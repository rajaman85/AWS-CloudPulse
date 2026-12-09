const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api";
const TOKEN_KEY = "cloudpulse_jwt_token";

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (res.status === 401) {
    setStoredToken(null);
    throw new ApiError("Session expired or unauthorized. Please sign in.", 401);
  }
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const errBody = await res.json();
      if (errBody?.detail) detail = String(errBody.detail);
    } catch {
      // ignore JSON parse failure
    }
    throw new ApiError(detail, res.status);
  }
  return res.json() as Promise<T>;
}

export const api = {
  login: (username: string, password: string) =>
    request<{ access_token: string; username: string; role: string }>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    }),
  me: () => request<{ username: string; role: string }>("/auth/me"),
  overview: (forceRefresh = false) =>
    request<import("../types/api").OverviewResponse>(`/overview?force_refresh=${forceRefresh}`),
  ec2: (forceRefresh = false) =>
    request<import("../types/api").ResourceEnvelope<import("../types/api").Ec2Instance>>(
      `/resources/ec2?force_refresh=${forceRefresh}`
    ),
  s3: (forceRefresh = false) =>
    request<import("../types/api").ResourceEnvelope<import("../types/api").S3Bucket>>(
      `/resources/s3?force_refresh=${forceRefresh}`
    ),
  ebs: (forceRefresh = false) =>
    request<import("../types/api").ResourceEnvelope<import("../types/api").EbsVolume>>(
      `/resources/ebs?force_refresh=${forceRefresh}`
    ),
  rds: (forceRefresh = false) =>
    request<import("../types/api").ResourceEnvelope<import("../types/api").RdsInstance>>(
      `/resources/rds?force_refresh=${forceRefresh}`
    ),
  lambda: (forceRefresh = false) =>
    request<import("../types/api").ResourceEnvelope<import("../types/api").LambdaFunction>>(
      `/resources/lambda?force_refresh=${forceRefresh}`
    ),
  refreshAll: () => request<Record<string, unknown>>("/resources/refresh", { method: "POST" }),
  metrics: (resourceType: string, resourceId: string, timeRange: string, forceRefresh = false) =>
    request<import("../types/api").ResourceMetricsResponse>(
      `/metrics/${encodeURIComponent(resourceType)}/${encodeURIComponent(resourceId)}?time_range=${timeRange}&force_refresh=${forceRefresh}`
    ),
  costs: (params: {
    granularity: "MONTHLY" | "DAILY";
    start_date?: string;
    end_date?: string;
    service?: string;
    region?: string;
    force_refresh?: boolean;
  }) => {
    const qs = new URLSearchParams();
    qs.set("granularity", params.granularity);
    if (params.start_date) qs.set("start_date", params.start_date);
    if (params.end_date) qs.set("end_date", params.end_date);
    if (params.service) qs.set("service", params.service);
    if (params.region) qs.set("region", params.region);
    if (params.force_refresh) qs.set("force_refresh", "true");
    return request<import("../types/api").CostAnalysisResponse>(`/costs/analysis?${qs.toString()}`);
  },
  recommendations: (forceRefresh = false) =>
    request<import("../types/api").RecommendationsResponse>(`/recommendations?force_refresh=${forceRefresh}`),
  simulatorCatalog: () => request<import("../types/api").SimulatorCatalog>("/simulator/catalog"),
  simulate: (payload: import("../types/api").SimulationRequest) =>
    request<import("../types/api").SimulationResponse>("/simulator/calculate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  budgets: (forceRefresh = false) =>
    request<import("../types/api").BudgetsResponse>(`/budgets?force_refresh=${forceRefresh}`),
  accountStatus: () => request<import("../types/api").AccountConnectionStatus>("/account/status"),
  getSettings: () => request<import("../types/api").AppSettings>("/account/settings"),
  updateSettings: (payload: { aws_region?: string; monthly_budget_usd?: number }) =>
    request<import("../types/api").AppSettings>("/account/settings", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
};
