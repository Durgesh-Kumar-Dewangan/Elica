"""Usage: python scripts/perf.py [N components]. Times import, scan, graph, impact and PDF on a random synthetic landscape."""
import os, random, sys, tempfile, time
sys.path.insert(0, ".")
os.environ.update(ERP_DB="sqlite:///" + tempfile.mktemp(suffix=".db"), ADMIN_PASSWORD="x")
from fastapi.testclient import TestClient
from app.main import app
N = int(sys.argv[1]) if len(sys.argv) > 1 else 500
random.seed(1)
comps = [dict(id=f"c{i}", name=f"C{i}", kind=random.choice(["module", "service", "database", "api", "job"]), criticality=random.randint(1, 5), process=f"P{i % 10}") for i in range(N)]
edges = [dict(src=f"c{i}", dst=f"c{j}", rel="DEPENDS_ON") for i in range(1, N) for j in {random.randrange(i) for _ in range(2)}]
snaps = [dict(component_id=f"c{i}", env=e, version="1", config={"timeout": 30, "auth_enabled": True, **({"timeout": 90} if e == "prod" and i % 5 == 0 else {})}) for i in range(N) for e in ("dev", "prod")]
c = TestClient(app); c.headers["Authorization"] = "Bearer " + c.post("/api/v1/auth/login", json={"username": "admin", "password": "x"}).json()["token"]
def t(label, fn):
    s = time.perf_counter(); r = fn(); print(f"{label:28s}{(time.perf_counter() - s) * 1000:9.0f} ms"); return r
print(f"{N} components, {len(edges)} edges, {len(snaps)} snapshots")
t("import", lambda: c.post("/api/v1/imports/json", json=dict(components=comps, edges=edges, snapshots=snaps)))
print("findings:", t("drift scan dev->prod", lambda: c.post("/api/v1/drift/scans", json={}).json()["findings"]))
t("graph + cycles", lambda: c.get("/api/v1/dependencies/graph"))
t("impact (1 component)", lambda: c.get("/api/v1/components/c0/impact"))
t("findings list with impact", lambda: c.get("/api/v1/drift/findings"))
t("executive PDF", lambda: c.get("/api/v1/reports/executive?fmt=pdf"))
