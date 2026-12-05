import os
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from .api.v1.router import api_router
from .core import auth, obs

app = FastAPI(title="ELICA: ERP Landscape Intelligence & Configuration Auditor", version="1.0", dependencies=[Depends(auth.guard)])
app.add_middleware(CORSMiddleware, allow_origins=os.getenv("CORS_ORIGINS", "*").split(","), allow_methods=["*"], allow_headers=["*"])
@app.middleware("http")
async def limit_body(req, call):
    if int(req.headers.get("content-length") or 0) > 4_000_000: return JSONResponse({"detail": "payload too large (max 4 MB)"}, 413)
    return await call(req)
app.include_router(api_router)
S = os.path.join(os.path.dirname(__file__), "static")
app.mount("/static", StaticFiles(directory=S), name="static")
@app.get("/")
def index(): return FileResponse(os.path.join(S, "index.html"))
obs.setup(app); auth.ensure_admin()
