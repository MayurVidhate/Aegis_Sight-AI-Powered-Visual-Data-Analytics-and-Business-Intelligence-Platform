from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from app.services.agent.nodes import (
    context_reasoning_node,
    document_retriever_node,
    incident_logger_node,
    query_understanding_node,
    response_generator_node,
    supervisor_alert_node,
    visual_inspector_node,
)
from app.services.agent.state import AgentState


def route_after_query_understanding(state: AgentState) -> str:
    if state.get("requires_visual"):
        return "visual_inspector"
    return "document_retriever"


def route_after_context_reasoning(state: AgentState) -> str:
    if state.get("incident_candidate"):
        return "incident_logger"
    return "response_generator"


def build_visiondesk_graph():
    """
    Constructs and compiles the full Milestone 3 LangGraph orchestrator.
    Nodes:
      1. Query Understanding
      2. Visual Inspector
      3. Document Retriever
      4. Context Reasoning
      5. Incident Logger
      6. Supervisor Alert
      7. Response Generator
    """
    workflow = StateGraph(AgentState)

    # Register Nodes
    workflow.add_node("query_understanding", query_understanding_node)
    workflow.add_node("visual_inspector", visual_inspector_node)
    workflow.add_node("document_retriever", document_retriever_node)
    workflow.add_node("context_reasoning", context_reasoning_node)
    workflow.add_node("incident_logger", incident_logger_node)
    workflow.add_node("supervisor_alert", supervisor_alert_node)
    workflow.add_node("response_generator", response_generator_node)

    # Entry edge
    workflow.add_edge(START, "query_understanding")

    # Conditional routing after query understanding
    workflow.add_conditional_edges(
        "query_understanding",
        route_after_query_understanding,
        {
            "visual_inspector": "visual_inspector",
            "document_retriever": "document_retriever",
        },
    )

    # Visual Inspector proceeds to Document Retriever for cross-referencing policy
    workflow.add_edge("visual_inspector", "document_retriever")

    # Document Retriever proceeds to Context Reasoning to fuse evidence
    workflow.add_edge("document_retriever", "context_reasoning")

    # Conditional routing: Log incident if candidate exists, else skip to response generator
    workflow.add_conditional_edges(
        "context_reasoning",
        route_after_context_reasoning,
        {
            "incident_logger": "incident_logger",
            "response_generator": "response_generator",
        },
    )

    # Incident Logger proceeds to Supervisor Alert
    workflow.add_edge("incident_logger", "supervisor_alert")

    # Supervisor Alert proceeds to Response Generator
    workflow.add_edge("supervisor_alert", "response_generator")

    # Response Generator completes the workflow
    workflow.add_edge("response_generator", END)

    return workflow.compile()


# Compiled singleton graph
visiondesk_agent = build_visiondesk_graph()
