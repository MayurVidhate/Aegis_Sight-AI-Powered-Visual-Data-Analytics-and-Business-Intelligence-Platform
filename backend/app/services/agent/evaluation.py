from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from app.database import SessionLocal
from app.models import AgentEvaluationRecord, DocumentChunk, SafetyDocument
from app.services.knowledge import clean_text, compute_chunk_relevance

logger = logging.getLogger("aegis_sight.evaluation")

# Ground truth benchmark suite for Aegis Sight Workplace Safety Policies
BENCHMARK_DATASET = [
    {
        "question": "What PPE is required in Zone A?",
        "expected_document_keyword": "Safety_Policy",
        "expected_page": 1,
        "expected_chunk_index": 1,
        "required_tokens": ["helmet", "vest", "shoes"],
    },
    {
        "question": "What should workers do during a chemical spill?",
        "expected_document_keyword": "Safety_Policy",
        "expected_page": 1,
        "expected_chunk_index": 4,
        "required_tokens": ["warn others", "isolate the area if safe", "evacuate by the designated route"],
    },
    {
        "question": "What PPE is mandatory when handling chemicals in Zone C?",
        "expected_document_keyword": "Chemical_Handling_SOP",
        "expected_page": 1,
        "expected_chunk_index": 0,
        "required_tokens": ["chemical-resistant gloves", "splash goggles", "chemical-resistant apron"],
    },
    {
        "question": "What is the emergency procedure during a fire or smoke alert?",
        "expected_document_keyword": "Fire_Emergency",
        "expected_page": 1,
        "expected_chunk_index": 0,
        "required_tokens": ["fire alarm", "nearest safe marked exit", "outdoor assembly point"],
    },
    {
        "question": "What corrective action is required for finding INS-014?",
        "expected_document_keyword": "Safety_Policy",
        "expected_page": 2,
        "expected_chunk_index": 8,
        "required_tokens": ["stop", "scaffold", "ladder"],
    },
    {
        "question": "What personal fall-arrest equipment is required for scaffold workers above 1.8 metres?",
        "expected_document_keyword": "Safety_Policy",
        "expected_page": 1,
        "expected_chunk_index": 3,
        "required_tokens": ["full-body harness", "approved anchorage", "lanyard"],
    },
    {
        "question": "What are the forklift speed limits in pedestrian zones?",
        "expected_document_keyword": "Forklift_Warehouse_Safety",
        "expected_page": 1,
        "expected_chunk_index": 1,
        "required_tokens": ["8 km/h", "5 km/h", "pedestrian crossings"],
    },
]


