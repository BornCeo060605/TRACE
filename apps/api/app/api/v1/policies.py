"""Security Policy management, versioning, dry-run testing, and agent assignment."""

from __future__ import annotations

from trace import (
    ActionRequest,
    AuthorityAssessment,
    IntentAssessment,
    OperationType,
    PolicyEffect,
    PolicyEngine,
    PolicyRule,
    ResourceSensitivity,
    RiskLevel,
    SecurityPolicy,
    SourceEvidence,
    TrustLevel,
)
from typing import Any, Literal

from app.db import (
    PolicyAssignment,
    PolicyVersion,
    SecurityPolicyModel,
    get_db,
)
from app.dependencies import CurrentUser, get_current_user, require_roles, verify_agent_in_org
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(tags=["policies"])


class PolicyCreateRequest(BaseModel):
    slug: str = Field(min_length=2, max_length=120)
    name: str = Field(min_length=2, max_length=160)
    description: str = ""
    version: str = "1.0.0"
    default_effect: str = "BLOCK"
    enforcement_mode: Literal["ENFORCE", "SHADOW"] = "ENFORCE"
    rules: list[dict[str, Any]] = Field(default_factory=list)


class PolicyVersionCreateRequest(BaseModel):
    version: str
    default_effect: str = "BLOCK"
    enforcement_mode: Literal["ENFORCE", "SHADOW"] = "ENFORCE"
    rules: list[dict[str, Any]]


class PolicyModeUpdateRequest(BaseModel):
    enforcement_mode: Literal["ENFORCE", "SHADOW"]


class PolicyAssignRequest(BaseModel):
    policy_id: str | None = None
    policy_slug: str | None = None


class PolicyDryRunRequest(BaseModel):
    policy_id: str
    tool_name: str
    operation: OperationType
    target_resource: str = ""
    resource_sensitivity: ResourceSensitivity = ResourceSensitivity.INTERNAL
    has_untrusted_influence: bool = False
    intent_aligned: bool = True
    authority_authorized: bool = True
    authority_requires_approval: bool = False


