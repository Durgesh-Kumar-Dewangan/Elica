from app.core import secrets, supabase_auth
from app.db import Session, Profile


def test_round_trip_and_ciphertext_is_not_plain():
    stored = secrets.encrypt("userkey12345")
    assert stored.startswith("enc:v1:") and "userkey12345" not in stored
    assert secrets.decrypt(stored) == "userkey12345"


def test_legacy_plain_value_still_readable():
    assert secrets.decrypt("oldplainkey1") == "oldplainkey1"


def test_wrong_key_decrypts_to_empty(monkeypatch):
    stored = secrets.encrypt("userkey12345")
    monkeypatch.setenv("BYOK_ENCRYPTION_KEY", "a-different-key-value")
    assert secrets.decrypt(stored) == ""


def test_saved_key_is_encrypted_in_database(monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    from app.core import supabase_auth
    supabase_auth.create_confirmed_user("byok@example.com", "password123", "byokuser")
    _, body = supabase_auth.sign_in("byok@example.com", "password123")
    client = TestClient(app)
    headers = {"Authorization": "Bearer " + body["access_token"]}
    r = client.put("/api/v1/auth/byok", json={"provider": "groq", "key": "userkey12345", "model": ""}, headers=headers)
    assert r.status_code == 200 and r.json()["byok"]["key_hint"] == "...2345"
    with Session() as db:
        stored = db.query(Profile).filter_by(username="byokuser").one().byok_key
    assert stored.startswith("enc:v1:") and "userkey12345" not in stored
