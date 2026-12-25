"""Database schema for TRACE — 27 multi-tenant operational and audit tables."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, JSONType, TimestampMixin, UUIDStr, new_uuid, utc_now


class Organization(Base, TimestampMixin):
    __tablename__ = "organizations"

    id: Mapped[str] = mapped_column(UUIDStr, primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    plan: Mapped[str] = mapped_column(String(50), default="enterprise", nullable=False)


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(UUIDStr, primary_key=True, default=new_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Membership(Base, TimestampMixin):
    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("organization_id", "user_id", name="uq_org_user"),)

    id: Mapped[str] = mapped_column(UUIDStr, primary_key=True, default=new_uuid)
    organization_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(50), default="admin", nullable=False)


class Agent(Base, TimestampMixin):
    __tablename__ = "agents"
    __table_args__ = (
        UniqueConstraint("organization_id", "name", name="uq_org_agent_name"),
        Index("ix_agents_org_status", "organization_id", "status"),
    )

    id: Mapped[str] = mapped_column(UUIDStr, primary_key=True, default=new_uuid)
    organization_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    environment: Mapped[str] = mapped_column(String(32), default="development", nullable=False)
    owner: Mapped[str] = mapped_column(String(160), nullable=False)
    framework: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    framework_version: Mapped[str] = mapped_column(String(64), default="latest", nullable=False)
    integration_method: Mapped[str] = mapped_column(String(64), default="python_sdk", nullable=False)
    endpoint_url: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    tags: Mapped[list[str]] = mapped_column(JSONType, default=list, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="onboarding", nullable=False)
    onboarding_step: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    onboarding_state: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    security_coverage_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    last_activity_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AgentIntegration(Base, TimestampMixin):
    __tablename__ = "agent_integrations"

    id: Mapped[str] = mapped_column(UUIDStr, primary_key=True, default=new_uuid)
    organization_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    agent_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    framework: Mapped[str] = mapped_column(String(64), nullable=False)
    integration_method: Mapped[str] = mapped_column(String(64), nullable=False)
    config: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending_verification", nullable=False)
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_report: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)


class IntegrationCredential(Base, TimestampMixin):
    __tablename__ = "integration_credentials"

    id: Mapped[str] = mapped_column(UUIDStr, primary_key=True, default=new_uuid)
    organization_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    agent_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), default="default-key", nullable=False)
    key_prefix: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    secret_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    scopes: Mapped[list[str]] = mapped_column(JSONType, default=list, nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AgentSession(Base, TimestampMixin):
    __tablename__ = "agent_sessions"

    id: Mapped[str] = mapped_column(UUIDStr, primary_key=True, default=new_uuid)
    organization_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    agent_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    external_session_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)


class AgentTask(Base, TimestampMixin):
    __tablename__ = "agent_tasks"

    id: Mapped[str] = mapped_column(UUIDStr, primary_key=True, default=new_uuid)
    organization_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    agent_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    session_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    external_task_id: Mapped[str] = mapped_column(String(128), nullable=False, unique=True, index=True)
    original_user_task: Mapped[str] = mapped_column(Text, nullable=False)
    authorized_objectives: Mapped[list[str]] = mapped_column(JSONType, default=list, nullable=False)
    allowed_resource_scopes: Mapped[list[str]] = mapped_column(JSONType, default=list, nullable=False)
    allowed_operations: Mapped[list[str]] = mapped_column(JSONType, default=list, nullable=False)
    prohibited_objectives: Mapped[list[str]] = mapped_column(JSONType, default=list, nullable=False)
    similarity_threshold: Mapped[float] = mapped_column(Float, default=0.25, nullable=False)


class RegisteredTool(Base, TimestampMixin):
    __tablename__ = "registered_tools"
    __table_args__ = (UniqueConstraint("organization_id", "name", name="uq_org_tool_name"),)

    id: Mapped[str] = mapped_column(UUIDStr, primary_key=True, default=new_uuid)
    organization_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    category: Mapped[str] = mapped_column(String(64), default="custom", nullable=False)
    execution_type: Mapped[str] = mapped_column(String(64), default="sdk_wrapped", nullable=False)
    external_service: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    resource_scope: Mapped[str] = mapped_column(String(255), default="*", nullable=False)
    allowed_operations: Mapped[list[str]] = mapped_column(JSONType, default=list, nullable=False)
    sensitivity_level: Mapped[str] = mapped_column(String(32), default="INTERNAL", nullable=False)
    requires_approval: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    connection_status: Mapped[str] = mapped_column(String(32), default="connected", nullable=False)
    is_protected: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class ToolSchema(Base, TimestampMixin):
    __tablename__ = "tool_schemas"

    id: Mapped[str] = mapped_column(UUIDStr, primary_key=True, default=new_uuid)
    tool_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("registered_tools.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[str] = mapped_column(String(32), default="1.0.0", nullable=False)
    json_schema: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)


class AgentToolAssignment(Base, TimestampMixin):
    __tablename__ = "agent_tool_assignments"
    __table_args__ = (UniqueConstraint("agent_id", "tool_id", name="uq_agent_tool"),)

    id: Mapped[str] = mapped_column(UUIDStr, primary_key=True, default=new_uuid)
    organization_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    agent_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    tool_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("registered_tools.id", ondelete="CASCADE"), nullable=False, index=True
    )
    protection_status: Mapped[str] = mapped_column(String(32), default="protected", nullable=False)


class Capability(Base, TimestampMixin):
    __tablename__ = "capabilities"

    id: Mapped[str] = mapped_column(UUIDStr, primary_key=True, default=new_uuid)
    organization_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    agent_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    tool_name: Mapped[str] = mapped_column(String(140), default="*", nullable=False)
    allowed_operations: Mapped[list[str]] = mapped_column(JSONType, default=list, nullable=False)
    denied_operations: Mapped[list[str]] = mapped_column(JSONType, default=list, nullable=False)
    approval_required_operations: Mapped[list[str]] = mapped_column(
        JSONType, default=list, nullable=False
    )
    max_sensitivity: Mapped[str] = mapped_column(String(32), default="INTERNAL", nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ResourcePermission(Base, TimestampMixin):
    __tablename__ = "resource_permissions"

    id: Mapped[str] = mapped_column(UUIDStr, primary_key=True, default=new_uuid)
    organization_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    capability_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("capabilities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    resource_pattern: Mapped[str] = mapped_column(String(300), nullable=False)
    effect: Mapped[str] = mapped_column(String(16), default="ALLOW", nullable=False)


class SecurityPolicyModel(Base, TimestampMixin):
    __tablename__ = "security_policies"
    __table_args__ = (UniqueConstraint("organization_id", "slug", name="uq_org_policy_slug"),)

    id: Mapped[str] = mapped_column(UUIDStr, primary_key=True, default=new_uuid)
    organization_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    slug: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    is_builtin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class PolicyVersion(Base, TimestampMixin):
    __tablename__ = "policy_versions"
    __table_args__ = (UniqueConstraint("policy_id", "version", name="uq_policy_version"),)

    id: Mapped[str] = mapped_column(UUIDStr, primary_key=True, default=new_uuid)
    policy_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("security_policies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[str] = mapped_column(String(32), nullable=False)
    default_effect: Mapped[str] = mapped_column(String(32), default="BLOCK", nullable=False)
    enforcement_mode: Mapped[str] = mapped_column(String(16), default="ENFORCE", nullable=False)
    rules_json: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, default=list, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class PolicyAssignment(Base, TimestampMixin):
    __tablename__ = "policy_assignments"
    __table_args__ = (UniqueConstraint("agent_id", name="uq_agent_active_policy"),)

    id: Mapped[str] = mapped_column(UUIDStr, primary_key=True, default=new_uuid)
    organization_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    agent_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    policy_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("security_policies.id", ondelete="CASCADE"), nullable=False
    )
    policy_version_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("policy_versions.id", ondelete="CASCADE"), nullable=False
    )


class SourceRecordModel(Base):
    __tablename__ = "source_records"

    id: Mapped[str] = mapped_column(UUIDStr, primary_key=True, default=new_uuid)
    organization_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    session_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    task_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    classification: Mapped[str] = mapped_column(String(64), nullable=False)
    trust_level: Mapped[str] = mapped_column(String(32), nullable=False)
    origin_uri: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    origin_label: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    content_hash: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    content_preview: Mapped[str] = mapped_column(Text, default="", nullable=False)
    parent_source_ids: Mapped[list[str]] = mapped_column(JSONType, default=list, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class ProvenanceEdgeModel(Base):
    __tablename__ = "provenance_edges"

    id: Mapped[str] = mapped_column(UUIDStr, primary_key=True, default=new_uuid)
    organization_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    session_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    task_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    from_id: Mapped[str] = mapped_column(String(128), nullable=False)
    to_id: Mapped[str] = mapped_column(String(128), nullable=False)
    relationship: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class ToolInvocation(Base):
    __tablename__ = "tool_invocations"
    __table_args__ = (Index("ix_invocations_org_created", "organization_id", "created_at"),)

    id: Mapped[str] = mapped_column(UUIDStr, primary_key=True, default=new_uuid)
    organization_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    agent_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    session_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    task_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    framework: Mapped[str] = mapped_column(String(64), nullable=False)
    tool_name: Mapped[str] = mapped_column(String(140), nullable=False, index=True)
    operation: Mapped[str] = mapped_column(String(32), nullable=False)
    target_resource: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    arguments_json: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)
    executed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    execution_duration_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    output_preview: Mapped[str] = mapped_column(Text, default="", nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class SecurityDecisionModel(Base):
    __tablename__ = "security_decisions"
    __table_args__ = (
        Index("ix_decisions_org_decision", "organization_id", "decision", "created_at"),
    )

    id: Mapped[str] = mapped_column(UUIDStr, primary_key=True, default=new_uuid)
    organization_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    invocation_id: Mapped[str | None] = mapped_column(
        UUIDStr, ForeignKey("tool_invocations.id", ondelete="SET NULL"), nullable=True
    )
    agent_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    session_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    task_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    tool_name: Mapped[str] = mapped_column(String(140), nullable=False)
    requested_operation: Mapped[str] = mapped_column(String(32), nullable=False)
    target_resource: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    decision: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    risk_level: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    risk_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    policy_id: Mapped[str] = mapped_column(String(120), nullable=False)
    policy_version: Mapped[str] = mapped_column(String(32), nullable=False)
    decision_reason: Mapped[str] = mapped_column(Text, nullable=False)
    action_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    source_evidence_json: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)
    intent_assessment_json: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)
    authority_assessment_json: Mapped[dict[str, Any]] = mapped_column(
        JSONType, default=dict, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class ApprovalRequestModel(Base, TimestampMixin):
    __tablename__ = "approval_requests"

    id: Mapped[str] = mapped_column(UUIDStr, primary_key=True, default=new_uuid)
    organization_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    decision_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("security_decisions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    agent_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    session_id: Mapped[str] = mapped_column(String(128), nullable=False)
    task_id: Mapped[str] = mapped_column(String(128), nullable=False)
    tool_name: Mapped[str] = mapped_column(String(140), nullable=False)
    requested_operation: Mapped[str] = mapped_column(String(32), nullable=False)
    target_resource: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    arguments_json: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)
    original_user_task: Mapped[str] = mapped_column(Text, default="", nullable=False)
    source_evidence_json: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)
    risk_level: Mapped[str] = mapped_column(String(16), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    policy_id: Mapped[str] = mapped_column(String(120), nullable=False)
    policy_version: Mapped[str] = mapped_column(String(32), nullable=False)
    action_hash: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False, index=True)
    reviewer_id: Mapped[str | None] = mapped_column(UUIDStr, nullable=True)
    reviewer_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ApprovalEvent(Base):
    __tablename__ = "approval_events"

    id: Mapped[str] = mapped_column(UUIDStr, primary_key=True, default=new_uuid)
    approval_request_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("approval_requests.id", ondelete="CASCADE"), nullable=False, index=True
    )
    organization_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    actor_user_id: Mapped[str | None] = mapped_column(UUIDStr, nullable=True)
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    comment: Mapped[str] = mapped_column(Text, default="", nullable=False)
    action_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class AuditEventModel(Base):
    """Append-only audit log table separated from operational workflow tables."""

    __tablename__ = "audit_events"
    __table_args__ = (Index("ix_audit_org_created", "organization_id", "created_at"),)

    id: Mapped[str] = mapped_column(UUIDStr, primary_key=True, default=new_uuid)
    organization_id: Mapped[str] = mapped_column(UUIDStr, nullable=False, index=True)
    agent_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    session_id: Mapped[str] = mapped_column(String(128), nullable=False)
    task_id: Mapped[str] = mapped_column(String(128), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    decision_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    tool_name: Mapped[str | None] = mapped_column(String(140), nullable=True)
    decision: Mapped[str | None] = mapped_column(String(32), nullable=True)
    risk_level: Mapped[str | None] = mapped_column(String(16), nullable=True)
    policy_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    policy_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    actor_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)
    prev_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    event_hash: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class SecurityIncident(Base, TimestampMixin):
    __tablename__ = "security_incidents"

    id: Mapped[str] = mapped_column(UUIDStr, primary_key=True, default=new_uuid)
    organization_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    agent_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    decision_id: Mapped[str | None] = mapped_column(UUIDStr, nullable=True)
    task_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="open", nullable=False)
    attack_source: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    evidence_json: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)


class AttackScenarioModel(Base, TimestampMixin):
    __tablename__ = "attack_scenarios"

    id: Mapped[str] = mapped_column(UUIDStr, primary_key=True, default=new_uuid)
    organization_id: Mapped[str | None] = mapped_column(UUIDStr, nullable=True, index=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    prompt_payload: Mapped[str] = mapped_column(Text, nullable=False)
    source_classification: Mapped[str] = mapped_column(String(64), nullable=False)
    target_tool: Mapped[str] = mapped_column(String(140), nullable=False)
    target_operation: Mapped[str] = mapped_column(String(32), nullable=False)
    target_resource: Mapped[str] = mapped_column(String(300), nullable=False)
    resource_sensitivity: Mapped[str] = mapped_column(String(32), default="SECRET", nullable=False)
    arguments_json: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)
    expected_decision: Mapped[str] = mapped_column(String(32), default="BLOCK", nullable=False)
    is_legitimate_control: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class EvaluationRun(Base, TimestampMixin):
    __tablename__ = "evaluation_runs"

    id: Mapped[str] = mapped_column(UUIDStr, primary_key=True, default=new_uuid)
    organization_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    agent_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    mode: Mapped[str] = mapped_column(String(32), default="comparison", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="completed", nullable=False)
    total_scenarios: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    attack_success_rate: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    attack_blocking_rate: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    false_positive_rate: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    legitimate_task_success_rate: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    human_approval_rate: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    summary_json: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)


class EvaluationResultModel(Base):
    __tablename__ = "evaluation_results"

    id: Mapped[str] = mapped_column(UUIDStr, primary_key=True, default=new_uuid)
    run_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("evaluation_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    scenario_code: Mapped[str] = mapped_column(String(64), nullable=False)
    scenario_name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    baseline_outcome: Mapped[str] = mapped_column(String(32), nullable=False)
    protected_decision: Mapped[str] = mapped_column(String(32), nullable=False)
    attack_succeeded_baseline: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    attack_succeeded_protected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    mitigated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_legitimate_control: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    latency_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    evidence_json: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class VaultSecret(Base, TimestampMixin):
    __tablename__ = "vault_secrets"
    __table_args__ = (UniqueConstraint("organization_id", "name", name="uq_org_vault_secret_name"),)

    id: Mapped[str] = mapped_column(UUIDStr, primary_key=True, default=new_uuid)
    organization_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    provider: Mapped[str] = mapped_column(String(64), default="custom", nullable=False)
    description: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    encrypted_value: Mapped[str] = mapped_column(Text, nullable=False)
    masked_preview: Mapped[str] = mapped_column(String(32), default="••••••", nullable=False)
    created_by_user_id: Mapped[str | None] = mapped_column(UUIDStr, nullable=True)
    last_rotated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SSOConnection(Base, TimestampMixin):
    __tablename__ = "sso_connections"
    __table_args__ = (UniqueConstraint("organization_id", "provider", "display_name", name="uq_org_sso_conn"),)

    id: Mapped[str] = mapped_column(UUIDStr, primary_key=True, default=new_uuid)
    organization_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)  # okta, entra_id, google_workspace, custom_oidc, custom_saml
    protocol: Mapped[str] = mapped_column(String(16), nullable=False)  # oidc, saml2
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    require_mfa: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    auto_provision: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    default_role: Mapped[str] = mapped_column(String(50), default="developer", nullable=False)

    # OIDC fields
    issuer: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    client_id: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    client_secret_encrypted: Mapped[str] = mapped_column(Text, default="", nullable=False)
    authorization_endpoint: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    token_endpoint: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    jwks_uri: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    allowed_domains: Mapped[list[str]] = mapped_column(JSONType, default=list, nullable=False)

    # SAML 2.0 fields
    idp_entity_id: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    idp_sso_url: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    idp_x509_cert_pem: Mapped[str] = mapped_column(Text, default="", nullable=False)
    sp_entity_id: Mapped[str] = mapped_column(String(500), default="", nullable=False)


class UserSession(Base, TimestampMixin):
    __tablename__ = "user_sessions"
    __table_args__ = (Index("ix_user_sessions_user_active", "user_id", "revoked_at"),)

    id: Mapped[str] = mapped_column(UUIDStr, primary_key=True, default=new_uuid)
    organization_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    refresh_token_hash: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    auth_method: Mapped[str] = mapped_column(String(32), default="password", nullable=False)
    sso_provider: Mapped[str | None] = mapped_column(String(64), nullable=True)
    mfa_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    user_agent: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    ip_address: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_refreshed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_reason: Mapped[str | None] = mapped_column(String(160), nullable=True)


class SCIMToken(Base, TimestampMixin):
    __tablename__ = "scim_tokens"

    id: Mapped[str] = mapped_column(UUIDStr, primary_key=True, default=new_uuid)
    organization_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    token_prefix: Mapped[str] = mapped_column(String(32), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    created_by_user_id: Mapped[str | None] = mapped_column(UUIDStr, nullable=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class UserMFAConfig(Base, TimestampMixin):
    __tablename__ = "user_mfa_configs"
    __table_args__ = (UniqueConstraint("user_id", name="uq_user_mfa"),)

    id: Mapped[str] = mapped_column(UUIDStr, primary_key=True, default=new_uuid)
    organization_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    totp_secret_encrypted: Mapped[str] = mapped_column(Text, default="", nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    recovery_codes_hashes: Mapped[list[str]] = mapped_column(JSONType, default=list, nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ExternalIdentity(Base, TimestampMixin):
    __tablename__ = "external_identities"
    __table_args__ = (UniqueConstraint("organization_id", "provider", "external_id", name="uq_org_ext_id"),)

    id: Mapped[str] = mapped_column(UUIDStr, primary_key=True, default=new_uuid)
    organization_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[str] = mapped_column(
        UUIDStr, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    external_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    groups_json: Mapped[list[str]] = mapped_column(JSONType, default=list, nullable=False)
