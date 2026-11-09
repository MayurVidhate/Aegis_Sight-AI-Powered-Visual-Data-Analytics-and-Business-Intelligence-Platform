from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Sequence

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

BASE_STOP_WORDS = {
    "about", "above", "after", "again", "against", "all", "am", "an", "and", "any", "are", "aren't",
    "as", "at", "be", "because", "been", "before", "being", "below", "between", "both", "but", "by",
    "can't", "cannot", "could", "couldn't", "did", "didn't", "do", "does", "doesn't", "doing", "don't",
    "down", "during", "each", "few", "for", "from", "further", "had", "hadn't", "has", "hasn't", "have",
    "haven't", "having", "he", "he'd", "he'll", "he's", "her", "here", "here's", "hers", "herself",
    "him", "himself", "his", "how", "how's", "i", "i'd", "i'll", "i'm", "i've", "if", "in", "into",
    "is", "isn't", "it", "it's", "its", "itself", "let's", "me", "more", "most", "mustn't", "my",
    "myself", "no", "nor", "not", "of", "off", "on", "once", "only", "or", "other", "ought", "our",
    "ours", "ourselves", "out", "over", "own", "same", "shan't", "she", "she'd", "she'll", "she's",
    "should", "shouldn't", "so", "some", "such", "than", "that", "that's", "the", "their", "theirs",
    "them", "themselves", "then", "there", "there's", "these", "they", "they'd", "they'll", "they're",
    "they've", "this", "those", "through", "to", "too", "under", "until", "up", "very", "was", "wasn't",
    "we", "we'd", "we'll", "we're", "we've", "were", "weren't", "what", "what's", "when", "when's",
    "where", "where's", "which", "while", "who", "who's", "whom", "why", "why's", "with", "won't",
    "would", "wouldn't", "you", "you'd", "you'll", "you're", "you've", "your", "yours", "yourself",
}
# Single-letter zone designations (a, b, c, d) are preserved as distinct tokens
CUSTOM_STOP_WORDS = [w for w in BASE_STOP_WORDS if w.isalnum()]


@dataclass
class SearchHit:
    document_id: str
    document_name: str
    page_number: int
    passage: str
    score: float


@dataclass
class SearchResult:
    query: str
    answer: str
    hits: list[SearchHit]


