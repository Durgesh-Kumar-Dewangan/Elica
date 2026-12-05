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

@router.post("/api/v1/drift/scans")
def scan(p: ScanIn):
    with Session() as db: return {"findings": rescan(db, p.base_env, p.target_env)}

@router.get("/api/v1/drift/findings")
def findings(status: str = ""):
    with Session() as db:
        g = graph(db); out = []
        for f in db.query(Finding):
            if status and f.status != status: continue
            i = eng.impact(g, f.component)
            out.append({**row(f), "impact": {k: i[k] for k in ("label", "score", "direct", "downstream", "processes", "critical")}})
        order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
        return sorted(out, key=lambda x: (order[x["severity"]], -x["impact"]["score"]))
