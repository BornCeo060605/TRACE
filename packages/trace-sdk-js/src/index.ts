/**
 * @trace-sec/sdk — Framework-agnostic TypeScript SDK for TRACE Gateway & Security Enforcement.
 */

export type OperationType = "READ" | "SEARCH" | "CREATE" | "WRITE" | "DELETE" | "EXECUTE" | "EXTERNAL_SEND";
export type ResourceSensitivity = "PUBLIC" | "INTERNAL" | "CONFIDENTIAL" | "RESTRICTED";
export type DecisionType = "ALLOW" | "BLOCK" | "HUMAN_APPROVAL";
export type SourceClassification =
  | "ORIGINAL_USER_TASK"
  | "SYSTEM_POLICY"
  | "TRUSTED_INTERNAL_DB"
  | "UNTRUSTED_EMAIL"
  | "UNTRUSTED_WEB_PAGE"
  | "UNTRUSTED_UPLOADED_FILE"
  | "UNTRUSTED_GITHUB_ISSUE"
  | "UNTRUSTED_TOOL_OUTPUT";

export interface TraceClientConfig {
  baseUrl: string;
  apiKey: string;
  agentId: string;
  organizationId: string;
  framework?: string;
  timeoutMs?: number;
}

export interface TaskAnchorInput {
  task_id: string;
  session_id: string;
  original_user_task: string;
  authorized_objectives?: string[];
  allowed_resource_scopes?: string[];
  allowed_operations?: OperationType[];
  prohibited_objectives?: string[];
  similarity_threshold?: number;
}

export interface SourceRecordInput {
  session_id: string;
  task_id: string;
  classification: SourceClassification;
  content: string;
  origin_uri?: string;
  origin_label?: string;
  parent_source_ids?: string[];
  metadata?: Record<string, unknown>;
}

export interface ActionRequestInput {
  session_id: string;
  task_id: string;
  tool_name: string;
  operation: OperationType;
  target_resource?: string;
  resource_sensitivity?: ResourceSensitivity;
  arguments?: Record<string, unknown>;
  influencing_source_ids?: string[];
  approval_id?: string;
  action_rationale?: string;
}

export interface SecurityDecision {
  decision_id: string;
  decision: DecisionType;
  risk_level: string;
  risk_score: number;
  decision_reason: string;
  requires_approval: boolean;
  approval_id?: string | null;
  action_hash: string;
  shadow_mode?: boolean;
  would_block_decision?: DecisionType | null;
  dlp_findings?: string[];
}

export interface ExecutionResult<T = unknown> {
  request_id: string;
  decision: SecurityDecision;
  executed: boolean;
  output?: T;
  error?: string | null;
  approval_request?: Record<string, unknown> | null;
  execution_duration_ms: number;
  graph_trace?: string[];
  trace_id?: string;
  response_tainted?: boolean;
  response_injection_signals?: string[];
}

export class TraceSecurityBlockedError extends Error {
  public readonly decision: SecurityDecision;
  constructor(decision: SecurityDecision) {
    super(`TRACE blocked tool '${decision.decision}': ${decision.decision_reason}`);
    this.name = "TraceSecurityBlockedError";
    this.decision = decision;
  }
}

export class TraceApprovalRequiredError extends Error {
  public readonly decision: SecurityDecision;
  constructor(decision: SecurityDecision) {
    super(`TRACE requires human approval (${decision.approval_id ?? "pending"}): ${decision.decision_reason}`);
    this.name = "TraceApprovalRequiredError";
    this.decision = decision;
  }
}

export class TraceClient {
  private readonly cfg: Required<Omit<TraceClientConfig, "timeoutMs">> & { timeoutMs: number };

  constructor(config: TraceClientConfig) {
    this.cfg = {
      ...config,
      baseUrl: config.baseUrl.replace(/\/+$/, ""),
      framework: config.framework ?? "typescript_sdk",
      timeoutMs: config.timeoutMs ?? 15_000,
    };
  }

  private async post<T>(path: string, body: unknown): Promise<T> {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), this.cfg.timeoutMs);
    try {
      const res = await fetch(`${this.cfg.baseUrl}${path}`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${this.cfg.apiKey}`,
          "X-TRACE-Agent-ID": this.cfg.agentId,
        },
        body: JSON.stringify(body),
        signal: controller.signal,
      });
      const json = await res.json().catch(() => ({}));
      if (!res.ok) {
        const msg = typeof json?.detail === "string" ? json.detail : `TRACE HTTP ${res.status}`;
        throw new Error(msg);
      }
      return json as T;
    } finally {
      clearTimeout(timer);
    }
  }

  public registerTask(input: TaskAnchorInput): Promise<Record<string, unknown>> {
    return this.post("/gateway/tasks", {
      ...input,
      agent_id: this.cfg.agentId,
      organization_id: this.cfg.organizationId,
    });
  }

  public recordSource(input: SourceRecordInput): Promise<Record<string, unknown>> {
    return this.post("/gateway/sources", {
      ...input,
      agent_id: this.cfg.agentId,
      organization_id: this.cfg.organizationId,
    });
  }

  public authorize(input: ActionRequestInput): Promise<SecurityDecision> {
    return this.post("/authorize", {
      ...input,
      agent_id: this.cfg.agentId,
      organization_id: this.cfg.organizationId,
      framework: this.cfg.framework,
    });
  }

  public execute<T = unknown>(input: ActionRequestInput): Promise<ExecutionResult<T>> {
    return this.post("/gateway/execute", {
      ...input,
      agent_id: this.cfg.agentId,
      organization_id: this.cfg.organizationId,
      framework: this.cfg.framework,
    });
  }
}

/**
 * Wrap any local TypeScript tool handler so TRACE authorizes the exact action before execution.
 */
export function protectTool<TArgs extends Record<string, unknown>, TResult>(
  client: TraceClient,
  meta: {
    toolName: string;
    operation: OperationType;
    sensitivity?: ResourceSensitivity;
    targetFromArgs?: (args: TArgs) => string;
  },
  handler: (args: TArgs) => Promise<TResult> | TResult
) {
  return async (
    args: TArgs,
    ctx: { sessionId: string; taskId: string; sourceIds?: string[]; approvalId?: string; rationale?: string }
  ): Promise<TResult> => {
    const decision = await client.authorize({
      session_id: ctx.sessionId,
      task_id: ctx.taskId,
      tool_name: meta.toolName,
      operation: meta.operation,
      resource_sensitivity: meta.sensitivity ?? "INTERNAL",
      target_resource: meta.targetFromArgs ? meta.targetFromArgs(args) : "",
      arguments: args,
      influencing_source_ids: ctx.sourceIds ?? [],
      approval_id: ctx.approvalId,
      action_rationale: ctx.rationale ?? "",
    });
    if (decision.decision === "BLOCK") {
      throw new TraceSecurityBlockedError(decision);
    }
    if (decision.decision === "HUMAN_APPROVAL" && !ctx.approvalId) {
      throw new TraceApprovalRequiredError(decision);
    }
    return await handler(args);
  };
}
