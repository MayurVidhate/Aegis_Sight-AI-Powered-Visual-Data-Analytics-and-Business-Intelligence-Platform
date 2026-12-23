import { useEffect, useState, type FormEvent } from "react";
import {
  BookOpen,
  BrainCircuit,
  FileCheck2,
  FileText,
  Layers,
  Loader2,
  Search,
  ShieldAlert,
  Sparkles,
  X,
} from "lucide-react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { EmptyState, ErrorBanner } from "../components/EmptyState";
import { PageHeader } from "../components/PageHeader";
import { Skeleton } from "../components/Skeleton";
import { StatCard } from "../components/StatCard";
import type { ExtractedSafetyItem, KnowledgeSearchResponse } from "../types";

export function KnowledgeBasePage() {
  const [query, setQuery] = useState("");
  const searchLimit = 8;
  const [searching, setSearching] = useState(false);
  const [searchResult, setSearchResult] = useState<KnowledgeSearchResponse | null>(null);
  const [searchError, setSearchError] = useState<string | null>(null);

  const [stats, setStats] = useState<{
    total_documents: number;
    processed_documents: number;
    processing_documents: number;
    failed_documents: number;
    chunk_count: number;
    extraction_count: number;
    search_queries: number;
  } | null>(null);

  const [activeTab, setActiveTab] = useState<"search" | "catalog">("search");
  const [catalogItems, setCatalogItems] = useState<ExtractedSafetyItem[]>([]);
  const [catalogCategory, setCatalogCategory] = useState<string>("all");
  const [catalogSearch, setCatalogSearch] = useState("");
  const [catalogLoading, setCatalogLoading] = useState(false);

  const fetchStats = async () => {
    try {
      const data = await api.knowledge.stats();
      setStats(data);
    } catch {
      // Ignore initial stats load error if unauthenticated
    }
  };

  const fetchCatalog = async (cat?: string) => {
    setCatalogLoading(true);
    try {
      const categoryParam = cat && cat !== "all" ? cat : undefined;
      const data = await api.knowledge.extractions(categoryParam);
      setCatalogItems(data);
    } catch (err: unknown) {
      console.error(err);
    } finally {
      setCatalogLoading(false);
    }
  };

  useEffect(() => {
    fetchStats();
    fetchCatalog();
  }, []);

  const handleSearch = async (e?: FormEvent, customQuery?: string) => {
    if (e) e.preventDefault();
    const targetQuery = customQuery !== undefined ? customQuery : query;
    if (!targetQuery.trim()) return;

    setSearching(true);
    setSearchError(null);
    try {
      const res = await api.knowledge.search(targetQuery, searchLimit);
      setSearchResult(res);
      fetchStats();
    } catch (err: unknown) {
      if (err instanceof Error) {
        setSearchError(err.message);
      } else {
        setSearchError("Semantic search query failed.");
      }
    } finally {
      setSearching(false);
    }
  };

  const handleCategoryChange = (cat: string) => {
    setCatalogCategory(cat);
    fetchCatalog(cat);
  };

  const suggestedQueries = [
    "What PPE is mandatory in Zone A?",
    "Fall protection requirements on scaffolds",
    "Emergency protocol for chemical spill",
    "Forklift speed limits and pedestrian right-of-way",
    "Hard hat color codes and replacement schedule",
  ];

  const filteredCatalogItems = catalogItems.filter((item) => {
    if (!catalogSearch) return true;
    const term = catalogSearch.toLowerCase();
    return (
      item.content.toLowerCase().includes(term) ||
      item.document_name.toLowerCase().includes(term) ||
      item.category.toLowerCase().includes(term) ||
      item.source_passage.toLowerCase().includes(term)
    );
  });

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Semantic AI Intelligence"
        title="Knowledge Base & Retrieval"
        description="Ask natural-language questions across all uploaded site policies, OSHA standards, and equipment manuals."
        actions={
          <Link to="/documents" className="aegis-btn-secondary">
            <FileText className="h-4 w-4 text-teal-600" />
            <span>Manage Documents</span>
          </Link>
        }
      />

      {/* KPI Stats Banner */}
      <div className="grid grid-cols-1 gap-4 min-[420px]:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Indexed Documents"
          value={stats?.processed_documents ?? 0}
          tag="Ready"
          hint={`${stats?.total_documents ?? 0} total uploaded`}
          icon={FileCheck2}
          tone="blue"
        />
        <StatCard
          label="Text Chunks"
          value={stats?.chunk_count ?? 0}
          tag="Vectors"
          hint="Vectorized passages"
          icon={Layers}
          tone="lavender"
        />
        <StatCard
          label="Extracted Rules & Hazards"
          value={stats?.extraction_count ?? 0}
          tag="Verified"
          hint="Ground-truth safety rules"
          icon={ShieldAlert}
          tone="peach"
        />
        <StatCard
          label="Queries Answered"
          value={stats?.search_queries ?? 0}
          tag="Logged"
          hint="Semantic retrievals logged"
          icon={BrainCircuit}
          tone="green"
        />
      </div>

      {/* Tabs */}
      <div className="flex w-full flex-col gap-1.5 rounded-2xl border border-slate-200 bg-white p-1.5 shadow-sm sm:inline-flex sm:w-auto sm:flex-row sm:flex-wrap sm:items-center" role="tablist" aria-label="Knowledge base modes">
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "search"}
          onClick={() => setActiveTab("search")}
          className={`aegis-focus-ring flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold transition-all duration-150 active:scale-[0.98] ${
            activeTab === "search"
              ? "bg-teal-600 text-white shadow-sm"
              : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
          }`}
        >
          <Search className="h-4 w-4" aria-hidden="true" />
          <span>Semantic Question Answering</span>
        </button>

        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "catalog"}
          onClick={() => setActiveTab("catalog")}
          className={`aegis-focus-ring flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold transition-all duration-150 active:scale-[0.98] ${
            activeTab === "catalog"
              ? "bg-teal-600 text-white shadow-sm"
              : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
          }`}
        >
          <BookOpen className="h-4 w-4" aria-hidden="true" />
          <span>Safety Rules Catalog ({catalogItems.length})</span>
        </button>
      </div>

      {activeTab === "search" ? (
        <div className="aegis-page-enter space-y-6">
          <div className="aegis-card p-4 sm:p-6">
            <form onSubmit={handleSearch} className="space-y-4">
              <div className="relative flex flex-col gap-2 sm:block">
                <Search className="pointer-events-none absolute left-4 top-3.5 h-5 w-5 text-slate-400" />
                <input
                  type="text"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Ask any safety question (e.g. 'What PPE is mandatory in Zone A?')"
                  aria-label="Ask a safety question"
                  className="aegis-input py-3.5 pl-12 sm:pr-36"
                />
                <button
                  type="submit"
                  disabled={searching || !query.trim()}
                  className="aegis-btn-primary py-2.5 sm:absolute sm:bottom-1.5 sm:right-1.5 sm:top-1.5 sm:py-0"
                >
                  {searching ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" />
                      <span>Searching...</span>
                    </>
                  ) : (
                    <>
                      <Sparkles className="h-4 w-4" />
                      <span>Retrieve</span>
                    </>
                  )}
                </button>
              </div>

              <div>
                <p className="mb-2 text-xs font-semibold text-slate-500">Suggested queries:</p>
                <div className="flex flex-wrap gap-2">
                  {suggestedQueries.map((sq) => (
                    <button
                      type="button"
                      key={sq}
                      onClick={() => {
                        setQuery(sq);
                        handleSearch(undefined, sq);
                      }}
                      className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-600 transition hover:border-teal-300 hover:bg-teal-50/60 hover:text-teal-800"
                    >
                      {sq}
                    </button>
                  ))}
                </div>
              </div>
            </form>
          </div>

          {searchError && <ErrorBanner message={searchError} />}

          {searchResult && (
            <div className="space-y-6">
              <div className="rounded-2xl border border-teal-200 bg-gradient-to-br from-teal-50/70 via-white to-sky-50/60 p-6 shadow-card">
                <div className="flex items-center gap-2 text-teal-700">
                  <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-teal-100 text-teal-700">
                    <Sparkles className="h-4 w-4" />
                  </span>
                  <h3 className="text-xs font-bold uppercase tracking-wider">
                    Grounded Intelligence Answer
                  </h3>
                </div>
                <div className="mt-3 text-base leading-relaxed text-slate-800">
                  {searchResult.answer}
                </div>
                {searchResult.results.length > 0 &&
                  searchResult.answer !== "No supporting information found in the uploaded documents." && (
                    <div className="mt-3 flex flex-wrap items-center gap-2 text-xs">
                      <span className="font-semibold text-slate-600">Primary Source:</span>
                      <span className="rounded-lg border border-teal-200 bg-teal-50 px-2.5 py-0.5 font-mono font-medium text-teal-800">
                        {searchResult.results[0].document_name} · Page {searchResult.results[0].page_number}
                      </span>
                    </div>
                  )}
                <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-200/80 pt-3 text-xs text-slate-500">
                  <span>Based on {searchResult.results.length} relevant source passage(s)</span>
                  <span className="font-mono font-medium text-teal-700">
                    Strict Document Grounding · No Hallucination
                  </span>
                </div>
              </div>

              <div className="space-y-3">
                <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500">
                  Source Citations & Relevant Passages ({searchResult.results.length})
                </h3>

                {searchResult.results.length === 0 ? (
                  <EmptyState title="No matching passages found">
                    Upload more site documents or try broadening your search terms.
                  </EmptyState>
                ) : (
                  <div className="grid gap-3 sm:grid-cols-2">
                    {searchResult.results.map((hit, index) => (
                      <div
                        key={index}
                        className="aegis-card-hover flex flex-col justify-between p-4"
                      >
                        <div>
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span
                              className="min-w-0 max-w-full truncate rounded-lg bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-800 sm:max-w-[200px]"
                              title={hit.document_name}
                            >
                              {hit.document_name}
                            </span>
                            <div className="flex items-center gap-2">
                              <span className="font-mono text-xs font-semibold text-teal-700">
                                Page {hit.page_number}
                              </span>
                              <span
                                className={`rounded-md px-2 py-0.5 text-[10px] font-bold ${
                                  hit.score > 0.3
                                    ? "bg-emerald-100 text-emerald-800"
                                    : "bg-sky-100 text-sky-800"
                                }`}
                              >
                                {Math.round(hit.score * 100)}% match
                              </span>
                            </div>
                          </div>

                          <p className="mt-3 rounded-xl border border-slate-200/80 bg-slate-50/80 p-3 font-mono text-xs leading-relaxed text-slate-700">
                            "{hit.passage}"
                          </p>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      ) : (
        <div className="aegis-page-enter space-y-4">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Filter safety rules by category">
              {[
                "all",
                "ppe_requirements",
                "safety_rules",
                "workplace_hazards",
                "emergency_procedures",
                "compliance_requirements",
                "equipment_safety",
              ].map((cat) => (
                <button
                  key={cat}
                  type="button"
                  aria-pressed={catalogCategory === cat}
                  onClick={() => handleCategoryChange(cat)}
                  className={`aegis-focus-ring rounded-xl px-3 py-1.5 text-xs font-semibold capitalize transition-all duration-150 active:scale-[0.98] ${
                    catalogCategory === cat
                      ? "bg-violet-600 text-white shadow-sm"
                      : "border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 hover:text-slate-900"
                  }`}
                >
                  {cat.replace(/_/g, " ")}
                </button>
              ))}
            </div>

            <div className="relative w-full sm:w-64">
              <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
              <input
                type="text"
                value={catalogSearch}
                onChange={(e) => setCatalogSearch(e.target.value)}
                placeholder="Search catalog rules..."
                aria-label="Search catalog rules"
                className="aegis-input py-1.5 pl-8 pr-8 text-xs"
              />
              {catalogSearch ? (
                <button
                  type="button"
                  onClick={() => setCatalogSearch("")}
                  aria-label="Clear catalog search"
                  className="aegis-focus-ring absolute right-1.5 top-1 rounded-md p-1 text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-700"
                >
                  <X className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              ) : null}
            </div>
          </div>

          {catalogLoading ? (
            <div role="status" aria-live="polite" aria-label="Filtering safety catalog" className="grid gap-3 sm:grid-cols-2">
              {Array.from({ length: 4 }).map((_, idx) => (
                <div key={idx} className="aegis-card space-y-3 p-4">
                  <div className="flex items-center justify-between">
                    <Skeleton className="h-5 w-28 rounded-full" />
                    <Skeleton className="h-4 w-24" />
                  </div>
                  <Skeleton className="h-4 w-3/4" />
                  <Skeleton className="h-14 w-full" />
                </div>
              ))}
            </div>
          ) : filteredCatalogItems.length === 0 ? (
            <EmptyState
              title="No items found in this category"
              action={
                catalogSearch || catalogCategory !== "all" ? (
                  <button
                    type="button"
                    onClick={() => {
                      setCatalogSearch("");
                      if (catalogCategory !== "all") {
                        handleCategoryChange("all");
                      }
                    }}
                    className="aegis-btn-secondary py-2 text-xs"
                  >
                    <X className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Reset catalog filters</span>
                  </button>
                ) : undefined
              }
            >
              Upload more documents to extract safety guidelines and workplace hazards automatically.
            </EmptyState>
          ) : (
            <div className="grid gap-3 sm:grid-cols-2">
              {filteredCatalogItems.map((item) => (
                <div key={item.id} className="aegis-card-hover p-4">
                  <div className="flex items-center justify-between gap-2">
                    <span className="rounded-full bg-violet-100 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wide text-violet-800">
                      {item.category.replace(/_/g, " ")}
                    </span>
                    <span
                      className="max-w-[160px] truncate font-mono text-xs font-semibold text-teal-700"
                      title={item.document_name}
                    >
                      {item.document_name} · p.{item.page_number}
                    </span>
                  </div>

                  <p className="mt-2.5 text-sm font-semibold text-slate-900">{item.content}</p>

                  <div className="mt-2.5 rounded-xl border border-slate-200/80 bg-slate-50/80 p-3 text-xs italic text-slate-600">
                    <span className="font-semibold not-italic text-slate-700">Source passage: </span>"
                    {item.source_passage}"
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
