"""Live smoke test. Usage: BASE_URL=https://your-app.vercel.app ADMIN_PASSWORD=... python scripts/smoke.py"""
import json, os, sys, urllib.request
B = os.getenv("BASE_URL", "http://localhost:8000").rstrip("/") + "/api/v1"
def call(path, body=None, tok=None, raw=False):
    r = urllib.request.Request(B + path, json.dumps(body).encode() if body is not None else None, {"Content-Type": "application/json", **({"Authorization": "Bearer " + tok} if tok else {})}, method="POST" if body is not None else "GET")
    d = urllib.request.urlopen(r, timeout=60).read(); return d if raw else json.loads(d)
def step(name, ok):
    print(("PASS " if ok else "FAIL ") + name, flush=True)
    if not ok: sys.exit(1)
step("health", call("/health")["status"] == "ok")
tok = call("/auth/login", {"username": os.getenv("ADMIN_USER", "admin"), "password": os.environ["ADMIN_PASSWORD"]})["token"]; step("login", bool(tok))
st = call("/analysis/status", tok=tok); step(f"database = {st['db']}, server AI configured = {st['server']['configured']}", True)
call("/seed", {}, tok); n = call("/drift/scans", {}, tok)["findings"]; step(f"seed + scan ({n} findings)", n > 0)
f = next(x for x in call("/drift/findings?status=open", tok=tok) if x["severity"] == "critical"); step("critical finding with impact", bool(f["impact"]["direct"]))
t = call("/remediation/tasks", {"finding_id": f["id"]}, tok); call(f"/remediation/tasks/{t['id']}/approve", {}, tok)
done = call(f"/remediation/tasks/{t['id']}/apply", {}, tok); step("remediation applied and verified", done["verified"] == "resolved")
step("PDF report", call("/reports/executive?fmt=pdf", tok=tok, raw=True)[:4] == b"%PDF")
step("rules readable", "expected" in call("/settings/rules", tok=tok)); print("ALL SMOKE CHECKS PASSED")