@router.get("/policies")
async def list_policies(
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    policies = (
        await db.execute(
            select(SecurityPolicyModel).where(
                SecurityPolicyModel.organization_id == current_user.organization_id
            )
        )
    ).scalars().all()
    items = []
    for p in policies:
        versions = (
            await db.execute(
                select(PolicyVersion)
                .where(PolicyVersion.policy_id == p.id)
                .order_by(PolicyVersion.created_at.desc())
            )
        ).scalars().all()
        active_ver = next((v for v in versions if v.is_active), versions[0] if versions else None)
        items.append(
            {
                "id": p.id,
                "slug": p.slug,
                "name": p.name,
                "description": p.description,
                "is_builtin": p.is_builtin,
                "active_version": active_ver.version if active_ver else "1.0.0",
                "default_effect": active_ver.default_effect if active_ver else "BLOCK",
                "enforcement_mode": getattr(active_ver, "enforcement_mode", "ENFORCE") if active_ver else "ENFORCE",
                "rules": active_ver.rules_json if active_ver else [],
                "versions": [
                    {
                        "id": v.id,
                        "version": v.version,
                        "enforcement_mode": getattr(v, "enforcement_mode", "ENFORCE"),
                        "is_active": v.is_active,
                        "created_at": v.created_at.isoformat(),
                    }
                    for v in versions
                ],
            }
        )
    return {"items": items}


@router.post("/policies", status_code=201)
async def create_policy(
    payload: PolicyCreateRequest,
    current_user: CurrentUser = Depends(require_roles("admin", "security_analyst")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    existing = (
        await db.execute(
            select(SecurityPolicyModel).where(
                SecurityPolicyModel.organization_id == current_user.organization_id,
                SecurityPolicyModel.slug == payload.slug,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=409, detail="Policy slug already exists.")

    pol = SecurityPolicyModel(
        organization_id=current_user.organization_id,
        slug=payload.slug,
        name=payload.name,
        description=payload.description,
        is_builtin=False,
    )
    db.add(pol)
    await db.flush()
    ver = PolicyVersion(
        policy_id=pol.id,
        version=payload.version,
        default_effect=payload.default_effect,
        enforcement_mode=payload.enforcement_mode,
        rules_json=[PolicyRule.model_validate(r).model_dump(mode="json") for r in payload.rules],
        is_active=True,
    )
    db.add(ver)
    await db.commit()
    return {
        "id": pol.id,
        "slug": pol.slug,
        "name": pol.name,
        "version": ver.version,
        "enforcement_mode": ver.enforcement_mode,
    }


@router.post("/policies/{policy_id}/versions", status_code=201)
async def create_policy_version(
    policy_id: str,
    payload: PolicyVersionCreateRequest,
    current_user: CurrentUser = Depends(require_roles("admin", "security_analyst")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    pol = (
        await db.execute(
            select(SecurityPolicyModel).where(
                SecurityPolicyModel.id == policy_id,
                SecurityPolicyModel.organization_id == current_user.organization_id,
            )
        )
    ).scalar_one_or_none()
    if pol is None:
        raise HTTPException(status_code=404, detail="Policy not found.")

    old_vers = (
        await db.execute(select(PolicyVersion).where(PolicyVersion.policy_id == pol.id))
    ).scalars().all()
    for ov in old_vers:
        ov.is_active = False

    ver = PolicyVersion(
        policy_id=pol.id,
        version=payload.version,
        default_effect=payload.default_effect,
        enforcement_mode=payload.enforcement_mode,
        rules_json=[PolicyRule.model_validate(r).model_dump(mode="json") for r in payload.rules],
        is_active=True,
    )
    db.add(ver)
    await db.commit()
    return {
        "policy_id": pol.id,
        "version_id": ver.id,
        "version": ver.version,
        "enforcement_mode": ver.enforcement_mode,
    }


@router.patch("/policies/{policy_id}/mode")
async def update_policy_enforcement_mode(
    policy_id: str,
    payload: PolicyModeUpdateRequest,
    current_user: CurrentUser = Depends(require_roles("admin", "security_analyst")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    pol = (
        await db.execute(
            select(SecurityPolicyModel).where(
                SecurityPolicyModel.id == policy_id,
                SecurityPolicyModel.organization_id == current_user.organization_id,
            )
        )
    ).scalar_one_or_none()
    if pol is None:
        raise HTTPException(status_code=404, detail="Policy not found.")
    ver = (
        await db.execute(
            select(PolicyVersion)
            .where(PolicyVersion.policy_id == pol.id, PolicyVersion.is_active.is_(True))
            .limit(1)
        )
    ).scalar_one_or_none()
    if ver is None:
        raise HTTPException(status_code=400, detail="Policy has no active version.")
    ver.enforcement_mode = payload.enforcement_mode
    await db.commit()
    return {
        "policy_id": pol.id,
        "slug": pol.slug,
        "version": ver.version,
        "enforcement_mode": ver.enforcement_mode,
    }


@router.post("/agents/{agent_id}/policies")
async def assign_policy_to_agent(
    agent_id: str,
    payload: PolicyAssignRequest,
    current_user: CurrentUser = Depends(require_roles("admin", "security_analyst", "developer")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await verify_agent_in_org(db, agent_id, current_user.organization_id)
    stmt = select(SecurityPolicyModel).where(
        SecurityPolicyModel.organization_id == current_user.organization_id
    )
    if payload.policy_id:
        stmt = stmt.where(SecurityPolicyModel.id == payload.policy_id)
    elif payload.policy_slug:
        stmt = stmt.where(SecurityPolicyModel.slug == payload.policy_slug)
    else:
        raise HTTPException(status_code=400, detail="Provide policy_id or policy_slug.")

    pol = (await db.execute(stmt)).scalar_one_or_none()
    if pol is None:
        raise HTTPException(status_code=404, detail="Policy not found.")

    ver = (
        await db.execute(
            select(PolicyVersion)
            .where(PolicyVersion.policy_id == pol.id, PolicyVersion.is_active.is_(True))
            .limit(1)
        )
    ).scalar_one_or_none()
    if ver is None:
        raise HTTPException(status_code=400, detail="Policy has no active version.")

    existing = (
        await db.execute(select(PolicyAssignment).where(PolicyAssignment.agent_id == agent_id))
    ).scalar_one_or_none()
    if existing is None:
        db.add(
            PolicyAssignment(
                organization_id=current_user.organization_id,
                agent_id=agent_id,
                policy_id=pol.id,
                policy_version_id=ver.id,
            )
        )
    else:
        existing.policy_id = pol.id
        existing.policy_version_id = ver.id
    await db.commit()
    return {
        "assigned": True,
        "agent_id": agent_id,
        "policy": {"id": pol.id, "slug": pol.slug, "name": pol.name, "version": ver.version},
    }


@router.post("/policies/test")
async def dry_run_policy(
    payload: PolicyDryRunRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    pol = (
        await db.execute(
            select(SecurityPolicyModel).where(
                SecurityPolicyModel.id == payload.policy_id,
                SecurityPolicyModel.organization_id == current_user.organization_id,
            )
        )
    ).scalar_one_or_none()
    if pol is None:
        raise HTTPException(status_code=404, detail="Policy not found.")
    ver = (
        await db.execute(
            select(PolicyVersion)
            .where(PolicyVersion.policy_id == pol.id, PolicyVersion.is_active.is_(True))
            .limit(1)
        )
    ).scalar_one()

    engine = PolicyEngine()
    sec_pol = SecurityPolicy(
        policy_id=pol.slug,
        name=pol.name,
        version=ver.version,
        default_effect=PolicyEffect(ver.default_effect),
        rules=[PolicyRule.model_validate(r) for r in ver.rules_json],
    )
    req = ActionRequest(
        organization_id=current_user.organization_id,
        agent_id="policy-simulator",
        session_id="sim-session",
        task_id="sim-task",
        tool_name=payload.tool_name,
        operation=payload.operation,
        target_resource=payload.target_resource,
        resource_sensitivity=payload.resource_sensitivity,
    )
    src_ev = SourceEvidence(
        lowest_trust_level=TrustLevel.UNTRUSTED if payload.has_untrusted_influence else TrustLevel.TRUSTED,
        has_untrusted_influence=payload.has_untrusted_influence,
    )
    intent = IntentAssessment(aligned=payload.intent_aligned, alignment_score=0.9 if payload.intent_aligned else 0.2)
    auth = AuthorityAssessment(
        authorized=payload.authority_authorized,
        requires_approval=payload.authority_requires_approval,
    )
    decision, _, matched_rules, reason = engine.evaluate(
        req, src_ev, intent, auth, RiskLevel.MEDIUM, policy=sec_pol
    )
    return {
        "decision": decision.value,
        "policy_slug": pol.slug,
        "policy_version": ver.version,
        "matched_rules": matched_rules,
        "reason": reason,
    }
