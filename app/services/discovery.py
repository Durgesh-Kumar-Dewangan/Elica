from fastapi import HTTPException
from app.db import Component, Edge, Snapshot
from app.schemas import ImportIn
from app.repositories import log
RELS = {"DEPENDS_ON", "CALLS", "READS_FROM", "WRITES_TO", "TRIGGERS", "AUTHENTICATES_WITH"}

def do_import(db, p: ImportIn):
    known = {c.id for c in db.query(Component)}; dups = []
    for c in p.components:
        if c.id in known: dups.append(c.id); continue
        db.add(Component(**c.model_dump())); known.add(c.id)
    for e in p.edges:
        if e.rel not in RELS or e.src not in known or e.dst not in known:
            raise HTTPException(422, f"invalid edge {e.src}->{e.dst} ({e.rel})")
        db.merge(Edge(**e.model_dump()))
    for s in p.snapshots:
        if s.component_id not in known: raise HTTPException(422, f"unknown component {s.component_id}")
        db.merge(Snapshot(id=f"{s.component_id}@{s.env}", **s.model_dump()))
    log(db, f"import: {len(p.components)} components, {len(p.edges)} edges, {len(p.snapshots)} snapshots, duplicates={dups}")
    db.commit(); return {"duplicates": dups}
