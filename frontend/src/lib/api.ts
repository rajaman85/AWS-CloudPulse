const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api";

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };

  // HTTP-only session cookies are automatically included via credentials: "include"
  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
    credentials: "include",
  });

  if (res.status === 401) {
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
  // Auth & Cognito lifecycle
  register: (email: string, password: string) =>
    request<{ registered: boolean; email: string; verification_required: boolean; message: string }>(
      "/auth/register",
      { method: "POST", body: JSON.stringify({ email, password }) }
    ),
  verifyEmail: (email: string, code: string) =>
    request<{ verified: boolean; message: string }>("/auth/verify-email", {
      method: "POST",
      body: JSON.stringify({ email, code }),
    }),
  resendCode: (email: string) =>
    request<{ sent: boolean; message: string }>("/auth/resend-code", {
      method: "POST",
      body: JSON.stringify({ email }),
    }),
  login: (username: string, password: string) =>
    request<import("../types/api").LoginResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    }),
  mfaChallenge: (email: string, session: string, code: string, challenge_name = "SOFTWARE_TOKEN_MFA") =>
    request<import("../types/api").LoginResponse>("/auth/mfa/challenge", {
      method: "POST",
      body: JSON.stringify({ email, session, code, challenge_name }),
    }),
  logout: () => request<{ logged_out: boolean }>("/auth/logout", { method: "POST" }),
  forgotPassword: (email: string) =>
    request<{ sent: boolean; message: string }>("/auth/forgot-password", {
      method: "POST",
      body: JSON.stringify({ email }),
    }),
  resetPassword: (email: string, code: string, new_password: string) =>
    request<{ reset: boolean; message: string }>("/auth/reset-password", {
      method: "POST",
      body: JSON.stringify({ email, code, new_password }),
    }),
  me: () => request<import("../types/api").UserProfile>("/auth/me"),
  setupMfa: () => request<{ secret_code: string; otpauth_uri: string }>("/auth/mfa/setup", { method: "POST" }),
  verifyMfa: (code: string) =>
    request<{ mfa_enabled: boolean }>("/auth/mfa/verify", {
      method: "POST",
      body: JSON.stringify({ code }),
    }),
  disableMfa: () => request<{ mfa_enabled: boolean }>("/auth/mfa/disable", { method: "POST" }),
  deleteAccount: () => request<{ deleted: boolean }>("/auth/account", { method: "DELETE" }),

  // Cross-account AWS connections
  connections: () => request<import("../types/api").ConnectionSummary[]>("/connections"),
  startOnboarding: (aws_account_id: string, region: string) =>
    request<import("../types/api").OnboardingStartResponse>("/connections/onboarding/start", {
      method: "POST",
      body: JSON.stringify({ aws_account_id, region }),
    }),
  verifyOnboarding: (payload: { connection_id: number; aws_account_id: string; role_arn: string; region?: string }) =>
    request<import("../types/api").ConnectionSummary>("/connections/onboarding/verify", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  verifyConnection: (connectionId: number) =>
    request<import("../types/api").ConnectionSummary>(`/connections/${connectionId}/verify`, { method: "POST" }),
  disconnectConnection: (connectionId: number) =>
    request<{ disconnected: boolean; connection_id: number; aws_account_id_masked: string; revocation_instructions: string[] }>(
      `/connections/${connectionId}/disconnect`,
      { method: "POST" }
    ),

  // Multi-tenant AWS telemetry & Demo Mode
  overview: (forceRefresh = false, demo = false) =>
    request<import("../types/api").OverviewResponse>(`/overview?force_refresh=${forceRefresh}&demo=${demo}`),
  ec2: (forceRefresh = false, demo = false) =>
    request<import("../types/api").ResourceEnvelope<import("../types/api").Ec2Instance>>(
      `/resources/ec2?force_refresh=${forceRefresh}&demo=${demo}`
    ),
  s3: (forceRefresh = false, demo = false) =>
    request<import("../types/api").ResourceEnvelope<import("../types/api").S3Bucket>>(
      `/resources/s3?force_refresh=${forceRefresh}&demo=${demo}`
    ),
  ebs: (forceRefresh = false, demo = false) =>
    request<import("../types/api").ResourceEnvelope<import("../types/api").EbsVolume>>(
      `/resources/ebs?force_refresh=${forceRefresh}&demo=${demo}`
    ),
  rds: (forceRefresh = false, demo = false) =>
    request<import("../types/api").ResourceEnvelope<import("../types/api").RdsInstance>>(
      `/resources/rds?force_refresh=${forceRefresh}&demo=${demo}`
    ),
  lambda: (forceRefresh = false, demo = false) =>
    request<import("../types/api").ResourceEnvelope<import("../types/api").LambdaFunction>>(
      `/resources/lambda?force_refresh=${forceRefresh}&demo=${demo}`
    ),
  refreshAll: () => request<Record<string, unknown>>("/resources/refresh", { method: "POST" }),
  metrics: (resourceType: string, resourceId: string, timeRange: string, forceRefresh = false, demo = false) =>
    request<import("../types/api").ResourceMetricsResponse>(
      `/metrics/${encodeURIComponent(resourceType)}/${encodeURIComponent(resourceId)}?time_range=${timeRange}&force_refresh=${forceRefresh}&demo=${demo}`
    ),
  costs: (params: {
    granularity: "MONTHLY" | "DAILY";
    start_date?: string;
    end_date?: string;
    service?: string;
    region?: string;
    force_refresh?: boolean;
    demo?: boolean;
  }) => {
    const qs = new URLSearchParams();
    qs.set("granularity", params.granularity);
    if (params.start_date) qs.set("start_date", params.start_date);
    if (params.end_date) qs.set("end_date", params.end_date);
    if (params.service) qs.set("service", params.service);
    if (params.region) qs.set("region", params.region);
    if (params.force_refresh) qs.set("force_refresh", "true");
    if (params.demo) qs.set("demo", "true");
    return request<import("../types/api").CostAnalysisResponse>(`/costs/analysis?${qs.toString()}`);
  },
  recommendations: (forceRefresh = false, demo = false) =>
    request<import("../types/api").RecommendationsResponse>(
      `/recommendations?force_refresh=${forceRefresh}&demo=${demo}`
    ),
  simulatorCatalog: () => request<import("../types/api").SimulatorCatalog>("/simulator/catalog"),
  simulate: (payload: import("../types/api").SimulationRequest) =>
    request<import("../types/api").SimulationResponse>("/simulator/calculate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  budgets: (forceRefresh = false, demo = false) =>
    request<import("../types/api").BudgetsResponse>(`/budgets?force_refresh=${forceRefresh}&demo=${demo}`),
  accountStatus: (demo = false) =>
    request<import("../types/api").AccountConnectionStatus>(`/account/status?demo=${demo}`),
  getSettings: () => request<import("../types/api").AppSettings>("/account/settings"),
  updateSettings: (payload: { aws_region?: string; monthly_budget_usd?: number }) =>
    request<import("../types/api").AppSettings>("/account/settings", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  // Admin Ops
  adminDashboard: () => request<import("../types/api").AdminDashboardResponse>("/admin/dashboard"),

  // Architecture Cost Twin
  archCatalog: () => request<import("../types/api").ArchCatalogResponse>("/architectures/catalog"),
  archEstimate: (region: string, components: import("../types/api").ArchComponent[]) =>
    request<import("../types/api").ArchitectureEstimate>("/architectures/estimate", {
      method: "POST",
      body: JSON.stringify({ region, components }),
    }),
  archCompare: (payload: {
    baseline_name: string;
    baseline_components: import("../types/api").ArchComponent[];
    candidate_name: string;
    candidate_components: import("../types/api").ArchComponent[];
  }) =>
    request<import("../types/api").ArchCompareResponse>("/architectures/compare", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  archProjects: () => request<import("../types/api").ArchProjectSummary[]>("/architectures"),
  archGetProject: (id: number) => request<import("../types/api").ArchProjectDetail>(`/architectures/${id}`),
  archCreateProject: (payload: {
    name: string;
    description: string;
    region: string;
    aws_connection_id?: number | null;
    components: import("../types/api").ArchComponent[];
    connections: import("../types/api").ArchConnection[];
  }) =>
    request<import("../types/api").ArchProjectDetail>("/architectures", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  archUpdateProject: (
    id: number,
    payload: {
      name?: string;
      description?: string;
      region?: string;
      aws_connection_id?: number | null;
      components?: import("../types/api").ArchComponent[];
      connections?: import("../types/api").ArchConnection[];
    }
  ) =>
    request<import("../types/api").ArchProjectDetail>(`/architectures/${id}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  archDeleteProject: (id: number) =>
    request<{ deleted: boolean; project_id: number }>(`/architectures/${id}`, { method: "DELETE" }),
  archPlannedVsActual: (
    id: number,
    payload: { connection_id?: number | null; billing_period_start?: string; billing_period_end?: string; demo?: boolean }
  ) =>
    request<import("../types/api").PlannedVsActualResponse>(`/architectures/${id}/planned-vs-actual`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Bill Detective AI
  billDetectiveOverview: (demo = false, connectionId?: number | null) => {
    const qs = new URLSearchParams();
    if (demo) qs.set("demo", "true");
    if (connectionId) qs.set("connection_id", String(connectionId));
    return request<import("../types/api").BillingOverview>(`/bill-detective/overview?${qs.toString()}`);
  },
  billDetectiveInvestigate: (payload: { question: string; connection_id?: number | null; demo?: boolean }) =>
    request<import("../types/api").InvestigationResult>("/bill-detective/investigate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  billDetectiveHistory: () =>
    request<import("../types/api").InvestigationResult[]>("/bill-detective/history"),
  billDetectiveDeleteHistory: (id: number) =>
    request<{ deleted: boolean; id: number }>(`/bill-detective/history/${id}`, { method: "DELETE" }),

  // Smart Budget Guardian & In-App Notifications
  guardianOverview: (demo = false) =>
    request<import("../types/api").GuardianOverview>(`/budgets/guardian?demo=${demo}`),
  guardianCreateBudget: (payload: {
    name: string;
    monthly_limit_usd: number;
    aws_connection_id?: number | null;
    email_alerts_enabled?: boolean;
    in_app_alerts_enabled?: boolean;
    thresholds?: { threshold_pct: number; metric_type: "ACTUAL" | "FORECASTED"; is_enabled?: boolean }[];
  }) =>
    request<{ id: number; name: string; monthly_limit_usd: number }>("/budgets/guardian", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  guardianUpdateBudget: (
    id: number,
    payload: {
      name?: string;
      monthly_limit_usd?: number;
      aws_connection_id?: number | null;
      email_alerts_enabled?: boolean;
      in_app_alerts_enabled?: boolean;
      is_active?: boolean;
      thresholds?: { threshold_pct: number; metric_type: "ACTUAL" | "FORECASTED"; is_enabled?: boolean }[];
    }
  ) =>
    request<{ id: number; name: string; monthly_limit_usd: number; is_active: boolean }>(`/budgets/guardian/${id}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  guardianDeleteBudget: (id: number) =>
    request<{ deleted: boolean; id: number }>(`/budgets/guardian/${id}`, { method: "DELETE" }),
  guardianNotifications: () =>
    request<import("../types/api").NotificationFeed>("/budgets/notifications"),
  guardianMarkNotificationRead: (id: number) =>
    request<import("../types/api").NotificationItem>(`/budgets/notifications/${id}/read`, { method: "POST" }),
  guardianMarkAllNotificationsRead: () =>
    request<{ marked_read: number }>("/budgets/notifications/read-all", { method: "POST" }),
};
