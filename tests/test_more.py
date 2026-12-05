import time
from types import SimpleNamespace as NS
from fastapi.testclient import TestClient
from app.main import app
from app.core import auth
from app.services import engine as eng, synthetic
P = "/api/v1"
def client(u="admin", p="pw"):
    c = TestClient(app); c.headers["Authorization"] = "Bearer " + c.post(f"{P}/auth/login", json={"username": u, "password": p}).json()["token"]; return c
c = client(); c.post(f"{P}/seed")

def test_seed_meets_spec():
    d = synthetic.data(); m = {(x["component_id"], x["env"]): {**x["config"], "__version__": x["version"]} for x in d["snapshots"]}
    assert len(d["components"]) >= 15 and len(d["edges"]) >= 20 and {x["env"] for x in d["snapshots"]} == {"dev", "staging", "prod"}
    assert sum(len(eng.compare(m[(k["id"], "dev")], m[(k["id"], "prod")])) for k in d["components"]) >= 20

def test_graph_directions_and_traversal():
    comps = [NS(id=i, name=i, kind="service", criticality=k, process="") for i, k in (("a", 1), ("b", 2), ("c", 5), ("t", 1))]
    edges = [NS(src="a", dst="b", rel="CALLS"), NS(src="b", dst="c", rel="READS_FROM"), NS(src="t", dst="a", rel="TRIGGERS")]
    g = eng.build_graph(comps, edges)
    assert eng.dependents(g, "c") == {"b": 1, "a": 2}                      # t is not downstream of c
    assert eng.dependents(g, "t") == {"a": 1}                      # TRIGGERS(t,a): a depends on t
    assert eng.dependencies(g, "a") == {"b": 1, "t": 1, "c": 2}
    i = eng.impact(g, "c"); assert i["score"] == 5 + 2 / 1 + 1 / 2 and i["direct"] == ["b"] and i["downstream"] == ["a"]
    g.add_edge("c", "a"); assert eng.cycles(g)

def test_rescan_idempotent_and_unknown_env():
    n1 = c.post(f"{P}/drift/scans", json={}).json()["findings"]; ids1 = len(c.get(f"{P}/drift/findings").json())
    assert c.post(f"{P}/drift/scans", json={}).json()["findings"] == n1 and len(c.get(f"{P}/drift/findings").json()) == ids1
    assert c.post(f"{P}/drift/scans", json={"base_env": "nope", "target_env": "prod"}).json()["findings"] == 0

def test_ollama_path_is_grounded(monkeypatch):
    seen = {}
    def fake(prompt, byok=None, prefer=False): seen["p"] = prompt; return "LLM TEXT", "server:ollama"
    monkeypatch.setattr("app.api.v1.routes.analysis.ask_llm", fake)
    fid = "F-dev-prod-pay-timeout_s"; r = c.post(f"{P}/analysis/explain/{fid}").json()
    assert r["source"] == "ollama" and "ONLY" in seen["p"] and "timeout_s" in seen["p"] and r["checklist"]
    assert c.post(f"{P}/analysis/explain/F-bogus").status_code == 404

def test_ollama_down_falls_back(monkeypatch):
    def boom(p, byok=None, prefer=False): raise OSError("down")
    monkeypatch.setattr("app.api.v1.routes.analysis.ask_llm", boom)
    r = c.post(f"{P}/analysis/explain/F-dev-prod-pay-timeout_s").json()
    assert r["source"] == "deterministic-fallback" and "'timeout_s'" in r["text"] and "30" in r["text"] and "60" in r["text"]

def test_question_answering_refuses_unknown(monkeypatch):
    def boom(p, byok=None, prefer=False): raise OSError("down")
    monkeypatch.setattr("app.api.v1.routes.analysis.ask_llm", boom)
    r = c.post(f"{P}/analysis/query", json={"question": "What does the Payment Service depend on?"}).json()
    assert "bank" in r["answer"] and r["grounding"]
    r = c.post(f"{P}/analysis/query", json={"question": "Tell me about the SAP HANA cluster"}).json()
    assert r["source"] == "none" and not r["grounding"]       # does not invent facts
    assert c.post(f"{P}/analysis/query", json={"question": " "}).status_code == 422

