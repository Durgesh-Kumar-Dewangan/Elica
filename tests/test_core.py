import os, tempfile
from fastapi.testclient import TestClient
from app.main import app
from app.db import Session, Component
from app.services import engine as eng
P = "/api/v1"
def client(u="admin", p="pw"):
    c = TestClient(app); r = c.post(f"{P}/auth/login", json={"username": u, "password": p}); c.headers["Authorization"] = "Bearer " + r.json()["token"]; return c
c = client()

def test_compare_rules_and_expected_filtering():
    r = {f["key"]: f["rule"] for f in eng.compare({"a": 30, "auth_enabled": True, "db_host": "x", "s": 1, "n": 1}, {"a": 60, "auth_enabled": False, "db_host": "y", "s": "1"})}
    assert r == {"a": "LARGE_NUMERIC_CHANGE", "auth_enabled": "SECURITY_DIFF", "s": "TYPE_MISMATCH", "n": "MISSING_KEY"}
    assert eng.compare({"db_host": "a", "log_level": "d"}, {"db_host": "b", "log_level": "i"}) == []   # expected differences
    assert eng.compare({"__version__": "2.1"}, {"__version__": "2.0"})[0]["rule"] == "VERSION_MISMATCH"

def test_import_validation_duplicates_persistence():
    assert c.post(f"{P}/imports/csv", json={"components_csv": "id,name,kind\n,x,y"}).status_code == 422
    assert c.post(f"{P}/imports/json", json={"components": "nope"}).status_code == 422
    assert c.post(f"{P}/imports/json", json={"edges": [{"src": "a", "dst": "b", "rel": "CALLS"}]}).status_code == 422
    assert c.post(f"{P}/imports/csv", json={"components_csv": "id,name,kind,criticality\nz1,Zed,job,2"}).json()["duplicates"] == []
    assert c.post(f"{P}/imports/csv", json={"components_csv": "id,name,kind\nz1,Zed,job"}).json()["duplicates"] == ["z1"]
    c.post(f"{P}/seed")
    with Session() as db: assert db.query(Component).count() == 16   # persisted in DB

def test_graph_cycle_and_impact():
    g = c.get(f"{P}/dependencies/graph").json()
    assert any(set(x) == {"proc", "inv"} for x in g["cycles"])
    i = c.get(f"{P}/components/auth/impact").json()
    assert "pay" in i["direct"] and "jpay" in i["downstream"] and i["label"].startswith("potential")
    assert c.get(f"{P}/components/nope/impact").status_code == 404

def test_auth_and_permissions():
    assert TestClient(app).get(f"{P}/components").status_code == 401
    assert TestClient(app).post(f"{P}/auth/login", json={"username": "admin", "password": "bad"}).status_code == 401
    assert TestClient(app).get(f"{P}/health").status_code == 200
    assert c.post(f"{P}/auth/users", json={"username": "viewer1", "email": "viewer1@example.com", "password": "p", "role": "viewer"}).status_code == 200
    assert c.post(f"{P}/auth/users", json={"username": "analyst1", "email": "analyst1@example.com", "password": "p", "role": "analyst"}).status_code == 200
    assert c.post(f"{P}/auth/users", json={"username": "badrole1", "email": "badrole1@example.com", "password": "p", "role": "root"}).status_code == 422
    v, a = client("viewer1", "p"), client("analyst1", "p")
    assert v.get(f"{P}/components").status_code == 200 and v.post(f"{P}/drift/scans", json={}).status_code == 403
    assert a.post(f"{P}/drift/scans", json={}).status_code == 200 and a.post(f"{P}/remediation/tasks/1/approve").status_code == 403
    assert a.post(f"{P}/auth/users", json={"username": "noperm1", "email": "noperm1@example.com", "password": "p"}).status_code == 403

def test_end_to_end_drift_remediation():
    assert c.post(f"{P}/drift/scans", json={}).json()["findings"] >= 6
    f = {x["id"]: x for x in c.get(f"{P}/drift/findings").json()}
    fid = "F-dev-prod-auth-mfa_required"; assert f[fid]["severity"] == "critical" and f[fid]["impact"]["direct"]
    assert c.post(f"{P}/analysis/explain/{fid}").json()["source"] in ("ollama", "deterministic-fallback")
    t = c.post(f"{P}/remediation/tasks", json={"finding_id": fid}).json()
    assert c.post(f"{P}/remediation/tasks/{t['id']}/apply").status_code == 409   # approval required
    c.post(f"{P}/remediation/tasks/{t['id']}/approve")
    done = c.post(f"{P}/remediation/tasks/{t['id']}/apply").json()
    assert done["verified"] == "resolved" and done["before"] == {"mfa_required": False}

def test_reports_all_kinds_and_formats():
    for k in ["drift", "environment", "dependency", "critical", "impact", "security", "executive"]:
        assert c.get(f"{P}/reports/{k}").json()["rows"]
    assert c.get(f"{P}/reports/drift?fmt=csv").text.startswith("id,component")
    pdf = c.get(f"{P}/reports/executive?fmt=pdf"); assert pdf.content[:4] == b"%PDF"
    assert c.get(f"{P}/reports/bogus").status_code == 404 and c.get(f"{P}/reports/drift?fmt=xml").status_code == 422
