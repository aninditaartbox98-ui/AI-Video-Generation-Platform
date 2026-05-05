/**
 * API client for the AI Video Generator dashboard.
 *
 * All requests are routed through the Next.js proxy at /api/v1/...
 * The proxy (pages/api/v1/[...path].ts) injects the X-API-Key from the
 * session cookie and forwards to the backend at BACKEND_API_BASE.
 *
 * This means:
 *  - No CORS issues (same-origin requests to Next.js)
 *  - Auth cookie is handled server-side by the proxy
 *  - No API key needed in browser-side code
 *
 * For video/thumbnail URLs that go directly to the backend (for streaming),
 * we use NEXT_PUBLIC_API_BASE which is set in .env.local.
 */

// Direct backend URL — only used for media streaming (video/thumbnail src)
const BACKEND_URL =
  (process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8001").replace(/\/$/, "");

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

export interface JobSubmitResponse {
  job_id: string;
  status: string;
  message: string;
  poll_url: string;
}

export interface JobStatusResponse {
  job_id: string;
  topic: string;
  status: "pending" | "processing" | "done" | "failed";
  progress: number;
  step: string;
  video_filename: string | null;
  video_url: string | null;
  error: string | null;
  created_at: string;
  updated_at: string;
  credits_used: number;
  thumbnail_url: string | null;
  duration_seconds: number | null;
}

export interface JobListResponse {
  jobs: JobStatusResponse[];
  total: number;
  limit: number;
  offset: number;
}

export interface TopicVideoRequest {
  topic: string;
  scene_count?: number;
  script_style?: string;
  voice?: string;
  visual_style?: string;
  aspect_ratio?: string;
  quality?: string;
  export_format?: string;
  multi_export?: boolean;
}

export interface CreditCostResponse {
  scene_count: number;
  credits_per_scene: number;
  total_cost: number;
  credits_remaining: number | null;
  can_afford: boolean | null;
}

export interface UserResponse {
  user_id: string;
  name: string;
  email: string;
  credits: number;
  created_at: string;
}

export interface UsageSummaryResponse {
  user_id: string;
  credits_remaining: number;
  credits_used: number;
  jobs_count: number;
  avg_duration_seconds: number | null;
}

export interface ApiKeyMetadata {
  key_id: string;
  key_prefix: string;
  created_at: string;
  last_used: string | null;
}

export interface ApiKeyResponse {
  raw_key: string;
  prefix: string;
  message: string;
}

export interface SystemStatsResponse {
  total_jobs: number;
  active_jobs: number;
  failed_jobs: number;
  done_jobs: number;
  total_users: number;
  failure_rate: number;
}

export interface HealthService {
  status: "ok" | "error";
  detail: string;
}

export interface HealthResponse {
  status: "ok" | "degraded";
  services: Record<string, HealthService>;
}

export interface ConfigResponse {
  tts_provider: string;
  llm_provider: string;
  visual_backend: string;
}

export interface ConfigUpdateRequest {
  tts_provider?: string;
  llm_provider?: string;
  visual_backend?: string;
}

// ---------------------------------------------------------------------------
// Core fetch wrapper — routes through Next.js proxy at /api/v1/
// ---------------------------------------------------------------------------

async function proxyFetch<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  // All API calls go through the Next.js proxy (same-origin, no CORS)
  const url = `/api/v1${path}`;

  const response = await fetch(url, {
    ...options,
    credentials: "include", // send session cookie for auth
    headers: {
      "Content-Type": "application/json",
      ...(options.headers as Record<string, string>),
    },
  });

  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try {
      const body = await response.json();
      detail = body?.detail ?? detail;
    } catch {
      // ignore parse errors
    }
    throw new Error(detail);
  }

  if (response.status === 204) {
    return {} as T;
  }

  return response.json() as Promise<T>;
}

// ---------------------------------------------------------------------------
// Health
// ---------------------------------------------------------------------------

/** Fetch system health from the backend (proxied). */
export async function fetchHealth(): Promise<HealthResponse> {
  // Health endpoint is at /api/v1/health — proxy forwards to backend
  const response = await fetch("/api/v1/health", {
    credentials: "include",
  });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json();
}

// ---------------------------------------------------------------------------
// Jobs
// ---------------------------------------------------------------------------

/** Submit a new multi-scene video job. Returns immediately with a job_id. */
export async function submitJob(
  request: TopicVideoRequest
): Promise<JobSubmitResponse> {
  return proxyFetch<JobSubmitResponse>("/generate-video-from-topic", {
    method: "POST",
    body: JSON.stringify(request),
  });
}