def test_token_tamper_and_expiry():
    t = auth.make_token("x", "admin")
    assert auth.read_token(t)["r"] == "admin" and auth.read_token(t[:-2] + "00") is None and auth.read_token("junk") is None
    assert auth.read_token(auth.make_token("x", "admin", ttl=-5)) is None

def test_viewer_cannot_import_or_approve_and_missing_task():
    c.post(f"{P}/auth/users", json={"username": "vv", "password": "p", "role": "viewer"}); v = client("vv", "p")
    assert v.post(f"{P}/imports/json", json={}).status_code == 403 and v.post(f"{P}/remediation/tasks/1/approve").status_code == 403
    assert c.post(f"{P}/remediation/tasks", json={"finding_id": "nope"}).status_code == 404
    assert c.post(f"{P}/remediation/tasks/9999/approve").status_code == 404

def test_critical_and_security_reports_content():
    sec = c.get(f"{P}/reports/security").json()
    assert sec["rows"] and all(r[3] in eng.SECURITY for r in sec["rows"])
    assert {r[0] for r in c.get(f"{P}/reports/critical").json()["rows"]} >= {"auth", "pay", "fin"}

def test_scan_performance_budget():
    t = time.perf_counter(); c.post(f"{P}/drift/scans", json={}); assert time.perf_counter() - t < 2

class _Resp:
    def __init__(self, d): self.d = d
    def read(self, *a): import json; return json.dumps(self.d).encode()
def _fake(seen, payload):
    def f(req, timeout=0): seen["url"], seen["h"], seen["b"] = req.full_url, {k.lower(): v for k, v in req.headers.items()}, req.data; return _Resp(payload)
    return f
def test_groq_request_shape_and_parse(monkeypatch):
    from app.services import ai; seen = {}
    monkeypatch.setenv("GROQ_API_KEY", "gsk_x"); monkeypatch.setenv("GROQ_MODEL", "m1")
    monkeypatch.setattr(ai.urllib.request, "urlopen", _fake(seen, {"choices": [{"message": {"content": "hi"}}]}))
    assert ai.provider_name() == "groq" and ai.ask_llm("q")[0] == "hi"
    assert seen["url"].startswith("https://api.groq.com/openai/v1") and seen["h"]["authorization"] == "Bearer gsk_x" and b'"m1"' in seen["b"]
def test_gemini_request_shape_and_parse(monkeypatch):
    from app.services import ai; seen = {}
    monkeypatch.delenv("GROQ_API_KEY", raising=False); monkeypatch.setenv("GEMINI_API_KEY", "g_x"); monkeypatch.setenv("GEMINI_MODEL", "gm")
    monkeypatch.setattr(ai.urllib.request, "urlopen", _fake(seen, {"candidates": [{"content": {"parts": [{"text": "yo"}]}}]}))
    assert ai.provider_name() == "gemini" and ai.ask_llm("q")[0] == "yo"
    assert "/models/gm:generateContent" in seen["url"] and seen["h"]["x-goog-api-key"] == "g_x"
def test_provider_error_uses_fallback(monkeypatch):
    from app.services import ai
    monkeypatch.setenv("GROQ_API_KEY", "bad")
    def boom(req, timeout=0): raise OSError("401")
    monkeypatch.setattr(ai.urllib.request, "urlopen", boom)
    r = c.post(f"{P}/analysis/explain/F-dev-prod-pay-timeout_s").json()
    assert r["source"] == "deterministic-fallback"

def test_admin_only_user_listing():
    assert any(u["username"] == "admin" for u in c.get(f"{P}/auth/users").json())
    c.post(f"{P}/auth/users", json={"username": "an2", "password": "p", "role": "analyst"})
    assert client("an2", "p").get(f"{P}/auth/users").status_code == 403
