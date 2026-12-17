"""Authentication and organization session endpoints."""

from __future__ import annotations

from app.core.security import create_access_token, hash_password, verify_password
from app.db import Membership, Organization, User, get_db
from app.dependencies import CurrentUser, get_current_user
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=8, max_length=128)
    organization_name: str = Field(min_length=2, max_length=160)


@router.post("/login")
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db)) -> dict:
    user = (await db.execute(select(User).where(User.email == payload.email))).scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password."
        )
    row = (
        await db.execute(
            select(Membership, Organization)
            .join(Organization, Organization.id == Membership.organization_id)
            .where(Membership.user_id == user.id)
            .limit(1)
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=403, detail="User has no organization membership.")
    mem, org = row
    token = create_access_token(
        user_id=user.id, email=user.email, organization_id=org.id, role=mem.role
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "organization_id": org.id,
            "organization_name": org.name,
            "role": mem.role,
        },
    }


@router.post("/register", status_code=201)
async def register(payload: RegisterRequest, db: AsyncSession = Depends(get_db)) -> dict:
    exists = (await db.execute(select(User).where(User.email == payload.email))).scalar_one_or_none()
    if exists is not None:
        raise HTTPException(status_code=409, detail="Email is already registered.")

    slug = payload.organization_name.lower().replace(" ", "-")[:100]
    org = (await db.execute(select(Organization).where(Organization.slug == slug))).scalar_one_or_none()
    if org is None:
        org = Organization(name=payload.organization_name, slug=slug)
        db.add(org)
        await db.flush()

    user = User(
        email=payload.email,
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    await db.flush()
    mem = Membership(organization_id=org.id, user_id=user.id, role="admin")
    db.add(mem)
    await db.commit()

    token = create_access_token(
        user_id=user.id, email=user.email, organization_id=org.id, role="admin"
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "organization_id": org.id,
            "organization_name": org.name,
            "role": "admin",
        },
    }


@router.get("/me")
async def me(current_user: CurrentUser = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict:
    org = (
        await db.execute(select(Organization).where(Organization.id == current_user.organization_id))
    ).scalar_one()
    return {
        "id": current_user.user_id,
        "email": current_user.email,
        "full_name": current_user.full_name,
        "organization_id": current_user.organization_id,
        "organization_name": org.name,
        "role": current_user.role,
    }
