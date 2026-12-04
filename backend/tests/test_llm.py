from __future__ import annotations

import logging
from unittest.mock import MagicMock, patch

import pytest

from app.config import settings
from app.services.knowledge import perform_semantic_search
from app.services.llm import (
    FALLBACK_INSUFFICIENT_EVIDENCE,
    RAG_SYSTEM_PROMPT,
    generate_grounded_answer,
    is_llm_available,
    validate_citations,
)


# ==============================================================================
# 1. API KEY AVAILABILITY TESTS
# ==============================================================================


def test_is_llm_available_false_when_no_key(monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "")
    monkeypatch.delenv("SAFETY_LLM_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    assert not is_llm_available()


def test_is_llm_available_true_with_settings_key(monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "test_gemini_key_123")
    assert is_llm_available()


def test_is_llm_available_true_with_env_var(monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "")
    monkeypatch.setenv("SAFETY_LLM_API_KEY", "env_safety_key_456")
    assert is_llm_available()

    monkeypatch.delenv("SAFETY_LLM_API_KEY", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "env_gemini_key_789")
    assert is_llm_available()


# ==============================================================================
# 2. INPUT VALIDATION & OFFLINE DETERMINISTIC FALLBACK TESTS
# ==============================================================================


def test_generate_grounded_answer_empty_inputs(monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "")

    # Empty query
    assert generate_grounded_answer("", [{"passage": "text"}]) == FALLBACK_INSUFFICIENT_EVIDENCE
    assert generate_grounded_answer("   ", [{"passage": "text"}]) == FALLBACK_INSUFFICIENT_EVIDENCE

    # Empty passages
    assert generate_grounded_answer("What PPE is required?", []) == FALLBACK_INSUFFICIENT_EVIDENCE


def test_generate_grounded_answer_offline_fallback(monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "")
    monkeypatch.delenv("SAFETY_LLM_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    sample_passages = [
        {
            "document_id": "doc_safety_1",
            "document_name": "Plant_Safety_Manual.pdf",
            "page_number": 1,
            "passage": "Workers entering Zone A must wear a certified safety helmet, high-visibility vest and protective safety shoes.",
            "similarity_score": 0.95,
        }
    ]

    answer = generate_grounded_answer("What PPE is mandatory in Zone A?", sample_passages)
    assert "Zone A" in answer
    assert "helmet" in answer or "vest" in answer or "safety shoes" in answer

    # Out-of-domain query in offline mode
    out_of_domain = generate_grounded_answer("What is the recipe for chocolate chip cookies?", sample_passages)
    assert out_of_domain == FALLBACK_INSUFFICIENT_EVIDENCE


# ==============================================================================
# 3. CITATION VALIDATION TESTS
# ==============================================================================


@pytest.fixture()
def sample_retrieved_passages():
    return [
        {
            "document_id": "doc_1",
            "document_name": "Plant_Safety_Manual.pdf",
            "page_number": 1,
            "passage": "Workers entering Zone A must wear safety helmets and high-visibility vests.",
        },
        {
            "document_id": "doc_2",
            "document_name": "Chemical_Safety.pdf",
            "page_number": 3,
            "passage": "Chemical handling requires nitrile gloves and splash goggles.",
        },
    ]


def test_citation_validation_correct_document_and_page(sample_retrieved_passages):
    # Standard format matching both document and exact page
    ans1 = "Workers must wear safety helmets.\nSource: Plant_Safety_Manual.pdf, Page 1"
    assert validate_citations(ans1, sample_retrieved_passages) is True

    # Base name without extension with correct page
    ans2 = "Workers must wear safety helmets.\nSource: Plant_Safety_Manual, Page 1"
    assert validate_citations(ans2, sample_retrieved_passages) is True

    # Spaced name with correct page
    ans3 = "Workers must wear safety helmets.\nSource: Plant Safety Manual, Page 1"
    assert validate_citations(ans3, sample_retrieved_passages) is True


def test_citation_validation_correct_document_incorrect_page(sample_retrieved_passages):
    # Document exists in retrieved passages, but page number does not match
    ans_wrong_page = "Workers must wear safety helmets.\nSource: Plant_Safety_Manual.pdf, Page 2"
    assert validate_citations(ans_wrong_page, sample_retrieved_passages) is False

    ans_out_of_bounds = "Workers must wear safety helmets.\nSource: Plant_Safety_Manual.pdf, Page 99"
    assert validate_citations(ans_out_of_bounds, sample_retrieved_passages) is False


def test_citation_validation_correct_page_incorrect_document(sample_retrieved_passages):
    # Page 1 matches a valid page in retrieved passages, but document name was not retrieved
    ans_invented_doc = "Workers must wear safety helmets.\nSource: Warehouse_Guide.pdf, Page 1"
    assert validate_citations(ans_invented_doc, sample_retrieved_passages) is False

    # Page 3 matches doc_2's page, but attributed to an unretrieved document
    ans_invented_doc2 = "Wear splash goggles.\nSource: External_Safety_Report.pdf, Page 3"
    assert validate_citations(ans_invented_doc2, sample_retrieved_passages) is False


def test_citation_validation_missing_page_number(sample_retrieved_passages):
    # Document name is present but page number is omitted
    ans_no_page1 = "Workers must wear safety helmets.\nSource: Plant_Safety_Manual.pdf"
    assert validate_citations(ans_no_page1, sample_retrieved_passages) is False

    ans_no_page2 = "Workers must wear safety helmets.\nSource: Plant_Safety_Manual"
    assert validate_citations(ans_no_page2, sample_retrieved_passages) is False

    # Text completely lacking any citation tags
    ans_no_tag = "Workers in Zone A must wear certified safety helmets."
    assert validate_citations(ans_no_tag, sample_retrieved_passages) is False


def test_citation_validation_multiple_valid_citations(sample_retrieved_passages):
    # Multiple valid citations on separate lines
    ans_multi_lines = (
        "Helmets are required in Zone A, and splash goggles for chemical handling.\n"
        "Source: Plant_Safety_Manual.pdf, Page 1\n"
        "Source: Chemical_Safety.pdf, Page 3"
    )
    assert validate_citations(ans_multi_lines, sample_retrieved_passages) is True

    # Multiple valid citations separated by semicolon
    ans_multi_semi = (
        "Helmets and goggles are required.\n"
        "Sources: Plant_Safety_Manual.pdf, Page 1; Chemical_Safety.pdf, Page 3"
    )
    assert validate_citations(ans_multi_semi, sample_retrieved_passages) is True

    # Multiple valid bracketed citations
    ans_multi_bracket = (
        "Safety gear is mandatory. [Source: Plant_Safety_Manual.pdf, Page 1], [Source: Chemical_Safety.pdf, Page 3]"
    )
    assert validate_citations(ans_multi_bracket, sample_retrieved_passages) is True


def test_citation_validation_mixed_valid_and_invalid_citations(sample_retrieved_passages):
    # One valid citation and one with an incorrect page number
    ans_mixed_page = (
        "Helmets and goggles are required.\n"
        "Source: Plant_Safety_Manual.pdf, Page 1\n"
        "Source: Chemical_Safety.pdf, Page 99"
    )
    assert validate_citations(ans_mixed_page, sample_retrieved_passages) is False

    # One valid citation and one with an unretrieved document
    ans_mixed_doc = (
        "Helmets and goggles are required.\n"
        "Source: Plant_Safety_Manual.pdf, Page 1\n"
        "Source: External_Safety_Blog.pdf, Page 3"
    )
    assert validate_citations(ans_mixed_doc, sample_retrieved_passages) is False

    # One valid citation and one missing a page number
    ans_mixed_missing = (
        "Helmets and goggles are required.\n"
        "Source: Plant_Safety_Manual.pdf, Page 1\n"
        "Source: Chemical_Safety.pdf"
    )
    assert validate_citations(ans_mixed_missing, sample_retrieved_passages) is False


def test_citation_validation_fallback_and_edge_cases(sample_retrieved_passages):
    # Exact insufficient evidence fallback
    assert validate_citations(FALLBACK_INSUFFICIENT_EVIDENCE, sample_retrieved_passages) is True

    # Empty answer or whitespace
    assert validate_citations("", sample_retrieved_passages) is False
    assert validate_citations("   ", sample_retrieved_passages) is False

    # Empty retrieved passages
    valid_ans = "Workers must wear helmets.\nSource: Plant_Safety_Manual.pdf, Page 1"
    assert validate_citations(valid_ans, []) is False


# ==============================================================================
# 4. GEMINI INTEGRATION & MOCKED NETWORK TESTS
# ==============================================================================


def test_gemini_integration_success_mocked(monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "mock_gemini_api_key_xyz")

    sample_passages = [
        {
            "document_id": "doc_plant_1",
            "document_name": "Plant_Safety_Manual.pdf",
            "page_number": 2,
            "passage": "Hearing protection must be worn when operating grinding equipment.",
            "similarity_score": 0.92,
        }
    ]

    mock_response = MagicMock()
    mock_response.text = (
        "Hearing protection is required when operating grinding machinery.\n"
        "Source: Plant_Safety_Manual.pdf, Page 2."
    )

    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = mock_response

    with patch("google.genai.Client", return_value=mock_client) as mock_client_cls:
        ans = generate_grounded_answer("What PPE is needed for grinding?", sample_passages)

        # Verify Client initialized with 10.0s timeout in HttpOptions
        assert mock_client_cls.called
        kwargs = mock_client_cls.call_args.kwargs
        assert kwargs["api_key"] == "mock_gemini_api_key_xyz"
        assert kwargs["http_options"].timeout == 10.0

        # Verify generate_content parameters
        call_kwargs = mock_client.models.generate_content.call_args.kwargs
        assert call_kwargs["config"].temperature == 0.0
        assert call_kwargs["config"].max_output_tokens == 600
        assert call_kwargs["config"].system_instruction == RAG_SYSTEM_PROMPT

        # Verify answer returned
        assert "Hearing protection" in ans
        assert "Plant_Safety_Manual.pdf" in ans


def test_gemini_citation_failure_triggers_deterministic_fallback(monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "mock_gemini_api_key_xyz")

    sample_passages = [
        {
            "document_id": "doc_plant_1",
            "document_name": "Plant_Safety_Manual.pdf",
            "page_number": 1,
            "passage": "Workers entering Zone A must wear a certified safety helmet, high-visibility vest and protective safety shoes.",
            "similarity_score": 0.95,
        }
    ]

    # Case A: Model returned text without any document citations (hallucinated structure)
    mock_response = MagicMock()
    mock_response.text = "Just wear a helmet and vest."

    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = mock_response

    with patch("google.genai.Client", return_value=mock_client):
        ans = generate_grounded_answer("What PPE is mandatory in Zone A?", sample_passages)
        # Citation validation rejected the response and safely fell back to local synthesis
        assert "Workers entering Zone A must wear a certified safety helmet" in ans

    # Case B: Model returned text with correct document but incorrect page number
    mock_response_bad_page = MagicMock()
    mock_response_bad_page.text = (
        "Workers in Zone A must wear safety helmets.\n"
        "Source: Plant_Safety_Manual.pdf, Page 42."
    )
    mock_client.models.generate_content.return_value = mock_response_bad_page

    with patch("google.genai.Client", return_value=mock_client):
        ans_bad_page = generate_grounded_answer("What PPE is mandatory in Zone A?", sample_passages)
        # Rejects incorrect page and reverts to local deterministic synthesis
        assert "Workers entering Zone A must wear a certified safety helmet" in ans_bad_page

    # Case C: Model returned text with missing page number
    mock_response_no_page = MagicMock()
    mock_response_no_page.text = (
        "Workers in Zone A must wear safety helmets.\n"
        "Source: Plant_Safety_Manual.pdf"
    )
    mock_client.models.generate_content.return_value = mock_response_no_page

    with patch("google.genai.Client", return_value=mock_client):
        ans_no_page = generate_grounded_answer("What PPE is mandatory in Zone A?", sample_passages)
        # Rejects missing page and reverts to local deterministic synthesis
        assert "Workers entering Zone A must wear a certified safety helmet" in ans_no_page


def test_gemini_timeout_triggers_deterministic_fallback(monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "mock_gemini_api_key_xyz")

    sample_passages = [
        {
            "document_id": "doc_plant_1",
            "document_name": "Plant_Safety_Manual.pdf",
            "page_number": 1,
            "passage": "Workers entering Zone A must wear a certified safety helmet, high-visibility vest and protective safety shoes.",
            "similarity_score": 0.95,
        }
    ]

    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = TimeoutError("Request timed out after 10.0 seconds")

    with patch("google.genai.Client", return_value=mock_client):
        ans = generate_grounded_answer("What PPE is mandatory in Zone A?", sample_passages)

        # Timeout handled cleanly; deterministic synthesis invoked
        assert "Workers entering Zone A must wear a certified safety helmet" in ans


def test_gemini_api_key_redaction_in_logs(monkeypatch, caplog):
    secret_key = "super_secret_gemini_api_key_9999"
    monkeypatch.setattr(settings, "llm_api_key", secret_key)

    sample_passages = [
        {
            "document_id": "doc_plant_1",
            "document_name": "Plant_Safety_Manual.pdf",
            "page_number": 1,
            "passage": "Workers entering Zone A must wear a certified safety helmet, high-visibility vest and protective safety shoes.",
            "similarity_score": 0.95,
        }
    ]

    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = RuntimeError(f"Connection failed with key {secret_key}")

    with caplog.at_level(logging.WARNING):
        with patch("google.genai.Client", return_value=mock_client):
            ans = generate_grounded_answer("What PPE is mandatory in Zone A?", sample_passages)

            # Verification: API key must NOT be leaked into logs
            assert secret_key not in caplog.text
            assert "[REDACTED_API_KEY]" in caplog.text

            # Verification: Safe local synthesis returned
            assert "Workers entering Zone A must wear a certified safety helmet" in ans


def test_gemini_empty_response_triggers_deterministic_fallback(monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "mock_gemini_api_key_xyz")

    sample_passages = [
        {
            "document_id": "doc_plant_1",
            "document_name": "Plant_Safety_Manual.pdf",
            "page_number": 1,
            "passage": "Workers entering Zone A must wear a certified safety helmet, high-visibility vest and protective safety shoes.",
            "similarity_score": 0.95,
        }
    ]

    mock_response = MagicMock()
    mock_response.text = ""

    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = mock_response

    with patch("google.genai.Client", return_value=mock_client):
        ans = generate_grounded_answer("What PPE is mandatory in Zone A?", sample_passages)
        assert "Workers entering Zone A must wear a certified safety helmet" in ans


# ==============================================================================
# 5. SEMANTIC SEARCH INTEGRATION TEST
# ==============================================================================


def test_perform_semantic_search_offline_and_llm_integration(monkeypatch):
    chunks = [
        {
            "document_id": "doc_1",
            "document_name": "Emergency_Procedures.pdf",
            "page_number": 3,
            "text": "During a fire emergency, activate the alarm, evacuate through the nearest safe exit, and proceed to the assembly point.",
        }
    ]

    # Offline mode (no API key)
    monkeypatch.setattr(settings, "llm_api_key", "")
    res_offline = perform_semantic_search("What should workers do during a fire emergency?", chunks)
    assert len(res_offline.hits) > 0
    assert "alarm" in res_offline.answer.lower()
    assert "assembly point" in res_offline.answer.lower()

    # Online mode (mocked Gemini with valid citation)
    monkeypatch.setattr(settings, "llm_api_key", "mock_key_abc")
    mock_response = MagicMock()
    mock_response.text = (
        "In a fire emergency, raise the alarm and proceed to the assembly point.\n"
        "Source: Emergency_Procedures.pdf, Page 3."
    )
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = mock_response

    with patch("google.genai.Client", return_value=mock_client):
        res_online = perform_semantic_search("What should workers do during a fire emergency?", chunks)
        assert len(res_online.hits) > 0
        assert "Source: Emergency_Procedures.pdf, Page 3." in res_online.answer
