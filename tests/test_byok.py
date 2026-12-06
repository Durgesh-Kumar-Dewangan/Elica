import urllib.error
from fastapi.testclient import TestClient
from app.main import app
from app.services import ai
P = "/api/v1"
def client(u="admin", p="pw"):
    c = TestClient(app); c.headers["Authorization"] = "Bearer " + c.post(f"{P}/auth/login", json={"username": u, "password": p}).json()["token"]; return c
c = client(); c.post(f"{P}/seed"); c.post(f"{P}/drift/scans", json={})
class R:
    def __init__(s, d): s.d = d
    def read(s, *a): import json; return json.dumps(s.d).encode()
OK = {"choices": [{"message": {"content": "hi"}}]}
def fake_urlopen(bad_keys):
    def f(req, timeout=0):
        auth = {k.lower(): v for k, v in req.headers.items()}.get("authorization", "")
        if any(k in auth for k in bad_keys): raise urllib.error.HTTPError(req.full_url, 401, "no", {}, None)
        return R(OK)
    return f
B = {"provider": "groq", "key": "userkey12345", "model": None}

def test_expired_server_key_falls_back_to_byok(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "serverkey1"); monkeypatch.setattr(ai.urllib.request, "urlopen", fake_urlopen(["serverkey1"]))
    assert ai.ask_llm("q", B) == ("hi", "byok:groq")
def test_missing_server_key_uses_byok_else_errors(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False); monkeypatch.delenv("GEMINI_API_KEY", raising=False); monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setattr(ai.urllib.request, "urlopen", fake_urlopen([]))
    assert ai.ask_llm("q", B)[1] == "byok:groq"
    try: ai.ask_llm("q"); assert False
    except RuntimeError as e: assert "no AI key configured" in str(e)
def test_prefer_my_key_and_both_bad(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "serverkey1"); monkeypatch.setattr(ai.urllib.request, "urlopen", fake_urlopen([]))
    assert ai.ask_llm("q", B, prefer=True)[1] == "byok:groq" and ai.ask_llm("q", B)[1] == "server:groq"
    monkeypatch.setattr(ai.urllib.request, "urlopen", fake_urlopen(["serverkey1", "userkey12345"]))
    try: ai.ask_llm("q", B); assert False
    except RuntimeError as e: assert "expired" in str(e) and "userkey12345" not in str(e)
def test_byok_header_validation():
    ok = {"x-llm-provider": "gemini", "x-llm-key": "abcdefgh12", "x-llm-model": "gemini-x"}
    assert ai.byok_from(ok)["model"] == "gemini-x"
    assert ai.byok_from({**ok, "x-llm-model": "../../evil"})["model"] is None
    for bad in ({**ok, "x-llm-provider": "evil"}, {**ok, "x-llm-key": "short"}, {**ok, "x-llm-key": "has space inside"}, {}): assert ai.byok_from(bad) is None
def test_test_endpoint_reports_expired_key_without_echo(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False); monkeypatch.setenv("LLM_PROVIDER", "groq"); monkeypatch.setattr(ai.urllib.request, "urlopen", fake_urlopen(["badbadbad1"]))
    h = {"X-LLM-Provider": "groq", "X-LLM-Key": "badbadbad1"}; r = c.post(f"{P}/analysis/test", headers=h)
    assert r.json()["ok"] is False and "expired" in r.json()["error"] and "badbadbad1" not in r.text
    assert c.post(f"{P}/analysis/test").json()["ok"] is False   # nothing configured
def test_viewer_can_use_ai_helpers_and_status():
    c.post(f"{P}/auth/users", json={"username": "viewer2", "email": "viewer2@example.com", "password": "p", "role": "viewer"}); v = client("viewer2", "p")
    assert v.post(f"{P}/analysis/explain/F-dev-prod-pay-timeout_s").status_code == 200 and v.get(f"{P}/analysis/status").json()["db"] in ("sqlite", "postgresql")
def test_password_change_and_rules_admin_only():
    c.post(f"{P}/auth/users", json={"username": "pw1", "email": "pw1@example.com", "password": "oldpass12", "role": "viewer"}); u = client("pw1", "oldpass12")
    assert u.post(f"{P}/auth/password", json={"old": "nope", "new": "newpass123"}).status_code == 403 and u.post(f"{P}/auth/password", json={"old": "oldpass12", "new": "short"}).status_code == 422
    assert u.post(f"{P}/auth/password", json={"old": "oldpass12", "new": "newpass123"}).status_code == 200
    assert TestClient(app).post(f"{P}/auth/login", json={"username": "pw1", "password": "newpass123"}).status_code == 200
    assert u.put(f"{P}/settings/rules", json={"expected": ["x"]}).status_code == 403 and u.get(f"{P}/settings/rules").status_code == 200
def test_editable_rules_change_scan_results():
    c.post(f"{P}/drift/scans", json={}); ids = lambda: {f["id"] for f in c.get(f"{P}/drift/findings?status=open").json()}
    assert "F-dev-prod-pay-timeout_s" in ids()
    assert c.put(f"{P}/settings/rules", json={"expected": ["db_host", "log_level", "timeout_s"], "security": ["auth_enabled"]}).status_code == 200
    assert c.put(f"{P}/settings/rules", json={"expected": ["bad key!"]}).status_code == 422
    c.post(f"{P}/drift/scans", json={}); assert "F-dev-prod-pay-timeout_s" not in ids()
    c.put(f"{P}/settings/rules", json={"reset": True}); c.post(f"{P}/drift/scans", json={}); assert "F-dev-prod-pay-timeout_s" in ids()
