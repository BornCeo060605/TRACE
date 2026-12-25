"""Secret Vault & credential brokering endpoints (admin-managed, never returns plaintext)."""

from __future__ import annotations

from datetime import UTC, datetime

from app.db import VaultSecret, get_db
from app.dependencies import CurrentUser, get_current_user, require_roles
from app.services.gateway_service import append_db_audit_event
from app.services.vault_service import encrypt_vault_secret, mask_secret_preview
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/vault", tags=["vault"])


class VaultSecretCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120, pattern=r"^[A-Za-z0-9_.\-]+$")
    value: str = Field(min_length=4, max_length=4096)
    provider: str = Field(default="custom", max_length=64)
    description: str = Field(default="", max_length=300)


@router.get("/secrets")
async def list_vault_secrets(
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    rows = (
        await db.execute(
            select(VaultSecret)
            .where(VaultSecret.organization_id == current_user.organization_id)
            .order_by(VaultSecret.created_at.desc())
        )
    ).scalars().all()
    return {
        "items": [
            {
                "id": s.id,
                "name": s.name,
                "provider": s.provider,
                "description": s.description,
                "masked_preview": s.masked_preview,
                "created_by_user_id": s.created_by_user_id,
                "last_rotated_at": s.last_rotated_at.isoformat() if s.last_rotated_at else None,
                "created_at": s.created_at.isoformat(),
            }
            for s in rows
        ]
    }


@router.post("/secrets", status_code=status.HTTP_201_CREATED)
async def upsert_vault_secret(
    payload: VaultSecretCreateRequest,
    current_user: CurrentUser = Depends(require_roles("admin", "security_analyst")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    existing = (
        await db.execute(
            select(VaultSecret).where(
                VaultSecret.organization_id == current_user.organization_id,
                VaultSecret.name == payload.name,
            )
        )
    ).scalar_one_or_none()
    encrypted = encrypt_vault_secret(current_user.organization_id, payload.value)
    masked = mask_secret_preview(payload.value)
    now = datetime.now(UTC)
    if existing is not None:
        existing.encrypted_value = encrypted
        existing.masked_preview = masked
        existing.provider = payload.provider
        existing.description = payload.description
        existing.last_rotated_at = now
        secret_row = existing
        action = "VAULT_SECRET_ROTATED"
    else:
        secret_row = VaultSecret(
            organization_id=current_user.organization_id,
            name=payload.name,
            provider=payload.provider,
            description=payload.description,
            encrypted_value=encrypted,
            masked_preview=masked,
            created_by_user_id=current_user.user_id,
            last_rotated_at=now,
        )
        db.add(secret_row)
        action = "VAULT_SECRET_CREATED"
    await db.flush()
    await append_db_audit_event(
        db,
        organization_id=current_user.organization_id,
        agent_id="vault",
        session_id="admin-vault",
        task_id=secret_row.name,
        event_type=action,
        decision="ALLOW",
        actor_id=current_user.user_id,
        payload={"secret_id": secret_row.id, "secret_name": secret_row.name, "provider": secret_row.provider},
    )
    await db.commit()
    return {
        "id": secret_row.id,
        "name": secret_row.name,
        "provider": secret_row.provider,
        "description": secret_row.description,
        "masked_preview": secret_row.masked_preview,
        "last_rotated_at": now.isoformat(),
    }


@router.delete("/secrets/{secret_id}")
async def delete_vault_secret(
    secret_id: str,
    current_user: CurrentUser = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    row = (
        await db.execute(
            select(VaultSecret).where(
                VaultSecret.id == secret_id,
                VaultSecret.organization_id == current_user.organization_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Vault secret not found.")
    name = row.name
    await db.delete(row)
    await append_db_audit_event(
        db,
        organization_id=current_user.organization_id,
        agent_id="vault",
        session_id="admin-vault",
        task_id=name,
        event_type="VAULT_SECRET_DELETED",
        decision="ALLOW",
        actor_id=current_user.user_id,
        payload={"secret_id": secret_id, "secret_name": name},
    )
    await db.commit()
    return {"deleted": True, "id": secret_id, "name": name}