/** Fetch a single job by ID. */
export async function fetchJob(jobId: string): Promise<JobStatusResponse> {
  return proxyFetch<JobStatusResponse>(`/jobs/${jobId}`);
}

/** Alias for fetchJob — used by some pages. */
export const getJob = fetchJob;

/** List jobs with optional pagination and status filter. */
export async function fetchJobs(
  params: {
    limit?: number;
    offset?: number;
    status?: string;
  } = {}
): Promise<JobListResponse> {
  const query = new URLSearchParams();
  if (params.limit !== undefined) query.set("limit", String(params.limit));
  if (params.offset !== undefined) query.set("offset", String(params.offset));
  if (params.status) query.set("status", params.status);
  const qs = query.toString() ? `?${query.toString()}` : "";
  return proxyFetch<JobListResponse>(`/jobs${qs}`);
}

/** Alias for fetchJobs — used by some pages. */
export const listJobs = fetchJobs;

/** Retry a failed job. */
export async function retryJob(jobId: string): Promise<JobSubmitResponse> {
  return proxyFetch<JobSubmitResponse>(`/jobs/${jobId}/retry`, {
    method: "POST",
  });
}

/** Cancel a pending job (DELETE). */
export async function cancelJob(jobId: string): Promise<void> {
  await proxyFetch<void>(`/jobs/${jobId}`, { method: "DELETE" });
}

/** Alias for cancelJob — used by some pages. */
export const deleteJob = cancelJob;

// ---------------------------------------------------------------------------
// Videos — direct backend URLs for media streaming
// ---------------------------------------------------------------------------

/** Return the full URL to stream/download a completed video. */
export function videoUrl(filename: string): string {
  return `${BACKEND_URL}/api/v1/videos/${filename}`;
}

/** Return the full URL for a job thumbnail. */
export function thumbnailUrl(filename: string): string {
  return `${BACKEND_URL}/api/v1/thumbnails/${filename}`;
}

// ---------------------------------------------------------------------------
// Credits
// ---------------------------------------------------------------------------

/** Estimate the credit cost for a given scene count. */
export async function estimateCredits(
  params: { scene_count: number; user_id?: string }
): Promise<CreditCostResponse> {
  const query = new URLSearchParams({ scene_count: String(params.scene_count) });
  if (params.user_id) query.set("user_id", params.user_id);
  return proxyFetch<CreditCostResponse>(`/credits/estimate?${query}`);
}

// ---------------------------------------------------------------------------
// Users — current user (per-user API key required)
// ---------------------------------------------------------------------------

/** Get the current authenticated user's profile. */
export async function fetchCurrentUser(): Promise<UserResponse> {
  return proxyFetch<UserResponse>("/users/me");
}

/** Get the current user's usage summary. */
export async function fetchCurrentUsage(): Promise<UsageSummaryResponse> {
  return proxyFetch<UsageSummaryResponse>("/users/me/usage");
}

/** List API keys for the current user. */
export async function fetchCurrentApiKeys(): Promise<ApiKeyMetadata[]> {
  return proxyFetch<ApiKeyMetadata[]>("/users/me/keys");
}

/** Generate a new API key for the current user. */
export async function generateCurrentApiKey(): Promise<ApiKeyResponse> {
  return proxyFetch<ApiKeyResponse>("/users/me/keys", { method: "POST" });
}

/** Revoke an API key for the current user. */
export async function revokeCurrentApiKey(keyId: string): Promise<void> {
  await proxyFetch<void>(`/users/me/keys/${keyId}`, { method: "DELETE" });
}

// ---------------------------------------------------------------------------
// Admin
// ---------------------------------------------------------------------------

/** Fetch system-wide statistics (admin only). */
export async function fetchSystemStats(): Promise<SystemStatsResponse> {
  return proxyFetch<SystemStatsResponse>("/admin/stats");
}

// ---------------------------------------------------------------------------
// Config (settings page)
// ---------------------------------------------------------------------------

/** Fetch current runtime provider configuration. */
export async function fetchConfig(): Promise<ConfigResponse> {
  return proxyFetch<ConfigResponse>("/config");
}

/** Update runtime provider configuration. */
export async function updateConfig(
  update: ConfigUpdateRequest
): Promise<ConfigResponse> {
  return proxyFetch<ConfigResponse>("/config", {
    method: "POST",
    body: JSON.stringify(update),
  });
}
