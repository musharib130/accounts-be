import uuid

from app.services.token_service import (
    create_access_token,
    create_refresh_token,
    decode_token,
)


class TestTokenService:
    def test_create_access_token_returns_string(self):
        user_id = uuid.uuid4()
        token = create_access_token(user_id, "admin")
        assert isinstance(token, str)
        assert token.count(".") == 2

    def test_access_token_contains_sub(self):
        user_id = uuid.uuid4()
        token = create_access_token(user_id, "admin")
        decoded = decode_token(token)
        assert decoded["sub"] == str(user_id)

    def test_access_token_contains_role(self):
        token = create_access_token(uuid.uuid4(), "admin")
        decoded = decode_token(token)
        assert decoded["role"] == "admin"

    def test_access_token_has_type_access(self):
        token = create_access_token(uuid.uuid4(), "user")
        decoded = decode_token(token)
        assert decoded["type"] == "access"

    def test_access_token_has_expiry(self):
        token = create_access_token(uuid.uuid4(), "user")
        decoded = decode_token(token)
        assert "exp" in decoded

    def test_decode_token_valid(self):
        token = create_access_token(uuid.uuid4(), "user")
        decoded = decode_token(token)
        assert all(k in decoded for k in ("sub", "role", "type", "exp", "iat"))

    def test_decode_token_expired(self, monkeypatch):
        import app.services.token_service as ts
        from datetime import timedelta

        monkeypatch.setattr(ts.settings, "ACCESS_TOKEN_EXPIRE_MINUTES", -1)
        user_id = uuid.uuid4()
        token = create_access_token(user_id, "user")
        import jwt
        try:
            decode_token(token)
            assert False, "Should have raised"
        except ValueError as e:
            assert "expired" in str(e).lower()

    def test_decode_token_malformed(self):
        try:
            decode_token("not.a.token")
            assert False, "Should have raised"
        except ValueError:
            pass

    def test_refresh_token_has_type_refresh(self):
        user_id = uuid.uuid4()
        token = create_refresh_token(user_id)
        decoded = decode_token(token)
        assert decoded["type"] == "refresh"

    def test_refresh_token_longer_expiry(self):
        user_id = uuid.uuid4()
        at_decoded = decode_token(create_access_token(user_id, "user"))
        rt_decoded = decode_token(create_refresh_token(user_id))
        assert rt_decoded["exp"] > at_decoded["exp"]
