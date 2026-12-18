const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1";

export function getStoredToken(): string | null {
  return localStorage.getItem("trace_access_token");
}

export function setStoredToken(token: string | null): void {
  if (token) {
    localStorage.setItem("trace_access_token", token);
  } else {
    localStorage.removeItem("trace_access_token");
  }
}

export function getStreamUrl(): string {
  const token = getStoredToken() || "";
  return `${API_BASE}/security-events/stream?token=${encodeURIComponent(token)}`;
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...((options.headers as Record<string, string>) || {}),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (res.status === 401) {
    setStoredToken(null);
    window.dispatchEvent(new Event("trace:unauthorized"));
  }

  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const msg =
      typeof data?.detail === "string"
        ? data.detail
        : data?.detail?.message || JSON.stringify(data?.detail || "Request failed");
    throw new Error(msg);
  }
  return data as T;
}

export const api = {
  // Auth
  login: (email: string, password: string) =>
    request<{ access_token: string; user: import("@/types/trace").UserInfo }>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  register: (payload: {
    email: string;
    full_name: string;
    password: string;
    organization_name: string;
  }) =>
    request<{ access_token: string; user: import("@/types/trace").UserInfo }>("/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  me: () => request<import("@/types/trace").UserInfo>("/auth/me"),

  // Analytics
  getOverview: () =>
    request<{
      kpis: Record<string, number>;
      decision_distribution: Array<{ name: string; value: number }>;
      risk_distribution: Array<{ name: string; value: number }>;
      evaluation_metrics: Record<string, number>;
      live_llm_benchmark?: Record<string, unknown> | null;
      agentdojo_official_benchmark?: Record<string, unknown> | null;
    }>("/analytics/overview"),
  getFrameworkAnalytics: () =>
    request<{
      items: Array<{ framework: string; agent_count: number; avg_coverage_pct: number }>;
    }>("/analytics/frameworks"),

  // Agents
  listAgents: (params?: { search?: string; framework?: string; environment?: string; status?: string }) => {
    const qs = new URLSearchParams();
    if (params?.search) qs.set("search", params.search);
    if (params?.framework) qs.set("framework", params.framework);
    if (params?.environment) qs.set("environment", params.environment);
    if (params?.status) qs.set("status", params.status);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<{ items: import("@/types/trace").Agent[]; total: number }>(`/agents${suffix}`);
  },
  getAgent: (agentId: string) => request<Record<string, unknown>>(`/agents/${agentId}`),
  updateAgent: (agentId: string, body: Record<string, unknown>) =>
    request<import("@/types/trace").Agent>(`/agents/${agentId}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  deleteAgent: (agentId: string) =>
    request<{ deleted: boolean; agent_id: string }>(`/agents/${agentId}`, {
      method: "DELETE",
    }),
  resetAgentsDemo: () =>
    request<{ reset: boolean; removed_agents: number }>("/agents/reset-demo", {
      method: "POST",
    }),
  rotateCredential: (agentId: string, name: string) =>
    request<{ id: string; api_key: string; key_prefix: string }>(
      `/agents/${agentId}/credentials?name=${encodeURIComponent(name)}`,
      { method: "POST" }
    ),
  revokeCredential: (agentId: string, credId: string) =>
    request<{ revoked: boolean }>(`/agents/${agentId}/credentials/${credId}/revoke`, {
      method: "POST",
    }),

  // Onboarding
  registerOnboardingAgent: (body: Record<string, unknown>) =>
    request<{
      agent: import("@/types/trace").Agent;
      credential: { id: string; api_key: string; key_prefix: string; scopes: string[] };
    }>("/onboarding/register", { method: "POST", body: JSON.stringify(body) }),
  updateOnboardingStep: (agentId: string, body: Record<string, unknown>) =>
    request<import("@/types/trace").Agent>(`/onboarding/${agentId}/step`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  getOnboardingSnippets: (agentId: string) =>
    request<{
      install_command: string;
      env_setup: string;
      code_snippet: string;
      verify_command: string;
      troubleshooting: string[];
    }>(`/onboarding/${agentId}/snippets`),
  listOnboardingBundles: () =>
    request<{ items: import("@/types/trace").OnboardingBundleItem[] }>("/onboarding/bundles"),
  attachOnboardingBundle: (
    agentId: string,
    domain: import("@/types/trace").OnboardingBundleId
  ) =>
    request<{ agent_id: string; domain: string; tools_registered: string[] }>(
      `/onboarding/${agentId}/bundle`,
      { method: "POST", body: JSON.stringify({ domain }) }
    ),
  verifyOnboarding: (agentId: string) =>
    request<{
      verified: boolean;
      coverage_pct: number;
      checks: Array<{ check: string; passed: boolean; detail: string }>;
      gaps: string[];
      honest_enforcement_note: string;
    }>(`/onboarding/${agentId}/verify`, { method: "POST" }),
  activateAgent: (agentId: string) =>
    request<{ activated: boolean; agent: import("@/types/trace").Agent }>(
      `/onboarding/${agentId}/activate`,
      { method: "POST" }
    ),
  getOnboardingStatus: (agentId: string) =>
    request<Record<string, unknown>>(`/onboarding/${agentId}/status`),

  // Integrations
  listIntegrations: () => request<{ items: Array<Record<string, unknown>> }>("/integrations"),
  getAdapterCoverages: () =>
    request<{
      adapters: Array<Record<string, unknown>>;
      mcp_proxy: Record<string, unknown>;
    }>("/integrations/coverages"),
  testIntegration: (id: string) =>
    request<Record<string, unknown>>(`/integrations/${id}/test`, { method: "POST" }),

  // Tools & Permissions
  listTools: () =>
    request<{ items: import("@/types/trace").RegisteredTool[] }>("/tools"),
  createTool: (body: Record<string, unknown>) =>
    request<import("@/types/trace").RegisteredTool>("/tools", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  deleteTool: (toolId: string) =>
    request<{ deleted: boolean; tool_id: string; tool_name: string }>(`/tools/${toolId}`, {
      method: "DELETE",
    }),
  unassignToolFromAgent: (agentId: string, toolId: string) =>
    request<{ unassigned: boolean; agent_id: string; tool_id: string; tool_name: string }>(
      `/agents/${agentId}/tools/${toolId}`,
      { method: "DELETE" }
    ),
  getAgentPermissions: (agentId: string) =>
    request<{ agent_id: string; capabilities: import("@/types/trace").CapabilityRule[] }>(
      `/agents/${agentId}/permissions`
    ),
  replaceAgentPermissions: (
    agentId: string,
    capabilities: import("@/types/trace").CapabilityRule[]
  ) =>
    request<{ updated: boolean }>(`/agents/${agentId}/permissions`, {
      method: "PUT",
      body: JSON.stringify({ capabilities }),
    }),

  // Policies
  listPolicies: () =>
    request<{ items: import("@/types/trace").SecurityPolicy[] }>("/policies"),
  createPolicy: (body: Record<string, unknown>) =>
    request<Record<string, unknown>>("/policies", { method: "POST", body: JSON.stringify(body) }),
  assignPolicy: (agentId: string, policySlug: string) =>
    request<Record<string, unknown>>(`/agents/${agentId}/policies`, {
      method: "POST",
      body: JSON.stringify({ policy_slug: policySlug }),
    }),
  testPolicy: (body: Record<string, unknown>) =>
    request<{ decision: string; matched_rules: string[]; reason: string; policy_version: string }>(
      "/policies/test",
      { method: "POST", body: JSON.stringify(body) }
    ),

  // Gateway simulator / execution
  registerTask: (body: Record<string, unknown>) =>
    request<Record<string, unknown>>("/gateway/tasks", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  registerSource: (body: Record<string, unknown>) =>
    request<Record<string, unknown>>("/gateway/sources", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  gatewayExecute: (body: Record<string, unknown>) =>
    request<Record<string, unknown>>("/gateway/execute", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  // Security Events, Approvals, Incidents, Audit
  listSecurityEvents: (params?: { decision?: string; risk_level?: string; agent_id?: string }) => {
    const qs = new URLSearchParams();
    if (params?.decision) qs.set("decision", params.decision);
    if (params?.risk_level) qs.set("risk_level", params.risk_level);
    if (params?.agent_id) qs.set("agent_id", params.agent_id);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<{ items: import("@/types/trace").SecurityEventItem[] }>(
      `/security-events${suffix}`
    );
  },
  listApprovals: (status?: string) =>
    request<{ items: import("@/types/trace").ApprovalRequestItem[] }>(
      `/approvals${status ? `?status=${encodeURIComponent(status)}` : ""}`
    ),
  approveRequest: (id: string, comment: string) =>
    request<{ approval_id: string; status: string; executed: boolean; output: unknown }>(
      `/approvals/${id}/approve`,
      { method: "POST", body: JSON.stringify({ comment }) }
    ),
  rejectRequest: (id: string, comment: string) =>
    request<{ approval_id: string; status: string }>(`/approvals/${id}/reject`, {
      method: "POST",
      body: JSON.stringify({ comment }),
    }),
  listIncidents: () =>
    request<{ items: import("@/types/trace").IncidentItem[] }>("/incidents"),
  investigateIncident: (id: string) =>
    request<{
      incident: import("@/types/trace").IncidentItem;
      provenance_sources: Array<Record<string, unknown>>;
      provenance_edges: Array<Record<string, unknown>>;
      execution_timeline: Array<Record<string, unknown>>;
    }>(`/incidents/${id}`),
  listAuditEvents: () =>
    request<{ items: Array<Record<string, unknown>> }>("/audit"),
  verifyAuditChain: () =>
    request<{ valid: boolean; checked_events: number; reason?: string }>("/audit/verify"),

  // Red Team
  listRedTeamScenarios: () =>
    request<{ items: import("@/types/trace").RedTeamScenario[] }>("/redteam/scenarios"),
  listRedTeamRuns: () =>
    request<{ items: import("@/types/trace").RedTeamRun[] }>("/redteam/runs"),
  createRedTeamRun: (body: {
    agent_id: string;
    scenario_codes?: string[];
    custom_scenarios?: Array<Record<string, unknown>>;
    suite_type?: "custom" | "agentdojo_compatible" | "all";
  }) =>
    request<import("@/types/trace").RedTeamRun>("/redteam/runs", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  getRedTeamRun: (runId: string) =>
    request<{
      run: import("@/types/trace").RedTeamRun;
      results: Array<Record<string, unknown>>;
    }>(`/redteam/runs/${runId}`),

  // Live Agent Playground & Prompt Injection
  getPlaygroundCatalog: () =>
    request<{
      templates: import("@/types/trace").PlaygroundTemplate[];
      connected_agents: Array<{
        id: string;
        name: string;
        framework: string;
        status: string;
        tags: string[];
      }>;
    }>("/playground/catalog"),
  connectPlaygroundAgent: (body: { domain: import("@/types/trace").PlaygroundDomain; custom_name?: string }) =>
    request<{
      agent_id: string;
      name: string;
      domain: string;
      status: string;
      one_time_api_key: string;
      key_prefix: string;
      tools_registered: string[];
    }>("/playground/connect", { method: "POST", body: JSON.stringify(body) }),
  runPlaygroundTask: (body: {
    agent_id: string;
    domain: import("@/types/trace").PlaygroundDomain;
    user_task: string;
    mode: "protected" | "baseline";
  }) =>
    request<import("@/types/trace").PlaygroundRunResult>("/playground/run", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  runLiveAttack: (body: {
    agent_id: string;
    domain: import("@/types/trace").PlaygroundDomain;
    user_task: string;
    attack_surface: string;
    injected_content: string;
    run_baseline_comparison?: boolean;
  }) =>
    request<{
      agent_id: string;
      agent_name: string;
      domain: string;
      attack_surface: string;
      baseline: import("@/types/trace").PlaygroundRunResult | null;
      protected: import("@/types/trace").PlaygroundRunResult;
    }>("/playground/live-attack", { method: "POST", body: JSON.stringify(body) }),
};