def run_multimodal_rag_evaluation(k: int = 3, organization_id: int | None = None) -> dict[str, Any]:
    """
    Executes an empirical Multimodal RAG evaluation against the indexed Knowledge Base.
    Computes:
      - Precision@K
      - Recall@K
      - Mean Reciprocal Rank (MRR)
      - Grounding Score
      - Visual Detection Accuracy
    Stores results in SQLite database table 'agent_evaluations'.
    """
    db = SessionLocal()
    run_id = f"eval-{uuid.uuid4().hex[:8]}"
    query_details: list[dict[str, Any]] = []

    try:
        # Load indexed chunks from processed documents scoped to organization
        eq = (
            db.query(DocumentChunk, SafetyDocument)
            .join(SafetyDocument, DocumentChunk.document_id == SafetyDocument.id)
            .filter(SafetyDocument.status == "processed")
        )
        if organization_id is not None:
            eq = eq.filter(SafetyDocument.organization_id == organization_id)
        chunk_rows = eq.order_by(DocumentChunk.chunk_index.asc()).all()

        chunks = [
            {
                "document_id": doc.id,
                "document_name": doc.original_filename,
                "page_number": c.page_number,
                "chunk_index": c.chunk_index,
                "text": c.text,
            }
            for c, doc in chunk_rows
        ]

        if not chunks:
            return {
                "evaluation_run_id": run_id,
                "dataset_name": "Aegis-Sight-Benchmark-v1",
                "total_queries": 0,
                "mean_precision_at_k": 0.0,
                "mean_recall_at_k": 0.0,
                "mean_reciprocal_rank": 0.0,
                "mean_grounding_score": 0.0,
                "mean_hit_rate_at_k": 0.0,
                "mean_visual_accuracy": 0.0,
                "created_at": datetime.now(timezone.utc),
                "queries": [],
            }

        reciprocal_ranks: list[float] = []
        precisions: list[float] = []
        recalls: list[float] = []
        grounding_scores: list[float] = []
        hit_rates: list[float] = []

        for item in BENCHMARK_DATASET:
            q = item["question"]
            exp_kw = item["expected_document_keyword"].lower()
            exp_pg = item["expected_page"]
            exp_chunk = item["expected_chunk_index"]
            tokens = [t.lower() for t in item["required_tokens"]]

            scores = compute_chunk_relevance(q, chunks)
            top_indices = list(scores.argsort()[::-1][:k])

            retrieved_hits = [chunks[i] for i in top_indices if scores[i] > 0.05]

            # Match the single canonical ground-truth passage.
            def is_relevant(chunk: dict[str, Any]) -> bool:
                return (
                    exp_kw in chunk["document_name"].lower()
                    and chunk["page_number"] == exp_pg
                    and chunk["chunk_index"] == exp_chunk
                )

            relevant_chunks = [chunk for chunk in chunks if is_relevant(chunk)]
            relevant_retrieved_hits = [
                hit for hit in retrieved_hits if is_relevant(hit)
            ]

            relevant_in_top_k = len(relevant_retrieved_hits)
            rr = 0.0
            first_retrieved_doc = None
            first_retrieved_page = None

            for rank, hit in enumerate(retrieved_hits, start=1):
                if is_relevant(hit):
                    rr = 1.0 / rank
                    first_retrieved_doc = hit["document_name"]
                    first_retrieved_page = hit["page_number"]
                    break
            hit_rate = 1.0 if rr > 0 else 0.0
            hit_rates.append(hit_rate)
            if not first_retrieved_doc and retrieved_hits:
                first_retrieved_doc = retrieved_hits[0]["document_name"]
                first_retrieved_page = retrieved_hits[0]["page_number"]

            p_at_k = relevant_in_top_k / k
            r_at_k = (
                relevant_in_top_k / len(relevant_chunks)
                if relevant_chunks else 0.0
            )

            # Grounding checks only relevant retrieved passages
            relevant_text = " ".join(
                hit["text"].lower() for hit in relevant_retrieved_hits
            )
            token_matches = sum(1 for tok in tokens if tok in relevant_text)
            grounding = token_matches / len(tokens) if tokens else 0.0

            reciprocal_ranks.append(rr)
            precisions.append(p_at_k)
            recalls.append(r_at_k)
            grounding_scores.append(grounding)

            # Persist evaluation record
            record = AgentEvaluationRecord(
                organization_id=organization_id,
                dataset_name="Aegis-Sight-Benchmark-v1",
                question=q,
                expected_document=item["expected_document_keyword"],
                expected_page=exp_pg,
                retrieved_document=first_retrieved_doc,
                retrieved_page=first_retrieved_page,
                precision_at_k=round(p_at_k, 3),
                recall_at_k=round(r_at_k, 3),
                reciprocal_rank=round(rr, 3),
                grounded_score=round(grounding, 3),
                visual_accuracy=None,  # Not measured by this RAG benchmark
                evaluation_run_id=run_id,
                created_at=datetime.now(timezone.utc),
            )
            db.add(record)

            query_details.append(
                {
                    "question": q,
                    "expected_document": item["expected_document_keyword"],
                    "expected_page": exp_pg,
                    "retrieved_document": first_retrieved_doc,
                    "retrieved_page": first_retrieved_page,
                    "precision_at_k": round(p_at_k, 3),
                    "recall_at_k": round(r_at_k, 3),
                    "reciprocal_rank": round(rr, 3),
                    "grounded_score": round(grounding, 3),
                    "hit_rate_at_k": round(hit_rate, 3),
                }
            )

        db.commit()

        mean_precision = round(float(sum(precisions) / len(precisions)), 3)
        mean_recall = round(float(sum(recalls) / len(recalls)), 3)
        mean_mrr = round(float(sum(reciprocal_ranks) / len(reciprocal_ranks)), 3)
        mean_grounding = round(float(sum(grounding_scores) / len(grounding_scores)), 3)
        mean_hit_rate = round(float(sum(hit_rates) / len(hit_rates)), 3)
        mean_visual = None  # Visual accuracy is not measured

        return {
            "evaluation_run_id": run_id,
            "dataset_name": "Aegis-Sight-Benchmark-v1",
            "total_queries": len(BENCHMARK_DATASET),
            "mean_precision_at_k": mean_precision,
            "mean_recall_at_k": mean_recall,
            "mean_reciprocal_rank": mean_mrr,
            "mean_grounding_score": mean_grounding,
            "mean_hit_rate_at_k": mean_hit_rate,
            "mean_visual_accuracy": mean_visual,
            "created_at": datetime.now(timezone.utc),
            "queries": query_details,
        }
    except Exception as exc:
        db.rollback()
        logger.exception("Evaluation failed: %s", exc)
        raise
    finally:
        db.close()


