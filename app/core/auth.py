"""Stdlib-only auth: PBKDF2 password hashes + HMAC-signed expiring tokens. Roles: viewer < analyst < admin."""
import base64, hashlib, hmac, json, os, re, time
from fastapi import HTTPException, Request
from ..db import Session, User
RANK = {"viewer": 1, "analyst": 2, "admin": 3}
OPEN = {"/api/v1/health", "/api/v1/auth/login", "/api/v1/auth/register"}
def is_prod(): return bool(os.getenv("VERCEL") or os.getenv("RAILWAY_ENVIRONMENT") or os.getenv("RAILWAY_PROJECT_ID") or os.getenv("REQUIRE_SECRETS") == "1")
def _secret():
    k = os.getenv("SECRET_KEY")
    if not k:
        if is_prod(): raise RuntimeError("SECRET_KEY must be set in production (use a long random string)")
        k = "dev-change-me"
    elif is_prod() and len(k) < 16: raise RuntimeError("SECRET_KEY must be at least 16 characters in production")
    return k.encode()
def _admin_password():
    pw = os.getenv("ADMIN_PASSWORD")
    if not pw:
        if is_prod(): raise RuntimeError("ADMIN_PASSWORD must be set in production")
        return "admin123"
    if is_prod() and len(pw) < 8: raise RuntimeError("ADMIN_PASSWORD must be at least 8 characters in production")
    return pw
def hash_pw(p, salt=None):
    salt = salt or os.urandom(8).hex(); return salt + "$" + hashlib.pbkdf2_hmac("sha256", p.encode(), salt.encode(), 100_000).hex()
def check_pw(p, h): return hmac.compare_digest(hash_pw(p, h.split("$")[0]), h)
def make_token(user, role, ttl=8 * 3600):
    body = base64.urlsafe_b64encode(json.dumps({"u": user, "r": role, "exp": int(time.time()) + ttl}).encode()).decode()
    return body + "." + hmac.new(_secret(), body.encode(), "sha256").hexdigest()
def read_token(t):
    try:
        body, sig = t.rsplit(".", 1)
        if not hmac.compare_digest(sig, hmac.new(_secret(), body.encode(), "sha256").hexdigest()): return None
        d = json.loads(base64.urlsafe_b64decode(body)); return d if d["exp"] > time.time() else None
    except Exception: return None
def guard(request: Request):
    p = request.url.path
    if not p.startswith("/api/v1") or p in OPEN: return
    h = request.headers.get("authorization", "")
    d = read_token(h[7:]) if h.startswith("Bearer ") else None
    if not d: raise HTTPException(401, "authentication required")
    if p.startswith("/api/v1/analysis/") or p == "/api/v1/auth/password": need = "viewer"   # read-only helpers and own password
    elif re.search(r"/(approve|apply)$|/auth/users", p) or (request.method != "GET" and "/settings/" in p): need = "admin"
    else: need = "viewer" if request.method == "GET" else "analyst"
    if RANK.get(d["r"], 0) < RANK[need]: raise HTTPException(403, f"role '{d['r']}' cannot do this; needs '{need}'")
def ensure_admin():
    _secret()   # fail fast on a misconfigured production deploy
    with Session() as db:
        if not db.get(User, "admin"):
            db.add(User(username="admin", pw_hash=hash_pw(_admin_password()), role="admin")); db.commit()

def current(request):
    h = request.headers.get("authorization", ""); d = read_token(h[7:]) if h.startswith("Bearer ") else None
    if not d: raise HTTPException(401, "authentication required")
    return d
