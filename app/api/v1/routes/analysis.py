import re
from fastapi import APIRouter, HTTPException, Request
from app.db import Session, Finding, engine as dbe
from app.services import engine as eng, ai
from app.core import auth
from app.services.ai import ask_llm, byok_from
from app.repositories import graph
router = APIRouter()
def _pref(r): return r.headers.get("x-llm-prefer") == "1"
@router.get("/api/v1/analysis/status")
def status(): return {"server": {"provider": ai.provider_name(), "configured": ai.server_ready()}, "db": dbe.dialect.name}
@router.post("/api/v1/analysis/test")
def test_key(request: Request):
    b = byok_from(request.headers)
    if not b and not ai.server_ready(): return {"ok": False, "error": "No key provided. Paste a key and save it first."}
    try: return {"ok": True, "via": ask_llm("Reply with the single word OK.", b, True)[1]}
    except Exception as e: return {"ok": False, "error": str(e)}
@router.post("/api/v1/analysis/explain/{fid:path}")
def explain(fid: str, request: Request):
    with Session() as db:
        f = db.get(Finding, fid)
        if not f: raise HTTPException(404, "finding not found")
        i = eng.impact(graph(db), f.component)
    facts = (f"Evidence: {f.evidence}. Severity {f.severity}. Directly dependent: {i['direct']}. Downstream: {i['downstream']}. "
             f"Business processes (potential): {i['processes']}. Recommended: {f.action}")
    try:
        text, via = ask_llm("Explain this ERP configuration finding for an engineer in 4 sentences. Use ONLY these facts, add nothing:\n" + facts, byok_from(request.headers), _pref(request))
        used, src = via.split(":")
    except Exception:
        text = (f"{f.component} has a {f.severity} drift on '{f.key}': {f.base_env} has {f.expected!r} but {f.env} has {f.actual!r} (rule {f.rule}). "
                f"Potentially affected: {', '.join(i['direct'] + i['downstream']) or 'nothing found'}; processes: {', '.join(i['processes']) or 'none'}. Next step: {f.action}")
        used, src = None, "deterministic-fallback"
    return {"source": src, "key_used": used, "text": text, "grounding": facts,
            "checklist": [f"Confirm {f.component}.{f.key} in {f.base_env} ({f.expected!r}) vs {f.env} ({f.actual!r})", "Check the change ticket / owner for this component", f"Review dependents: {i['direct'] or 'none'}", f.action]}
@router.post("/api/v1/analysis/query")
def query(body: dict, request: Request):
    q = str(body.get("question", "")).strip()
    if not q or len(q) > 1000: raise HTTPException(422, "question required (max 1000 characters)")
    words = set(re.findall(r"[a-z0-9_]+", q.lower()))
    with Session() as db:
        g = graph(db); fs = db.query(Finding).filter(Finding.status == "open").all()
        hits = [n for n, d in g.nodes(data=True) if n.lower() in words or re.search(r"(?<!\w)" + re.escape(d["name"].lower()) + r"(?!\w)", q.lower())]
        facts = [f"{n} ({g.nodes[n]['name']}): kind={g.nodes[n]['kind']}, criticality={g.nodes[n]['crit']}, depends on {sorted(eng.dependencies(g, n))}, "
                 f"depended on by {sorted(eng.dependents(g, n))}, open findings {[f.id for f in fs if f.component == n]}" for n in hits]
    if not facts: return {"source": "none", "key_used": None, "answer": "No component named in the question exists in the stored landscape, so I cannot answer.", "grounding": []}
    try:
        ans, via = ask_llm("Answer the question using ONLY these facts; say so if they are insufficient.\nFacts:\n" + "\n".join(facts) + "\nQuestion: " + q, byok_from(request.headers), _pref(request))
        used, src = via.split(":")
    except Exception: ans, used, src = "\n".join(facts), None, "deterministic-fallback"
    return {"source": src, "key_used": used, "answer": ans, "grounding": facts}
