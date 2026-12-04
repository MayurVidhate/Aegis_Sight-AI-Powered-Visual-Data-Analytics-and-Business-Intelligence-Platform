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
} from "lucide-react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { EmptyState, ErrorBanner, LoadingBlock } from "../components/EmptyState";
import type { ExtractedSafetyItem, KnowledgeSearchResponse } from "../types";

export function KnowledgeBasePage() {
  const [query, setQuery] = useState("");
  const searchLimit = 8;
  const [searching, setSearching] = useState(false);
  const [searchResult, setSearchResult] = useState<KnowledgeSearchResponse | null>(null);
  const [searchError, setSearchError] = useState<string | null>(null);

  // Stats
  const [stats, setStats] = useState<{
    total_documents: number;
    processed_documents: number;
    processing_documents: number;
    failed_documents: number;
    chunk_count: number;
    extraction_count: number;
    search_queries: number;
  } | null>(null);

  // Extractions Catalog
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
      fetchStats(); // Update query count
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
      {/* Header */}
      <header className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <p className="text-xs uppercase tracking-[0.25em] text-teal-700">Semantic AI Intelligence</p>
          <h1 className="mt-1 text-3xl font-semibold text-slate-900">Knowledge Base & Retrieval</h1>
          <p className="mt-1 text-sm text-slate-600">
            Ask natural-language questions across all uploaded site policies, OSHA standards, and equipment manuals.
          </p>
        </div>

        <Link
          to="/documents"
          className="inline-flex items-center gap-2 rounded-xl border border-cyan-400/30 bg-cyan-400/10 px-4 py-2 text-xs font-semibold text-cyan-700 transition hover:bg-cyan-400/20"
        >
          <FileText className="h-4 w-4" />
          <span>Manage Documents</span>
        </Link>
      </header>

      {/* KPI Stats Banner */}
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="flex items-center justify-between text-slate-600">
            <span className="text-xs font-medium">Indexed Documents</span>
            <FileCheck2 className="h-4 w-4 text-cyan-700" />
          </div>
          <p className="mt-2 text-2xl font-bold text-slate-900">{stats?.processed_documents ?? 0}</p>
          <p className="mt-1 text-xs text-slate-500">{stats?.total_documents ?? 0} total uploaded</p>
        </div>

        <div className="rounded-2xl border border-purple-500/20 bg-purple-50 p-4 shadow-sm">
          <div className="flex items-center justify-between text-purple-700">
            <span className="text-xs font-medium">Text Chunks</span>
            <Layers className="h-4 w-4 text-purple-700" />
          </div>
          <p className="mt-2 text-2xl font-bold text-purple-700">{stats?.chunk_count ?? 0}</p>
          <p className="mt-1 text-xs text-purple-700/70">Vectorized passages</p>
        </div>

        <div className="rounded-2xl border border-amber-500/20 bg-amber-50 p-4 shadow-sm">
          <div className="flex items-center justify-between text-amber-700">
            <span className="text-xs font-medium">Extracted Rules & Hazards</span>
            <ShieldAlert className="h-4 w-4 text-amber-700" />
          </div>
          <p className="mt-2 text-2xl font-bold text-amber-700">{stats?.extraction_count ?? 0}</p>
          <p className="mt-1 text-xs text-amber-700/70">Ground-truth safety rules</p>
        </div>

        <div className="rounded-2xl border border-emerald-500/20 bg-emerald-50 p-4 shadow-sm">
          <div className="flex items-center justify-between text-emerald-700">
            <span className="text-xs font-medium">Queries Answered</span>
            <BrainCircuit className="h-4 w-4 text-emerald-700" />
          </div>
          <p className="mt-2 text-2xl font-bold text-emerald-700">{stats?.search_queries ?? 0}</p>
          <p className="mt-1 text-xs text-emerald-700/70">Semantic retrievals logged</p>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex items-center gap-2 border-b border-slate-200 pb-2">
        <button
          onClick={() => setActiveTab("search")}
          className={`flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold transition ${
            activeTab === "search"
              ? "bg-cyan-600 text-white shadow-md shadow-cyan-900/30"
              : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
          }`}
        >
          <Search className="h-4 w-4" />
          <span>Semantic Question Answering</span>
        </button>

        <button
          onClick={() => setActiveTab("catalog")}
          className={`flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold transition ${
            activeTab === "catalog"
              ? "bg-cyan-600 text-white shadow-md shadow-cyan-900/30"
              : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
          }`}
        >
          <BookOpen className="h-4 w-4" />
          <span>Safety Rules Catalog ({catalogItems.length})</span>
        </button>
      </div>

      {activeTab === "search" ? (
        <div className="space-y-6">
          {/* Search Box */}
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
            <form onSubmit={handleSearch} className="space-y-4">
              <div className="relative">
                <Search className="absolute left-4 top-4 h-5 w-5 text-slate-600" />
                <input
                  type="text"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Ask any safety question (e.g. 'What PPE is mandatory in Zone A?')"
                  className="w-full rounded-2xl border border-slate-300 bg-white py-3.5 pl-12 pr-32 text-sm text-slate-900 placeholder-slate-500 focus:border-cyan-400 focus:outline-none focus:ring-1 focus:ring-cyan-400"
                />
                <button
                  type="submit"
                  disabled={searching || !query.trim()}
                  className="absolute right-2 top-2 bottom-2 flex items-center gap-2 rounded-xl bg-gradient-to-r from-teal-500 to-cyan-500 px-5 text-xs font-bold text-navy-950 shadow-md shadow-cyan-900/30 transition hover:from-teal-400 hover:to-cyan-400 disabled:opacity-50"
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

              {/* Suggestions */}
              <div>
                <p className="mb-2 text-xs font-medium text-slate-600">Suggested queries:</p>
                <div className="flex flex-wrap gap-2">
                  {suggestedQueries.map((sq) => (
                    <button
                      type="button"
                      key={sq}
                      onClick={() => {
                        setQuery(sq);
                        handleSearch(undefined, sq);
                      }}
                      className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs text-slate-600 transition hover:border-cyan-400/50 hover:bg-slate-100 hover:text-cyan-700"
                    >
                      {sq}
                    </button>
                  ))}
                </div>
              </div>
            </form>
          </div>

          {searchError && <ErrorBanner message={searchError} />}

          {/* Results Display */}
          {searchResult && (
            <div className="space-y-6">
              {/* Synthesized Answer Box */}
              <div className="rounded-2xl border border-cyan-400/30 bg-gradient-to-b from-cyan-50 to-white p-6 shadow-xl backdrop-blur-md">
                <div className="flex items-center gap-2 text-cyan-700">
                  <Sparkles className="h-5 w-5" />
                  <h3 className="text-sm font-bold uppercase tracking-wider">Grounded Intelligence Answer</h3>
                </div>
                <div className="mt-3 text-base leading-relaxed text-slate-700 font-sans selection:bg-cyan-400 selection:text-navy-950">
                  {searchResult.answer}
                </div>
                {searchResult.results.length > 0 &&
                  searchResult.answer !== "No supporting information found in the uploaded documents." && (
                    <div className="mt-3 flex flex-wrap items-center gap-2 text-xs text-cyan-700/90">
                      <span className="font-semibold text-slate-600">Primary Source:</span>
                      <span className="rounded-md border border-cyan-500/20 bg-cyan-50 px-2 py-0.5 font-mono text-cyan-700">
                        {searchResult.results[0].document_name} | Page {searchResult.results[0].page_number}
                      </span>
                    </div>
                  )}
                <div className="mt-4 flex items-center justify-between border-t border-slate-200 pt-3 text-xs text-slate-600">
                  <span>Based on {searchResult.results.length} relevant source passage(s)</span>
                  <span className="font-mono text-cyan-700">Strict Document Grounding | No Hallucination</span>
                </div>
              </div>

              {/* Evidence Cards */}
              <div className="space-y-3">
                <h3 className="text-sm font-semibold uppercase tracking-wider text-slate-600">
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
                        className="flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-4 shadow-sm transition hover:border-cyan-400/40"
                      >
                        <div>
                          <div className="flex items-center justify-between gap-2">
                            <span className="rounded bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-900 truncate max-w-[200px]" title={hit.document_name}>
                              {hit.document_name}
                            </span>
                            <div className="flex items-center gap-2">
                              <span className="text-xs font-mono text-cyan-700">
                                Page {hit.page_number}
                              </span>
                              <span
                                className={`rounded px-1.5 py-0.5 text-[10px] font-bold ${
                                  hit.score > 0.3
                                    ? "bg-emerald-100 text-emerald-700"
                                    : "bg-cyan-100 text-cyan-700"
                                }`}
                              >
                                {Math.round(hit.score * 100)}% match
                              </span>
                            </div>
                          </div>

                          <p className="mt-3 text-xs leading-relaxed text-slate-700 font-mono bg-slate-50 p-3 rounded-lg border border-slate-200">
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
        /* Catalog View */
        <div className="space-y-4">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            {/* Filter Pills */}
            <div className="flex flex-wrap items-center gap-1.5">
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
                  onClick={() => handleCategoryChange(cat)}
                  className={`rounded-lg px-3 py-1 text-xs font-medium capitalize transition ${
                    catalogCategory === cat
                      ? "bg-purple-600 text-slate-900 shadow-md shadow-purple-900/30 font-bold"
                      : "bg-slate-50 text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                  }`}
                >
                  {cat.replace(/_/g, " ")}
                </button>
              ))}
            </div>

            {/* In-catalog search */}
            <div className="relative w-full sm:w-64">
              <Search className="absolute left-3 top-2.5 h-3.5 w-3.5 text-slate-600" />
              <input
                type="text"
                value={catalogSearch}
                onChange={(e) => setCatalogSearch(e.target.value)}
                placeholder="Search catalog rules..."
                className="w-full rounded-xl border border-slate-200 bg-white py-1.5 pl-8 pr-3 text-xs text-slate-900 placeholder-slate-500 focus:border-cyan-400 focus:outline-none"
              />
            </div>
          </div>

          {catalogLoading ? (
            <LoadingBlock label="Filtering safety catalog..." />
          ) : filteredCatalogItems.length === 0 ? (
            <EmptyState title="No items found in this category">
              Upload more documents to extract safety guidelines and workplace hazards automatically.
            </EmptyState>
          ) : (
            <div className="grid gap-3 sm:grid-cols-2">
              {filteredCatalogItems.map((item) => (
                <div
                  key={item.id}
                  className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm transition hover:border-purple-400/40"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="rounded-full bg-purple-100 px-2.5 py-0.5 text-[11px] font-semibold text-purple-700 uppercase tracking-wide">
                      {item.category.replace(/_/g, " ")}
                    </span>
                    <span className="text-xs font-mono text-cyan-700 truncate max-w-[150px]" title={item.document_name}>
                      {item.document_name} | p.{item.page_number}
                    </span>
                  </div>

                  <p className="mt-2 text-sm font-medium text-slate-900">{item.content}</p>

                  <div className="mt-2 rounded-lg border border-slate-200 bg-slate-50 p-2.5 text-xs text-slate-600 italic">
                    <span className="font-semibold text-slate-500 not-italic">Source passage: </span>
                    "{item.source_passage}"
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
