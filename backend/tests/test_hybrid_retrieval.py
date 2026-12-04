from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock
import pytest
import chromadb

from app.services.knowledge import (
    SearchHit,
    SearchResult,
    are_chunks_equivalent,
    chunk_identifier,
    clean_text,
    hybrid_search,
    perform_semantic_search,
    reciprocal_rank_fusion,
)
from app.services.vector_store import add_chunks_to_vector_store


@pytest.fixture()
def isolated_chroma(tmp_path: Path):
    """
    Creates an isolated ChromaDB PersistentClient in a unique temporary directory.
    Guarantees zero reads or writes to the production ChromaDB directory.
    """
    chroma_tmp = tmp_path / "test_isolated_hybrid_chroma"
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
# 1. CHUNK EQUIVALENCE & DEDUPLICATION TESTS
# ==============================================================================


def test_are_chunks_equivalent_by_explicit_id():
    c1 = {"id": "chk_doc1_0", "document_id": "doc1", "text": "First passage"}
    c2 = {"id": "chk_doc1_0", "document_id": "doc1", "text": "First passage variant"}
    c3 = {"id": "chk_doc1_1", "document_id": "doc1", "text": "First passage"}

    assert are_chunks_equivalent(c1, c2)
    assert not are_chunks_equivalent(c1, c3)


def test_are_chunks_equivalent_by_chunk_index():
    c1 = {"document_id": "doc_a", "chunk_index": 2, "page_number": 1, "text": "Passage text A"}
    c2 = {"document_id": "doc_a", "chunk_index": 2, "page_number": 1, "passage": "Passage text A"}
    c3 = {"document_id": "doc_a", "chunk_index": 3, "page_number": 1, "text": "Passage text A"}
    c4 = {"document_id": "doc_b", "chunk_index": 2, "page_number": 1, "text": "Passage text A"}

    assert are_chunks_equivalent(c1, c2)
    assert not are_chunks_equivalent(c1, c3)
    assert not are_chunks_equivalent(c1, c4)


def test_are_chunks_equivalent_by_page_and_text_fingerprint():
    # In-memory chunk without chunk_index matching a ChromaDB chunk
    c_lex = {
        "document_id": "doc_chem",
        "page_number": 2,
        "text": "All personnel handling solvents must wear splash goggles and nitrile gloves.",
    }
    c_dense = {
        "id": "chk_doc_chem_0",
        "document_id": "doc_chem",
        "page_number": 2,
        "chunk_index": 0,
        "passage": "All personnel handling solvents must wear splash goggles and nitrile gloves.",
    }
    c_diff_page = {
        "document_id": "doc_chem",
        "page_number": 3,
        "text": "All personnel handling solvents must wear splash goggles and nitrile gloves.",
    }
    c_diff_text = {
        "document_id": "doc_chem",
        "page_number": 2,
        "text": "Emergency evacuation route to Assembly Point 4.",
    }

    assert are_chunks_equivalent(c_lex, c_dense)
    assert not are_chunks_equivalent(c_lex, c_diff_page)
    assert not are_chunks_equivalent(c_lex, c_diff_text)


def test_chunk_identifier_deterministic():
    c_with_id = {"id": "chk_custom_123", "document_id": "doc1"}
    assert chunk_identifier(c_with_id) == "chk_custom_123"

    c_with_idx = {"document_id": "doc_safety", "chunk_index": 4}
    assert chunk_identifier(c_with_idx) == "chk_doc_safety_4"

    c_without_idx = {
        "document_id": "doc_policy",
        "page_number": 2,
        "text": "Wear high-visibility vest in loading dock.",
    }
    cid = chunk_identifier(c_without_idx)
    assert cid.startswith("chk_doc_policy_p2_")
    # Repeated call produces deterministic output
    assert chunk_identifier(c_without_idx) == cid


# ==============================================================================
# 2. RECIPROCAL RANK FUSION (RRF) TESTS
# ==============================================================================


def test_reciprocal_rank_fusion_combines_and_deduplicates():
    sparse_list = [
        {"document_id": "doc1", "chunk_index": 0, "text": "Passage 1", "score": 0.85},
        {"document_id": "doc1", "chunk_index": 1, "text": "Passage 2", "score": 0.65},
        {"document_id": "doc2", "chunk_index": 0, "text": "Passage 3", "score": 0.45},
    ]
    dense_list = [
        {"document_id": "doc1", "chunk_index": 1, "text": "Passage 2", "similarity_score": 0.78},
        {"document_id": "doc1", "chunk_index": 0, "text": "Passage 1", "similarity_score": 0.72},
        {"document_id": "doc3", "chunk_index": 0, "text": "Passage 4", "similarity_score": 0.60},
    ]

    fused = reciprocal_rank_fusion([sparse_list, dense_list], k=60, weights=[1.0, 1.0])

    # Exactly 4 deduplicated unique chunks
    assert len(fused) == 4

    top_ids = [(item["document_id"], item["chunk_index"]) for item in fused]
    # The two chunks present in both rankers (doc1 chk 0 and doc1 chk 1) must be ranks 1 and 2
    assert ("doc1", 0) in top_ids[:2]
    assert ("doc1", 1) in top_ids[:2]

    # Verify score metadata preservation
    top_chunk = fused[0]
    assert "rrf_score" in top_chunk
    assert "normalized_rrf" in top_chunk
    assert "score" in top_chunk
    assert 0.0 < top_chunk["score"] <= 1.0
    assert top_chunk["sparse_score"] > 0.0
    assert top_chunk["dense_score"] > 0.0


