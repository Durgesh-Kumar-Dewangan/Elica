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
from app.api.v1.routes.drift import findings
from app.api.v1.routes.dependencies import graph_api
router = APIRouter()

@router.get("/api/v1/reports/{kind}")
def report(kind: str, fmt: str = "json"):
    if fmt not in ("json", "csv", "pdf"): raise HTTPException(422, "fmt must be json, csv or pdf")
    try: rep = reporting.build(kind, findings(status="open"), graph_api())
    except KeyError: raise HTTPException(404, f"unknown report; choose from {reporting.KINDS}")
    if fmt == "json": return rep
    return Response(reporting.render(rep, fmt), media_type="text/csv" if fmt == "csv" else "application/pdf")
