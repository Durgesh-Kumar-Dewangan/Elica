from fastapi import APIRouter
from .routes import health, imports, components, dependencies, drift, analysis, remediation, reports, audit, auth, settings
api_router = APIRouter()
for m in (health, imports, components, dependencies, drift, analysis, remediation, reports, audit, auth, settings):
    api_router.include_router(m.router)
