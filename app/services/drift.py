from app.db import Snapshot, Finding
from app.repositories import graph, log, get_rules
from app.services import engine as eng

def rescan(db, base, tgt):
    g = graph(db); exp, sec = get_rules(db); snaps = {(s.component_id, s.env): s for s in db.query(Snapshot)}
    cfg = lambda s: {**s.config, "__version__": s.version}; new = {}
    for cid in g.nodes:
        b, t = snaps.get((cid, base)), snaps.get((cid, tgt))
        if not (b and t): continue
        for f in eng.compare(cfg(b), cfg(t), exp, sec):
            fid = f"F-{base}-{tgt}-{cid}-{f['key']}"
            new[fid] = dict(id=fid, component=cid, base_env=base, env=tgt, status="open", **f,
                            evidence=f"{cid}@{base}.{f['key']}={f['expected']!r} vs {cid}@{tgt}.{f['key']}={f['actual']!r}; rule={f['rule']}")
    for o in db.query(Finding).filter_by(base_env=base, env=tgt):
        if o.id not in new: o.status = "resolved"
    for fid, f in new.items():
        o = db.get(Finding, fid)
        if o:
            for k, v in f.items():
                if k != "status": setattr(o, k, v)
            if o.status == "resolved": o.status = "open"
        else: db.add(Finding(**f))
    log(db, f"scan {base}->{tgt}: {len(new)} findings"); db.commit(); return len(new)