def test_reciprocal_rank_fusion_empty_inputs():
    assert reciprocal_rank_fusion([]) == []
    assert reciprocal_rank_fusion([[]]) == []
    assert reciprocal_rank_fusion([[], []]) == []


# ==============================================================================
# 3. HYBRID SEARCH INTEGRATION & FALLBACK TESTS (ISOLATED CLIENT)
# ==============================================================================


@pytest.fixture()
def sample_corpus():
    return [
        {
            "document_id": "doc_zone_a",
            "document_name": "Safety_Policy_Zone_A.pdf",
            "page_number": 1,
            "chunk_index": 0,
            "text": "Workers entering Zone A must wear a certified safety helmet, high-visibility vest and safety shoes.",
        },
        {
            "document_id": "doc_fire",
            "document_name": "Fire_Emergency_Procedure.pdf",
            "page_number": 1,
            "chunk_index": 0,
            "text": "In case of fire or smoke, sound the alarm and proceed immediately to Assembly Point 3.",
        },
        {
            "document_id": "doc_chem",
            "document_name": "Chemical_Handling_SOP.pdf",
            "page_number": 1,
            "chunk_index": 0,
            "text": "For acid transfer in Zone C, wear chemical-resistant splash goggles, rubber apron, and neoprene gloves.",
        },
    ]


def test_hybrid_search_with_isolated_chromadb(isolated_chroma, sample_corpus):
    # Upsert test chunks into isolated ChromaDB
    add_chunks_to_vector_store(sample_corpus, client=isolated_chroma)

    hits = hybrid_search(
        "What PPE is mandatory in Zone A?",
        sample_corpus,
        limit=3,
        chroma_client=isolated_chroma,
    )

    assert len(hits) > 0
    top_hit = hits[0]
    assert top_hit.document_id == "doc_zone_a"
    assert top_hit.page_number == 1
    assert "safety helmet" in top_hit.passage.lower()
    assert 0.0 < top_hit.score <= 1.0


def test_hybrid_search_graceful_lexical_fallback_on_empty_chroma(isolated_chroma, sample_corpus):
    # ChromaDB has 0 vectors
    hits = hybrid_search(
        "emergency fire procedure and alarm",
        sample_corpus,
        limit=3,
        chroma_client=isolated_chroma,
    )

    # Should fall back cleanly to lexical search without error
    assert len(hits) > 0
    top_hit = hits[0]
    assert top_hit.document_id == "doc_fire"
    assert "alarm" in top_hit.passage.lower()


def test_hybrid_search_graceful_fallback_on_chroma_exception(sample_corpus):
    broken_client = MagicMock()
    broken_client.get_or_create_collection.side_effect = RuntimeError("ChromaDB connection unavailable")

    hits = hybrid_search(
        "What PPE is required when handling acid?",
        sample_corpus,
        limit=3,
        chroma_client=broken_client,
    )

    # Lexical fallback succeeds seamlessly despite vector store failure
    assert len(hits) > 0
    top_hit = hits[0]
    assert top_hit.document_id == "doc_chem"
    assert "acid" in top_hit.passage.lower()


def test_perform_semantic_search_hybrid_e2e(isolated_chroma, sample_corpus):
    add_chunks_to_vector_store(sample_corpus, client=isolated_chroma)

    result = perform_semantic_search(
        "What PPE is required in Zone A?",
        sample_corpus,
        limit=3,
        chroma_client=isolated_chroma,
    )

    assert isinstance(result, SearchResult)
    assert len(result.hits) > 0
    assert result.hits[0].document_id == "doc_zone_a"
    assert "safety helmet" in result.answer.lower() or "Zone A" in result.answer


def test_perform_semantic_search_out_of_domain_negative_query(isolated_chroma, sample_corpus):
    add_chunks_to_vector_store(sample_corpus, client=isolated_chroma)

    result = perform_semantic_search(
        "What is today's cafeteria lunch special and menu?",
        sample_corpus,
        limit=3,
        chroma_client=isolated_chroma,
    )

    assert result.answer == "No supporting information found in the uploaded documents."
    assert result.hits == []
