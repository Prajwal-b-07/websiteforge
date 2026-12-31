"""
Authenticated AES-256-GCM secret encryption for storing Gemini API keys at rest.
- Derives a 256-bit key from AI_ENCRYPTION_MASTER_KEY (or SECRET_KEY in local dev only).
- Fails securely in production if AI_ENCRYPTION_MASTER_KEY is missing or weak.
- Supports key versioning (`v1:<nonce_b64>:<ct_b64>`) and master-key rotation.
- Never logs or returns raw plaintext secrets outside backend provider calls.
"""

import base64
import hashlib
import os
from typing import Optional

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.config import settings


class SecretEncryptionError(RuntimeError):
    """Raised when encryption configuration is missing or ciphertext cannot be verified."""


def _derive_aes_key(raw_secret: str) -> bytes:
    if not raw_secret or len(raw_secret.strip()) < 16:
        raise SecretEncryptionError(
            "AI_ENCRYPTION_MASTER_KEY must be configured with at least 16 characters."
        )
    return hashlib.sha256(raw_secret.strip().encode("utf-8")).digest()


def _get_primary_master_secret() -> str:
    if settings.AI_ENCRYPTION_MASTER_KEY.strip():
        return settings.AI_ENCRYPTION_MASTER_KEY.strip()
    if settings.is_production:
        raise SecretEncryptionError(
            "AI_ENCRYPTION_MASTER_KEY is required in production to encrypt/decrypt API keys."
        )
    return f"dev-ai-master::{settings.SECRET_KEY}"


def mask_api_key(raw_key: str) -> str:
    """Return a safe masked representation (e.g. 'AIza••••7x9Q') without exposing the secret."""
    cleaned = (raw_key or "").strip()
    if len(cleaned) <= 8:
        return "••••"
    return f"{cleaned[:4]}••••{cleaned[-4:]}"


def encrypt_secret(plaintext: str, key_version: Optional[str] = None) -> tuple[str, str]:
    """Encrypt a secret using AES-256-GCM. Returns (versioned_ciphertext, key_version)."""
    cleaned = (plaintext or "").strip()
    if not cleaned:
        raise SecretEncryptionError("Cannot encrypt an empty API key.")
    version = key_version or settings.AI_ENCRYPTION_KEY_VERSION or "v1"
    aes_key = _derive_aes_key(_get_primary_master_secret())
    nonce = os.urandom(12)
    aad = version.encode("utf-8")
    ct = AESGCM(aes_key).encrypt(nonce, cleaned.encode("utf-8"), aad)
    payload = (
        f"{version}:"
        f"{base64.urlsafe_b64encode(nonce).decode('ascii')}:"
        f"{base64.urlsafe_b64encode(ct).decode('ascii')}"
    )
    return payload, version


def decrypt_secret(ciphertext: str) -> str:
    """Decrypt a versioned AES-256-GCM secret, trying previous master key during rotation."""
    parts = (ciphertext or "").split(":", 2)
    if len(parts) != 3:
        raise SecretEncryptionError("Malformed encrypted secret format.")
    version, nonce_b64, ct_b64 = parts
    try:
        nonce = base64.urlsafe_b64decode(nonce_b64.encode("ascii"))
        ct = base64.urlsafe_b64decode(ct_b64.encode("ascii"))
    except Exception as exc:
        raise SecretEncryptionError("Invalid base64 in encrypted secret.") from exc

    aad = version.encode("utf-8")
    candidates = [_get_primary_master_secret()]
    if settings.AI_ENCRYPTION_PREVIOUS_KEY.strip():
        candidates.append(settings.AI_ENCRYPTION_PREVIOUS_KEY.strip())

    for candidate in candidates:
        try:
            aes_key = _derive_aes_key(candidate)
            pt = AESGCM(aes_key).decrypt(nonce, ct, aad)
            return pt.decode("utf-8")
        except Exception:
            continue

    raise SecretEncryptionError("Failed to decrypt API key with configured master key(s).")


def rotate_ciphertext(ciphertext: str, new_version: Optional[str] = None) -> tuple[str, str]:
    """Re-encrypt an existing ciphertext under the current primary master key."""
    plaintext = decrypt_secret(ciphertext)
    return encrypt_secret(plaintext, key_version=new_version)
