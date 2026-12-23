import type {
  ActivityLogItem,
  AgentChatResponse,
  AgentConversation,
  AgentMessage,
  AppSettings,
  AuthToken,
  DashboardStats,
  DocumentPreview,
  EvaluationSummary,
  ExtractedSafetyItem,
  InvitationPreview,
  JobDetail,
  JobSummary,
  KnowledgeSearchResponse,
  Membership,
  OrgAdminOverview,
  OrganizationDetail,
  OrganizationInvitation,
  OrganizationMemberDetail,
  OrganizationRole,
  PlatformOrganization,
  PlatformStats,
  PlatformUser,
  SafetyDocument,
  SafetyIncident,
  SafetyRule,
  User,
  Violation,
} from "./types";

const API = import.meta.env.VITE_API_URL ?? "";

function getAuthHeader(): Record<string, string> {
  const headers: Record<string, string> = {};
  const token = localStorage.getItem("aegis_token");
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  const orgId = localStorage.getItem("aegis_org_id");
  if (orgId) {
    headers["X-Organization-Id"] = orgId;
  }
  return headers;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const authHeaders = getAuthHeader();
  const mergedHeaders = {
    ...authHeaders,
    ...(init?.headers || {}),
  };

  const response = await fetch(`${API}${path}`, {
    ...init,
    credentials: "same-origin",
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
    login: (email: string, password: string, organization_id?: number) =>
      request<AuthToken & { user: User }>("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password, organization_id }),
      }),
    logout: () =>
      request<{ status: string }>("/api/auth/logout", {
        method: "POST",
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

  // Organizations, Membership, Invitations & Activity Logs
  organizations: {
    register: (payload: {
      company_name: string;
      organization_email: string;
      industry?: string;
      description?: string;
      admin_full_name: string;
      admin_email: string;
      password: string;
      confirm_password: string;
    }) =>
      request<AuthToken & { user: User }>("/api/organizations/register", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }),
    me: () => request<OrganizationDetail>("/api/organizations/me"),
    update: (payload: {
      name?: string;
      description?: string;
      industry?: string;
      contact_email?: string;
      contact_phone?: string;
      address?: string;
      preferences?: Record<string, unknown>;
    }) =>
      request<OrganizationDetail>("/api/organizations/me", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }),
    uploadLogo: async (file: File) => {
      const body = new FormData();
      body.append("file", file);
      return request<OrganizationDetail>("/api/organizations/me/logo", {
        method: "POST",
        body,
      });
    },
    myMemberships: () => request<Membership[]>("/api/organizations/my-memberships"),
    switch: (organization_id: number) =>
      request<AuthToken & { user: User }>("/api/organizations/switch", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ organization_id }),
      }),
    overview: () => request<OrgAdminOverview>("/api/organizations/overview"),
    members: (params?: { search?: string; role?: string; status?: string }) => {
      const q = new URLSearchParams();
      if (params?.search) q.set("search", params.search);
      if (params?.role) q.set("role", params.role);
      if (params?.status) q.set("status", params.status);
      const suffix = q.toString() ? `?${q}` : "";
      return request<OrganizationMemberDetail[]>(`/api/organizations/members${suffix}`);
    },
    updateMember: (
      memberId: number,
      payload: { role?: OrganizationRole; membership_status?: "active" | "deactivated" }
    ) =>
      request<OrganizationMemberDetail>(`/api/organizations/members/${memberId}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }),
    removeMember: (memberId: number) =>
      request<{ status: string; id: number }>(`/api/organizations/members/${memberId}`, {
        method: "DELETE",
      }),
    invitations: () => request<OrganizationInvitation[]>("/api/organizations/invitations"),
    invite: (email: string, role: OrganizationRole) =>
      request<OrganizationInvitation>("/api/organizations/invitations", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, role }),
      }),
    revokeInvitation: (invitationId: number) =>
      request<{ status: string; id: number }>(`/api/organizations/invitations/${invitationId}`, {
        method: "DELETE",
      }),
    previewInvitation: (token: string) =>
      request<InvitationPreview>(
        `/api/organizations/invitations/preview?token=${encodeURIComponent(token)}`
      ),
    acceptInvitation: (payload: { token: string; full_name?: string; password?: string }) =>
      request<AuthToken & { user: User }>("/api/organizations/invitations/accept", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }),
    activityLogs: (params?: { action?: string; search?: string; limit?: number; offset?: number }) => {
      const q = new URLSearchParams();
      if (params?.action) q.set("action", params.action);
      if (params?.search) q.set("search", params.search);
      if (params?.limit) q.set("limit", String(params.limit));
      if (params?.offset) q.set("offset", String(params.offset));
      const suffix = q.toString() ? `?${q}` : "";
      return request<ActivityLogItem[]>(`/api/organizations/activity-logs${suffix}`);
    },
  },

  // Platform Super Admin
  platform: {
    statistics: () => request<PlatformStats>("/api/platform/statistics"),
    organizations: (params?: { search?: string; status?: string }) => {
      const q = new URLSearchParams();
      if (params?.search) q.set("search", params.search);
      if (params?.status) q.set("status", params.status);
      const suffix = q.toString() ? `?${q}` : "";
      return request<PlatformOrganization[]>(`/api/platform/organizations${suffix}`);
    },
    createOrganization: (payload: {
      name: string;
      industry?: string;
      contact_email: string;
      description?: string;
      admin_email?: string;
    }) =>
      request<PlatformOrganization>("/api/platform/organizations", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }),
    updateOrganizationStatus: (organizationId: number, status: "active" | "suspended") =>
      request<PlatformOrganization>(`/api/platform/organizations/${organizationId}/status`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status }),
      }),
    users: (search?: string) => {
      const suffix = search ? `?search=${encodeURIComponent(search)}` : "";
      return request<PlatformUser[]>(`/api/platform/users${suffix}`);
    },
    activityLogs: (limit = 100) =>
      request<ActivityLogItem[]>(`/api/platform/activity-logs?limit=${limit}`),
  },
};
