from __future__ import annotations

import math
from pathlib import Path
import pytest
import chromadb

from app.services.embeddings import (
    EMBEDDING_DIM,
    generate_embedding,
    generate_embeddings_batch,
    get_embedding_model,
    resolve_local_snapshot_dir,
)
from app.services.vector_store import (
    add_chunks_to_vector_store,
    build_chunk_vector_id,
    count_vectors,
    delete_document_vectors,
    get_chunk_by_id,
    get_chunks_collection,
    query_vector_store,
)


@pytest.fixture()
def isolated_chroma(tmp_path: Path):
    """
    Creates an isolated ChromaDB PersistentClient in a unique temp directory.
    Guarantees zero reads or writes to the production ChromaDB directory.
    """
    chroma_tmp = tmp_path / "test_isolated_chroma"
    chroma_tmp.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(
        path=str(chroma_tmp),
        settings=chromadb.config.Settings(
            anonymized_telemetry=False,
            allow_reset=True,
        ),
    )
    return client


# ==============================================================================
# EMBEDDINGS TESTS
# ==============================================================================


def test_offline_model_snapshot_resolution():
    snapshot = resolve_local_snapshot_dir()
    assert snapshot is not None, "Local SentenceTransformer snapshot must exist"
    assert snapshot.is_dir()
    assert (snapshot / "model.safetensors").is_file()


def test_offline_model_loading_without_downloads():
    model = get_embedding_model()
    assert model is not None, "SentenceTransformer model must load from local cache"
    # Verify execution is on CPU
    assert model.device.type == "cpu"


def test_embedding_dimensions_and_normalization():
    text = "Wear high-visibility safety vests and hard hats in Zone A."
    vector = generate_embedding(text)

    # 1. Dimension check
    assert len(vector) == EMBEDDING_DIM
    assert EMBEDDING_DIM == 384
    assert isinstance(vector[0], float)

    # 2. L2 Normalization check (unit vector: magnitude approximately 1.0)
    magnitude = math.sqrt(sum(x * x for x in vector))
    assert abs(magnitude - 1.0) < 1e-4, f"Vector should be L2-normalized, got magnitude {magnitude}"


def test_empty_embedding_returns_zero_vector():
    vec_empty = generate_embedding("")
    vec_ws = generate_embedding("   \t\n  ")

    assert len(vec_empty) == 384
    assert all(x == 0.0 for x in vec_empty)
    assert len(vec_ws) == 384
    assert all(x == 0.0 for x in vec_ws)


def test_batch_embedding_generation():
    inputs = [
        "Safety goggles are required in the grinding booth.",
        "",
        "Chemical-resistant nitrile gloves are mandatory for solvent transfer.",
        "   ",
        "Fall-arrest harness must be tied off above 1.8 metres.",
    ]

    batch = generate_embeddings_batch(inputs, batch_size=2)
    assert len(batch) == 5

    # Valid non-empty items are normalized 384-d vectors
    for idx in (0, 2, 4):
        assert len(batch[idx]) == 384
        mag = math.sqrt(sum(x * x for x in batch[idx]))
        assert abs(mag - 1.0) < 1e-4

    # Empty and whitespace-only items are zero-vectors
    assert all(x == 0.0 for x in batch[1])
    assert all(x == 0.0 for x in batch[3])


# ==============================================================================
# VECTOR STORE TESTS (ISOLATED CLIENT)
# ==============================================================================


def test_deterministic_chunk_vector_ids():
    doc_id = "7050eaba-bb64-40dc-a79a-f6ce765f7e98"
    vid_0 = build_chunk_vector_id(doc_id, 0)
    vid_1 = build_chunk_vector_id(doc_id, 1)

    assert vid_0 == f"chk_{doc_id}_0"
    assert vid_1 == f"chk_{doc_id}_1"
    # Deterministic stability
    assert build_chunk_vector_id(doc_id, 0) == vid_0


def test_vector_store_isolated_crud(isolated_chroma):
    coll = get_chunks_collection(isolated_chroma)
    assert coll.count() == 0

    sample_chunks = [
        {
            "document_id": "doc_policy_1",
            "document_name": "Safety_Policy_Zone_A.pdf",
            "page_number": 1,
            "chunk_index": 0,
            "text": "All personnel entering Zone A must wear a certified safety helmet, high-visibility vest, and safety boots.",
        },
        {
            "document_id": "doc_policy_1",
            "document_name": "Safety_Policy_Zone_A.pdf",
            "page_number": 1,
            "chunk_index": 1,
            "text": "Emergency fire alarm protocol: immediately alert coworkers and evacuate to assembly point 3.",
        },
        {
            "document_id": "doc_chem_2",
            "document_name": "Chemical_Handling_SOP.pdf",
            "page_number": 2,
            "chunk_index": 0,
            "text": "For acid handling, wear chemical-resistant splash goggles, rubber apron, and neoprene gloves.",
        },
    ]

    # 1. Upsert
    added = add_chunks_to_vector_store(sample_chunks, client=isolated_chroma)
    assert added == 3
    assert count_vectors(isolated_chroma) == 3

    # 2. Get by deterministic ID
    record = get_chunk_by_id("chk_doc_policy_1_0", client=isolated_chroma)
    assert record is not None
    assert record["document_id"] == "doc_policy_1"
    assert record["page_number"] == 1
    assert "Zone A" in record["passage"]

    # 3. Query
    hits = query_vector_store("chemical gloves and acid protection", n_results=2, client=isolated_chroma)
    assert len(hits) > 0
    top_hit = hits[0]
    assert top_hit["document_id"] == "doc_chem_2"
    assert "neoprene gloves" in top_hit["passage"]
    assert 0.0 <= top_hit["similarity_score"] <= 1.0

    # 4. Idempotent re-upsert (no duplicate vectors)
    re_added = add_chunks_to_vector_store(sample_chunks, client=isolated_chroma)
    assert re_added == 3
    assert count_vectors(isolated_chroma) == 3

    # 5. Delete document
    delete_document_vectors("doc_policy_1", client=isolated_chroma)
    assert count_vectors(isolated_chroma) == 1
    remaining = query_vector_store("Zone A", client=isolated_chroma)
    assert all(h["document_id"] != "doc_policy_1" for h in remaining)
