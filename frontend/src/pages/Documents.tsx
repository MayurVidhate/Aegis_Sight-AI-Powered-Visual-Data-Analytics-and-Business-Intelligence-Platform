import {
  AlertTriangle,
  CheckCircle2,
  Eye,
  FileCheck2,
  FileText,
  Layers,
  Loader2,
  RefreshCw,
  Search,
  ShieldAlert,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { EmptyState, ErrorBanner } from "../components/EmptyState";
import { PageHeader } from "../components/PageHeader";
import { TableSkeleton } from "../components/Skeleton";
import { StatCard } from "../components/StatCard";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import type { DocumentPreview, ExtractedSafetyItem, SafetyDocument } from "../types";

export function DocumentsPage() {
  const { hasPermission } = useAuth();
  const canUpload = hasPermission("documents:upload");
  const canDelete = hasPermission("documents:delete");
  const toast = useToast();
  const [documents, setDocuments] = useState<SafetyDocument[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [searchQuery, setSearchQuery] = useState("");

  // Modals state
  const [previewDocId, setPreviewDocId] = useState<string | null>(null);
  const [previewData, setPreviewData] = useState<DocumentPreview | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [activePreviewPage, setActivePreviewPage] = useState(1);

  const [extractionsDocId, setExtractionsDocId] = useState<string | null>(null);
  const [extractionsDocName, setExtractionsDocName] = useState<string>("");
  const [extractionsList, setExtractionsList] = useState<ExtractedSafetyItem[]>([]);
  const [extractionsLoading, setExtractionsLoading] = useState(false);
  const [selectedCategory, setSelectedCategory] = useState<string>("all");

  const [deleteTarget, setDeleteTarget] = useState<{ id: string; name: string } | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [reprocessingId, setReprocessingId] = useState<string | null>(null);

  const fileInputRef = useRef<HTMLInputElement>(null);

  const fetchDocuments = async () => {
    try {
      const data = await api.documents.list();
      setDocuments(data);
    } catch (err: unknown) {
      if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("Failed to load documents.");
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!previewDocId && !extractionsDocId) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setPreviewDocId(null);
        setExtractionsDocId(null);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [previewDocId, extractionsDocId]);

  useEffect(() => {
    fetchDocuments();
    const interval = setInterval(() => {
      setDocuments((prev) => {
        const hasPending = prev.some((d) => d.status === "uploaded" || d.status === "processing");
        if (hasPending) {
          api.documents.list().then(setDocuments).catch(() => {});
        }
        return prev;
      });
    }, 5000);
    return () => clearInterval(interval);
  }, []);

  const handleFileUpload = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    setUploading(true);
    setError(null);
    try {
      const fileArray = Array.from(files);
      const res = await api.documents.upload(fileArray);
      const duplicateCount = res.filter((d) => d.duplicate).length;
      if (duplicateCount > 0) {
        toast.info(
          `${duplicateCount} document(s) were recognized as identical duplicates and re-indexed without re-upload.`,
          "Duplicate document detected"
        );
      } else {
        toast.success(`${res.length} document(s) uploaded for processing.`);
      }
      await fetchDocuments();
    } catch (err: unknown) {
      if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("Document upload failed.");
      }
    } finally {
      setUploading(false);
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
    }
  };

  const confirmDelete = async () => {
    if (!deleteTarget) return;
    const { id, name } = deleteTarget;
    setDeleting(true);
    try {
      await api.documents.delete(id);
      setDocuments((prev) => prev.filter((d) => d.id !== id));
      toast.success(`Removed "${name}" from library.`);
      setDeleteTarget(null);
    } catch (err: unknown) {
      toast.error(err instanceof Error ? err.message : "Failed to delete document.");
    } finally {
      setDeleting(false);
    }
  };

  const handleReprocess = async (docId: string) => {
    setReprocessingId(docId);
    try {
      await api.documents.reprocess(docId);
      await fetchDocuments();
      toast.info("Document queued for re-processing.");
    } catch (err: unknown) {
      toast.error(err instanceof Error ? err.message : "Failed to trigger reprocessing.");
    } finally {
      setReprocessingId(null);
    }
  };

  const openPreview = async (doc: SafetyDocument) => {
    setPreviewDocId(doc.id);
    setPreviewLoading(true);
    setActivePreviewPage(1);
    try {
      const res = await api.documents.preview(doc.id);
      setPreviewData(res);
    } catch (err: unknown) {
      toast.error(err instanceof Error ? err.message : "Failed to fetch document pages.");
      setPreviewDocId(null);
    } finally {
      setPreviewLoading(false);
    }
  };

  const openExtractions = async (doc: SafetyDocument) => {
    setExtractionsDocId(doc.id);
    setExtractionsDocName(doc.original_filename);
    setExtractionsLoading(true);
    setSelectedCategory("all");
    try {
      const res = await api.documents.extractions(doc.id);
      setExtractionsList(res);
    } catch (err: unknown) {
      toast.error(err instanceof Error ? err.message : "Failed to fetch safety extractions.");
      setExtractionsDocId(null);
    } finally {
      setExtractionsLoading(false);
    }
  };

  const filteredDocuments = documents.filter((doc) => {
    const matchesStatus =
      statusFilter === "all" ||
      doc.status === statusFilter ||
      (statusFilter === "pending" && (doc.status === "uploaded" || doc.status === "processing"));
    const matchesSearch =
      searchQuery === "" || doc.original_filename.toLowerCase().includes(searchQuery.toLowerCase());
    return matchesStatus && matchesSearch;
  });

  const formatBytes = (bytes: number) => {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  };

  const getExtBadge = (ext: string) => {
    switch (ext.toLowerCase()) {
      case ".pdf":
        return (
          <span className="rounded-md border border-rose-200 bg-rose-50 px-2 py-0.5 text-[11px] font-bold text-rose-700">
            PDF
          </span>
        );
      case ".docx":
        return (
          <span className="rounded-md border border-sky-200 bg-sky-50 px-2 py-0.5 text-[11px] font-bold text-sky-700">
            DOCX
          </span>
        );
      case ".csv":
        return (
          <span className="rounded-md border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[11px] font-bold text-emerald-700">
            CSV
          </span>
        );
      default:
        return (
          <span className="rounded-md border border-amber-200 bg-amber-50 px-2 py-0.5 text-[11px] font-bold text-amber-700">
            TXT
          </span>
        );
    }
  };

  const getStatusBadge = (status: string, needsOcr: boolean) => {
    if (status === "processed") {
      return (
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 text-xs font-semibold text-emerald-700">
            <CheckCircle2 className="h-3.5 w-3.5" /> Processed
          </span>
          {needsOcr && (
            <span
              className="rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 text-[10px] font-semibold text-amber-800"
              title="Scanned or image-based document"
            >
              Needs OCR
            </span>
          )}
        </div>
      );
    }
    if (status === "processing" || status === "uploaded") {
      return (
        <span className="inline-flex items-center gap-1.5 rounded-full border border-sky-200 bg-sky-50 px-2.5 py-0.5 text-xs font-semibold text-sky-700">
          <Loader2 className="h-3.5 w-3.5 animate-spin" /> Processing
        </span>
      );
    }
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-rose-200 bg-rose-50 px-2.5 py-0.5 text-xs font-semibold text-rose-700">
        <AlertTriangle className="h-3.5 w-3.5" /> Failed
      </span>
    );
  };

  const totalProcessed = documents.filter((d) => d.status === "processed").length;
  const totalProcessing = documents.filter((d) => d.status === "uploaded" || d.status === "processing").length;
  const totalPages = documents.reduce((acc, d) => acc + (d.page_count || 0), 0);

  if (loading) {
    return (
      <div className="space-y-6">
        <PageHeader
          eyebrow="Knowledge & Safety Documents"
          title="Document Library"
          description="Upload site protocols, OSHA manuals, and safety checklists for automated intelligence extraction."
        />
        <TableSkeleton rows={5} columns={6} />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Knowledge & Safety Documents"
        title="Document Library"
        description="Upload site protocols, OSHA manuals, and safety checklists for automated intelligence extraction."
        actions={
          canUpload ? (
            <div>
              <input
                type="file"
                ref={fileInputRef}
                onChange={(e) => handleFileUpload(e.target.files)}
                multiple
                accept=".pdf,.docx,.txt,.csv"
                className="hidden"
              />
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                disabled={uploading}
                className="aegis-btn-primary"
              >
                {uploading ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    <span>Uploading & Parsing...</span>
                  </>
                ) : (
                  <>
                    <Upload className="h-4 w-4" />
                    <span>Upload Documents</span>
                  </>
                )}
              </button>
            </div>
          ) : undefined
        }
      />

      {error && <ErrorBanner message={error} />}

      {/* Summary Stat Grid */}
      <div className="grid grid-cols-1 gap-4 min-[420px]:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Total Documents"
          value={documents.length}
          tag="Library"
          hint={`${totalPages} pages extracted`}
          icon={FileText}
          tone="blue"
        />
        <StatCard
          label="Indexed & Ready"
          value={totalProcessed}
          tag="Searchable"
          hint="Full text search active"
          icon={FileCheck2}
          tone="green"
        />
        <StatCard
          label="In Pipeline"
          value={totalProcessing}
          tag="Queue"
          hint="Text extraction active"
          icon={Loader2}
          tone="teal"
        />
        <StatCard
          label="Supported Formats"
          value="4 Types"
          tag="25 MB"
          hint="PDF, DOCX, TXT, CSV"
          icon={Layers}
          tone="lavender"
        />
      </div>

      {/* Drag & Drop Area */}
      {canUpload ? (
        <button
          type="button"
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault();
            handleFileUpload(e.dataTransfer.files);
          }}
          onClick={() => fileInputRef.current?.click()}
          disabled={uploading}
          className="aegis-focus-ring group flex w-full cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed border-slate-300 bg-white p-5 text-center shadow-card transition-all duration-200 hover:border-teal-400 hover:bg-teal-50/30 active:scale-[0.995] disabled:pointer-events-none disabled:opacity-60 sm:p-8"
        >
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-teal-50 text-teal-700 ring-1 ring-teal-200/70 transition-transform duration-200 group-hover:scale-105 group-hover:bg-teal-100">
            <Upload className="h-6 w-6" aria-hidden="true" />
          </div>
          <h3 className="mt-3 text-sm font-bold text-slate-900">
            Drop safety manuals, SOPs, or inspection checklists here
          </h3>
          <p className="mt-1 text-xs text-slate-600">
            Supports PDF, DOCX, TXT, and CSV up to 25MB · Automated chunking and deduplication
          </p>
        </button>
      ) : null}

      {/* Filter and Search Bar */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="relative max-w-sm flex-1">
          <Search className="pointer-events-none absolute left-3.5 top-2.5 h-4 w-4 text-slate-400" aria-hidden="true" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Filter documents by name..."
            aria-label="Filter documents by name"
            className="aegis-input py-2 pl-10 pr-8 text-xs"
          />
          {searchQuery ? (
            <button
              type="button"
              onClick={() => setSearchQuery("")}
              aria-label="Clear document search"
              className="aegis-focus-ring absolute right-2 top-1.5 rounded-md p-1 text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-700"
            >
              <X className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          ) : null}
        </div>

        <div className="inline-flex flex-wrap items-center gap-1 rounded-xl border border-slate-200 bg-white p-1 shadow-sm" role="group" aria-label="Filter documents by status">
          {["all", "processed", "pending", "failed"].map((f) => (
            <button
              key={f}
              type="button"
              aria-pressed={statusFilter === f}
              onClick={() => setStatusFilter(f)}
              className={`aegis-focus-ring rounded-lg px-3 py-1.5 text-xs font-semibold capitalize transition-all duration-150 ${
                statusFilter === f
                  ? "bg-teal-600 text-white shadow-sm"
                  : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
              }`}
            >
              {f}
            </button>
          ))}
        </div>
      </div>

      {/* Documents Table */}
      {filteredDocuments.length === 0 ? (
        <EmptyState
          title="No documents found"
          action={
            searchQuery || statusFilter !== "all" ? (
              <button
                type="button"
                onClick={() => {
                  setSearchQuery("");
                  setStatusFilter("all");
                }}
                className="aegis-btn-secondary py-2 text-xs"
              >
                <X className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Clear filters</span>
              </button>
            ) : undefined
          }
        >
          {searchQuery || statusFilter !== "all"
            ? "No documents match the current search or status filter."
            : "Upload safety manuals, policies, or site rules to start querying them with semantic AI."}
        </EmptyState>
      ) : (
        <div className="aegis-card aegis-page-enter overflow-hidden">
          {/* Mobile Card Layout */}
          <div className="divide-y divide-slate-200/80 md:hidden">
            {filteredDocuments.map((doc) => (
              <div key={doc.id} className="space-y-3 p-4">
                <div className="flex items-start justify-between gap-2.5">
                  <div className="flex min-w-0 items-center gap-2">
                    <span className="shrink-0">{getExtBadge(doc.file_ext)}</span>
                    <span className="truncate text-sm font-semibold text-slate-900" title={doc.original_filename}>
                      {doc.original_filename}
                    </span>
                  </div>
                  <div className="shrink-0">{getStatusBadge(doc.status, doc.needs_ocr)}</div>
                </div>

                {doc.error_message && (
                  <p className="text-xs text-rose-700">{doc.error_message}</p>
                )}

                <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500">
                  <span>
                    {doc.page_count > 0
                      ? `${doc.page_count} ${doc.file_ext === ".csv" ? "rows" : "pages"}`
                      : "Pending parse"}
                  </span>
                  <span>·</span>
                  <span>{formatBytes(doc.size_bytes)}</span>
                  <span>·</span>
                  <span>{new Date(doc.created_at).toLocaleDateString()}</span>
                </div>

                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <button
                    type="button"
                    onClick={() => openPreview(doc)}
                    className="aegis-focus-ring inline-flex min-h-[36px] items-center gap-1.5 rounded-xl border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-semibold text-slate-700 transition hover:border-sky-200 hover:bg-sky-50 hover:text-sky-700"
                  >
                    <Eye className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Preview</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => openExtractions(doc)}
                    className="aegis-focus-ring inline-flex min-h-[36px] items-center gap-1.5 rounded-xl border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-semibold text-slate-700 transition hover:border-violet-200 hover:bg-violet-50 hover:text-violet-700"
                  >
                    <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Rules</span>
                  </button>
                  {canUpload ? (
                    <button
                      type="button"
                      disabled={reprocessingId === doc.id}
                      onClick={() => handleReprocess(doc.id)}
                      aria-label={`Reprocess ${doc.original_filename}`}
                      className="aegis-focus-ring inline-flex min-h-[36px] items-center justify-center rounded-xl border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-slate-600 transition hover:border-teal-200 hover:bg-teal-50 hover:text-teal-700 disabled:opacity-50"
                    >
                      <RefreshCw
                        className={`h-3.5 w-3.5 ${reprocessingId === doc.id ? "animate-spin text-teal-600" : ""}`}
                        aria-hidden="true"
                      />
                    </button>
                  ) : null}
                  {canDelete ? (
                    <button
                      type="button"
                      onClick={() => setDeleteTarget({ id: doc.id, name: doc.original_filename })}
                      aria-label={`Delete ${doc.original_filename}`}
                      className="aegis-focus-ring ml-auto inline-flex min-h-[36px] items-center justify-center rounded-xl border border-rose-200 bg-rose-50 px-2.5 py-1.5 text-rose-700 transition hover:bg-rose-100"
                    >
                      <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                    </button>
                  ) : null}
                </div>
              </div>
            ))}
          </div>

          {/* Tablet & Desktop Table Layout */}
          <div className="hidden overflow-x-auto md:block">
            <table className="min-w-full text-left text-sm text-slate-600">
              <thead className="border-b border-slate-200 bg-slate-50/90 text-[11px] font-bold uppercase tracking-wider text-slate-600">
                <tr>
                  <th className="px-5 py-3.5">Document Name</th>
                  <th className="px-4 py-3.5">Status</th>
                  <th className="px-4 py-3.5">Pages / Rows</th>
                  <th className="px-4 py-3.5">Size</th>
                  <th className="px-4 py-3.5">Uploaded</th>
                  <th className="px-5 py-3.5 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200/70">
                {filteredDocuments.map((doc) => (
                  <tr
                    key={doc.id}
                    className="transition-colors duration-150 hover:bg-teal-50/40 focus-within:bg-teal-50/30"
                  >
                    <td className="px-5 py-3.5">
                      <div className="flex items-center gap-2.5">
                        {getExtBadge(doc.file_ext)}
                        <span
                          className="max-w-xs truncate font-semibold text-slate-900"
                          title={doc.original_filename}
                        >
                          {doc.original_filename}
                        </span>
                      </div>
                    </td>
                    <td className="px-4 py-3.5">
                      {getStatusBadge(doc.status, doc.needs_ocr)}
                      {doc.error_message && (
                        <p className="mt-1 max-w-xs truncate text-[11px] text-rose-700" title={doc.error_message}>
                          {doc.error_message}
                        </p>
                      )}
                    </td>
                    <td className="px-4 py-3.5 text-xs text-slate-600">
                      {doc.page_count > 0 ? (
                        <span>
                          <strong className="text-slate-900">{doc.page_count}</strong>{" "}
                          {doc.file_ext === ".csv" ? "rows" : "pages"} ({(doc.char_count || 0).toLocaleString()} chars)
                        </span>
                      ) : (
                        "—"
                      )}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3.5 text-xs text-slate-600">
                      {formatBytes(doc.size_bytes)}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3.5 text-xs text-slate-600">
                      {new Date(doc.created_at).toLocaleDateString()}{" "}
                      {new Date(doc.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      <div className="flex items-center justify-end gap-1">
                        <button
                          type="button"
                          onClick={() => openPreview(doc)}
                          className="aegis-focus-ring rounded-lg p-1.5 text-slate-500 transition-all duration-150 hover:bg-sky-50 hover:text-sky-700 active:scale-95"
                          title="View document text pages"
                          aria-label={`Preview ${doc.original_filename}`}
                        >
                          <Eye className="h-4 w-4" aria-hidden="true" />
                        </button>
                        <button
                          type="button"
                          onClick={() => openExtractions(doc)}
                          className="aegis-focus-ring rounded-lg p-1.5 text-slate-500 transition-all duration-150 hover:bg-violet-50 hover:text-violet-700 active:scale-95"
                          title="View extracted safety intelligence"
                          aria-label={`View extractions for ${doc.original_filename}`}
                        >
                          <ShieldAlert className="h-4 w-4" aria-hidden="true" />
                        </button>
                        {canUpload ? (
                          <button
                            type="button"
                            disabled={reprocessingId === doc.id}
                            onClick={() => handleReprocess(doc.id)}
                            className="aegis-focus-ring rounded-lg p-1.5 text-slate-500 transition-all duration-150 hover:bg-teal-50 hover:text-teal-700 active:scale-95 disabled:opacity-50"
                            title="Re-run extraction pipeline"
                            aria-label={`Reprocess ${doc.original_filename}`}
                          >
                            <RefreshCw
                              className={`h-4 w-4 ${reprocessingId === doc.id ? "animate-spin text-teal-600" : ""}`}
                              aria-hidden="true"
                            />
                          </button>
                        ) : null}
                        {canDelete ? (
                          <button
                            type="button"
                            onClick={() => setDeleteTarget({ id: doc.id, name: doc.original_filename })}
                            className="aegis-focus-ring rounded-lg p-1.5 text-slate-500 transition hover:bg-rose-50 hover:text-rose-700"
                            title="Delete document"
                            aria-label={`Delete ${doc.original_filename}`}
                          >
                            <Trash2 className="h-4 w-4" />
                          </button>
                        ) : null}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Document Pages Preview Modal */}
      {previewDocId && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Document pages preview"
          className="aegis-modal-backdrop fixed inset-0 z-50 flex items-center justify-center bg-slate-900/45 p-4 backdrop-blur-sm"
        >
          <div className="aegis-modal-panel flex max-h-[90vh] w-full max-w-4xl flex-col rounded-2xl border border-slate-200 bg-white shadow-2xl">
            <div className="flex items-center justify-between gap-3 border-b border-slate-200 px-4 py-3.5 sm:px-6 sm:py-4">
              <div className="min-w-0">
                <h3 className="truncate text-base font-bold text-slate-900">
                  {previewData?.document.original_filename || "Document Viewer"}
                </h3>
                <p className="text-xs text-slate-500">
                  {previewData?.pages.length || 0} extracted page(s) · Grounded safety text
                </p>
              </div>
              <button
                type="button"
                onClick={() => setPreviewDocId(null)}
                aria-label="Close document preview"
                className="aegis-focus-ring shrink-0 rounded-lg p-1.5 text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-900"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="flex flex-1 flex-col overflow-hidden p-4 sm:p-6">
              {previewLoading ? (
                <div className="flex flex-1 items-center justify-center py-16">
                  <Loader2 className="h-8 w-8 animate-spin text-teal-600" />
                </div>
              ) : previewData?.pages && previewData.pages.length > 0 ? (
                <div className="flex flex-1 flex-col gap-4 overflow-hidden">
                  <div className="flex items-center gap-1.5 overflow-x-auto pb-2">
                    {previewData.pages.map((p) => (
                      <button
                        key={p.page_number}
                        type="button"
                        onClick={() => setActivePreviewPage(p.page_number)}
                        className={`shrink-0 rounded-xl px-3 py-1.5 text-xs font-semibold transition ${
                          activePreviewPage === p.page_number
                            ? "bg-teal-600 text-white shadow-sm"
                            : "border border-slate-200 bg-slate-50 text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                        }`}
                      >
                        Page {p.page_number}
                      </button>
                    ))}
                  </div>

                  <div className="flex-1 overflow-y-auto whitespace-pre-wrap rounded-xl border border-slate-200 bg-slate-50/70 p-5 font-mono text-xs leading-relaxed text-slate-700">
                    {previewData.pages.find((p) => p.page_number === activePreviewPage)?.text ||
                      "No content on this page."}
                  </div>
                </div>
              ) : (
                <div className="py-12 text-center text-sm text-slate-600">
                  No extracted text found for this document. Try clicking Re-process.
                </div>
              )}
            </div>

            <div className="flex items-center justify-end border-t border-slate-200 px-6 py-3">
              <button
                type="button"
                onClick={() => setPreviewDocId(null)}
                className="aegis-btn-secondary py-1.5 text-xs"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Safety Extractions Modal */}
      {extractionsDocId && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Extracted safety intelligence"
          className="aegis-modal-backdrop fixed inset-0 z-50 flex items-center justify-center bg-slate-900/45 p-4 backdrop-blur-sm"
        >
          <div className="aegis-modal-panel flex max-h-[90vh] w-full max-w-4xl flex-col rounded-2xl border border-violet-200 bg-white shadow-2xl">
            <div className="flex items-center justify-between gap-3 border-b border-slate-200 px-4 py-3.5 sm:px-6 sm:py-4">
              <div className="min-w-0">
                <h3 className="text-base font-bold text-slate-900">Extracted Safety Intelligence</h3>
                <p className="truncate text-xs font-medium text-violet-700">
                  {extractionsDocName} · {extractionsList.length} categorized safety items
                </p>
              </div>
              <button
                type="button"
                onClick={() => setExtractionsDocId(null)}
                aria-label="Close extracted safety intelligence"
                className="aegis-focus-ring shrink-0 rounded-lg p-1.5 text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-900"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="flex flex-1 flex-col space-y-4 overflow-hidden p-4 sm:p-6">
              <div className="flex flex-wrap items-center gap-1.5">
                {[
                  "all",
                  "ppe_requirements",
                  "safety_rules",
                  "workplace_hazards",
                  "emergency_procedures",
                  "compliance_requirements",
                  "inspection_findings",
                ].map((cat) => (
                  <button
                    key={cat}
                    type="button"
                    onClick={() => setSelectedCategory(cat)}
                    className={`rounded-xl px-3 py-1.5 text-xs font-semibold capitalize transition ${
                      selectedCategory === cat
                        ? "bg-violet-600 text-white shadow-sm"
                        : "border border-slate-200 bg-slate-50 text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                    }`}
                  >
                    {cat.replace(/_/g, " ")}
                  </button>
                ))}
              </div>

              <div className="flex-1 space-y-3 overflow-y-auto pr-1">
                {extractionsLoading ? (
                  <div className="flex items-center justify-center py-16">
                    <Loader2 className="h-8 w-8 animate-spin text-violet-600" />
                  </div>
                ) : extractionsList.length === 0 ? (
                  <div className="py-12 text-center text-sm text-slate-600">
                    No safety items were classified in this document.
                  </div>
                ) : (
                  extractionsList
                    .filter((item) => selectedCategory === "all" || item.category === selectedCategory)
                    .map((item) => (
                      <div
                        key={item.id}
                        className="rounded-xl border border-slate-200 bg-slate-50/60 p-4 transition hover:border-violet-300 hover:bg-white"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="rounded-full bg-violet-100 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wide text-violet-800">
                            {item.category.replace(/_/g, " ")}
                          </span>
                          <span className="font-mono text-xs font-semibold text-teal-700">
                            Page / Row {item.page_number}
                          </span>
                        </div>
                        <p className="mt-2 text-sm font-semibold text-slate-900">{item.content}</p>
                        <div className="mt-2.5 rounded-lg border border-slate-200/80 bg-white p-2.5 text-xs italic text-slate-600">
                          <span className="font-semibold not-italic text-slate-700">Source passage: </span>"
                          {item.source_passage}"
                        </div>
                      </div>
                    ))
                )}
              </div>
            </div>

            <div className="flex items-center justify-end border-t border-slate-200 px-6 py-3">
              <button
                type="button"
                onClick={() => setExtractionsDocId(null)}
                className="aegis-btn-secondary py-1.5 text-xs"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}

      <ConfirmDialog
        open={deleteTarget !== null}
        title="Delete safety document?"
        description={
          <>
            You are about to permanently delete{" "}
            <span className="font-semibold text-slate-900">{deleteTarget?.name}</span>. Extracted safety
            rules and vectorized search chunks from this file will be removed.
          </>
        }
        confirmLabel="Delete document"
        cancelLabel="Keep document"
        tone="danger"
        busy={deleting}
        onConfirm={confirmDelete}
        onCancel={() => {
          if (!deleting) setDeleteTarget(null);
        }}
      />
    </div>
  );
}
