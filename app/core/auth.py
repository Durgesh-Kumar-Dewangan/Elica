"""Authorization. Accounts live in Supabase Auth; each account has a profile row (username, role, display name, BYOK settings) keyed by its Supabase user id. Roles: viewer < analyst < admin."""
import os, re
from fastapi import HTTPException, Request
from ..db import Session, Profile
from . import secrets, supabase_auth

RANK = {"viewer": 1, "analyst": 2, "admin": 3}
OPEN = {"/api/v1/health", "/api/v1/auth/login", "/api/v1/auth/register"}
SELF_SERVICE = ("/api/v1/auth/password", "/api/v1/auth/profile", "/api/v1/auth/byok")
ADMIN_USERNAME = "admin"
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "admin@elica.app")

def is_prod(): return bool(os.getenv("VERCEL") or os.getenv("RAILWAY_ENVIRONMENT") or os.getenv("RAILWAY_PROJECT_ID") or os.getenv("REQUIRE_SECRETS") == "1")
def _admin_password():
    pw = os.getenv("ADMIN_PASSWORD")
    if not pw:
        if is_prod(): raise RuntimeError("ADMIN_PASSWORD must be set in production")
        return "admin123"
    if is_prod() and len(pw) < 8: raise RuntimeError("ADMIN_PASSWORD must be at least 8 characters in production")
    return pw

def ensure_profile(user: dict) -> Profile:
    """Profile for a Supabase user; accounts first seen here start as viewers."""
    with Session() as db:
        p = db.get(Profile, user["id"])
        if p is None:
            name = (user.get("user_metadata") or {}).get("username") or f"user-{user['id'][:8]}"
            if db.query(Profile).filter_by(username=name).first(): name = f"user-{user['id'][:8]}"
            p = Profile(id=user["id"], username=name, email=user.get("email") or "", role="viewer")
            db.add(p); db.commit()
        return p

def _token(request: Request) -> str:
    h = request.headers.get("authorization", "")
    return h[7:] if h.startswith("Bearer ") else ""

def identity(request: Request) -> dict | None:
    token = _token(request)
    user = supabase_auth.verify_token(token) if token else None
    if not user: return None
    p = ensure_profile(user)
    return {"id": p.id, "u": p.username, "r": p.role, "email": p.email, "token": token}

def current(request: Request) -> dict:
    d = identity(request)
    if not d: raise HTTPException(401, "authentication required")
    return d

def stored_byok(request: Request) -> dict | None:
    """The user's saved key: used only after the server's free keys, as the BYOK fallback."""
    d = identity(request)
    if not d: return None
    with Session() as db: p = db.get(Profile, d["id"])
    if not p or not p.byok_key: return None
    return {"provider": p.byok_provider, "key": secrets.decrypt(p.byok_key), "model": p.byok_model or None}

def guard(request: Request):
    p = request.url.path
    if not p.startswith("/api/v1") or p in OPEN: return
    d = identity(request)
    if not d: raise HTTPException(401, "authentication required")
    if p.startswith("/api/v1/analysis/") or p.startswith(SELF_SERVICE): need = "viewer"
    elif re.search(r"/(approve|apply)$|/auth/users", p) or (request.method != "GET" and "/settings/" in p): need = "admin"
    else: need = "viewer" if request.method == "GET" else "analyst"
    if RANK.get(d["r"], 0) < RANK[need]: raise HTTPException(403, f"role '{d['r']}' cannot do this; needs '{need}'")

def ensure_admin():
    password = _admin_password()   # fail fast on a misconfigured production deploy
    if not supabase_auth.configured(): return
    with Session() as db:
        if db.query(Profile).filter_by(username=ADMIN_USERNAME).first(): return
    status, body = supabase_auth.create_confirmed_user(ADMIN_EMAIL, password, ADMIN_USERNAME)
    if status == 200 and body.get("id"): user = body
    else:
        status, body = supabase_auth.sign_in(ADMIN_EMAIL, password)
        if status != 200: return
        user = body.get("user") or {}
    with Session() as db:
        db.merge(Profile(id=user["id"], username=ADMIN_USERNAME, email=ADMIN_EMAIL, role="admin")); db.commit()
