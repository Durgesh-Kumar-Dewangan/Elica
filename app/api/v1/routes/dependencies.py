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

@router.get("/api/v1/dependencies/graph")
def graph_api():
    with Session() as db:
        g = graph(db)
        return {"nodes": [{"id": n, **d} for n, d in g.nodes(data=True)],
                "edges": [{"src": a, "dst": b, "rel": d["rel"]} for a, b, d in g.edges(data=True)], "cycles": eng.cycles(g)}