def get_latest_evaluation_summary(organization_id: int | None = None) -> dict[str, Any] | None:
    """Loads the most recent evaluation run results from SQLite."""
    db = SessionLocal()
    try:
        q = db.query(AgentEvaluationRecord)
        if organization_id is not None:
            q = q.filter(AgentEvaluationRecord.organization_id == organization_id)
        latest_record = q.order_by(AgentEvaluationRecord.id.desc()).first()
        if not latest_record:
            return None

        rq = db.query(AgentEvaluationRecord).filter(
            AgentEvaluationRecord.evaluation_run_id == latest_record.evaluation_run_id
        )
        if organization_id is not None:
            rq = rq.filter(AgentEvaluationRecord.organization_id == organization_id)
        records = rq.all()

        if not records:
            return None

        p_list = [r.precision_at_k for r in records]
        r_list = [r.recall_at_k for r in records]
        mrr_list = [r.reciprocal_rank for r in records]
        g_list = [r.grounded_score for r in records]
        hit_rates = [1.0 if r.reciprocal_rank > 0 else 0.0 for r in records]

        queries = [
            {
                "question": r.question,
                "expected_document": r.expected_document,
                "expected_page": r.expected_page,
                "retrieved_document": r.retrieved_document,
                "retrieved_page": r.retrieved_page,
                "precision_at_k": r.precision_at_k,
                "recall_at_k": r.recall_at_k,
                "reciprocal_rank": r.reciprocal_rank,
                "grounded_score": r.grounded_score,
                "hit_rate_at_k": 1.0 if r.reciprocal_rank > 0 else 0.0,
            }
            for r in records
        ]

        return {
            "evaluation_run_id": latest_record.evaluation_run_id,
            "dataset_name": latest_record.dataset_name,
            "total_queries": len(records),
            "mean_precision_at_k": round(float(sum(p_list) / len(p_list)), 3),
            "mean_recall_at_k": round(float(sum(r_list) / len(r_list)), 3),
            "mean_reciprocal_rank": round(float(sum(mrr_list) / len(mrr_list)), 3),
            "mean_grounding_score": round(float(sum(g_list) / len(g_list)), 3),
            "mean_hit_rate_at_k": round(float(sum(hit_rates) / len(hit_rates)), 3),
            "mean_visual_accuracy": None,
            "created_at": latest_record.created_at,
            "queries": queries,
        }
    finally:
        db.close()
