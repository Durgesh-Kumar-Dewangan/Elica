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
router = APIRouter()

@router.get("/api/v1/audit")
def audit():
    with Session() as db: return [{"ts": str(a.ts), "msg": a.msg} for a in db.query(Audit).order_by(Audit.id.desc()).limit(50)]
