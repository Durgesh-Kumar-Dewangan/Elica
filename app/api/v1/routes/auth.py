import csv, io, json, os, re, urllib.request
from typing import Any
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from app.db import Session, Component, Edge, Snapshot, Finding, Task, Audit, User
from app.core import auth
from app.services import engine as eng, synthetic, reporting
from app.schemas import *
from app.repositories import row, log, graph
router = APIRouter()

@router.post("/api/v1/auth/login")
def login(p: LoginIn):
    with Session() as db:
        u = db.get(User, p.username)
        if not u or not auth.check_pw(p.password, u.pw_hash): raise HTTPException(401, "bad credentials")
        return {"token": auth.make_token(u.username, u.role), "role": u.role}

class RegisterIn(BaseModel):
    username: str; password: str
@router.post("/api/v1/auth/register")
def register(p: RegisterIn):
    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,32}", p.username): raise HTTPException(422, "username must be 3-32 characters: letters, numbers, dot, dash or underscore")
    if not 8 <= len(p.password) <= 256: raise HTTPException(422, "password must be 8-256 characters")
    with Session() as db:
        if db.get(User, p.username): raise HTTPException(409, "username is taken")
        db.add(User(username=p.username, pw_hash=auth.hash_pw(p.password), role="viewer")); log(db, f"user {p.username} self-registered as viewer")
        try: db.commit()
        except IntegrityError: db.rollback(); raise HTTPException(409, "username is taken")
    return {"token": auth.make_token(p.username, "viewer"), "role": "viewer"}

@router.post("/api/v1/auth/users")
def mk_user(p: UserIn):
    if p.role not in auth.RANK: raise HTTPException(422, f"role must be one of {list(auth.RANK)}")
    with Session() as db:
        if db.get(User, p.username): raise HTTPException(409, "user exists")
        db.add(User(username=p.username, pw_hash=auth.hash_pw(p.password), role=p.role)); log(db, f"user {p.username} ({p.role}) created"); db.commit()
    return {"username": p.username, "role": p.role}

@router.get("/api/v1/auth/users")
def list_users():
    with Session() as db: return [{"username": u.username, "role": u.role} for u in db.query(User)]


class PwIn(BaseModel):
    old: str; new: str
@router.post("/api/v1/auth/password")
def chpw(p: PwIn, request: Request):
    d = auth.current(request)
    if len(p.new) < 8: raise HTTPException(422, "new password must be at least 8 characters")
    with Session() as db:
        u = db.get(User, d["u"])
        if not u or not auth.check_pw(p.old, u.pw_hash): raise HTTPException(403, "current password is wrong")
        u.pw_hash = auth.hash_pw(p.new); log(db, f"password changed for {u.username}"); db.commit()
    return {"ok": True}
