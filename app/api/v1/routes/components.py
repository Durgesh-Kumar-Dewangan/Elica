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

@router.get("/api/v1/components")
def components(q: str = ""):
    with Session() as db: return [row(c) for c in db.query(Component) if q.lower() in (c.name + c.id + c.kind).lower()]

@router.get("/api/v1/components/{cid:path}/impact")
def impact(cid: str):
    with Session() as db:
        g = graph(db)
        if cid not in g: raise HTTPException(404, "component not found")
        return {**eng.impact(g, cid), "dependencies": sorted(eng.dependencies(g, cid))}
