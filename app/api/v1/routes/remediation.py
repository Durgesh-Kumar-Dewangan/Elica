import csv, io, json, os, re, urllib.request
from typing import Any
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel
from app.db import Session, Component, Edge, Snapshot, Finding, Task, Audit, User
from app.core import auth
from app.services import engine as eng, synthetic, reporting
from app.schemas import *
from app.repositories import row, log, graph
from app.services.drift import rescan
router = APIRouter()

@router.post("/api/v1/remediation/tasks")
def mk_task(body: dict):
    with Session() as db:
        f = db.get(Finding, body.get("finding_id", ""))
        if not f: raise HTTPException(404, "finding not found")
        t = Task(finding_id=f.id, proposed={f.key: f.expected}); db.add(t); log(db, f"task created for {f.id}"); db.commit(); return row(t)

@router.get("/api/v1/remediation/tasks")
def tasks():
    with Session() as db: return [row(t) for t in db.query(Task)]

@router.post("/api/v1/remediation/tasks/{tid}/approve")
def approve(tid: int):
    with Session() as db:
        t = db.get(Task, tid)
        if not t: raise HTTPException(404, "task not found")
        t.status = "approved"; log(db, f"task {tid} approved"); db.commit(); return row(t)

@router.post("/api/v1/remediation/tasks/{tid}/apply")
def apply(tid: int):
    with Session() as db:
        t = db.get(Task, tid)
        if not t: raise HTTPException(404, "task not found")
        if t.status != "approved": raise HTTPException(409, "task must be approved before apply")
        f = db.get(Finding, t.finding_id); s = db.get(Snapshot, f"{f.component}@{f.env}")  # simulator only
        (k, v), = t.proposed.items(); cfg = dict(s.config)
        if k == "__version__": t.before = {k: s.version}; s.version = v
        else:
            t.before = {k: cfg.get(k)}
            if v is None: cfg.pop(k, None)
            else: cfg[k] = v
            s.config = cfg
        t.after = {k: v}; db.commit(); rescan(db, f.base_env, f.env)
        t.verified = "resolved" if db.get(Finding, f.id).status == "resolved" else "still-open"
        t.status = "applied"; log(db, f"task {tid} applied to simulator; verification={t.verified}"); db.commit(); return row(t)
