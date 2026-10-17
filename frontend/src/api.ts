import type { AppSettings, DashboardStats, JobDetail, JobSummary, SafetyRule, Violation } from "./types";

const API = import.meta.env.VITE_API_URL ?? "";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API}${path}`, init);
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const body = await response.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      detail = await response.text();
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
  health: () => request<{ status: string }>("/api/health"),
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
};
