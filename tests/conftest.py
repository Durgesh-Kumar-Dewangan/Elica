import os, tempfile, uuid
os.environ.update(ERP_DB="sqlite:///" + tempfile.mktemp(suffix=".db"), ADMIN_PASSWORD="pw", SECRET_KEY="t")

from app.core import supabase_auth

# Tests run against an in-memory stand-in for Supabase Auth so they never touch the live project.
_users: dict[str, dict] = {}
_tokens: dict[str, dict] = {}


def _fake_create(email, password, username):
    if email in _users: return 422, {"msg": "User already registered"}
    user = {"id": str(uuid.uuid4()), "email": email, "password": password, "user_metadata": {"username": username}}
    _users[email] = user
    return 200, {k: user[k] for k in ("id", "email", "user_metadata")}


def _fake_sign_in(email, password):
    user = _users.get(email)
    if not user or user["password"] != password: return 400, {"msg": "Invalid login credentials"}
    token = uuid.uuid4().hex
    _tokens[token] = user
    return 200, {"access_token": token, "user": {k: user[k] for k in ("id", "email", "user_metadata")}}


def _fake_update_password(user_id, password):
    for user in _users.values():
        if user["id"] == user_id: user["password"] = password; return 200, {}
    return 404, {"msg": "not found"}


def _fake_verify(token):
    user = _tokens.get(token)
    return {k: user[k] for k in ("id", "email", "user_metadata")} if user else None


supabase_auth.configured = lambda: True
supabase_auth.create_confirmed_user = _fake_create
supabase_auth.sign_in = _fake_sign_in
supabase_auth.update_password = _fake_update_password
supabase_auth.verify_token = _fake_verify
