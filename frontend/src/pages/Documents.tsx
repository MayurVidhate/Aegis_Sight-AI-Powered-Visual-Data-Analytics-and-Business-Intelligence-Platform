import { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Eye,
  Loader2,
  RefreshCw,
  Search,
  ShieldAlert,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import { api } from "../api";
import { EmptyState, ErrorBanner, LoadingBlock } from "../components/EmptyState";
import type { DocumentPreview, ExtractedSafetyItem, SafetyDocument } from "../types";

export function DocumentsPage() {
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
    fetchDocuments();
    // Poll every 5s if any document is currently in "uploaded" or "processing" status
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
        alert(
          `${duplicateCount} document(s) were recognized as identical duplicates and re-indexed without re-upload.`
        );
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

  const handleDelete = async (docId: string, name: string) => {
    if (!confirm(`Are you sure you want to delete "${name}"? Extracted safety data will be unindexed.`)) {
      return;
    }
    try {
      await api.documents.delete(docId);
      setDocuments((prev) => prev.filter((d) => d.id !== docId));
    } catch (err: unknown) {
      alert(err instanceof Error ? err.message : "Failed to delete document.");
    }
  };

  const handleReprocess = async (docId: string) => {
    try {
      await api.documents.reprocess(docId);
      await fetchDocuments();
    } catch (err: unknown) {
      alert(err instanceof Error ? err.message : "Failed to trigger reprocessing.");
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
      alert(err instanceof Error ? err.message : "Failed to fetch document pages.");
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
      alert(err instanceof Error ? err.message : "Failed to fetch safety extractions.");
      setExtractionsDocId(null);
    } finally {
      setExtractionsLoading(false);
    }
  };

  // Filtered documents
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
        return <span className="rounded bg-rose-500/20 px-2 py-0.5 text-[11px] font-semibold text-rose-700">PDF</span>;
      case ".docx":
        return <span className="rounded bg-blue-500/20 px-2 py-0.5 text-[11px] font-semibold text-blue-300">DOCX</span>;
      case ".csv":
        return <span className="rounded bg-emerald-500/20 px-2 py-0.5 text-[11px] font-semibold text-emerald-700">CSV</span>;
      default:
        return <span className="rounded bg-amber-500/20 px-2 py-0.5 text-[11px] font-semibold text-amber-700">TXT</span>;
    }
  };

  const getStatusBadge = (status: string, needsOcr: boolean) => {
    if (status === "processed") {
      return (
        <div className="flex items-center gap-1.5">
          <span className="flex items-center gap-1 rounded-full bg-emerald-500/10 px-2.5 py-1 text-xs font-medium text-emerald-400 border border-emerald-500/30">
            <CheckCircle2 className="h-3.5 w-3.5" /> Processed
          </span>
          {needsOcr && (
            <span className="rounded-full bg-amber-500/10 px-2 py-0.5 text-[10px] font-medium text-amber-700 border border-amber-500/30" title="Scanned or image-based document">
              Needs OCR
            </span>
          )}
        </div>
      );
    }
    if (status === "processing" || status === "uploaded") {
      return (
        <span className="flex items-center gap-1.5 rounded-full bg-cyan-500/10 px-2.5 py-1 text-xs font-medium text-cyan-700 border border-cyan-500/30">
          <Loader2 className="h-3.5 w-3.5 animate-spin" /> Processing
        </span>
      );
    }
    return (
      <span className="flex items-center gap-1 rounded-full bg-rose-500/10 px-2.5 py-1 text-xs font-medium text-rose-400 border border-rose-500/30">
        <AlertTriangle className="h-3.5 w-3.5" /> Failed
      </span>
    );
  };

  const totalProcessed = documents.filter((d) => d.status === "processed").length;
  const totalProcessing = documents.filter((d) => d.status === "uploaded" || d.status === "processing").length;
  const totalPages = documents.reduce((acc, d) => acc + (d.page_count || 0), 0);

  if (loading) return <LoadingBlock label="Loading document library..." />;

  return (
    <div className="space-y-6">
      {/* Header */}
      <header className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <p className="text-xs uppercase tracking-[0.25em] text-teal-700">Knowledge & Safety Documents</p>
          <h1 className="mt-1 text-3xl font-semibold text-slate-900">Document Library</h1>
          <p className="mt-1 text-sm text-slate-600">
            Upload site protocols, OSHA manuals, and safety checklists for automated intelligence extraction.
          </p>
        </div>

        {/* Upload Trigger Button */}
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
            onClick={() => fileInputRef.current?.click()}
            disabled={uploading}
            className="flex items-center gap-2 rounded-xl bg-gradient-to-r from-teal-500 to-cyan-500 px-4 py-2.5 text-sm font-semibold text-navy-950 shadow-lg shadow-cyan-900/40 transition hover:from-teal-400 hover:to-cyan-400 disabled:opacity-50"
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
      </header>

      {error && <ErrorBanner message={error} />}

      {/* Summary Stat Grid */}
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
          <p className="text-xs font-medium text-slate-600">Total Documents</p>
          <p className="mt-1 text-2xl font-bold text-slate-900">{documents.length}</p>
          <p className="mt-1 text-xs text-slate-500">{totalPages} pages extracted</p>
        </div>
        <div className="rounded-2xl border border-emerald-500/20 bg-emerald-500/5 p-4 shadow-sm">
          <p className="text-xs font-medium text-emerald-700">Indexed & Ready</p>
          <p className="mt-1 text-2xl font-bold text-emerald-400">{totalProcessed}</p>
          <p className="mt-1 text-xs text-emerald-400/70">Full text search active</p>
        </div>
        <div className="rounded-2xl border border-cyan-500/20 bg-cyan-500/5 p-4 shadow-sm">
          <p className="text-xs font-medium text-cyan-700">In Pipeline</p>
          <p className="mt-1 text-2xl font-bold text-cyan-400">{totalProcessing}</p>
          <p className="mt-1 text-xs text-cyan-400/70">Text extraction active</p>
        </div>
        <div className="rounded-2xl border border-purple-500/20 bg-purple-500/5 p-4 shadow-sm">
          <p className="text-xs font-medium text-purple-700">Supported Formats</p>
          <p className="mt-1 text-sm font-semibold text-slate-900">PDF, DOCX, TXT, CSV</p>
          <p className="mt-1 text-xs text-purple-400/70">Up to 25MB each</p>
        </div>
      </div>

      {/* Drag & Drop Area */}
      <div
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => {
          e.preventDefault();
          handleFileUpload(e.dataTransfer.files);
        }}
        onClick={() => fileInputRef.current?.click()}
        className="group flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed border-slate-300 bg-white/40 p-8 text-center transition hover:border-cyan-400/50 hover:bg-white/70"
      >
        <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-slate-50 text-cyan-400 transition group-hover:scale-110 group-hover:bg-cyan-400/10">
          <Upload className="h-6 w-6" />
        </div>
        <h3 className="mt-3 text-sm font-semibold text-slate-900">
          Drop safety manuals, SOPs, or inspection checklists here
        </h3>
        <p className="mt-1 text-xs text-slate-600">
          Supports PDF, DOCX, TXT, and CSV up to 25MB • Automated chunking and deduplication
        </p>
      </div>

      {/* Filter and Search Bar */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="relative flex-1 max-w-sm">
          <Search className="absolute left-3.5 top-2.5 h-4 w-4 text-slate-600" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Filter documents by name..."
            className="w-full rounded-xl border border-slate-200 bg-white py-2 pl-9 pr-3 text-xs text-slate-900 placeholder-slate-500 focus:border-cyan-400 focus:outline-none"
          />
        </div>

        <div className="flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white/80 p-1">
          {["all", "processed", "pending", "failed"].map((f) => (
            <button
              key={f}
              onClick={() => setStatusFilter(f)}
              className={`rounded-lg px-3 py-1 text-xs font-medium capitalize transition ${
                statusFilter === f
                  ? "bg-cyan-400/20 text-cyan-700"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              {f}
            </button>
          ))}
        </div>
      </div>

      {/* Documents Table */}
      {filteredDocuments.length === 0 ? (
        <EmptyState title="No documents found">
          Upload safety manuals, policies, or site rules to start querying them with semantic AI.
        </EmptyState>
      ) : (
        <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white/60 shadow-sm">
          <table className="w-full text-left text-sm text-slate-600">
            <thead className="border-b border-slate-200 bg-slate-50 text-[11px] uppercase tracking-wider text-slate-600">
              <tr>
                <th className="px-4 py-3.5">Document Name</th>
                <th className="px-4 py-3.5">Status</th>
                <th className="px-4 py-3.5">Pages / Rows</th>
                <th className="px-4 py-3.5">Size</th>
                <th className="px-4 py-3.5">Uploaded</th>
                <th className="px-4 py-3.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/5">
              {filteredDocuments.map((doc) => (
                <tr key={doc.id} className="transition hover:bg-white/[0.02]">
                  <td className="px-4 py-3.5">
                    <div className="flex items-center gap-2.5">
                      {getExtBadge(doc.file_ext)}
                      <span className="font-medium text-slate-900 max-w-xs truncate" title={doc.original_filename}>
                        {doc.original_filename}
                      </span>
                    </div>
                  </td>
                  <td className="px-4 py-3.5">
                    {getStatusBadge(doc.status, doc.needs_ocr)}
                    {doc.error_message && (
                      <p className="mt-1 text-[11px] text-rose-400 max-w-xs truncate" title={doc.error_message}>
                        {doc.error_message}
                      </p>
                    )}
                  </td>
                  <td className="px-4 py-3.5 text-xs text-slate-600">
                    {doc.page_count > 0 ? (
                      <span>
                        <strong className="text-slate-900">{doc.page_count}</strong> {doc.file_ext === ".csv" ? "rows" : "pages"} (
                        {(doc.char_count || 0).toLocaleString()} chars)
                      </span>
                    ) : (
                      "—"
                    )}
                  </td>
                  <td className="px-4 py-3.5 text-xs text-slate-600">{formatBytes(doc.size_bytes)}</td>
                  <td className="px-4 py-3.5 text-xs text-slate-600">
                    {new Date(doc.created_at).toLocaleDateString()} {new Date(doc.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                  </td>
                  <td className="px-4 py-3.5 text-right">
                    <div className="flex items-center justify-end gap-1.5">
                      <button
                        onClick={() => openPreview(doc)}
                        className="rounded-lg p-1.5 text-slate-600 hover:bg-slate-100 hover:text-cyan-700"
                        title="View document text pages"
                      >
                        <Eye className="h-4 w-4" />
                      </button>
                      <button
                        onClick={() => openExtractions(doc)}
                        className="rounded-lg p-1.5 text-slate-600 hover:bg-slate-100 hover:text-purple-700"
                        title="View extracted safety intelligence"
                      >
                        <ShieldAlert className="h-4 w-4" />
                      </button>
                      <button
                        onClick={() => handleReprocess(doc.id)}
                        className="rounded-lg p-1.5 text-slate-600 hover:bg-slate-100 hover:text-teal-700"
                        title="Re-run extraction pipeline"
                      >
                        <RefreshCw className="h-4 w-4" />
                      </button>
                      <button
                        onClick={() => handleDelete(doc.id, doc.original_filename)}
                        className="rounded-lg p-1.5 text-slate-600 hover:bg-rose-500/20 hover:text-rose-400"
                        title="Delete document"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Document Pages Preview Modal */}
      {previewDocId && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm">
          <div className="flex max-h-[90vh] w-full max-w-4xl flex-col rounded-2xl border border-slate-200 bg-white shadow-2xl">
            {/* Modal Header */}
            <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4">
              <div>
                <h3 className="text-base font-semibold text-slate-900">
                  {previewData?.document.original_filename || "Document Viewer"}
                </h3>
                <p className="text-xs text-slate-600">
                  {previewData?.pages.length || 0} extracted page(s) • Grounded safety text
                </p>
              </div>
              <button
                onClick={() => setPreviewDocId(null)}
                className="rounded-lg p-1 text-slate-600 hover:bg-slate-100 hover:text-slate-900"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            {/* Modal Body */}
            <div className="flex flex-1 flex-col overflow-hidden p-6">
              {previewLoading ? (
                <div className="flex flex-1 items-center justify-center py-16">
                  <Loader2 className="h-8 w-8 animate-spin text-cyan-400" />
                </div>
              ) : previewData?.pages && previewData.pages.length > 0 ? (
                <div className="flex flex-1 flex-col gap-4 overflow-hidden">
                  {/* Page selector pills */}
                  <div className="flex items-center gap-1.5 overflow-x-auto pb-2">
                    {previewData.pages.map((p) => (
                      <button
                        key={p.page_number}
                        onClick={() => setActivePreviewPage(p.page_number)}
                        className={`rounded-lg px-3 py-1 text-xs font-medium transition ${
                          activePreviewPage === p.page_number
                            ? "bg-cyan-500 text-navy-950 font-bold shadow-md shadow-cyan-900/30"
                            : "bg-slate-50 text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                        }`}
                      >
                        Page {p.page_number}
                      </button>
                    ))}
                  </div>

                  {/* Page content box */}
                  <div className="flex-1 overflow-y-auto rounded-xl border border-slate-200 bg-white/80 p-5 font-mono text-xs leading-relaxed text-slate-600 whitespace-pre-wrap selection:bg-cyan-400 selection:text-slate-900">
                    {previewData.pages.find((p) => p.page_number === activePreviewPage)?.text ||
                      "No content on this page."}
                  </div>
                </div>
              ) : (
                <div className="py-12 text-center text-slate-600 text-sm">
                  No extracted text found for this document. Try clicking Re-process.
                </div>
              )}
            </div>

            {/* Modal Footer */}
            <div className="flex items-center justify-end border-t border-slate-200 px-6 py-3">
              <button
                onClick={() => setPreviewDocId(null)}
                className="rounded-xl border border-slate-200 bg-slate-50 px-4 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-100 hover:text-slate-900"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Safety Extractions Modal */}
      {extractionsDocId && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm">
          <div className="flex max-h-[90vh] w-full max-w-4xl flex-col rounded-2xl border border-purple-500/20 bg-white shadow-2xl">
            {/* Modal Header */}
            <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4">
              <div>
                <h3 className="text-base font-semibold text-slate-900">Extracted Safety Intelligence</h3>
                <p className="text-xs text-purple-400">
                  {extractionsDocName} • {extractionsList.length} categorized safety items
                </p>
              </div>
              <button
                onClick={() => setExtractionsDocId(null)}
                className="rounded-lg p-1 text-slate-600 hover:bg-slate-100 hover:text-slate-900"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            {/* Modal Body */}
            <div className="flex flex-1 flex-col overflow-hidden p-6 space-y-4">
              {/* Category filter */}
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
                    onClick={() => setSelectedCategory(cat)}
                    className={`rounded-lg px-2.5 py-1 text-xs font-medium capitalize transition ${
                      selectedCategory === cat
                        ? "bg-purple-600 text-slate-900 shadow-md shadow-purple-900/30"
                        : "bg-slate-50 text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                    }`}
                  >
                    {cat.replace(/_/g, " ")}
                  </button>
                ))}
              </div>

              {/* Items List */}
              <div className="flex-1 overflow-y-auto space-y-3 pr-1">
                {extractionsLoading ? (
                  <div className="flex items-center justify-center py-16">
                    <Loader2 className="h-8 w-8 animate-spin text-purple-400" />
                  </div>
                ) : extractionsList.length === 0 ? (
                  <div className="py-12 text-center text-slate-600 text-sm">
                    No safety items were classified in this document.
                  </div>
                ) : (
                  extractionsList
                    .filter((item) => selectedCategory === "all" || item.category === selectedCategory)
                    .map((item) => (
                      <div
                        key={item.id}
                        className="rounded-xl border border-slate-200 bg-white/60 p-4 transition hover:border-purple-400/40"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="rounded-full bg-purple-500/20 px-2.5 py-0.5 text-[11px] font-semibold text-purple-700 uppercase tracking-wide">
                            {item.category.replace(/_/g, " ")}
                          </span>
                          <span className="text-xs font-mono text-cyan-700">
                            Page / Row {item.page_number}
                          </span>
                        </div>
                        <p className="mt-2 text-sm font-medium text-slate-900">{item.content}</p>
                        <div className="mt-2.5 rounded-lg border border-slate-200 bg-white/[0.02] p-2.5 text-xs text-slate-600 italic">
                          <span className="font-semibold text-slate-500 not-italic">Source passage: </span>
                          "{item.source_passage}"
                        </div>
                      </div>
                    ))
                )}
              </div>
            </div>

            {/* Modal Footer */}
            <div className="flex items-center justify-end border-t border-slate-200 px-6 py-3">
              <button
                onClick={() => setExtractionsDocId(null)}
                className="rounded-xl border border-slate-200 bg-slate-50 px-4 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-100 hover:text-slate-900"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
