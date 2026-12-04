import type {
  AgentChatResponse,
  AgentConversation,
  AgentMessage,
  AppSettings,
  AuthToken,
  DashboardStats,
  DocumentPreview,
  EvaluationSummary,
  ExtractedSafetyItem,
  JobDetail,
  JobSummary,
  KnowledgeSearchResponse,
  SafetyDocument,
  SafetyIncident,
  SafetyRule,
  User,
  Violation,
} from "./types";

const API = import.meta.env.VITE_API_URL ?? "";

function getAuthHeader(): Record<string, string> {
  const token = localStorage.getItem("aegis_token");
  if (token) {
    return { Authorization: `Bearer ${token}` };
  }
  return {};
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const authHeaders = getAuthHeader();
  const mergedHeaders = {
    ...authHeaders,
    ...(init?.headers || {}),
  };

  const response = await fetch(`${API}${path}`, {
    ...init,
    headers: mergedHeaders,
  });


  if (!response.ok) {
    const responseText = await response.text();
    let detail = responseText || response.statusText;

    try {
      const body = JSON.parse(responseText);
      if (body.detail !== undefined) {
        detail =
          typeof body.detail === "string"
            ? body.detail
            : JSON.stringify(body.detail);
      }
    } catch {
      // Keep the original response text if it is not valid JSON.
    }

    throw new Error(detail || "Request failed");
  }

  return response.json() as Promise<T>;
}

export function mediaSrc(url: string | null | undefined): string {
  if (!url) return "";
  if (url.startsWith("http")) return url;
  return `${API}${url}`;
}

export const api = {
  // System Health
  health: () => request<{ status: string }>("/api/health"),

  // Authentication
  auth: {
    register: (email: string, password: string, full_name?: string) =>
      request<AuthToken & { user: User }>("/api/auth/register", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password, full_name: full_name || "" }),
      }),
    login: (email: string, password: string) =>
      request<AuthToken & { user: User }>("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      }),
    me: () => request<User>("/api/auth/me"),
    updateProfile: (payload: { full_name?: string; current_password?: string; new_password?: string }) =>
      request<User>("/api/auth/profile", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }),
    forgotPassword: (email: string) =>
      request<{ message: string; reset_url?: string }>("/api/auth/forgot-password", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email }),
      }),
    resetPassword: (token: string, new_password: string) =>
      request<{ status: string; message: string }>("/api/auth/reset-password", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token, new_password }),
      }),
  },

  // Document Library
  documents: {
    upload: async (files: File[]) => {
      const body = new FormData();
      for (const file of files) {
        body.append("files", file);
      }
      return request<SafetyDocument[]>("/api/documents/upload", {
        method: "POST",
        body,
      });
    },
    list: (status?: string) => {
      const suffix = status ? `?status=${encodeURIComponent(status)}` : "";
      return request<SafetyDocument[]>(`/api/documents${suffix}`);
    },
    get: (id: string) => request<SafetyDocument>(`/api/documents/${id}`),
    preview: (id: string) => request<DocumentPreview>(`/api/documents/${id}/preview`),
    extractions: (id: string, category?: string) => {
      const suffix = category ? `?category=${encodeURIComponent(category)}` : "";
      return request<ExtractedSafetyItem[]>(`/api/documents/${id}/extractions${suffix}`);
    },
    delete: (id: string) =>
      request<{ status: string; id: string }>(`/api/documents/${id}`, {
        method: "DELETE",
      }),
    reprocess: (id: string) =>
      request<SafetyDocument>(`/api/documents/${id}/reprocess`, {
        method: "POST",
      }),
  },

  // Knowledge Base & Semantic Search
  knowledge: {
    search: (query: string, limit: number = 8) =>
      request<KnowledgeSearchResponse>("/api/knowledge/search", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query, limit }),
      }),
    extractions: (category?: string) => {
      const suffix = category ? `?category=${encodeURIComponent(category)}` : "";
      return request<ExtractedSafetyItem[]>(`/api/knowledge/extractions${suffix}`);
    },
    stats: () =>
      request<{
        total_documents: number;
        processed_documents: number;
        processing_documents: number;
        failed_documents: number;
        chunk_count: number;
        extraction_count: number;
        search_queries: number;
      }>("/api/knowledge/stats"),
  },

  // Milestone 1 Analytics & YOLO Operations
  dashboard: () => request<DashboardStats>("/api/dashboard"),
  settings: () => request<AppSettings>("/api/settings"),
  updateSettings: (payload: Partial<AppSettings>) =>
    request<AppSettings>("/api/settings", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  rules: () => request<SafetyRule[]>("/api/rules"),
  patchRule: (id: number, payload: Partial<SafetyRule>) =>
    request<SafetyRule>(`/api/rules/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  jobs: (params?: { status?: string; media_type?: string }) => {
    const query = new URLSearchParams();
    if (params?.status) query.set("status", params.status);
    if (params?.media_type) query.set("media_type", params.media_type);
    const suffix = query.toString() ? `?${query}` : "";
    return request<JobSummary[]>(`/api/jobs${suffix}`);
  },
  job: (id: string) => request<JobDetail>(`/api/jobs/${id}`),
  upload: async (file: File) => {
    const body = new FormData();
    body.append("file", file);
    return request<JobSummary>("/api/jobs", { method: "POST", body });
  },
  violations: (status?: string) => {
    const suffix = status ? `?status=${encodeURIComponent(status)}` : "";
    return request<Violation[]>(`/api/violations${suffix}`);
  },
  review: (id: number, payload: { status: string; notes?: string }) =>
    request<Violation>(`/api/violations/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
    reportUrl: (kind: "csv" | "pdf", status?: string) => {
      const suffix = status ? `?status=${encodeURIComponent(status)}` : "";
      return `${API}/api/reports/${kind}${suffix}`;
    },

  downloadReport: async (kind: "csv" | "pdf", status?: string) => {
    const response = await fetch(api.reportUrl(kind, status), {
      headers: getAuthHeader(),
    });

    if (!response.ok) {
      const responseText = await response.text();
      let detail = responseText || response.statusText;

      try {
        const body = JSON.parse(responseText);
        if (body.detail !== undefined) {
          detail =
            typeof body.detail === "string"
              ? body.detail
              : JSON.stringify(body.detail);
        }
      } catch {
        // Keep the original response text.
      }

      throw new Error(detail || "Report download failed");
    }

    return response.blob();
  },
  agent: {
    chat: (formData: FormData) =>
      request<AgentChatResponse>("/api/agent/chat", {
        method: "POST",
        body: formData,
      }),
    conversations: () => request<AgentConversation[]>("/api/agent/conversations"),
    history: (conversationId: string) =>
      request<AgentMessage[]>(`/api/agent/conversations/${conversationId}`),
    incidents: (status?: string) => {
      const suffix = status ? `?status=${encodeURIComponent(status)}` : "";
      return request<SafetyIncident[]>(`/api/agent/incidents${suffix}`);
    },
    approveIncident: (incidentId: string, action = "approve", notes?: string, assignedSupervisor?: string) =>
      request<SafetyIncident>(`/api/agent/incidents/${incidentId}/approve`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action, notes, assigned_supervisor: assignedSupervisor }),
      }),
    workflows: () => request<any>("/api/agent/workflows"),
    evaluate: () => request<EvaluationSummary>("/api/agent/evaluate", { method: "POST" }),
    evaluationResults: () => request<EvaluationSummary>("/api/agent/evaluation-results"),
  },
};
