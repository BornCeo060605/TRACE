"""Encrypted secret vault & post-ALLOW credential brokering for TRACE SaaS."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from collections.abc import Iterable

from app.core.config import get_settings
from app.db.models import VaultSecret
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


def _derive_org_keys(organization_id: str) -> tuple[bytes, bytes]:
    settings = get_settings()
    pepper = settings.credential_hmac_pepper.encode("utf-8")
    enc_key = hmac.new(pepper, f"trace-vault-enc:{organization_id}".encode(), hashlib.sha256).digest()
    mac_key = hmac.new(pepper, f"trace-vault-mac:{organization_id}".encode(), hashlib.sha256).digest()
    return enc_key, mac_key


def _xor_keystream(enc_key: bytes, nonce: bytes, data: bytes) -> bytes:
    output = bytearray(len(data))
    counter = 0
    offset = 0
    while offset < len(data):
        block_input = nonce + counter.to_bytes(4, "big")
        keystream = hmac.new(enc_key, block_input, hashlib.sha256).digest()
        chunk_len = min(len(keystream), len(data) - offset)
        for i in range(chunk_len):
            output[offset + i] = data[offset + i] ^ keystream[i]
        offset += chunk_len
        counter += 1
    return bytes(output)


def encrypt_vault_secret(organization_id: str, plaintext: str) -> str:
    """Encrypt a secret using Encrypt-then-MAC (HMAC-SHA256 CTR + HMAC-SHA256 tag)."""
    if not plaintext:
        raise ValueError("Secret value cannot be empty.")
    enc_key, mac_key = _derive_org_keys(organization_id)
    nonce = secrets.token_bytes(16)
    ciphertext = _xor_keystream(enc_key, nonce, plaintext.encode("utf-8"))
    tag = hmac.new(mac_key, nonce + ciphertext, hashlib.sha256).digest()
    packed = base64.urlsafe_b64encode(nonce + tag + ciphertext).decode("ascii")
    return f"v1:{packed}"


def decrypt_vault_secret(organization_id: str, encrypted_token: str) -> str:
    """Verify authenticity and decrypt an organization vault secret (fail-closed)."""
    if not encrypted_token.startswith("v1:"):
        raise ValueError("Unsupported vault ciphertext version.")
    raw = base64.urlsafe_b64decode(encrypted_token[3:].encode("ascii"))
    if len(raw) < 49:
        raise ValueError("Malformed vault ciphertext payload.")
    nonce = raw[:16]
    tag = raw[16:48]
    ciphertext = raw[48:]
    enc_key, mac_key = _derive_org_keys(organization_id)
    expected_tag = hmac.new(mac_key, nonce + ciphertext, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected_tag):
        raise ValueError("Vault secret authentication tag mismatch.")
    return _xor_keystream(enc_key, nonce, ciphertext).decode("utf-8")


def mask_secret_preview(plaintext: str) -> str:
    """Return a non-recoverable display mask (never expose prefix or full key)."""
    if len(plaintext) <= 6:
        return "••••••"
    return f"••••{plaintext[-4:]}"


async def resolve_vault_secrets(
    db: AsyncSession,
    organization_id: str,
    secret_names: Iterable[str],
) -> dict[str, str]:
    """Decrypt requested secrets ONLY after gateway authorization allows execution."""
    names = [str(name).strip() for name in secret_names if str(name).strip()]
    if not names:
        return {}
    rows = (
        await db.execute(
            select(VaultSecret).where(
                VaultSecret.organization_id == organization_id,
                VaultSecret.name.in_(names),
            )
        )
    ).scalars().all()
    resolved: dict[str, str] = {}
    for row in rows:
        resolved[row.name] = decrypt_vault_secret(organization_id, row.encrypted_value)
    return resolved


def extract_vault_secret_names(data: object) -> list[str]:
    """Recursively find vault://SECRET_NAME placeholders in tool arguments."""
    found: list[str] = []
    if isinstance(data, str):
        if data.startswith("vault://") and len(data) > 8:
            found.append(data[8:].strip())
    elif isinstance(data, dict):
        for val in data.values():
            found.extend(extract_vault_secret_names(val))
    elif isinstance(data, (list, tuple)):
        for item in data:
            found.extend(extract_vault_secret_names(item))
    return list(dict.fromkeys(found))


def inject_vault_secrets(data: object, resolved: dict[str, str]) -> object:
    """Substitute vault://SECRET_NAME placeholders with decrypted credentials right before execution."""
    if isinstance(data, str):
        if data.startswith("vault://") and len(data) > 8:
            key = data[8:].strip()
            if key not in resolved:
                raise KeyError(f"Vault secret '{key}' is not configured in TRACE Secret Vault.")
            return resolved[key]
        return data
    if isinstance(data, dict):
        return {k: inject_vault_secrets(v, resolved) for k, v in data.items()}
    if isinstance(data, list):
        return [inject_vault_secrets(v, resolved) for v in data]
    return data


def scrub_secret_values(output: object, resolved: dict[str, str]) -> object:
    """Ensure decrypted vault secret values never leak into tool outputs or audit records."""
    if not resolved:
        return output
    secrets_list = [v for v in resolved.values() if v]
    if isinstance(output, str):
        cleaned = output
        for secret in secrets_list:
            cleaned = cleaned.replace(secret, mask_secret_preview(secret))
        return cleaned
    if isinstance(output, dict):
        return {k: scrub_secret_values(v, resolved) for k, v in output.items()}
    if isinstance(output, list):
        return [scrub_secret_values(v, resolved) for v in output]
    return output
