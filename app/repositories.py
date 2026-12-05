from . import db
from .db import Component, Edge, Audit, Setting
from .services import engine as eng

def row(o): return {c.name: getattr(o, c.name) for c in o.__table__.columns}

def log(db, msg): db.add(Audit(msg=msg))

def graph(db): return eng.build_graph(db.query(Component).all(), db.query(Edge).all())

def get_rules(db):
    v = (db.get(Setting, "rules").value if db.get(Setting, "rules") else {})
    return set(v.get("expected", eng.EXPECTED)), set(v.get("security", eng.SECURITY))
