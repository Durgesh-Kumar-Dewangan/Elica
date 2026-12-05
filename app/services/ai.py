"""LLM access. Order: server key (env) -> user's own key (BYOK, sent per request, never stored) -> deterministic text (callers).
LLM_PROVIDER overrides auto-pick (groq if GROQ_API_KEY, gemini if GEMINI_API_KEY, else ollama)."""
import json, os, re, urllib.error, urllib.request
def provider_name():
    p = os.getenv("LLM_PROVIDER", "").lower()
    if p in ("groq", "gemini", "ollama"): return p
    return "groq" if os.getenv("GROQ_API_KEY") else "gemini" if os.getenv("GEMINI_API_KEY") else "ollama"
def server_ready():
    p = provider_name(); return bool(os.getenv("OLLAMA_MODEL") or os.getenv("OLLAMA_URL")) if p == "ollama" else bool(os.getenv("GROQ_API_KEY" if p == "groq" else "GEMINI_API_KEY"))
def byok_from(h):
    p, k, m = h.get("x-llm-provider", ""), h.get("x-llm-key", "").strip(), h.get("x-llm-model", "").strip()
    if p not in ("groq", "gemini") or not (8 <= len(k) <= 400) or re.search(r"\s", k): return None
    return {"provider": p, "key": k, "model": m if re.fullmatch(r"[\w./:\-]{1,64}", m) and ".." not in m else None}
def _post(url, body, headers, timeout=25):
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json", **headers})
    return json.load(urllib.request.urlopen(req, timeout=timeout))
def _call(p, prompt, key=None, model=None):
    if p == "groq":
        r = _post(os.getenv("GROQ_URL", "https://api.groq.com/openai/v1/chat/completions"),
                  {"model": model or os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"), "temperature": 0, "messages": [{"role": "user", "content": prompt}]},
                  {"Authorization": "Bearer " + (key or os.environ["GROQ_API_KEY"])})
        return r["choices"][0]["message"]["content"]
    if p == "gemini":
        m = model or os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
        r = _post(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
                  {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0}},
                  {"x-goog-api-key": key or os.environ["GEMINI_API_KEY"]})
        return r["candidates"][0]["content"]["parts"][0]["text"]
    return _post(os.getenv("OLLAMA_URL", "http://localhost:11434/api/generate"),
                 {"model": os.getenv("OLLAMA_MODEL", "llama3.2"), "prompt": prompt, "stream": False}, {})["response"]
def _why(e):   # never include the key in messages
    if isinstance(e, urllib.error.HTTPError):
        return {401: "key invalid or expired", 403: "key invalid, expired or not allowed", 404: "model not found: change the model name", 429: "rate limit reached"}.get(e.code, f"provider error {e.code}")
    if isinstance(e, urllib.error.URLError): return "cannot reach the AI provider"
    return str(e) or type(e).__name__
def ask_llm(prompt, byok=None, prefer=False):
    srv = ("server", provider_name(), None, None) if server_ready() else None
    usr = ("byok", byok["provider"], byok["key"], byok["model"]) if byok else None
    errs = []
    for c in ([usr, srv] if prefer else [srv, usr]):
        if not c: continue
        try: return _call(c[1], prompt, c[2], c[3]), f"{c[0]}:{c[1]}"
        except Exception as e: errs.append(f"{c[0]} {c[1]}: {_why(e)}")
    raise RuntimeError("; ".join(errs) or "no AI key configured")
