from app.core.config import Settings, settings


class TestConfigDefaults:
    def test_app_name(self):
        assert settings.APP_NAME == "Immutable Accounting System"

    def test_debug_default_false(self):
        assert settings.DEBUG is False

    def test_database_url_default(self):
        assert settings.DATABASE_URL == "sqlite:///./accounts.db"

    def test_api_prefix(self):
        assert settings.API_V1_PREFIX == "/v1"


class TestConfigEnvOverride:
    def test_debug_override(self, monkeypatch):
        monkeypatch.setenv("DEBUG", "true")
        test_settings = Settings(_env_file=None)
        assert test_settings.DEBUG is True
