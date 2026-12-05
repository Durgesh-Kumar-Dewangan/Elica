import json, logging, os, time
class JF(logging.Formatter):
    def format(self, r): return json.dumps({"ts": self.formatTime(r), "level": r.levelname, "msg": r.getMessage()})
def setup(app):
    h = logging.StreamHandler(); h.setFormatter(JF()); lg = logging.getLogger("erp"); lg.addHandler(h); lg.setLevel(logging.INFO)
    @app.middleware("http")
    async def mw(req, call):
        t = time.perf_counter(); r = await call(req)
        lg.info(f"{req.method} {req.url.path} {r.status_code} {(time.perf_counter() - t) * 1000:.1f}ms"); return r
    if os.getenv("OTEL_ENABLED") == "1":
        try:
            from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor; FastAPIInstrumentor.instrument_app(app)
        except ImportError: lg.warning("OTEL_ENABLED=1 but opentelemetry-instrumentation-fastapi is not installed")
