import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  AlertCircle,
  AlertTriangle,
  Bot,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  Eye,
  FileCheck,
  FileText,
  Image as ImageIcon,
  Loader2,
  Mail,
  Maximize2,
  RefreshCw,
  Send,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Trash2,
  X,
  Zap,
} from "lucide-react";
import { api } from "../api";
import type {
  AgentChatResponse,
  AgentConversation,
  AgentMessage,
  EvaluationSummary,
  SafetyIncident,
  WorkflowStep,
} from "../types";

export function VisionDeskPage() {
  const [conversations, setConversations] = useState<AgentConversation[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<AgentMessage[]>([]);
  const [query, setQuery] = useState("");
  const [zone, setZone] = useState<string>("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Active Workflows State
  const [workflowSteps, setWorkflowSteps] = useState<WorkflowStep[]>([
    { name: "visual_inspector", label: "Visual Inspector", status: "idle", message: "YOLO detection engine ready", duration_ms: 0 },
    { name: "document_retriever", label: "Document Retriever", status: "idle", message: "Knowledge Base RAG indexed", duration_ms: 0 },
    { name: "context_reasoning", label: "Context Reasoning", status: "idle", message: "Evidence cross-referencing ready", duration_ms: 0 },
    { name: "incident_logger", label: "Incident Logger", status: "idle", message: "Deduplication & audit active", duration_ms: 0 },
    { name: "supervisor_alert", label: "Supervisor Alert", status: "idle", message: "Email dispatch ready (dev fallback)", duration_ms: 0 },
  ]);

  // Incidents awaiting approval
  const [pendingIncidents, setPendingIncidents] = useState<SafetyIncident[]>([]);
  const [approvingId, setApprovingId] = useState<string | null>(null);

  // Evaluation
  const [evaluation, setEvaluation] = useState<EvaluationSummary | null>(null);
  const [evaluating, setEvaluating] = useState(false);
  const [activeSideTab, setActiveSideTab] = useState<"workflows" | "evaluation" | "history">("workflows");

  // Modal Evidence Viewer
  const [modalImage, setModalImage] = useState<string | null>(null);

  // Citations accordion toggle
  const [expandedCitations, setExpandedCitations] = useState<Record<string, boolean>>({});

  const chatEndRef = useRef<HTMLDivElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // Suggested questions
  const suggestedQueries = [
    "Why was there a safety violation alert?",
    "Is this worker wearing the required PPE?",
    "What safety policy applies to Zone A?",
    "Show recent incidents involving missing helmets.",
    "What corrective action is recommended for chemical handling?",
  ];

  const fetchConversations = async () => {
    try {
      const data = await api.agent.conversations();
      setConversations(data);
    } catch {
      // ignore anonymous
    }
  };

  const fetchPendingIncidents = async () => {
    try {
      const data = await api.agent.incidents("awaiting_approval");
      setPendingIncidents(data);
    } catch {
      // ignore
    }
  };

  const fetchEvaluationResults = async () => {
    try {
      const data = await api.agent.evaluationResults();
      setEvaluation(data);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    fetchConversations();
    fetchPendingIncidents();
    fetchEvaluationResults();
  }, []);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  const handleSelectConversation = async (convId: string) => {
    setActiveConversationId(convId);
    try {
      const history = await api.agent.history(convId);
      setMessages(history);
    } catch (err: unknown) {
      console.error(err);
    }
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      const file = e.target.files[0];
      setSelectedFile(file);
      setPreviewUrl(URL.createObjectURL(file));
    }
  };

  const handleClearFile = () => {
    setSelectedFile(null);
    if (previewUrl) {
      URL.revokeObjectURL(previewUrl);
      setPreviewUrl(null);
    }
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  };

  const toggleCitation = (key: string) => {
    setExpandedCitations((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const handleSubmit = async (e?: FormEvent, customQuery?: string) => {
    if (e) e.preventDefault();
    const finalQuery = customQuery ?? query;
    if (!finalQuery.trim() && !selectedFile) return;

    setError(null);
    setLoading(true);

    // Optimistically push user message
    const tempUserMsg: AgentMessage = {
      id: `temp-${Date.now()}`,
      conversation_id: activeConversationId || "",
      sender: "user",
      text: finalQuery,
      image_url: previewUrl,
      evidence_url: null,
      citations: [],
      visual_findings: null,
      workflow_trace: [],
      incident: null,
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, tempUserMsg]);
    setQuery("");

    // Simulate Running state in Active Workflows
    setWorkflowSteps((prev) =>
      prev.map((s) => ({ ...s, status: s.name === "visual_inspector" && !selectedFile ? "skipped" : "running" }))
    );

    const formData = new FormData();
    formData.append("query", finalQuery);
    if (activeConversationId) formData.append("conversation_id", activeConversationId);
    if (zone) formData.append("zone", zone);
    if (selectedFile) formData.append("file", selectedFile);

    try {
      const res: AgentChatResponse = await api.agent.chat(formData);
      setActiveConversationId(res.conversation_id);

      // Append Agent response
      const agentMsg: AgentMessage = {
        id: res.message_id,
        conversation_id: res.conversation_id,
        sender: "agent",
        text: res.answer,
        image_url: null,
        evidence_url: res.visual_findings?.annotated_evidence_url || null,
        citations: res.citations,
        visual_findings: res.visual_findings,
        workflow_trace: res.workflow_trace,
        incident: res.incident,
        created_at: res.created_at,
      };

      setMessages((prev) => [...prev, agentMsg]);
      if (res.workflow_trace && res.workflow_trace.length > 0) {
        setWorkflowSteps(res.workflow_trace);
      }

      handleClearFile();
      fetchConversations();
      fetchPendingIncidents();
    } catch (err: unknown) {
      const errMsg = err instanceof Error ? err.message : "Workflow execution failed.";
      setError(errMsg);
      setWorkflowSteps((prev) =>
        prev.map((s) => ({ ...s, status: s.status === "running" ? "failed" : s.status }))
      );
    } finally {
      setLoading(false);
    }
  };

  const handleApproveIncident = async (incidentId: string) => {
    setApprovingId(incidentId);
    try {
      await api.agent.approveIncident(incidentId, "approve", "Approved via VisionDesk interface");
      await fetchPendingIncidents();
      // Update message state if this incident was displayed
      setMessages((prev) =>
        prev.map((m) => {
          if (m.incident && m.incident.id === incidentId) {
            return {
              ...m,
              incident: { ...m.incident, status: "logged", reviewed_by: "Safety Supervisor" },
            };
          }
          return m;
        })
      );
    } catch (err: unknown) {
      alert(`Approval error: ${err instanceof Error ? err.message : "Failed to approve incident."}`);
    } finally {
      setApprovingId(null);
    }
  };

  const handleRunEvaluation = async () => {
    setEvaluating(true);
    try {
      const res = await api.agent.evaluate();
      setEvaluation(res);
    } catch (err: unknown) {
      alert(`Evaluation error: ${err instanceof Error ? err.message : "Failed to run benchmark."}`);
    } finally {
      setEvaluating(false);
    }
  };

  const getStepStatusBadge = (status: WorkflowStep["status"]) => {
    switch (status) {
      case "completed":
        return (
          <span className="flex items-center gap-1 rounded-full bg-emerald-500/15 px-2 py-0.5 text-[11px] font-semibold text-emerald-300">
            <CheckCircle2 className="h-3 w-3" /> Completed
          </span>
        );
      case "running":
        return (
          <span className="flex items-center gap-1 rounded-full bg-purple-500/20 px-2 py-0.5 text-[11px] font-semibold text-purple-300 animate-pulse">
            <Loader2 className="h-3 w-3 animate-spin" /> Running
          </span>
        );
      case "awaiting_approval":
        return (
          <span className="flex items-center gap-1 rounded-full bg-amber-500/15 px-2 py-0.5 text-[11px] font-semibold text-amber-800">
            <Clock className="h-3 w-3" /> Awaiting Approval
          </span>
        );
      case "logged_dev":
        return (
          <span className="flex items-center gap-1 rounded-full bg-indigo-500/15 px-2 py-0.5 text-[11px] font-semibold text-indigo-300">
            <Mail className="h-3 w-3" /> Logged (Dev Mode)
          </span>
        );
      case "skipped":
        return (
          <span className="flex items-center gap-1 rounded-full bg-slate-700/50 px-2 py-0.5 text-[11px] font-medium text-slate-600">
            Skipped
          </span>
        );
      case "failed":
        return (
          <span className="flex items-center gap-1 rounded-full bg-rose-500/15 px-2 py-0.5 text-[11px] font-semibold text-rose-300">
            <AlertCircle className="h-3 w-3" /> Failed
          </span>
        );
      default:
        return (
          <span className="rounded-full bg-slate-800 px-2 py-0.5 text-[11px] font-medium text-slate-600">
            Idle
          </span>
        );
    }
  };

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between border-b border-slate-200 pb-5">
        <div className="flex items-center gap-3">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-tr from-purple-600 to-indigo-600 text-slate-900 shadow-lg shadow-purple-500/20">
            <Bot className="h-6 w-6" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-xl font-bold tracking-tight text-slate-900">VisionDesk Agent</h1>
              <span className="rounded-full bg-purple-500/20 border border-purple-500/30 px-2.5 py-0.5 text-[11px] font-semibold text-purple-300">
                Milestone 3: Multimodal RAG
              </span>
            </div>
            <p className="text-xs text-slate-600">
              LangGraph-orchestrated visual inspection, safety policy retrieval, and automated incident management.
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={() => {
              setActiveConversationId(null);
              setMessages([]);
              handleClearFile();
            }}
            className="flex items-center gap-1.5 rounded-xl border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-semibold text-slate-600 transition hover:bg-slate-100 hover:text-slate-900"
          >
            <RefreshCw className="h-3.5 w-3.5" /> New Session
          </button>
        </div>
      </div>

      {/* Main Grid: Left Chat Area, Right Active Workflows */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* Left Column: Chat Area (7 cols) */}
        <div className="lg:col-span-8 flex flex-col rounded-2xl border border-slate-200 bg-white shadow-xl overflow-hidden min-h-[720px]">
          {/* Chat Header Bar */}
          <div className="flex items-center justify-between border-b border-slate-200 bg-slate-50 px-5 py-3.5">
            <div className="flex items-center gap-2.5">
              <span className="relative flex h-2.5 w-2.5">
                <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75"></span>
                <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-emerald-500"></span>
              </span>
              <span className="text-xs font-semibold uppercase tracking-wider text-slate-600">
                Live Agent Channel
              </span>
              {zone && (
                <span className="rounded-md bg-cyan-500/10 border border-cyan-500/20 px-2 py-0.5 text-[10px] font-bold text-cyan-300 uppercase">
                  {zone}
                </span>
              )}
            </div>
            <div className="text-[11px] text-slate-600">
              YOLOv8n + TF-IDF Policy Engine
            </div>
          </div>

          {/* Messages Stream */}
          <div className="flex-1 overflow-y-auto p-5 space-y-6 max-h-[580px]">
            {messages.length === 0 && (
              <div className="flex flex-col items-center justify-center py-12 text-center">
                <div className="h-14 w-14 rounded-2xl bg-purple-500/10 border border-purple-500/20 flex items-center justify-center text-purple-400 mb-4">
                  <Sparkles className="h-7 w-7" />
                </div>
                <h3 className="text-base font-semibold text-slate-900">How can VisionDesk assist your safety inspection today?</h3>
                <p className="mt-1 max-w-md text-xs text-slate-600">
                  Ask policy questions, upload a worker photo for instant PPE verification, or investigate violation alerts.
                </p>

                {/* Suggested Question Chips */}
                <div className="mt-6 flex flex-wrap justify-center gap-2 max-w-lg">
                  {suggestedQueries.map((q, idx) => (
                    <button
                      key={idx}
                      onClick={() => handleSubmit(undefined, q)}
                      className="rounded-xl border border-purple-200 bg-purple-50 px-3 py-1.5 text-xs font-medium text-purple-800 transition hover:bg-purple-100 hover:border-purple-300 text-left"
                    >
                      {q}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {messages.map((msg) => (
              <div
                key={msg.id}
                className={`flex gap-3 ${msg.sender === "user" ? "justify-end" : "justify-start"}`}
              >
                {msg.sender === "agent" && (
                  <div className="h-8 w-8 shrink-0 rounded-xl bg-gradient-to-tr from-purple-600 to-indigo-600 text-slate-900 flex items-center justify-center shadow-md">
                    <Bot className="h-4 w-4" />
                  </div>
                )}

                <div
                  className={`max-w-[85%] rounded-2xl p-4 text-xs leading-relaxed space-y-3 ${
                    msg.sender === "user"
                      ? "bg-purple-600 text-slate-900 rounded-tr-none shadow-md"
                      : "bg-slate-50 border border-slate-200 text-slate-700 rounded-tl-none shadow-sm"
                  }`}
                >
                  {/* Attached user image thumbnail */}
                  {msg.image_url && (
                    <div className="relative rounded-xl overflow-hidden border border-slate-200 max-w-xs mb-2">
                      <img src={msg.image_url} alt="Uploaded query visual" className="w-full object-cover max-h-48" />
                    </div>
                  )}

                  {/* Main text content */}
                  {msg.text === "No supporting information found in the uploaded documents." ? (
                    <div className="flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50 p-3 text-amber-900">
                      <AlertCircle className="h-4 w-4 shrink-0 mt-0.5 text-amber-600" />
                      <div>
                        <p className="font-semibold text-xs">No Policy Evidence Found</p>
                        <p className="text-xs text-amber-800 mt-0.5">
                          No supporting information was found in the indexed safety documents for this inquiry.
                        </p>
                      </div>
                    </div>
                  ) : (
                    <div className="whitespace-pre-line font-sans text-sm">
                      {msg.text}
                    </div>
                  )}

                  {/* Visual Evidence Card (if generated) */}
                  {msg.evidence_url && (
                    <div className="mt-3 rounded-xl border border-cyan-500/30 bg-cyan-950/20 p-3 space-y-2">
                      <div className="flex items-center justify-between">
                        <span className="flex items-center gap-1.5 text-[11px] font-bold text-cyan-300">
                          <Eye className="h-3.5 w-3.5" /> Annotated Detection Evidence
                        </span>
                        <button
                          onClick={() => setModalImage(msg.evidence_url)}
                          className="flex items-center gap-1 text-[10px] text-cyan-400 hover:text-cyan-200"
                        >
                          <Maximize2 className="h-3 w-3" /> Expand
                        </button>
                      </div>
                      <div
                        onClick={() => setModalImage(msg.evidence_url)}
                        className="cursor-pointer rounded-lg overflow-hidden border border-cyan-500/20 max-h-48 bg-black/40 flex items-center justify-center"
                      >
                        <img src={msg.evidence_url} alt="YOLO Annotated Evidence" className="w-full object-contain" />
                      </div>

                      {/* PPE Detection Badges */}
                      {msg.visual_findings && (
                        <div className="flex flex-wrap gap-1.5 pt-1">
                          {msg.visual_findings.detected_ppe.map((item) => (
                            <span
                              key={item}
                              className="rounded-md bg-emerald-500/15 border border-emerald-500/30 px-2 py-0.5 text-[10px] font-semibold text-emerald-300"
                            >
                              ✓ {item}
                            </span>
                          ))}
                          {msg.visual_findings.missing_ppe.map((item) => (
                            <span
                              key={item}
                              className="rounded-md bg-rose-500/20 border border-rose-500/40 px-2 py-0.5 text-[10px] font-bold text-rose-300"
                            >
                              ✕ Missing {item}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  )}

                  {/* Document Policy Citations */}
                  {msg.citations && msg.citations.length > 0 && (
                    <div className="mt-3 space-y-1.5 pt-2 border-t border-slate-200">
                      <p className="text-[11px] font-bold uppercase tracking-wider text-purple-700 flex items-center gap-1">
                        <FileText className="h-3 w-3" /> Grounded Policy Citations ({msg.citations.length})
                      </p>
                      <div className="space-y-1.5">
                        {msg.citations.map((c, i) => {
                          const key = `${msg.id}-cite-${i}`;
                          const isExpanded = expandedCitations[key] ?? false;
                          return (
                            <div
                              key={i}
                              className="rounded-xl border border-slate-200 bg-white/[0.03] p-2.5 transition"
                            >
                              <div
                                onClick={() => toggleCitation(key)}
                                className="flex items-center justify-between cursor-pointer"
                              >
                                <div className="flex items-center gap-2 min-w-0">
                                  <FileCheck className="h-3.5 w-3.5 text-purple-400 shrink-0" />
                                  <span className="truncate font-semibold text-slate-700 text-xs">
                                    {c.document_name}
                                  </span>
                                  <span className="rounded bg-purple-500/20 px-1.5 py-0.2 text-[10px] font-bold text-purple-300">
                                    Page {c.page_number}
                                  </span>
                                </div>
                                <div className="flex items-center gap-1.5">
                                  <span className="text-[10px] text-slate-600">
                                    Score: {Math.round(c.relevance_score * 100)}%
                                  </span>
                                  {isExpanded ? (
                                    <ChevronUp className="h-3.5 w-3.5 text-slate-600" />
                                  ) : (
                                    <ChevronDown className="h-3.5 w-3.5 text-slate-600" />
                                  )}
                                </div>
                              </div>
                              {isExpanded && (
                                <p className="mt-2 text-[11px] italic text-slate-600 border-l-2 border-purple-500/50 pl-2 leading-relaxed bg-black/20 p-2 rounded">
                                  "{c.passage}"
                                </p>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  )}

                  {/* Incident Action Box (if generated) */}
                  {msg.incident && (
                    <div className="mt-3 rounded-xl border border-amber-500/30 bg-amber-950/20 p-3 space-y-2">
                      <div className="flex items-center justify-between">
                        <span className="flex items-center gap-1.5 text-xs font-bold text-amber-800">
                          <AlertTriangle className="h-3.5 w-3.5" /> Incident Record: {msg.incident.id}
                        </span>
                        <span
                          className={`rounded px-2 py-0.5 text-[10px] font-bold uppercase ${
                            msg.incident.status === "logged"
                              ? "bg-emerald-500/20 text-emerald-300 border border-emerald-500/30"
                              : "bg-amber-500/20 text-amber-800 border border-amber-500/30"
                          }`}
                        >
                          {msg.incident.status.replace("_", " ")}
                        </span>
                      </div>
                      <p className="text-[11px] text-slate-600 font-medium">
                        {msg.incident.title}
                      </p>

                      {msg.incident.status === "awaiting_approval" && (
                        <div className="pt-2 flex items-center justify-between border-t border-amber-500/20">
                          <span className="text-[10px] text-slate-600">
                            Assigned: {msg.incident.assigned_supervisor}
                          </span>
                          <button
                            onClick={() => handleApproveIncident(msg.incident!.id)}
                            disabled={approvingId === msg.incident.id}
                            className="flex items-center gap-1 rounded-lg bg-amber-500 px-2.5 py-1 text-xs font-bold text-black transition hover:bg-amber-400 disabled:opacity-50"
                          >
                            {approvingId === msg.incident.id ? (
                              <Loader2 className="h-3 w-3 animate-spin" />
                            ) : (
                              <CheckCircle2 className="h-3 w-3" />
                            )}
                            Approve Incident
                          </button>
                        </div>
                      )}
                    </div>
                  )}
                </div>

                {msg.sender === "user" && (
                  <div className="h-8 w-8 shrink-0 rounded-xl bg-purple-700 text-slate-900 flex items-center justify-center shadow-md font-bold text-xs">
                    YOU
                  </div>
                )}
              </div>
            ))}

            {loading && (
              <div className="flex gap-3 items-center">
                <div className="h-8 w-8 rounded-xl bg-purple-600/30 text-purple-300 flex items-center justify-center animate-pulse">
                  <Bot className="h-4 w-4" />
                </div>
                <div className="rounded-2xl rounded-tl-none bg-slate-50 border border-slate-200 p-3.5 text-xs text-slate-600 flex items-center gap-2">
                  <Loader2 className="h-3.5 w-3.5 animate-spin text-purple-400" />
                  <span>VisionDesk Agent is analyzing image and cross-referencing safety policies...</span>
                </div>
              </div>
            )}
            <div ref={chatEndRef} />
          </div>

          {/* Error Banner */}
          {error && (
            <div className="mx-5 mb-3 flex items-center justify-between rounded-xl border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
              <span className="flex items-center gap-1.5">
                <AlertCircle className="h-4 w-4" /> {error}
              </span>
              <button onClick={() => setError(null)}>
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          )}

          {/* Attached Image Preview bar */}
          {previewUrl && (
            <div className="mx-5 mb-2 flex items-center justify-between rounded-xl border border-purple-500/30 bg-purple-950/20 px-3 py-2">
              <div className="flex items-center gap-2.5 min-w-0">
                <img src={previewUrl} alt="Preview" className="h-10 w-10 rounded-lg object-cover border border-purple-500/40" />
                <div className="min-w-0 text-xs">
                  <p className="font-semibold text-slate-900 truncate">{selectedFile?.name}</p>
                  <p className="text-[10px] text-slate-600">Attached for YOLO inspection</p>
                </div>
              </div>
              <button
                onClick={handleClearFile}
                className="rounded-lg p-1 text-slate-600 hover:bg-rose-500/20 hover:text-rose-300 transition"
              >
                <Trash2 className="h-4 w-4" />
              </button>
            </div>
          )}

          {/* Chat Input Box */}
          <div className="border-t border-slate-200 bg-slate-50 p-4">
            <form onSubmit={handleSubmit} className="space-y-3">
              <div className="flex items-center gap-2">
                <input
                  type="text"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Ask a workplace safety question, or upload an image for PPE compliance..."
                  className="flex-1 rounded-xl border border-slate-200 bg-white/[0.03] px-4 py-2.5 text-xs text-slate-900 placeholder-slate-500 focus:border-purple-500 focus:outline-none focus:ring-1 focus:ring-purple-500 transition"
                />

                <input
                  type="file"
                  ref={fileInputRef}
                  onChange={handleFileChange}
                  accept="image/png,image/jpeg,image/webp"
                  className="hidden"
                />

                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  title="Upload worker image for YOLO inspection"
                  className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border transition ${
                    selectedFile
                      ? "border-purple-500 bg-purple-500/20 text-purple-300"
                      : "border-slate-200 bg-slate-50 text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                  }`}
                >
                  <ImageIcon className="h-4 w-4" />
                </button>

                <button
                  type="submit"
                  disabled={loading || (!query.trim() && !selectedFile)}
                  className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-gradient-to-tr from-purple-600 to-indigo-600 text-slate-900 font-bold transition hover:opacity-95 disabled:opacity-40"
                >
                  <Send className="h-4 w-4" />
                </button>
              </div>

              {/* Zone context selection dropdown */}
              <div className="flex items-center gap-2 text-[11px] text-slate-600">
                <span>Facility Zone Context:</span>
                <select
                  value={zone}
                  onChange={(e) => setZone(e.target.value)}
                  className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-slate-700 focus:border-purple-500 focus:outline-none"
                >
                  <option value="">Auto-Detect from Query</option>
                  <option value="Zone A">Zone A (Construction / General High-Risk)</option>
                  <option value="Zone B">Zone B (Grinding & Fabrication Area)</option>
                  <option value="Zone C">Zone C (Chemical Storage & Handling)</option>
                  <option value="Zone D">Zone D (Assembly & Maintenance)</option>
                </select>
              </div>
            </form>
          </div>
        </div>

        {/* Right Column: Active Workflows & Assistant Controls (4 cols) */}
        <div className="lg:col-span-4 space-y-6">
          {/* Side Tabs Selector */}
          <div className="flex rounded-xl border border-slate-200 bg-white p-1 text-xs">
            <button
              onClick={() => setActiveSideTab("workflows")}
              className={`flex-1 rounded-lg py-1.5 font-semibold transition ${
                activeSideTab === "workflows"
                  ? "bg-purple-600 text-slate-900 shadow"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              Workflows
            </button>
            <button
              onClick={() => setActiveSideTab("evaluation")}
              className={`flex-1 rounded-lg py-1.5 font-semibold transition ${
                activeSideTab === "evaluation"
                  ? "bg-purple-600 text-slate-900 shadow"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              Evaluation
            </button>
            <button
              onClick={() => setActiveSideTab("history")}
              className={`flex-1 rounded-lg py-1.5 font-semibold transition ${
                activeSideTab === "history"
                  ? "bg-purple-600 text-slate-900 shadow"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              Sessions
            </button>
          </div>

          {/* TAB 1: ACTIVE WORKFLOWS PANEL */}
          {activeSideTab === "workflows" && (
            <div className="space-y-4">
              <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm space-y-3">
                <div className="flex items-center justify-between border-b border-slate-200 pb-2.5">
                  <div className="flex items-center gap-2">
                    <Zap className="h-4 w-4 text-purple-400" />
                    <h2 className="text-xs font-bold uppercase tracking-wider text-slate-900">
                      LangGraph Agents
                    </h2>
                  </div>
                  <span className="text-[10px] text-slate-600">{workflowSteps.length} Active Nodes</span>
                </div>

                <div className="space-y-2">
                  {workflowSteps.map((step, idx) => (
                    <div
                      key={idx}
                      className="rounded-xl border border-slate-200 bg-slate-50 p-3 space-y-1 transition hover:border-slate-300"
                    >
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-semibold text-slate-900">
                          {step.label}
                        </span>
                        {getStepStatusBadge(step.status)}
                      </div>
                      <p className="text-[10px] text-slate-600 truncate">
                        {step.message || "Ready"}
                      </p>
                      {step.duration_ms > 0 && (
                        <p className="text-[9px] text-purple-400/80">
                          Execution: {step.duration_ms} ms
                        </p>
                      )}
                    </div>
                  ))}
                </div>
              </div>

              {/* Incidents Awaiting Approval Box */}
              {pendingIncidents.length > 0 && (
                <div className="rounded-2xl border border-amber-200 bg-amber-50 p-4 space-y-3 shadow-sm">
                  <div className="flex items-center gap-2 text-amber-800">
                    <ShieldAlert className="h-4 w-4" />
                    <h3 className="text-xs font-bold uppercase tracking-wider">
                      Human Review Required ({pendingIncidents.length})
                    </h3>
                  </div>
                  <p className="text-[11px] text-slate-600">
                    AI generated potential incidents requiring supervisor sign-off before official logging.
                  </p>

                  <div className="space-y-2">
                    {pendingIncidents.map((inc) => (
                      <div
                        key={inc.id}
                        className="rounded-xl border border-amber-200 bg-white p-3 space-y-2 text-xs"
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-bold text-slate-900">{inc.id}</span>
                          <span className="rounded bg-rose-500/20 px-1.5 py-0.5 text-[10px] font-bold text-rose-300 uppercase">
                            {inc.severity}
                          </span>
                        </div>
                        <p className="text-[11px] text-slate-600 leading-tight">
                          {inc.title}
                        </p>
                        <div className="flex items-center justify-between pt-1">
                          <span className="text-[10px] text-slate-600">
                            Ref: {inc.source_document ? `${inc.source_document} (p.${inc.page_number})` : "General"}
                          </span>
                          <button
                            onClick={() => handleApproveIncident(inc.id)}
                            disabled={approvingId === inc.id}
                            className="rounded-lg bg-amber-500 px-2 py-1 text-[11px] font-bold text-black hover:bg-amber-400 transition flex items-center gap-1 disabled:opacity-50"
                          >
                            {approvingId === inc.id ? (
                              <Loader2 className="h-3 w-3 animate-spin" />
                            ) : (
                              <CheckCircle2 className="h-3 w-3" />
                            )}
                            Approve
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {/* TAB 2: MULTIMODAL RAG EVALUATION PANEL */}
          {activeSideTab === "evaluation" && (
            <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm space-y-4">
              <div className="flex items-center justify-between border-b border-slate-200 pb-2.5">
                <div className="flex items-center gap-2">
                  <ShieldCheck className="h-4 w-4 text-cyan-400" />
                  <h2 className="text-xs font-bold uppercase tracking-wider text-slate-900">
                    Empirical Evaluation
                  </h2>
                </div>
                <button
                  onClick={handleRunEvaluation}
                  disabled={evaluating}
                  className="flex items-center gap-1 rounded-lg bg-cyan-500/20 border border-cyan-500/30 px-2.5 py-1 text-[11px] font-bold text-cyan-300 hover:bg-cyan-500/30 transition disabled:opacity-50"
                >
                  {evaluating ? (
                    <Loader2 className="h-3 w-3 animate-spin" />
                  ) : (
                    <RefreshCw className="h-3 w-3" />
                  )}
                  Run Benchmark
                </button>
              </div>

              {evaluation ? (
                <div className="space-y-4">
                  <div className="grid grid-cols-2 gap-2 text-center">
                    <div className="rounded-xl border border-slate-200 bg-slate-50 p-2.5">
                      <p className="text-[10px] uppercase tracking-wider text-slate-600">Recall@3</p>
                      <p className="text-lg font-bold text-cyan-300">
                        {Math.round(evaluation.mean_recall_at_k * 100)}%
                      </p>
                    </div>
                    <div className="rounded-xl border border-slate-200 bg-slate-50 p-2.5">
                      <p className="text-[10px] uppercase tracking-wider text-slate-600">Precision@3</p>
                      <p className="text-lg font-bold text-purple-300">
                        {Math.round(evaluation.mean_precision_at_k * 100)}%
                      </p>
                    </div>
                    <div className="rounded-xl border border-slate-200 bg-slate-50 p-2.5">
                      <p className="text-[10px] uppercase tracking-wider text-slate-600">Hit Rate@3</p>
                      <p className="text-lg font-bold text-emerald-700">
                        {Math.round(evaluation.mean_hit_rate_at_k * 100)}%
                      </p>
                    </div>
                    <div className="rounded-xl border border-slate-200 bg-slate-50 p-2.5">
                      <p className="text-[10px] uppercase tracking-wider text-slate-600">Mean RR (MRR)</p>
                      <p className="text-lg font-bold text-emerald-300">
                        {evaluation.mean_reciprocal_rank.toFixed(2)}
                      </p>
                    </div>
                    <div className="rounded-xl border border-slate-200 bg-slate-50 p-2.5">
                      <p className="text-[10px] uppercase tracking-wider text-slate-600">Grounding Score</p>
                      <p className="text-lg font-bold text-amber-800">
                        {Math.round(evaluation.mean_grounding_score * 100)}%
                      </p>
                    </div>
                  </div>

                  <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs space-y-1">
                    <div className="flex justify-between text-slate-600">
                      <span>Visual Accuracy:</span>
                      <span className="font-bold text-amber-700">Not measured</span>
                    </div>
                    <div className="flex justify-between text-slate-600">
                      <span>Benchmark Questions:</span>
                      <span className="font-bold text-slate-900">{evaluation.total_queries} Test Cases</span>
                    </div>
                    <div className="flex justify-between text-slate-600">
                      <span>Run ID:</span>
                      <span className="font-mono text-[10px] text-purple-300">{evaluation.evaluation_run_id}</span>
                    </div>
                  </div>

                  {/* Benchmark Queries Breakdown */}
                  <div className="space-y-1.5">
                    <p className="text-[10px] uppercase tracking-wider font-bold text-slate-600">
                      Test Suite Breakdown:
                    </p>
                    <div className="max-h-48 overflow-y-auto space-y-1.5 pr-1">
                      {evaluation.queries.map((q, idx) => (
                        <div
                          key={idx}
                          className="rounded-lg border border-slate-200 bg-slate-50 p-2 text-[10px] space-y-0.5"
                        >
                          <p className="font-semibold text-slate-700 truncate">{q.question}</p>
                          <div className="flex justify-between text-slate-600">
                            <span>Expected: p.{q.expected_page}</span>
                            <span>Retrieved: p.{q.retrieved_page ?? "N/A"}</span>
                            <span className={q.recall_at_k > 0 ? "text-emerald-400 font-bold" : "text-rose-400 font-bold"}>
                              {q.recall_at_k > 0 ? "PASS" : "FAIL"}
                            </span>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              ) : (
                <div className="py-8 text-center text-xs text-slate-600">
                  <p>No evaluation run yet.</p>
                  <button
                    onClick={handleRunEvaluation}
                    disabled={evaluating}
                    className="mt-3 rounded-lg bg-purple-600 px-3 py-1.5 text-xs font-bold text-slate-900"
                  >
                    Run Evaluation
                  </button>
                </div>
              )}
            </div>
          )}

          {/* TAB 3: CONVERSATION SESSIONS */}
          {activeSideTab === "history" && (
            <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm space-y-3">
              <div className="flex items-center justify-between border-b border-slate-200 pb-2.5">
                <h2 className="text-xs font-bold uppercase tracking-wider text-slate-900">
                  Previous Sessions
                </h2>
                <span className="text-[10px] text-slate-600">{conversations.length} saved</span>
              </div>

              {conversations.length === 0 ? (
                <p className="py-6 text-center text-xs text-slate-600">No previous sessions.</p>
              ) : (
                <div className="space-y-1.5 max-h-72 overflow-y-auto">
                  {conversations.map((c) => (
                    <button
                      key={c.id}
                      onClick={() => handleSelectConversation(c.id)}
                      className={`w-full rounded-xl p-2.5 text-left text-xs transition border ${
                        activeConversationId === c.id
                          ? "border-purple-500/50 bg-purple-500/10 text-slate-900 font-semibold"
                          : "border-transparent bg-white/[0.02] text-slate-600 hover:bg-white/[0.06]"
                      }`}
                    >
                      <p className="truncate">{c.title || "Safety Inspection"}</p>
                      <p className="text-[10px] text-slate-600 mt-0.5">
                        {c.message_count} messages • {new Date(c.updated_at).toLocaleDateString()}
                      </p>
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Modal Evidence Viewer */}
      {modalImage && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-sm p-4"
          onClick={() => setModalImage(null)}
        >
          <div
            className="relative max-w-4xl max-h-[90vh] rounded-2xl overflow-hidden border border-slate-200 bg-slate-900 p-2 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <button
              onClick={() => setModalImage(null)}
              className="absolute top-4 right-4 z-10 rounded-full bg-black/60 p-2 text-slate-900 hover:bg-black transition"
            >
              <X className="h-5 w-5" />
            </button>
            <img src={modalImage} alt="Expanded Evidence" className="max-h-[85vh] w-full object-contain rounded-xl" />
          </div>
        </div>
      )}
    </div>
  );
}
