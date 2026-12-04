from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Sequence

from app.config import DATA_DIR, settings

logger = logging.getLogger("aegis_sight.embeddings")

# Enforce offline behavior across Hugging Face ecosystem
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

EMBEDDING_DIM = 384
CACHE_DIR = getattr(settings, "cache_dir", None) or (DATA_DIR / ".cache")

_model = None


def resolve_local_snapshot_dir() -> Path | None:
    """
    Locates the locally cached snapshot of sentence-transformers/all-MiniLM-L6-v2.
    Returns the Path to the snapshot directory if valid, or None if unavailable.
    """
    model_root = Path(CACHE_DIR) / "models--sentence-transformers--all-MiniLM-L6-v2" / "snapshots"
    if not model_root.is_dir():
        return None

    # Check known commit hash snapshot first
    default_snapshot = model_root / "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
    if (default_snapshot / "model.safetensors").is_file():
        return default_snapshot

    # Otherwise discover any available snapshot containing model weights
    for child in model_root.iterdir():
        if child.is_dir() and (child / "model.safetensors").is_file():
            return child

    return None


def get_embedding_model():
    """
    Loads and caches the SentenceTransformer model on CPU using only local files.
    Does not attempt network calls or automatic downloads.
    """
    global _model
    if _model is not None:
        return _model

    snapshot_dir = resolve_local_snapshot_dir()
    if snapshot_dir is None:
        logger.error(
            "Local SentenceTransformer snapshot not found under %s. Auto-download is disabled.",
            CACHE_DIR,
        )
        return None

    try:
        from sentence_transformers import SentenceTransformer

        logger.info("Loading SentenceTransformer model from offline snapshot: %s", snapshot_dir)
        _model = SentenceTransformer(
            str(snapshot_dir),
            cache_folder=str(CACHE_DIR),
            device="cpu",
            local_files_only=True,
        )
        return _model
    except Exception as exc:
        logger.error("Failed to load local SentenceTransformer model: %s", exc)
        _model = None
        return None


def generate_embedding(text: str) -> list[float]:
    """
    Generates a normalized 384-dimensional dense vector for a single text.
    If text is empty or whitespace-only, returns a zero vector.
    Raises RuntimeError if the offline model is unavailable.
    """
    clean = (text or "").strip()
    if not clean:
        return [0.0] * EMBEDDING_DIM

    model = get_embedding_model()
    if model is None:
        raise RuntimeError(
            "SentenceTransformer model 'all-MiniLM-L6-v2' is not available in local cache. "
            "Automatic online downloads are disabled for security and air-gap safety."
        )

    vec = model.encode(clean, normalize_embeddings=True)
    return [float(x) for x in vec]


def generate_embeddings_batch(
    texts: Sequence[str],
    batch_size: int = 32,
) -> list[list[float]]:
    """
    Batched generation of normalized dense embeddings on CPU.
    Preserves exact input indexing; empty or whitespace-only texts receive zero vectors.
    Raises RuntimeError if the offline model is unavailable.
    """
    if not texts:
        return []

    cleaned_texts = [(t or "").strip() for t in texts]
    non_empty_indices = [i for i, t in enumerate(cleaned_texts) if len(t) > 0]

    # Initialize results with zero vectors
    results: list[list[float]] = [[0.0] * EMBEDDING_DIM for _ in range(len(texts))]

    if not non_empty_indices:
        return results

    model = get_embedding_model()
    if model is None:
        raise RuntimeError(
            "SentenceTransformer model 'all-MiniLM-L6-v2' is not available in local cache. "
            "Automatic online downloads are disabled for security and air-gap safety."
        )

    inputs = [cleaned_texts[idx] for idx in non_empty_indices]
    encoded = model.encode(
        inputs,
        batch_size=batch_size,
        show_progress_bar=False,
        normalize_embeddings=True,
    )

    for i, original_idx in enumerate(non_empty_indices):
        results[original_idx] = [float(x) for x in encoded[i]]

    return results
