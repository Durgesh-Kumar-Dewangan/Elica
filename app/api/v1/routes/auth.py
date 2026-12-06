import re
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from app.db import Session, Profile
from app.core import auth, supabase_auth, secrets as byok_crypto
from app.repositories import log

router = APIRouter()
USERNAME_PATTERN = r"[A-Za-z0-9_.-]{3,32}"
EMAIL_PATTERN = r"[^@\s]+@[^@\s]+\.[^@\s]+"
BYOK_PROVIDERS = ("groq", "gemini")

class LoginBody(BaseModel):
    username: str; password: str
class RegisterBody(BaseModel):
    username: str; email: str; password: str
class AccountBody(RegisterBody):
    role: str = "viewer"
class PasswordBody(BaseModel):
    old: str; new: str
class ProfileBody(BaseModel):
    display_name: str = ""
class ByokBody(BaseModel):
    provider: str; key: str; model: str = ""

def _view(p: Profile) -> dict:
    byok = {"provider": p.byok_provider, "model": p.byok_model, "key_hint": "..." + byok_crypto.decrypt(p.byok_key)[-4:]} if p.byok_key else None
    return {"username": p.username, "email": p.email, "role": p.role, "display_name": p.display_name or "", "byok": byok}

def _signed_in(token: str, role: str, username: str) -> dict:
    return {"token": token, "role": role, "username": username}

def _create_account(username: str, email: str, password: str, role: str) -> Profile:
    status, body = supabase_auth.create_confirmed_user(email, password, username)
    if status != 200 or not body.get("id"):
        msg = supabase_auth.error_message(body)
        if status in (400, 422) and re.search(r"already|registered", msg, re.I): raise HTTPException(409, "an account with this email already exists")
        if status in (400, 422): raise HTTPException(422, msg or "could not create the account")
        raise HTTPException(502, "authentication service error")
    with Session() as db:
        p = Profile(id=body["id"], username=username, email=email, role=role)
        db.add(p); log(db, f"user {username} ({role}) created")
        try: db.commit()
        except IntegrityError: db.rollback(); raise HTTPException(409, "username is taken")
    return p

@router.post("/api/v1/auth/login")
def login(b: LoginBody):
    name = b.username.strip()
    email = name.lower() if "@" in name else ""
    if not email:
        with Session() as db: p = db.query(Profile).filter_by(username=name).first()
        email = p.email if p else ""
    status, body = supabase_auth.sign_in(email, b.password) if email else (400, {})
    if status != 200 or not body.get("access_token"): raise HTTPException(401, "Invalid username or password")
    p = auth.ensure_profile(body.get("user") or {})
    return _signed_in(body["access_token"], p.role, p.username)

@router.post("/api/v1/auth/register")
def register(b: RegisterBody):
    username, email = b.username.strip(), b.email.strip().lower()
    if not re.fullmatch(USERNAME_PATTERN, username): raise HTTPException(422, "username must be 3-32 characters: letters, numbers, dot, dash or underscore")
    if not re.fullmatch(EMAIL_PATTERN, email): raise HTTPException(422, "enter a valid email address")
    if not 8 <= len(b.password) <= 256: raise HTTPException(422, "password must be 8-256 characters")
    with Session() as db:
        if db.query(Profile).filter_by(username=username).first(): raise HTTPException(409, "username is taken")
    _create_account(username, email, b.password, "viewer")
    status, body = supabase_auth.sign_in(email, b.password)
    if status != 200 or not body.get("access_token"): raise HTTPException(502, "account created; sign in to continue")
    return _signed_in(body["access_token"], "viewer", username)

@router.post("/api/v1/auth/users")
def mk_user(b: AccountBody):
    username = b.username.strip()
    if b.role not in auth.RANK: raise HTTPException(422, f"role must be one of {list(auth.RANK)}")
    if not re.fullmatch(USERNAME_PATTERN, username): raise HTTPException(422, "username must be 3-32 characters: letters, numbers, dot, dash or underscore")
    p = _create_account(username, b.email.strip().lower(), b.password, b.role)
    return {"username": p.username, "role": p.role}

@router.get("/api/v1/auth/users")
def list_users():
    with Session() as db: return [{"username": p.username, "role": p.role, "email": p.email} for p in db.query(Profile).order_by(Profile.username)]

@router.post("/api/v1/auth/password")
def chpw(b: PasswordBody, request: Request):
    d = auth.current(request)
    if len(b.new) < 8: raise HTTPException(422, "new password must be at least 8 characters")
    status, _ = supabase_auth.sign_in(d["email"], b.old)
    if status != 200: raise HTTPException(403, "current password is wrong")
    status, body = supabase_auth.update_password(d["id"], b.new)
    if status != 200: raise HTTPException(502, supabase_auth.error_message(body) or "could not change the password")
    with Session() as db: log(db, f"password changed for {d['u']}"); db.commit()
    return {"ok": True}

@router.get("/api/v1/auth/profile")
def get_profile(request: Request):
    d = auth.current(request)
    with Session() as db: return _view(db.get(Profile, d["id"]))

@router.put("/api/v1/auth/profile")
def put_profile(b: ProfileBody, request: Request):
    d = auth.current(request)
    with Session() as db:
        p = db.get(Profile, d["id"]); p.display_name = b.display_name.strip()[:80]; db.commit()
        return _view(p)

@router.put("/api/v1/auth/byok")
def save_byok(b: ByokBody, request: Request):
    d = auth.current(request)
    key, model = b.key.strip(), b.model.strip()
    if b.provider not in BYOK_PROVIDERS: raise HTTPException(422, f"provider must be one of {list(BYOK_PROVIDERS)}")
    if not (8 <= len(key) <= 400) or re.search(r"\s", key): raise HTTPException(422, "the API key looks invalid")
    if model and (not re.fullmatch(r"[\w./:\-]{1,64}", model) or ".." in model): raise HTTPException(422, "the model name looks invalid")
    with Session() as db:
        p = db.get(Profile, d["id"]); p.byok_provider, p.byok_key, p.byok_model = b.provider, byok_crypto.encrypt(key), model
        log(db, f"AI key saved for {d['u']} ({b.provider})"); db.commit()
        return _view(p)

@router.delete("/api/v1/auth/byok")
def clear_byok(request: Request):
    d = auth.current(request)
    with Session() as db:
        p = db.get(Profile, d["id"]); p.byok_provider, p.byok_key, p.byok_model = "", "", ""
        log(db, f"AI key removed for {d['u']}"); db.commit()
        return _view(p)
