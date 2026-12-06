"""Supabase Auth (GoTrue) over its REST API. Stdlib only; the Supabase secret key never leaves the server."""
import hashlib, json, os, time, urllib.error, urllib.request

_cache: dict[str, tuple[float, dict]] = {}
_CACHE_SECONDS = 60


def configured() -> bool:
    return bool(os.getenv("SUPABASE_URL") and _publishable() and _secret())


def _publishable() -> str:
    return os.getenv("SUPABASE_PUBLISHABLE_KEY") or os.getenv("SUPABASE_ANON_KEY") or ""


def _secret() -> str:
    return os.getenv("SUPABASE_SECRET_KEY") or os.getenv("SUPABASE_SERVICE_ROLE_KEY") or ""


def _call(method: str, path: str, api_key: str, body: dict | None = None, bearer: str | None = None) -> tuple[int, dict]:
    if not configured():
        raise RuntimeError("Supabase Auth is not configured: set SUPABASE_URL and the Supabase keys")
    headers = {"apikey": api_key, "Content-Type": "application/json", "Authorization": "Bearer " + (bearer or api_key)}
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(os.environ["SUPABASE_URL"].rstrip("/") + "/auth/v1" + path, data, headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            raw = r.read()
            return r.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw) if raw else {}
        except ValueError:
            return e.code, {"msg": raw.decode(errors="replace")[:200]}


def _message(body: dict) -> str:
    return str(body.get("msg") or body.get("message") or body.get("error_description") or body.get("error") or "")


def create_confirmed_user(email: str, password: str, username: str) -> tuple[int, dict]:
    """Admin create: the account is usable immediately, so no confirmation email is required."""
    return _call("POST", "/admin/users", _secret(), {
        "email": email, "password": password, "email_confirm": True,
        "user_metadata": {"username": username},
    })


def sign_in(email: str, password: str) -> tuple[int, dict]:
    return _call("POST", "/token?grant_type=password", _publishable(), {"email": email, "password": password})


def update_password(user_id: str, password: str) -> tuple[int, dict]:
    return _call("PUT", f"/admin/users/{user_id}", _secret(), {"password": password})


def verify_token(token: str) -> dict | None:
    """Return the Supabase user for a valid access token, or None. Results are cached briefly per token."""
    key = hashlib.sha256(token.encode()).hexdigest()
    hit = _cache.get(key)
    if hit and hit[0] > time.time():
        return hit[1]
    status, body = _call("GET", "/user", _publishable(), bearer=token)
    if status != 200 or not body.get("id"):
        _cache.pop(key, None)
        return None
    _cache[key] = (time.time() + _CACHE_SECONDS, body)
    return body


def forget_token(token: str) -> None:
    _cache.pop(hashlib.sha256(token.encode()).hexdigest(), None)


def error_message(body: dict) -> str:
    return _message(body)
