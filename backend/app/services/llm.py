from __future__ import annotations

import logging
import os
import re
from typing import Any

from app.config import settings

logger = logging.getLogger("aegis_sight.llm")

FALLBACK_INSUFFICIENT_EVIDENCE = "No supporting information found in the uploaded documents."

RAG_SYSTEM_PROMPT = """You are an industrial safety expert for Aegis Sight Workplace Intelligence.
Your task is to answer safety questions strictly using ONLY the provided verified document passages.

MANDATORY SAFETY RULES:
1. Grounding: Answer ONLY with facts directly stated in the context. Never invent safety rules, hazards, or PPE requirements.
2. Insufficient Evidence: If the context does not explicitly provide the information needed to answer the question, you must respond with:
"No supporting information found in the uploaded documents."
3. Citations: At the end of your answer, include the exact document name and page number for the evidence used, formatted as:
Source: <Document Name>, Page <Page Number>.
4. Format: Be concise, direct, professional, and safety-focused. Do not output conversational filler.
"""


def _get_api_key() -> str:
    """Retrieves the Gemini API key from configuration or environment without exposing it."""
    return (
        settings.llm_api_key
        or os.environ.get("SAFETY_LLM_API_KEY", "")
        or os.environ.get("GEMINI_API_KEY", "")
    ).strip()


def is_llm_available() -> bool:
    """Returns True if an LLM API key is configured in the environment or settings."""
    return bool(_get_api_key())


def validate_citations(answer: str, retrieved_passages: list[dict[str, Any]]) -> bool:
    """
    Validates that an LLM-generated answer contains verifiable source citations
    where every citation strictly matches both a retrieved document and its exact
    page number, or is the exact safe insufficient-evidence fallback.
    """
    clean_answer = (answer or "").strip()
    if not clean_answer:
        return False

    if clean_answer == FALLBACK_INSUFFICIENT_EVIDENCE:
        return True

    if not retrieved_passages:
        return False

    # Map retrieved documents and their valid page numbers
    doc_valid_pages: dict[str, set[int]] = {}
    for p in retrieved_passages:
        raw_name = (p.get("document_name") or "").strip()
        if not raw_name:
            continue
        try:
            page_num = int(p.get("page_number") or 1)
        except (ValueError, TypeError):
            page_num = 1

        base_name = re.sub(r"\.[a-zA-Z0-9]+$", "", raw_name).strip()
        spaced_name = base_name.replace("_", " ").strip()

        for variant in (raw_name, base_name, spaced_name):
            v_lower = variant.lower()
            if len(v_lower) > 2:
                doc_valid_pages.setdefault(v_lower, set()).add(page_num)

    if not doc_valid_pages:
        return False

    # Extract all citation lines / occurrences
    source_matches = list(re.finditer(r"(?:\[\s*)?(?:Source|Sources):\s*([^\]\r\n]+)", clean_answer, re.IGNORECASE))
    if not source_matches:
        return False

    citation_items: list[str] = []
    for sm in source_matches:
        line_content = sm.group(1).strip().rstrip("].)")
        parts = re.split(r";|\band\s+(?=[a-zA-Z0-9_\[])|(?<=\d)\s*,\s*(?=[a-zA-Z0-9_\[])", line_content)
        for part in parts:
            p_strip = part.strip(" \t\n,[]()")
            if p_strip:
                citation_items.append(p_strip)

    if not citation_items:
        return False

    # Validate each citation item against the retrieved document and page
    for item in citation_items:
        m = re.search(r"^(.*?)(?:,\s*|\s*\(|\s*-\s*|\s+)Page\s*(\d+)\b", item, re.IGNORECASE)
        if not m:
            # Missing page number or invalid citation formatting
            return False

        cited_doc_raw = m.group(1).strip().strip("[](),")
        page_str = m.group(2).strip()
        try:
            cited_page = int(page_str)
        except ValueError:
            return False

        cited_doc_lower = cited_doc_raw.lower()
        cited_doc_lower = re.sub(r"^(?:\[\d+\]|\d+\.|\*|-)\s*", "", cited_doc_lower).strip()

        matched_pages: set[int] | None = None
        for valid_key, valid_pages in doc_valid_pages.items():
            if cited_doc_lower == valid_key:
                matched_pages = valid_pages
                break
            if len(valid_key) > 3 and (cited_doc_lower.endswith(valid_key) or valid_key in cited_doc_lower):
                matched_pages = valid_pages
                break

        if matched_pages is None:
            # Document name not in retrieved passages
            return False

        if cited_page not in matched_pages:
            # Page number does not match retrieved passage for this document
            return False

    return True


