"""Encryption at rest for user-supplied AI keys (BYOK). Fernet, with the key derived from BYOK_ENCRYPTION_KEY or SECRET_KEY."""
import base64, hashlib, os
from cryptography.fernet import Fernet, InvalidToken

_PREFIX = "enc:v1:"


def _is_production() -> bool:
    return bool(os.getenv("VERCEL") or os.getenv("RAILWAY_ENVIRONMENT") or os.getenv("RAILWAY_PROJECT_ID") or os.getenv("REQUIRE_SECRETS") == "1")


def _fernet() -> Fernet:
    material = os.getenv("BYOK_ENCRYPTION_KEY") or os.getenv("SECRET_KEY")
    if not material:
        if _is_production(): raise RuntimeError("BYOK_ENCRYPTION_KEY or SECRET_KEY must be set in production")
        material = "dev-only-byok-key"
    digest = hashlib.sha256(material.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt(plain: str) -> str:
    if not plain: return ""
    return _PREFIX + _fernet().encrypt(plain.encode()).decode()


def decrypt(stored: str) -> str:
    if not stored: return ""
    if not stored.startswith(_PREFIX): return stored   # rows saved before encryption was added
    try:
        return _fernet().decrypt(stored[len(_PREFIX):].encode()).decode()
    except InvalidToken:
        return ""
