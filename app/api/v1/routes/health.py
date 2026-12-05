import logging
from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text
from app.db import Session, engine as dbe
router = APIRouter()
@router.get("/api/v1/health")
def health():
    try:
        with Session() as db: db.execute(text("select 1"))
        return {"status": "ok", "db": dbe.dialect.name}
    except Exception as e:
        logging.getLogger("erp").error("health check failed: %s: %s", type(e).__name__, (str(e).splitlines() or [""])[0][:160])
        return JSONResponse({"status": "down", "db": dbe.dialect.name}, 503)
