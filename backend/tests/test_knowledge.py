from __future__ import annotations

from pathlib import Path

from pypdf import PdfReader

from app.services.knowledge import chunk_pages, perform_semantic_search, strip_boundary_fragment


def _sample_policy_chunks() -> list[dict]:
    pdf_path = Path("data/documents/10e30ffe-cad0-43a5-ba0f-b8486316ce7e.pdf")
    if not pdf_path.is_file():
        pdf_path = Path("backend/data/documents/10e30ffe-cad0-43a5-ba0f-b8486316ce7e.pdf")
    if not pdf_path.is_file():
        raise FileNotFoundError(f"Sample policy PDF not found: {pdf_path}")

    reader = PdfReader(str(pdf_path))
    pages = [
        (page_number, page.extract_text() or "")
        for page_number, page in enumerate(reader.pages, start=1)
    ]

    chunks = chunk_pages(pages)
    return [
        {
            "document_id": "sample-policy-test",
            "document_name": "Aegis_Sight_Sample_Workplace_Safety_Policy.pdf",
            "page_number": page_number,
            "text": text,
        }
        for chunk_index, page_number, text in chunks
    ]

def test_strip_boundary_fragment():
    dirty = "must not be used. The worker must report it to the supervisor. 3. Zone-Specific Requirements"
    cleaned = strip_boundary_fragment(dirty)
    assert not cleaned.startswith("must not be used.")
    assert cleaned.startswith("The worker must report")


def test_chunk_pages_preserves_sentences():
    pages = [
        (1, "First rule here. Second rule applies. Third rule mandatory."),
        (2, "Fourth rule applies. Fifth rule in effect."),
    ]
    chunks = chunk_pages(pages, chunk_size_words=10, overlap_words=4)
    assert len(chunks) >= 2
    for _, _, text in chunks:
        assert not text.startswith("rule ")
        assert text[0].isupper()


def test_all_five_sample_policy_qa_questions():
    chunks = _sample_policy_chunks()
    assert len(chunks) >= 5, "Database must have indexed sample policy chunks"

    # 1. Zone A
    res1 = perform_semantic_search("What PPE is required in Zone A?", chunks)
    assert res1.answer == "Workers entering Zone A must wear a certified safety helmet, high-visibility vest and protective safety shoes."
    assert "must not be used." not in res1.answer
    assert len(res1.hits) > 0
    assert "Safety_Policy" in res1.hits[0].document_name
    assert res1.hits[0].page_number in (1, 2)

    # 1b. Zone A mandatory variant
    res1b = perform_semantic_search("What PPE is mandatory in Zone A?", chunks)
    assert res1b.answer == "Workers entering Zone A must wear a certified safety helmet, high-visibility vest and protective safety shoes."

    # 2. Grinding area / Production floor PPE
    res2 = perform_semantic_search("What PPE is required in the grinding area?", chunks)
    assert len(res2.hits) > 0
    assert len(res2.answer) > 15

    # 3. Chemical handling
    res3 = perform_semantic_search("What PPE is required when handling chemicals?", chunks)
    assert "chemical" in res3.answer.lower() or "gloves" in res3.answer.lower()
    assert len(res3.hits) > 0

    # 4. INS-014
    res4 = perform_semantic_search("What corrective action is required for INS-014?", chunks)
    assert "scaffold" in res4.answer.lower() or "ladder" in res4.answer.lower() or "stop" in res4.answer.lower()
    assert len(res4.hits) > 0

    # 5. Fire emergency
    res5 = perform_semantic_search("What should workers do during a fire emergency?", chunks)
    assert "raise the alarm" in res5.answer.lower()
    assert "nearest safe exit" in res5.answer.lower()
    assert "assembly point" in res5.answer.lower()
    assert len(res5.hits) > 0

    # 6. Negative query
    res6 = perform_semantic_search("What is the cafeteria lunch menu?", chunks)
    assert res6.answer == "No supporting information found in the uploaded documents."
    assert res6.hits == []