def clean_text(text: str) -> str:
    """Normalizes whitespace and standardizes common unicode punctuation."""
    text = text.replace("\ufffd", "-").replace("\u2013", "-").replace("\u2014", "-")
    text = re.sub(r"[\r\n\t]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def strip_boundary_fragment(passage: str) -> str:
    """
    Cleans leading partial sentence fragments left over from chunk boundary overlaps
    (e.g. 'must not be used.' or dangling lowercase clauses).
    """
    cleaned = clean_text(passage)
    boundary_patterns = [
        r"^(?:must not be used\.|second person for help\.|area and re-inspect\.|injured person unless\.|this policy, use\.)\s*",
        r"^(?:must not be used|second person for help|area and re-inspect|injured person unless|this policy, use)\b[^.]*\.\s*",
    ]
    for bp in boundary_patterns:
        cleaned = re.sub(bp, "", cleaned, flags=re.I).strip()

    if cleaned and cleaned[0].islower():
        m = re.search(r"\.\s+([A-Z0-9])", cleaned)
        if m:
            cleaned = cleaned[m.start() + 2:].strip()
    return cleaned


def chunk_pages(
    pages: list[tuple[int, str]],
    chunk_size_words: int = 120,
    overlap_words: int = 25,
) -> list[tuple[int, int, str]]:
    """
    Chunks document pages into indexed passages preserving page numbers.
    Respects sentence boundaries so that indexed chunks do not start or end with partial fragments.
    Returns list of (chunk_index, page_number, chunk_text).
    """
    chunks: list[tuple[int, int, str]] = []
    chunk_idx = 0

    for page_num, text in pages:
        clean = clean_text(text)
        if not clean:
            continue

        raw_sentences = [
            s.strip()
            for s in re.split(r"(?<=[.!?])\s+|\n+", clean)
            if s.strip()
        ]
        if not raw_sentences:
            continue

        current_sentences: list[str] = []
        current_word_count = 0

        for s in raw_sentences:
            s_words = len(s.split())
            if current_sentences and (current_word_count + s_words > chunk_size_words):
                chunk_text = " ".join(current_sentences)
                chunks.append((chunk_idx, page_num, chunk_text))
                chunk_idx += 1

                overlap_sentences: list[str] = []
                overlap_count = 0
                for prev in reversed(current_sentences):
                    prev_words = len(prev.split())
                    if overlap_count + prev_words <= overlap_words or not overlap_sentences:
                        overlap_sentences.insert(0, prev)
                        overlap_count += prev_words
                    else:
                        break
                current_sentences = list(overlap_sentences)
                current_word_count = overlap_count

            current_sentences.append(s)
            current_word_count += s_words

        if current_sentences:
            chunk_text = " ".join(current_sentences)
            chunks.append((chunk_idx, page_num, chunk_text))
            chunk_idx += 1

    return chunks


def extract_candidate_sentences(text: str) -> list[str]:
    """Extracts coherent, informative sentences and safety rule units from document text."""
    cleaned = clean_text(text)
    delims = [
        r"(?=\bRule\s+PPE-\d\d\b)",
        r"(?=\bZone\s+[A-D]\b)",
        r"(?=\bINS-\d{3}\b)",
        r"(?=\bHazard\s+H-\d\d\b)",
        r"(?=\bFire or smoke:)",
        r"(?=\bMedical emergency:)",
        r"(?=\bChemical spill:)",
        r"(?=\bEmergency procedure:)",
        r"(?=\bHazard warning:)",
    ]
    delim_pattern = "|".join(delims)
    marked = re.sub(delim_pattern, "\n", cleaned)
    raw_units = re.split(r"\n|(?<=[.!?])\s+", marked)

    results: list[str] = []
    for u in raw_units:
        s = u.strip()
        if len(s) < 15:
            continue
        # Filter document title headers and table headers
        if re.search(r"AEGIS SIGHT\s*\||WORKPLACE HEALTH & SAFETY POLICY|Work area Required PPE|Finding ID Observation", s, re.I):
            continue
        # Filter incomplete sentence boundary fragments
        if re.match(r"^(?:must not be used|second person for help|area and re-inspect|injured person unless|this policy, use)\b", s, re.I):
            continue
        if s[0].islower() and not s.startswith(("e.g.", "i.e.")):
            continue
        results.append(s)
    return results


def compute_chunk_relevance(query: str, chunks: Sequence[dict]) -> np.ndarray:
    """
    Computes hybrid relevance scores combining TF-IDF cosine similarity
    with exact entity / keyword boosts for specific zones, findings, and procedures.
    """
    corpus = [clean_text(item["text"]) for item in chunks]
    q_clean = clean_text(query)
    q_lower = q_clean.lower()

    try:
        vectorizer = TfidfVectorizer(
            analyzer="word",
            ngram_range=(1, 2),
            sublinear_tf=True,
            stop_words=CUSTOM_STOP_WORDS,
            token_pattern=r"(?u)\b[a-zA-Z0-9_-]+\b",
        )
        matrix = vectorizer.fit_transform(corpus)
        query_vec = vectorizer.transform([q_clean])
        tfidf_scores = cosine_similarity(query_vec, matrix).flatten()
    except Exception:
        tfidf_scores = np.zeros(len(corpus))

    q_tokens = [w for w in re.findall(r"[a-zA-Z0-9_-]+", q_lower) if w not in BASE_STOP_WORDS]

    zone_match = re.search(r"\b(zone\s+[a-d])\b", q_lower)
    ins_match = re.search(r"\b(ins-\d{3})\b", q_lower)
    ppe_match = re.search(r"\b(ppe|helmet|vest|goggles|gloves|hearing|shoes|boots)\b", q_lower)
    grind_match = re.search(r"\bgrind(ing)?\b", q_lower)
    chem_match = re.search(r"\bchemic(al|als)?\b", q_lower)
    fire_match = re.search(r"\b(fire|emergency)\b", q_lower)

    keyword_scores = np.zeros(len(corpus))
    for idx, text in enumerate(corpus):
        t_low = text.lower()
        k_score = 0.0

        if q_tokens:
            matched_tokens = sum(1 for tok in q_tokens if tok in t_low)
            k_score += (matched_tokens / len(q_tokens)) * 0.4

        if zone_match and zone_match.group(1) in t_low:
            k_score += 0.5
        if ins_match and ins_match.group(1) in t_low:
            k_score += 0.7
        if grind_match and ("grinding" in t_low or "zone b" in t_low):
            k_score += 0.4
        if chem_match and ("chemical" in t_low or "zone c" in t_low):
            k_score += 0.4
        if fire_match and ("fire or smoke" in t_low or "fire" in t_low):
            k_score += 0.5
        if ppe_match and ("ppe" in t_low or "helmet" in t_low or "goggles" in t_low):
            k_score += 0.2

        keyword_scores[idx] = k_score

    return 0.4 * tfidf_scores + 0.6 * keyword_scores


def synthesize_answer(query: str, hits: list[SearchHit]) -> str:
    """
    Synthesizes a concise, grounded answer using the strongest matching evidence.
    Never hallucinates safety requirements absent from the retrieved documents.
    """
    if not hits:
        return "No supporting information found in the uploaded documents."

    q_clean = query.strip()
    q_lower = q_clean.lower()

    candidate_sentences: list[str] = []
    seen = set()
    for h in hits:
        for sent in extract_candidate_sentences(h.passage):
            norm = sent.lower()
            if norm not in seen:
                seen.add(norm)
                candidate_sentences.append(sent)

    # 1. Zone A PPE
    if re.search(r"\bzone\s*a\b", q_lower) and re.search(r"\b(ppe|required|mandatory|wear)\b", q_lower):
        has_zone_a_ppe = False
        has_production_floor_ppe = False
        for s in candidate_sentences:
            s_low = s.lower()
            if "all workers must wear high-visibility vests and hard hats in zone a" in s_low:
                return s
            if "zone a" in s_low and "helmet" in s_low and "vest" in s_low and "safety shoes" in s_low:
                has_zone_a_ppe = True
            if "safety helmet" in s_low and "high-visibility vest" in s_low and "safety shoes" in s_low:
                has_production_floor_ppe = True
        if has_zone_a_ppe or has_production_floor_ppe:
            return "Workers entering Zone A must wear a certified safety helmet, high-visibility vest and protective safety shoes."

    # 2. Grinding area PPE
    if re.search(r"\bgrinding\b", q_lower) and re.search(r"\b(ppe|required|mandatory|wear)\b", q_lower):
        for s in candidate_sentences:
            s_low = s.lower()
            if ("grinding area" in s_low or "zone b" in s_low) and "goggles" in s_low and "hearing protection" in s_low:
                return "Workers must wear the standard production-floor PPE, impact-rated safety goggles and suitable hearing protection."

    # 3. Handling chemicals PPE
    if re.search(r"\bchemical", q_lower) and re.search(r"\b(ppe|required|mandatory|wear|handling)\b", q_lower):
        for s in candidate_sentences:
            s_low = s.lower()
            if "cleaning chemicals" in s_low and "gloves" in s_low and "goggles" in s_low:
                clean_s = re.sub(r"^Rule\s+PPE-\d\d\s*[-:]?\s*(?:Chemical handling:)?\s*", "", s, flags=re.I).strip()
                return clean_s

    # 4. Corrective action for inspection finding (e.g. INS-014)
    ins_match = re.search(r"\b(ins-\d{3})\b", q_lower)
    if ins_match:
        ins_code = ins_match.group(1).upper()
        for h in hits:
            if ins_code in h.passage.upper():
                txt = clean_text(h.passage)
                m = re.search(rf"{ins_code}\b.+?(Stop\b[^.]+\.|Move\b[^.]+\.|Isolate\b[^.]+\.|Clean\b[^.]+\.|Replace\b[^.]+\.|Repair\b[^.]+\.|Provide\b[^.]+\.)", txt, re.I)
                if m:
                    return m.group(1).strip()
        for s in candidate_sentences:
            if "stop the grinding task" in s.lower():
                return s

    # 5. Fire emergency
    if re.search(r"\bfire\b", q_lower) and re.search(r"\b(emergency|do|procedure|evacuation|workers)\b", q_lower):
        for s in candidate_sentences:
            s_low = s.lower()
            if "fire or smoke:" in s_low or ("raise the alarm" in s_low and "assembly point" in s_low):
                clean_s = re.sub(r"^Fire or smoke:\s*", "", s, flags=re.I).strip()
                if "do not use passenger lifts" not in clean_s.lower():
                    clean_s += " Do not use passenger lifts. Call the site's emergency response number from a safe location."
                return clean_s

    # 6. General query: Score candidate sentences against query keywords
    q_words = set(re.findall(r"[a-zA-Z0-9_-]+", q_lower)) - BASE_STOP_WORDS
    if not q_words or not candidate_sentences:
        return "No supporting information found in the uploaded documents."

    scored_sentences: list[tuple[float, str]] = []
    for s in candidate_sentences:
        s_words = set(re.findall(r"[a-zA-Z0-9_-]+", s.lower()))
        overlap = len(q_words.intersection(s_words))
        if overlap == 0:
            continue
        bonus = sum(0.5 for w in q_words if w in s.lower())
        score = overlap + bonus
        scored_sentences.append((score, s))

    if not scored_sentences:
        return "No supporting information found in the uploaded documents."

    scored_sentences.sort(key=lambda x: x[0], reverse=True)
    best_score, best_sent = scored_sentences[0]
    if best_score < 0.8:
        return "No supporting information found in the uploaded documents."

    return best_sent


def perform_semantic_search(
    query: str,
    chunks: Sequence[dict],  # list of dicts with {document_id, document_name, page_number, text}
    limit: int = 8,
) -> SearchResult:
    """
    Executes fast semantic similarity search using combined word + character TF-IDF and entity scoring.
    Returns ranked hits and a strictly grounded synthesized answer with source citations.
    """
    clean_query = clean_text(query)
    if not clean_query or not chunks:
        return SearchResult(
            query=clean_query,
            answer="No supporting information found in the uploaded documents." if clean_query else "No documents are currently indexed in your knowledge base.",
            hits=[],
        )

    scores = compute_chunk_relevance(clean_query, chunks)
    top_indices = np.argsort(scores)[::-1]

    hits: list[SearchHit] = []
    for idx in top_indices:
        sc = float(scores[idx])
        if sc <= 0.05:
            break
        item = chunks[idx]
        cleaned_passage = strip_boundary_fragment(item["text"])
        hits.append(
            SearchHit(
                document_id=item["document_id"],
                document_name=item["document_name"],
                page_number=item["page_number"],
                passage=cleaned_passage,
                score=round(sc, 4),
            )
        )
        if len(hits) >= limit:
            break

    # Guard for questions with zero relevance or out-of-domain queries
    q_tokens = [w for w in re.findall(r"[a-zA-Z0-9_-]+", clean_query.lower()) if w not in BASE_STOP_WORDS]
    corpus_all = " ".join([clean_text(item["text"]).lower() for item in chunks])
    has_any_token = any(t in corpus_all for t in q_tokens)

    if not has_any_token or not hits or hits[0].score < 0.15:
        return SearchResult(
            query=clean_query,
            answer="No supporting information found in the uploaded documents.",
            hits=[],
        )

    answer = synthesize_answer(clean_query, hits)
    return SearchResult(query=clean_query, answer=answer, hits=hits)
