"""Environment-driven settings: production-safe defaults on hosting platforms."""

import importlib

import pytest
from django.core.exceptions import ImproperlyConfigured

PLATFORM_VARS = (
    "VERCEL", "RENDER", "DJANGO_DEBUG", "DJANGO_SECRET_KEY", "DJANGO_ALLOWED_HOSTS",
    "RENDER_EXTERNAL_HOSTNAME", "VERCEL_PROJECT_PRODUCTION_URL", "VERCEL_BRANCH_URL", "VERCEL_URL",
)


@pytest.fixture
def load_settings(monkeypatch):
    """Re-import config.settings under a clean environment (ignoring any local .env file)."""
    monkeypatch.setattr("dotenv.load_dotenv", lambda *args, **kwargs: None)
    for name in PLATFORM_VARS:
        monkeypatch.delenv(name, raising=False)

    def load(**env):
        for name, value in env.items():
            monkeypatch.setenv(name, value)
        return importlib.reload(importlib.import_module("config.settings"))

    return load


def test_local_development_defaults(load_settings):
    settings = load_settings()
    assert settings.DEBUG is True
    assert settings.ALLOWED_HOSTS == ["localhost", "127.0.0.1"]


def test_vercel_trusts_its_own_domains_and_turns_debug_off(load_settings):
    settings = load_settings(
        VERCEL="1",
        DJANGO_SECRET_KEY="test-secret",
        VERCEL_PROJECT_PRODUCTION_URL="truck-api.vercel.app",
        VERCEL_BRANCH_URL="truck-api-git-main.vercel.app",
        VERCEL_URL="truck-api-abc123.vercel.app",
    )
    assert settings.DEBUG is False
    assert {"truck-api.vercel.app", "truck-api-git-main.vercel.app", "truck-api-abc123.vercel.app"} <= set(
        settings.ALLOWED_HOSTS
    )


def test_render_hostname_is_trusted(load_settings):
    settings = load_settings(RENDER="true", DJANGO_SECRET_KEY="test-secret", RENDER_EXTERNAL_HOSTNAME="truck-api.onrender.com")
    assert settings.DEBUG is False
    assert "truck-api.onrender.com" in settings.ALLOWED_HOSTS


def test_production_refuses_the_dev_secret_key(load_settings):
    with pytest.raises(ImproperlyConfigured):
        load_settings(VERCEL="1")


def test_debug_can_still_be_forced_on(load_settings):
    assert load_settings(VERCEL="1", DJANGO_DEBUG="true").DEBUG is True
