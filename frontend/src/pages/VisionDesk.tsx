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
import { api, mediaSrc } from "../api";
import { PageHeader } from "../components/PageHeader";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import type {
  AgentChatResponse,
  AgentConversation,
  AgentMessage,
  EvaluationSummary,
  SafetyIncident,
  WorkflowStep,
} from "../types";

export function VisionDeskPage() {
  const { hasPermission } = useAuth();
  const canUseAgent = hasPermission("agent:use");
  const canReviewIncidents = hasPermission("incidents:review");
  const toast = useToast();
  const [conversations, setConversations] = useState<AgentConversation[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<AgentMessage[]>([]);
  const [query, setQuery] = useState("");
  const [zone, setZone] = useState<string>("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [workflowSteps, setWorkflowSteps] = useState<WorkflowStep[]>([
    { name: "visual_inspector", label: "Visual Inspector", status: "idle", message: "YOLO detection engine ready", duration_ms: 0 },
    { name: "document_retriever", label: "Document Retriever", status: "idle", message: "Knowledge Base RAG indexed", duration_ms: 0 },
    { name: "context_reasoning", label: "Context Reasoning", status: "idle", message: "Evidence cross-referencing ready", duration_ms: 0 },
    { name: "incident_logger", label: "Incident Logger", status: "idle", message: "Deduplication & audit active", duration_ms: 0 },
    { name: "supervisor_alert", label: "Supervisor Alert", status: "idle", message: "Email dispatch ready (dev fallback)", duration_ms: 0 },
  ]);

  const [pendingIncidents, setPendingIncidents] = useState<SafetyIncident[]>([]);
  const [approvingId, setApprovingId] = useState<string | null>(null);

  const [evaluation, setEvaluation] = useState<EvaluationSummary | null>(null);
  const [evaluating, setEvaluating] = useState(false);
  const [activeSideTab, setActiveSideTab] = useState<"workflows" | "evaluation" | "history">("workflows");
  const [inspectorOpenMobile, setInspectorOpenMobile] = useState(true);

  const [modalImage, setModalImage] = useState<string | null>(null);
  const [expandedCitations, setExpandedCitations] = useState<Record<string, boolean>>({});

  const chatEndRef = useRef<HTMLDivElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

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
    if (!modalImage) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setModalImage(null);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [modalImage]);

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
      toast.success(`Incident ${incidentId} approved and logged.`);
    } catch (err: unknown) {
      toast.error(err instanceof Error ? err.message : "Failed to approve incident.", "Approval error");
    } finally {
      setApprovingId(null);
    }
  };

  const handleRunEvaluation = async () => {
    setEvaluating(true);
    try {
      const res = await api.agent.evaluate();
      setEvaluation(res);
      toast.success("Evaluation benchmark completed.");
    } catch (err: unknown) {
      toast.error(err instanceof Error ? err.message : "Failed to run benchmark.", "Evaluation error");
    } finally {
      setEvaluating(false);
    }
  };

  const getStepStatusBadge = (status: WorkflowStep["status"]) => {
    switch (status) {
      case "completed":
        return (
          <span className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-700">
            <CheckCircle2 className="h-3 w-3" /> Completed
          </span>
        );
      case "running":
        return (
          <span className="inline-flex items-center gap-1 rounded-full border border-violet-200 bg-violet-50 px-2 py-0.5 text-[11px] font-semibold text-violet-700 animate-pulse">
            <Loader2 className="h-3 w-3 animate-spin" /> Running
          </span>
        );
      case "awaiting_approval":
        return (
          <span className="inline-flex items-center gap-1 rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 text-[11px] font-semibold text-amber-800">
            <Clock className="h-3 w-3" /> Awaiting Approval
          </span>
        );
      case "logged_dev":
        return (
          <span className="inline-flex items-center gap-1 rounded-full border border-indigo-200 bg-indigo-50 px-2 py-0.5 text-[11px] font-semibold text-indigo-700">
            <Mail className="h-3 w-3" /> Logged (Dev Mode)
          </span>
        );
      case "skipped":
        return (
          <span className="inline-flex items-center gap-1 rounded-full border border-slate-200 bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600">
            Skipped
          </span>
        );
      case "failed":
        return (
          <span className="inline-flex items-center gap-1 rounded-full border border-rose-200 bg-rose-50 px-2 py-0.5 text-[11px] font-semibold text-rose-700">
            <AlertCircle className="h-3 w-3" /> Failed
          </span>
        );
      default:
        return (
          <span className="rounded-full border border-slate-200 bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600">
            Idle
          </span>
        );
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Multimodal RAG Copilot"
        title="VisionDesk Agent"
        description="LangGraph-orchestrated visual inspection, safety policy retrieval, and automated incident management."
        actions={
          <div className="flex items-center gap-2.5">
            <span className="hidden rounded-full border border-violet-200 bg-violet-50 px-3 py-1 text-xs font-semibold text-violet-700 sm:inline-flex">
              Multimodal RAG
            </span>
            <button
              type="button"
              onClick={() => {
                setActiveConversationId(null);
                setMessages([]);
                handleClearFile();
              }}
              className="aegis-btn-secondary py-2 text-xs"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              <span>New Session</span>
            </button>
          </div>
        }
      />

      <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-12">
        {/* Left Column: Chat Area */}
        <div className="aegis-card flex min-h-[460px] min-w-0 flex-col overflow-hidden sm:min-h-[560px] lg:col-span-8 lg:min-h-[680px]">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200/80 bg-slate-50/80 px-4 py-3 sm:px-5 sm:py-3.5">
            <div className="flex items-center gap-2.5">
              <span className="relative flex h-2.5 w-2.5">
                <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75"></span>
                <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-emerald-500"></span>
              </span>
              <span className="text-xs font-bold uppercase tracking-wider text-slate-700">
                Live Agent Channel
              </span>
              {zone && (
                <span className="rounded-md border border-teal-200 bg-teal-50 px-2 py-0.5 text-[10px] font-bold uppercase text-teal-800">
                  {zone}
                </span>
              )}
            </div>
            <div className="text-[11px] font-medium text-slate-500">
              YOLOv8n + TF-IDF Policy Engine
            </div>
          </div>

          <div className="max-h-[55vh] flex-1 space-y-4 overflow-y-auto p-3.5 sm:space-y-5 sm:p-5 lg:max-h-[560px]">
            {messages.length === 0 && (
              <div className="flex flex-col items-center justify-center py-10 text-center">
                <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-2xl border border-violet-200 bg-violet-50 text-violet-600 shadow-sm">
                  <Sparkles className="h-7 w-7" />
                </div>
                <h3 className="text-base font-bold text-slate-900">
                  How can VisionDesk assist your safety inspection today?
                </h3>
                <p className="mt-1.5 max-w-md text-xs leading-relaxed text-slate-600">
                  Ask policy questions, upload a worker photo for instant PPE verification, or investigate
                  violation alerts.
                </p>

                <div className="mt-6 flex max-w-xl flex-wrap justify-center gap-2">
                  {suggestedQueries.map((q, idx) => (
                    <button
                      key={idx}
                      type="button"
                      onClick={() => handleSubmit(undefined, q)}
                      className="rounded-xl border border-violet-200 bg-violet-50/70 px-3 py-1.5 text-left text-xs font-medium text-violet-800 transition hover:border-violet-300 hover:bg-violet-100"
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
                  <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-teal-500 to-violet-600 text-white shadow-sm">
                    <Bot className="h-4 w-4" />
                  </div>
                )}

                <div
                  className={`min-w-0 max-w-[88%] space-y-3 break-words rounded-2xl p-3.5 text-xs leading-relaxed sm:max-w-[85%] sm:p-4 ${
                    msg.sender === "user"
                      ? "rounded-tr-none bg-violet-600 text-white shadow-sm"
                      : "rounded-tl-none border border-slate-200/80 bg-slate-50/80 text-slate-800 shadow-sm"
                  }`}
                >
                  {msg.image_url && (
                    <div className="mb-2 max-w-xs overflow-hidden rounded-xl border border-white/30">
                      <img src={msg.image_url} alt="Uploaded query visual" className="max-h-48 w-full object-cover" />
                    </div>
                  )}

                  {msg.text === "No supporting information found in the uploaded documents." ? (
                    <div className="flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50 p-3 text-amber-900">
                      <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
                      <div>
                        <p className="text-xs font-semibold">No Policy Evidence Found</p>
                        <p className="mt-0.5 text-xs text-amber-800">
                          No supporting information was found in the indexed safety documents for this inquiry.
                        </p>
                      </div>
                    </div>
                  ) : (
                    <div className="whitespace-pre-line font-sans text-sm leading-relaxed">{msg.text}</div>
                  )}

                  {msg.evidence_url && (
                    <div className="mt-3 space-y-2.5 rounded-xl border border-sky-200 bg-sky-50/70 p-3">
                      <div className="flex items-center justify-between">
                        <span className="flex items-center gap-1.5 text-[11px] font-bold text-sky-800">
                          <Eye className="h-3.5 w-3.5" /> Annotated Detection Evidence
                        </span>
                        <button
                          type="button"
                          onClick={() => setModalImage(mediaSrc(msg.evidence_url))}
                          className="flex items-center gap-1 rounded-md bg-white px-2 py-0.5 text-[10px] font-semibold text-sky-700 ring-1 ring-sky-200 hover:bg-sky-100"
                        >
                          <Maximize2 className="h-3 w-3" /> Expand
                        </button>
                      </div>
                      <div
                        onClick={() => setModalImage(mediaSrc(msg.evidence_url))}
                        className="flex max-h-48 cursor-pointer items-center justify-center overflow-hidden rounded-lg border border-sky-200 bg-slate-900"
                      >
                        <img
                          src={mediaSrc(msg.evidence_url)}
                          alt="YOLO Annotated Evidence"
                          className="w-full object-contain"
                        />
                      </div>

                      {msg.visual_findings && (
                        <div className="flex flex-wrap gap-1.5 pt-1">
                          {msg.visual_findings.detected_ppe.map((item) => (
                            <span
                              key={item}
                              className="rounded-md border border-emerald-200 bg-emerald-100 px-2 py-0.5 text-[10px] font-semibold text-emerald-800"
                            >
                              ✓ {item}
                            </span>
                          ))}
                          {msg.visual_findings.missing_ppe.map((item) => (
                            <span
                              key={item}
                              className="rounded-md border border-rose-200 bg-rose-100 px-2 py-0.5 text-[10px] font-bold text-rose-800"
                            >
                              ✕ Missing {item}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  )}

                  {msg.citations && msg.citations.length > 0 && (
                    <div className="mt-3 space-y-1.5 border-t border-slate-200/80 pt-2.5">
                      <p className="flex items-center gap-1 text-[11px] font-bold uppercase tracking-wider text-violet-700">
                        <FileText className="h-3 w-3" /> Grounded Policy Citations ({msg.citations.length})
                      </p>
                      <div className="space-y-1.5">
                        {msg.citations.map((c, i) => {
                          const key = `${msg.id}-cite-${i}`;
                          const isExpanded = expandedCitations[key] ?? false;
                          return (
                            <div
                              key={i}
                              className="rounded-xl border border-slate-200 bg-white p-2.5 transition-colors"
                            >
                              <button
                                type="button"
                                aria-expanded={isExpanded}
                                onClick={() => toggleCitation(key)}
                                className="aegis-focus-ring flex w-full items-center justify-between gap-2 rounded-lg text-left"
                              >
                                <div className="flex min-w-0 items-center gap-2">
                                  <FileCheck className="h-3.5 w-3.5 shrink-0 text-violet-600" aria-hidden="true" />
                                  <span className="truncate text-xs font-semibold text-slate-800">
                                    {c.document_name}
                                  </span>
                                  <span className="shrink-0 rounded bg-violet-100 px-1.5 py-0.5 text-[10px] font-bold text-violet-800">
                                    Page {c.page_number}
                                  </span>
                                </div>
                                <div className="flex shrink-0 items-center gap-1.5">
                                  <span className="text-[10px] font-medium text-slate-500">
                                    Score: {Math.round(c.relevance_score * 100)}%
                                  </span>
                                  {isExpanded ? (
                                    <ChevronUp className="h-3.5 w-3.5 text-slate-500" aria-hidden="true" />
                                  ) : (
                                    <ChevronDown className="h-3.5 w-3.5 text-slate-500" aria-hidden="true" />
                                  )}
                                </div>
                              </button>
                              {isExpanded && (
                                <p className="mt-2 rounded-lg border-l-2 border-violet-400 bg-slate-50 p-2.5 text-[11px] italic leading-relaxed text-slate-700">
                                  "{c.passage}"
                                </p>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  )}

                  {msg.incident && (
                    <div className="mt-3 space-y-2 rounded-xl border border-amber-200 bg-amber-50/80 p-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="flex items-center gap-1.5 text-xs font-bold text-amber-900">
                          <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-amber-600" /> Incident Record:{" "}
                          {msg.incident.id}
                        </span>
                        <span
                          className={`rounded-md border px-2 py-0.5 text-[10px] font-bold uppercase ${
                            msg.incident.status === "logged"
                              ? "border-emerald-200 bg-emerald-100 text-emerald-800"
                              : "border-amber-200 bg-amber-100 text-amber-800"
                          }`}
                        >
                          {msg.incident.status.replace("_", " ")}
                        </span>
                      </div>
                      <p className="text-[11px] font-medium text-slate-700">{msg.incident.title}</p>

                      {msg.incident.status === "awaiting_approval" && (
                        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-amber-200/80 pt-2">
                          <span className="text-[10px] text-slate-600">
                            Assigned: {msg.incident.assigned_supervisor}
                          </span>
                          <button
                            type="button"
                            onClick={() => handleApproveIncident(msg.incident!.id)}
                            disabled={approvingId === msg.incident.id}
                            className="flex items-center gap-1 rounded-lg bg-amber-500 px-2.5 py-1 text-xs font-bold text-white transition hover:bg-amber-600 disabled:opacity-50"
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
                  <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-violet-700 text-[10px] font-bold text-white shadow-sm">
                    YOU
                  </div>
                )}
              </div>
            ))}

            {loading && (
              <div className="flex items-center gap-3">
                <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-violet-100 text-violet-700 animate-pulse">
                  <Bot className="h-4 w-4" />
                </div>
                <div className="flex items-center gap-2 rounded-2xl rounded-tl-none border border-slate-200 bg-slate-50 p-3.5 text-xs text-slate-600">
                  <Loader2 className="h-3.5 w-3.5 animate-spin text-violet-600" />
                  <span>VisionDesk Agent is analyzing image and cross-referencing safety policies...</span>
                </div>
              </div>
            )}
            <div ref={chatEndRef} />
          </div>

          {error && (
            <div className="mx-5 mb-3 flex items-center justify-between rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800">
              <span className="flex items-center gap-1.5">
                <AlertCircle className="h-4 w-4 text-rose-600" /> {error}
              </span>
              <button type="button" onClick={() => setError(null)} className="text-rose-600 hover:text-rose-800">
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          )}

          {previewUrl && (
            <div className="mx-5 mb-2 flex items-center justify-between rounded-xl border border-violet-200 bg-violet-50/70 px-3 py-2">
              <div className="flex min-w-0 items-center gap-2.5">
                <img
                  src={previewUrl}
                  alt="Preview"
                  className="h-10 w-10 rounded-lg border border-violet-200 object-cover"
                />
                <div className="min-w-0 text-xs">
                  <p className="truncate font-semibold text-slate-900">{selectedFile?.name}</p>
                  <p className="text-[10px] text-slate-500">Attached for YOLO inspection</p>
                </div>
              </div>
              <button
                type="button"
                onClick={handleClearFile}
                className="rounded-lg p-1 text-slate-500 transition hover:bg-rose-100 hover:text-rose-700"
              >
                <Trash2 className="h-4 w-4" />
              </button>
            </div>
          )}

          <div className="border-t border-slate-200/80 bg-slate-50/80 p-3 sm:p-4">
            {canUseAgent ? (
            <form onSubmit={handleSubmit} className="space-y-3">
              <div className="flex items-center gap-2">
                <input
                  type="text"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Ask a safety question or upload an image..."
                  aria-label="Ask VisionDesk Agent"
                  className="aegis-input min-w-0 flex-1 py-2.5 text-xs"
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
                  aria-label="Upload worker image for YOLO inspection"
                  className={`aegis-focus-ring flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border transition-all duration-150 active:scale-95 ${
                    selectedFile
                      ? "border-violet-400 bg-violet-100 text-violet-700"
                      : "border-slate-200 bg-white text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                  }`}
                >
                  <ImageIcon className="h-4 w-4" aria-hidden="true" />
                </button>

                <button
                  type="submit"
                  aria-label="Send message"
                  disabled={loading || (!query.trim() && !selectedFile)}
                  className="aegis-focus-ring flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-violet-600 text-white shadow-sm transition-all duration-150 hover:bg-violet-700 active:scale-95 disabled:pointer-events-none disabled:opacity-40"
                >
                  {loading ? (
                    <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  ) : (
                    <Send className="h-4 w-4" aria-hidden="true" />
                  )}
                </button>
              </div>

              <div className="flex flex-col gap-1.5 text-[11px] text-slate-600 sm:flex-row sm:items-center sm:gap-2">
                <span className="shrink-0 font-semibold">Facility Zone Context:</span>
                <select
                  value={zone}
                  onChange={(e) => setZone(e.target.value)}
                  aria-label="Facility zone context"
                  className="w-full max-w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-slate-700 focus:border-violet-500 focus:outline-none sm:w-auto sm:py-1"
                >
                  <option value="">Auto-Detect from Query</option>
                  <option value="Zone A">Zone A (Construction / General High-Risk)</option>
                  <option value="Zone B">Zone B (Grinding & Fabrication Area)</option>
                  <option value="Zone C">Zone C (Chemical Storage & Handling)</option>
                  <option value="Zone D">Zone D (Assembly & Maintenance)</option>
                </select>
              </div>
            </form>
            ) : (
              <p className="py-2 text-center text-xs font-medium text-slate-500">
                Read-only access · Sending prompts or running visual inspections requires Safety Officer or Organization Admin role.
              </p>
            )}
          </div>
        </div>

        {/* Right Column: Active Workflows & Assistant Controls */}
        <div className="min-w-0 space-y-4 lg:col-span-4 lg:space-y-5">
          {/* Mobile / Tablet Collapsible Header */}
          <button
            type="button"
            aria-expanded={inspectorOpenMobile}
            onClick={() => setInspectorOpenMobile((prev) => !prev)}
            className="aegis-focus-ring flex w-full items-center justify-between rounded-2xl border border-slate-200 bg-white px-4 py-3 text-left text-xs font-bold text-slate-800 shadow-sm lg:hidden"
          >
            <span className="flex items-center gap-2">
              <Zap className="h-4 w-4 text-violet-600" aria-hidden="true" />
              <span>Agent Workflows, Evaluation & Sessions</span>
              {pendingIncidents.length > 0 ? (
                <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-bold text-amber-800">
                  {pendingIncidents.length} review
                </span>
              ) : null}
            </span>
            {inspectorOpenMobile ? (
              <ChevronUp className="h-4 w-4 text-slate-500" aria-hidden="true" />
            ) : (
              <ChevronDown className="h-4 w-4 text-slate-500" aria-hidden="true" />
            )}
          </button>

          <div className={`${inspectorOpenMobile ? "block" : "hidden"} space-y-5 lg:block`}>
          <div className="flex rounded-2xl border border-slate-200 bg-white p-1.5 text-xs shadow-sm" role="tablist" aria-label="VisionDesk inspector panels">
            <button
              type="button"
              role="tab"
              aria-selected={activeSideTab === "workflows"}
              onClick={() => setActiveSideTab("workflows")}
              className={`aegis-focus-ring flex-1 rounded-xl py-2 font-semibold transition-all duration-150 active:scale-[0.98] ${
                activeSideTab === "workflows"
                  ? "bg-violet-600 text-white shadow-sm"
                  : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
              }`}
            >
              Workflows
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeSideTab === "evaluation"}
              onClick={() => setActiveSideTab("evaluation")}
              className={`aegis-focus-ring flex-1 rounded-xl py-2 font-semibold transition-all duration-150 active:scale-[0.98] ${
                activeSideTab === "evaluation"
                  ? "bg-violet-600 text-white shadow-sm"
                  : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
              }`}
            >
              Evaluation
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeSideTab === "history"}
              onClick={() => setActiveSideTab("history")}
              className={`aegis-focus-ring flex-1 rounded-xl py-2 font-semibold transition-all duration-150 active:scale-[0.98] ${
                activeSideTab === "history"
                  ? "bg-violet-600 text-white shadow-sm"
                  : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
              }`}
            >
              Sessions
            </button>
          </div>

          {activeSideTab === "workflows" && (
            <div className="space-y-4">
              <div className="aegis-card space-y-3 p-4">
                <div className="flex items-center justify-between border-b border-slate-200/80 pb-2.5">
                  <div className="flex items-center gap-2">
                    <Zap className="h-4 w-4 text-violet-600" />
                    <h2 className="text-xs font-bold uppercase tracking-wider text-slate-900">
                      LangGraph Agents
                    </h2>
                  </div>
                  <span className="text-[11px] font-medium text-slate-500">
                    {workflowSteps.length} Active Nodes
                  </span>
                </div>

                <div className="space-y-2">
                  {workflowSteps.map((step, idx) => (
                    <div
                      key={idx}
                      className="space-y-1 rounded-xl border border-slate-200/80 bg-slate-50/70 p-3 transition hover:border-slate-300"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-semibold text-slate-900">{step.label}</span>
                        {getStepStatusBadge(step.status)}
                      </div>
                      <p className="truncate text-[11px] text-slate-600">{step.message || "Ready"}</p>
                      {step.duration_ms > 0 && (
                        <p className="text-[10px] font-medium text-violet-700">
                          Execution: {step.duration_ms} ms
                        </p>
                      )}
                    </div>
                  ))}
                </div>
              </div>

              {pendingIncidents.length > 0 && (
                <div className="space-y-3 rounded-2xl border border-amber-200 bg-amber-50/80 p-4 shadow-card">
                  <div className="flex items-center gap-2 text-amber-900">
                    <ShieldAlert className="h-4 w-4 text-amber-600" />
                    <h3 className="text-xs font-bold uppercase tracking-wider">
                      Human Review Required ({pendingIncidents.length})
                    </h3>
                  </div>
                  <p className="text-[11px] text-slate-700">
                    AI generated potential incidents requiring supervisor sign-off before official logging.
                  </p>

                  <div className="space-y-2">
                    {pendingIncidents.map((inc) => (
                      <div
                        key={inc.id}
                        className="space-y-2 rounded-xl border border-amber-200 bg-white p-3 text-xs"
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-bold text-slate-900">{inc.id}</span>
                          <span className="rounded bg-rose-100 px-1.5 py-0.5 text-[10px] font-bold uppercase text-rose-800">
                            {inc.severity}
                          </span>
                        </div>
                        <p className="text-[11px] leading-tight text-slate-700">{inc.title}</p>
                        <div className="flex items-center justify-between pt-1">
                          <span className="text-[10px] text-slate-500">
                            Ref: {inc.source_document ? `${inc.source_document} (p.${inc.page_number})` : "General"}
                          </span>
                          {canReviewIncidents ? (
                            <button
                              type="button"
                              onClick={() => handleApproveIncident(inc.id)}
                              disabled={approvingId === inc.id}
                              className="flex items-center gap-1 rounded-lg bg-amber-500 px-2.5 py-1 text-[11px] font-bold text-white transition hover:bg-amber-600 disabled:opacity-50"
                            >
                              {approvingId === inc.id ? (
                                <Loader2 className="h-3 w-3 animate-spin" />
                              ) : (
                                <CheckCircle2 className="h-3 w-3" />
                              )}
                              Approve
                            </button>
                          ) : (
                            <span className="text-[10px] font-semibold text-amber-800">
                              Awaiting Supervisor
                            </span>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {activeSideTab === "evaluation" && (
            <div className="aegis-card space-y-4 p-4">
              <div className="flex items-center justify-between border-b border-slate-200/80 pb-2.5">
                <div className="flex items-center gap-2">
                  <ShieldCheck className="h-4 w-4 text-teal-600" />
                  <h2 className="text-xs font-bold uppercase tracking-wider text-slate-900">
                    Empirical Evaluation
                  </h2>
                </div>
                {canUseAgent ? (
                  <button
                    type="button"
                    onClick={handleRunEvaluation}
                    disabled={evaluating}
                    className="flex items-center gap-1 rounded-lg border border-teal-200 bg-teal-50 px-2.5 py-1 text-[11px] font-bold text-teal-800 transition hover:bg-teal-100 disabled:opacity-50"
                  >
                    {evaluating ? (
                      <Loader2 className="h-3 w-3 animate-spin" />
                    ) : (
                      <RefreshCw className="h-3 w-3" />
                    )}
                    Run Benchmark
                  </button>
                ) : null}
              </div>

              {evaluation ? (
                <div className="space-y-4">
                  <div className="grid grid-cols-2 gap-2 text-center">
                    <div className="rounded-xl border border-sky-200 bg-sky-50/70 p-2.5">
                      <p className="text-[10px] font-semibold uppercase tracking-wider text-sky-700">Recall@3</p>
                      <p className="text-lg font-bold text-sky-900">
                        {Math.round(evaluation.mean_recall_at_k * 100)}%
                      </p>
                    </div>
                    <div className="rounded-xl border border-violet-200 bg-violet-50/70 p-2.5">
                      <p className="text-[10px] font-semibold uppercase tracking-wider text-violet-700">
                        Precision@3
                      </p>
                      <p className="text-lg font-bold text-violet-900">
                        {Math.round(evaluation.mean_precision_at_k * 100)}%
                      </p>
                    </div>
                    <div className="rounded-xl border border-emerald-200 bg-emerald-50/70 p-2.5">
                      <p className="text-[10px] font-semibold uppercase tracking-wider text-emerald-700">
                        Hit Rate@3
                      </p>
                      <p className="text-lg font-bold text-emerald-900">
                        {Math.round(evaluation.mean_hit_rate_at_k * 100)}%
                      </p>
                    </div>
                    <div className="rounded-xl border border-teal-200 bg-teal-50/70 p-2.5">
                      <p className="text-[10px] font-semibold uppercase tracking-wider text-teal-700">
                        Mean RR (MRR)
                      </p>
                      <p className="text-lg font-bold text-teal-900">
                        {evaluation.mean_reciprocal_rank.toFixed(2)}
                      </p>
                    </div>
                    <div className="col-span-2 rounded-xl border border-amber-200 bg-amber-50/70 p-2.5">
                      <p className="text-[10px] font-semibold uppercase tracking-wider text-amber-800">
                        Grounding Score
                      </p>
                      <p className="text-lg font-bold text-amber-900">
                        {Math.round(evaluation.mean_grounding_score * 100)}%
                      </p>
                    </div>
                  </div>

                  <div className="space-y-1.5 rounded-xl border border-slate-200/80 bg-slate-50/80 p-3 text-xs">
                    <div className="flex justify-between text-slate-600">
                      <span>Visual Accuracy:</span>
                      <span className="font-bold text-amber-700">
                        {evaluation.mean_visual_accuracy !== null
                          ? `${Math.round(evaluation.mean_visual_accuracy * 100)}%`
                          : "Not measured"}
                      </span>
                    </div>
                    <div className="flex justify-between text-slate-600">
                      <span>Benchmark Questions:</span>
                      <span className="font-bold text-slate-900">{evaluation.total_queries} Test Cases</span>
                    </div>
                    <div className="flex justify-between text-slate-600">
                      <span>Run ID:</span>
                      <span className="font-mono text-[10px] font-semibold text-violet-700">
                        {evaluation.evaluation_run_id}
                      </span>
                    </div>
                  </div>

                  <div className="space-y-1.5">
                    <p className="text-[10px] font-bold uppercase tracking-wider text-slate-500">
                      Test Suite Breakdown:
                    </p>
                    <div className="max-h-48 space-y-1.5 overflow-y-auto pr-1">
                      {evaluation.queries.map((q, idx) => (
                        <div
                          key={idx}
                          className="space-y-0.5 rounded-lg border border-slate-200/80 bg-slate-50/70 p-2 text-[10px]"
                        >
                          <p className="truncate font-semibold text-slate-800">{q.question}</p>
                          <div className="flex justify-between text-slate-600">
                            <span>Expected: p.{q.expected_page}</span>
                            <span>Retrieved: p.{q.retrieved_page ?? "N/A"}</span>
                            <span className={q.recall_at_k > 0 ? "font-bold text-emerald-700" : "font-bold text-rose-700"}>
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
                  {canUseAgent ? (
                    <button
                      type="button"
                      onClick={handleRunEvaluation}
                      disabled={evaluating}
                      className="mt-3 rounded-xl bg-violet-600 px-3.5 py-2 text-xs font-semibold text-white shadow-sm hover:bg-violet-700"
                    >
                      Run Evaluation
                    </button>
                  ) : null}
                </div>
              )}
            </div>
          )}

          {activeSideTab === "history" && (
            <div className="aegis-card space-y-3 p-4">
              <div className="flex items-center justify-between border-b border-slate-200/80 pb-2.5">
                <h2 className="text-xs font-bold uppercase tracking-wider text-slate-900">
                  Previous Sessions
                </h2>
                <span className="text-[11px] font-medium text-slate-500">{conversations.length} saved</span>
              </div>

              {conversations.length === 0 ? (
                <p className="py-6 text-center text-xs text-slate-500">No previous sessions.</p>
              ) : (
                <div className="max-h-72 space-y-1.5 overflow-y-auto">
                  {conversations.map((c) => (
                    <button
                      key={c.id}
                      type="button"
                      onClick={() => handleSelectConversation(c.id)}
                      className={`w-full rounded-xl border p-2.5 text-left text-xs transition ${
                        activeConversationId === c.id
                          ? "border-violet-300 bg-violet-50 font-semibold text-violet-950"
                          : "border-transparent bg-slate-50/70 text-slate-700 hover:bg-slate-100"
                      }`}
                    >
                      <p className="truncate">{c.title || "Safety Inspection"}</p>
                      <p className="mt-0.5 text-[10px] text-slate-500">
                        {c.message_count} messages · {new Date(c.updated_at).toLocaleDateString()}
                      </p>
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}
          </div>
        </div>
      </div>

      {/* Modal Evidence Viewer */}
      {modalImage && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Expanded detection evidence"
          className="aegis-modal-backdrop fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-4 backdrop-blur-sm"
          onClick={() => setModalImage(null)}
        >
          <div
            className="aegis-modal-panel relative max-h-[90vh] max-w-4xl overflow-hidden rounded-2xl border border-slate-200 bg-white p-2 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <button
              type="button"
              onClick={() => setModalImage(null)}
              aria-label="Close evidence viewer"
              className="aegis-focus-ring absolute right-4 top-4 z-10 rounded-full bg-white/90 p-2 text-slate-800 shadow-md transition hover:bg-white"
            >
              <X className="h-5 w-5" />
            </button>
            <img
              src={modalImage}
              alt="Expanded Evidence"
              className="max-h-[85vh] w-full rounded-xl bg-slate-900 object-contain"
            />
          </div>
        </div>
      )}
    </div>
  );
}
