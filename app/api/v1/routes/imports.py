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
from app.services.discovery import do_import
router = APIRouter()

@router.post("/api/v1/imports/json")
def imp_json(p: ImportIn):
    with Session() as db: return do_import(db, p)

@router.post("/api/v1/imports/csv")
def imp_csv(body: dict):  # {"components_csv": "id,name,kind,criticality,process\n..."}
    rows = list(csv.DictReader(io.StringIO(body.get("components_csv", ""))))
    bad = [r for r in rows if not r.get("id") or not r.get("name") or not r.get("kind")]
    if bad: raise HTTPException(422, f"{len(bad)} row(s) missing id/name/kind")
    try: comps = [CompIn(id=r["id"], name=r["name"], kind=r["kind"], criticality=int(r.get("criticality") or 1), process=r.get("process") or "") for r in rows]
    except ValueError as e: raise HTTPException(422, "invalid row in CSV: " + str(e).splitlines()[0][:150])
    with Session() as db: return do_import(db, ImportIn(components=comps))

@router.post("/api/v1/seed")
def seed():
    with Session() as db:
        r = do_import(db, ImportIn(**synthetic.data())); return r