def _local_deterministic_fallback(query: str, retrieved_passages: list[dict[str, Any]]) -> str:
    """
    Invokes the local rule-grounded synthesis engine without network access.
    """
    from app.services.knowledge import SearchHit, synthesize_answer

    hits = [
        SearchHit(
            document_id=str(p.get("document_id") or ""),
            document_name=str(p.get("document_name") or ""),
            page_number=int(p.get("page_number") or 1),
            passage=str(p.get("passage") or ""),
            score=float(p.get("relevance_score") or p.get("similarity_score") or p.get("score") or 0.0),
        )
        for p in retrieved_passages
    ]
    return synthesize_answer(query, hits)


def generate_grounded_answer(
    query: str,
    retrieved_passages: list[dict[str, Any]],
) -> str:
    """
    Synthesizes a grounded answer using Google Gemini if configured,
    or falls back deterministically to rule-grounded synthesis.

    - Offline mode: If no API key is configured, uses local deterministic synthesis with zero network calls.
    - Gemini mode: Connects via google.genai SDK with 10s timeout, temperature 0.0, max 600 tokens.
    - Hallucination guardrail: Validates citations; falls back safely if citations are missing or invalid.
    """
    clean_query = (query or "").strip()
    if not clean_query:
        return FALLBACK_INSUFFICIENT_EVIDENCE

    if not retrieved_passages:
        return FALLBACK_INSUFFICIENT_EVIDENCE

    api_key = _get_api_key()
    if not api_key:
        logger.debug("No Gemini API key configured. Utilizing local deterministic synthesis.")
        return _local_deterministic_fallback(clean_query, retrieved_passages)

    # Format retrieved passages context block
    context_blocks = []
    for idx, p in enumerate(retrieved_passages, start=1):
        doc_name = p.get("document_name", "Unknown Document")
        page_num = p.get("page_number", 1)
        passage_text = (p.get("passage") or "").strip()
        context_blocks.append(f"[{idx}] Document: {doc_name} (Page {page_num})\nPassage: \"{passage_text}\"")

    context_str = "\n\n".join(context_blocks)
    prompt = f"USER QUESTION: {clean_query}\n\nRETRIEVED SAFETY POLICY CONTEXT:\n{context_str}\n\nGROUNDED ANSWER:"

    try:
        from google import genai
        from google.genai import types

        # Enforce 10-second client timeout
        http_options = types.HttpOptions(timeout=10.0)
        client = genai.Client(api_key=api_key, http_options=http_options)

        model_name = settings.llm_model or "gemini-1.5-flash"
        if not model_name.startswith("gemini-"):
            model_name = "gemini-1.5-flash"

        response = client.models.generate_content(
            model=model_name,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=RAG_SYSTEM_PROMPT,
                temperature=0.0,
                max_output_tokens=600,
            ),
        )

        answer_text = (getattr(response, "text", None) or "").strip()
        if not answer_text:
            logger.warning("Gemini returned empty response. Reverting to local deterministic synthesis.")
            return _local_deterministic_fallback(clean_query, retrieved_passages)

        # Validate answer grounding and citations
        if not validate_citations(answer_text, retrieved_passages):
            logger.warning(
                "Gemini answer failed citation validation. Reverting to local deterministic synthesis."
            )
            return _local_deterministic_fallback(clean_query, retrieved_passages)

        return answer_text

    except Exception as exc:
        # Scrub any sensitive tokens from error logging
        err_msg = str(exc)
        if api_key in err_msg:
            err_msg = err_msg.replace(api_key, "[REDACTED_API_KEY]")
        logger.warning(
            "Gemini LLM generation failed (%s). Falling back to deterministic grounded synthesis.",
            err_msg,
        )
        return _local_deterministic_fallback(clean_query, retrieved_passages)
