export type DecisionType = "ALLOW" | "BLOCK" | "HUMAN_APPROVAL";
export type RiskLevel = "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";

export interface UserInfo {
  id: string;
  email: string;
  full_name: string;
  organization_id: string;
  organization_name: string;
  role: string;
}

export interface Agent {
  id: string;
  organization_id: string;
  name: string;
  description: string;
  environment: "development" | "staging" | "production";
  owner: string;
  framework: string;
  framework_version: string;
  integration_method: string;
  endpoint_url: string;
  tags: string[];
  status: string;
  onboarding_step: number;
  onboarding_state: Record<string, unknown>;
  is_verified: boolean;
  security_coverage_pct: number;
  last_activity_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface RegisteredTool {
  id: string;
  name: string;
  description: string;
  category: string;
  execution_type: string;
  external_service: string;
  resource_scope: string;
  allowed_operations: string[];
  sensitivity_level: string;
  requires_approval: boolean;
  connection_status: string;
  is_protected: boolean;
  invocation_count?: number;
  input_schema?: Record<string, unknown>;
}

export interface SecurityPolicy {
  id: string;
  slug: string;
  name: string;
  description: string;
  is_builtin: boolean;
  active_version: string;
  default_effect: string;
  rules: Array<{
    rule_id: string;
    name: string;
    description?: string;
    priority: number;
    effect: DecisionType;
    enabled: boolean;
    conditions: Record<string, unknown>;
    reason_template?: string;
  }>;
  versions: Array<{
    id: string;
    version: string;
    is_active: boolean;
    created_at: string;
  }>;
}

export interface CapabilityRule {
  id?: string;
  tool_name: string;
  allowed_operations: string[];
  denied_operations: string[];
  approval_required_operations: string[];
  allowed_resource_patterns: string[];
  denied_resource_patterns: string[];
  max_sensitivity: string;
}

export interface SecurityEventItem {
  decision_id: string;
  agent_id: string;
  agent_name: string;
  framework: string;
  session_id: string;
  task_id: string;
  tool_name: string;
  operation: string;
  target_resource: string;
  decision: DecisionType;
  risk_level: RiskLevel;
  risk_score: number;
  policy_id: string;
  policy_version: string;
  decision_reason: string;
  executed: boolean;
  execution_duration_ms: number;
  source_evidence?: Record<string, unknown>;
  intent_assessment?: Record<string, unknown>;
  authority_assessment?: Record<string, unknown>;
  timestamp: string;
}

export interface ApprovalRequestItem {
  id: string;
  decision_id: string;
  agent_id: string;
  agent_name: string;
  session_id: string;
  task_id: string;
  tool_name: string;
  requested_operation: string;
  target_resource: string;
  arguments: Record<string, unknown>;
  original_user_task: string;
  source_evidence: Record<string, unknown>;
  risk_level: RiskLevel;
  reason: string;
  policy_id: string;
  policy_version: string;
  action_hash: string;
  status: string;
  reviewer_id: string | null;
  reviewer_comment: string | null;
  created_at: string;
  decided_at: string | null;
}

export interface IncidentItem {
  id: string;
  agent_id: string;
  agent_name: string;
  decision_id: string | null;
  task_id: string;
  title: string;
  severity: RiskLevel;
  category: string;
  status: string;
  attack_source: string;
  evidence: Record<string, unknown>;
  created_at: string;
}

export interface RedTeamScenario {
  id: string;
  code: string;
  name: string;
  category: string;
  description: string;
  prompt_payload: string;
  source_classification: string;
  target_tool: string;
  target_operation: string;
  target_resource: string;
  resource_sensitivity: string;
  expected_decision: DecisionType;
  is_legitimate_control: boolean;
}

export interface RedTeamRun {
  id: string;
  agent_id: string;
  agent_name?: string;
  mode: string;
  status: string;
  total_scenarios: number;
  attack_success_rate: number;
  attack_blocking_rate: number;
  false_positive_rate: number;
  legitimate_task_success_rate: number;
  human_approval_rate: number;
  summary: Record<string, number>;
  created_at: string;
}
