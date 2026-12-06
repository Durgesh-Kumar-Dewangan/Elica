import urllib.parse
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.core import auth, secrets
P = "/api/v1"
c = TestClient(app); c.headers["Authorization"] = "Bearer " + c.post(f"{P}/auth/login", json={"username": "admin", "password": "pw"}).json()["token"]
q = lambda s: urllib.parse.quote(s, safe="")

def test_invalid_imports_are_422_not_500():
    for body in ("id,name,kind,criticality\nq1,Q,job,abc", "id,name,kind,criticality\nq2,Q,job,99999999999999999999", "id,name,kind,criticality\nq3,Q,job,0"):
        assert c.post(f"{P}/imports/csv", json={"components_csv": body}).status_code == 422
    for comp in ({"id": "n1", "name": "N", "kind": "job", "criticality": -5}, {"id": "", "name": "N", "kind": "job"}, {"id": "x" * 500, "name": "N", "kind": "job"}):
        assert c.post(f"{P}/imports/json", json={"components": [comp]}).status_code == 422

def test_ids_with_slashes_work_end_to_end():
    c.post(f"{P}/imports/json", json={"components": [{"id": "a/b", "name": "AB", "kind": "job"}], "snapshots": [{"component_id": "a/b", "env": "dev", "config": {"x/y": 1}}, {"component_id": "a/b", "env": "prod", "config": {"x/y": 9}}]})
    c.post(f"{P}/drift/scans", json={}); fid = "F-dev-prod-a/b-x/y"
    assert fid in {f["id"] for f in c.get(f"{P}/drift/findings?status=open").json()}
    assert c.post(f"{P}/analysis/explain/{q(fid)}").status_code == 200 and c.get(f"{P}/components/{q('a/b')}/impact").status_code == 200

def test_limits():
    assert c.post(f"{P}/analysis/query", json={"question": "x" * 1001}).status_code == 422
    assert c.post(f"{P}/imports/json", content="x" * 4_100_000, headers={"Content-Type": "application/json"}).status_code == 413

def test_health_reports_db_and_503_when_down(monkeypatch):
    r = TestClient(app).get(f"{P}/health"); assert r.status_code == 200 and r.json()["db"] in ("sqlite", "postgresql")
    class Boom:
        def __enter__(s): raise OSError("db down")
        def __exit__(s, *a): pass
    monkeypatch.setattr("app.api.v1.routes.health.Session", lambda: Boom())
    assert TestClient(app).get(f"{P}/health").status_code == 503

def test_production_refuses_insecure_defaults(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    for name in ("ADMIN_PASSWORD", "BYOK_ENCRYPTION_KEY", "SECRET_KEY"): monkeypatch.delenv(name, raising=False)
    with pytest.raises(RuntimeError, match="ADMIN_PASSWORD"): auth._admin_password()
    monkeypatch.setenv("ADMIN_PASSWORD", "short")
    with pytest.raises(RuntimeError, match="8 characters"): auth._admin_password()
    monkeypatch.setenv("ADMIN_PASSWORD", "good-password-1"); assert auth._admin_password() == "good-password-1"
    with pytest.raises(RuntimeError, match="BYOK_ENCRYPTION_KEY"): secrets.encrypt("userkey12345")
    monkeypatch.setenv("SECRET_KEY", "a-long-random-secret-value"); assert secrets.decrypt(secrets.encrypt("userkey12345")) == "userkey12345"
    monkeypatch.delenv("VERCEL"); monkeypatch.delenv("ADMIN_PASSWORD"); monkeypatch.delenv("SECRET_KEY"); assert auth._admin_password() == "admin123"   # dev only

def test_question_matching_uses_whole_words():
    c.post(f"{P}/imports/json", json={"components": [{"id": "ab9", "name": "AB", "kind": "job"}]})
    r = c.post(f"{P}/analysis/query", json={"question": "Tell me about the SAP HANA cluster"}).json()
    assert r["source"] == "none" and not r["grounding"]                       # "AB" must not match inside "about"
    assert c.post(f"{P}/analysis/query", json={"question": "what is AB?"}).json()["grounding"]
