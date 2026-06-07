from app.services.password_service import hash_password, verify_password


class TestPasswordService:
    def test_hash_password_returns_string(self):
        pwd = "SecurePass123!"
        result = hash_password(pwd)
        assert isinstance(result, str)

    def test_hash_password_differs_from_input(self):
        pwd = "SecurePass123!"
        result = hash_password(pwd)
        assert result != pwd

    def test_hash_password_includes_salt(self):
        pwd = "SecurePass123!"
        result = hash_password(pwd)
        assert result.startswith("$2b$")

    def test_verify_password_correct(self):
        pwd = "SecurePass123!"
        hashed = hash_password(pwd)
        assert verify_password(pwd, hashed) is True

    def test_verify_password_incorrect(self):
        pwd = "SecurePass123!"
        hashed = hash_password(pwd)
        assert verify_password("WrongPass456!", hashed) is False

    def test_verify_password_empty(self):
        hashed = hash_password("real")
        assert verify_password("", hashed) is False

    def test_hash_is_not_deterministic(self):
        pwd = "SamePass123"
        h1 = hash_password(pwd)
        h2 = hash_password(pwd)
        assert h1 != h2

    def test_verify_password_special_chars(self):
        pwd = "P@$$w0rd!~#ábć"
        hashed = hash_password(pwd)
        assert verify_password(pwd, hashed) is True
