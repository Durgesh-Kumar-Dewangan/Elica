# ELICA: ERP Landscape Intelligence & Configuration Auditor
Synthetic-data FDE portfolio project: dependency graph, drift detection, impact analysis, local-AI explanations, reports, remediation simulator.

## Run (SQLite, zero setup)
    pip install -r requirements.txt
    ADMIN_PASSWORD=pick-one uvicorn app.main:app --reload     # UI: /   Swagger: /docs
Log in as `admin` (default password `admin123` if ADMIN_PASSWORD is unset: change it). Roles: viewer (read) < analyst (import/scan/tasks) < admin (approve/apply/users).

## Supabase (free Postgres)
Create a project, copy the pooler connection string into `DATABASE_URL` (add `?sslmode=require`), then:
    alembic upgrade head && AUTO_CREATE=0 uvicorn app.main:app
Free plan limits to know: 500 MB DB, 2 active projects, pauses after ~1 week of inactivity.

## Docker + local Postgres
    docker compose up --build

## Tests / performance
    python -m pytest -q
    python scripts/perf.py 1000

## Layout
app/main.py (app wiring), app/api/v1/routes (REST routers), app/schemas.py, app/repositories.py, app/core (auth, logging/OTel), app/services (engine, discovery, drift, ai, reporting, synthetic), app/db.py, migrations/, tests/, scripts/
Optional: set `OLLAMA_MODEL` for local-LLM explanations (deterministic fallback otherwise); `OTEL_ENABLED=1` with the OpenTelemetry package for tracing.

## Deploy: Railway (Docker)
1. Push to GitHub → Railway → New Project → Deploy from repo (Railway builds the `Dockerfile` automatically; no `railway.json` needed, Config as Code is deprecated).
2. Add a Postgres service, then on the app service set variables: `DATABASE_URL=${{Postgres.DATABASE_URL}}`, `SECRET_KEY`, `ADMIN_PASSWORD`.
3. Settings → Networking → Generate Domain; Settings → Deploy → Healthcheck Path `/api/v1/health`.
The container runs `alembic upgrade head` then uvicorn on Railway's `$PORT`.

## Deploy: Vercel (serverless)
1. Push to GitHub → Vercel → Import project (root `index.py` exposes `app`; Python 3.12 from `.python-version`).
2. Set env vars: `DATABASE_URL` (Supabase pooler URI, `?sslmode=require`, or any hosted Postgres), `SECRET_KEY`, `ADMIN_PASSWORD`.
   Vercel's filesystem is read-only, so SQLite is NOT persistent there: a hosted Postgres is required. Tables are created on first start.
3. Optional: `vercel deploy` from the CLI. Ollama is not reachable from Vercel/Railway, so AI explanations use the deterministic fallback unless `OLLAMA_URL` points to a reachable host.

## Hosted LLMs (for Vercel/Railway, where Ollama can't run)
Set `GROQ_API_KEY` (console.groq.com) or `GEMINI_API_KEY` (aistudio.google.com). Model names change often (Groq retired its older Llama IDs in 2026; Gemini free-tier models and quotas shift), so set `GROQ_MODEL` / `GEMINI_MODEL` to a model your key can call. Free tiers are rate-limited; on any error the app uses the deterministic fallback. Findings text is sent to the provider, so use synthetic data only on free tiers.

---
# Go-live checklist (Supabase + Vercel / Railway)

## 1. Supabase (database)
1. supabase.com → New project (free plan is fine) → choose a strong database password.
2. Click **Connect** → copy the **pooler** connection string (works from Vercel and Railway). If you get a network/IPv6 error with the direct string, switch to the pooler one.
3. Put it in `DATABASE_URL` and add `?sslmode=require` if it is not there. URL-encode special characters in the password.
4. Tables are created automatically on first start (Vercel) or by `alembic upgrade head` (Railway/Docker). Use ONE of the two paths per database. If you switch, run `alembic stamp head` once.

## 2. Environment variables (same on both platforms)
| Variable | Required | Purpose |
|---|---|---|
| `DATABASE_URL` | yes | Supabase connection string |
| `SECRET_KEY` | yes | Signs login tokens (long random string) |
| `ADMIN_PASSWORD` | yes | First admin password. Change it in Settings after sign-in |
| `GROQ_API_KEY` or `GEMINI_API_KEY` | no | Server AI key. Users can add their own in Settings (BYOK) |
| `GROQ_MODEL` / `GEMINI_MODEL` | no | Model names change; override if a call returns "model not found" |
| `CORS_ORIGINS` | no | Comma-separated allowed origins (default `*`) |

**Production safety:** when running on Vercel or Railway (or with `REQUIRE_SECRETS=1`) the app refuses to start unless `SECRET_KEY` (16+ chars) and `ADMIN_PASSWORD` (8+ chars) are set, so nobody can forge login tokens with a default key. `/api/v1/health` checks the database and returns 503 if it is unreachable.

## 3. Deploy
- **Vercel:** import the repo, add the variables, deploy. (`index.py` exposes the app.)
- **Railway:** new project from the repo (uses the `Dockerfile`), add the variables, generate a domain, set the healthcheck path to `/api/v1/health`.

## 4. Verify it is live
    BASE_URL=https://your-app-url ADMIN_PASSWORD=... python scripts/smoke.py
It logs in, loads the demo landscape, scans, approves and applies a fix, downloads a PDF and reads the rules. Promote only when it prints ALL SMOKE CHECKS PASSED.

## 5. Using your own AI key (BYOK)
Sign in → **Settings** → AI assistant → choose Groq or Gemini, paste the key, optionally a model name, **Save**, then **Test key**.
Order used: server key → your key → built-in text. Tick "Use my key first" to reverse the first two.
The key stays in your browser and is sent with AI requests only; the server never stores or logs it.

## 6. Roles
Viewer: read, ask, explain, reports. Analyst: import, scan, create tasks. Admin: approve/apply, users, drift rules.
