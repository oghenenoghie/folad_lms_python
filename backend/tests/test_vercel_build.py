import pytest

from vercel_build import find_config_errors

GOOD = {
    "DJANGO_SETTINGS_MODULE": "config.settings.prod",
    "DJANGO_SECRET_KEY": "k" * 50,
    "DJANGO_ALLOWED_HOSTS": "api.example.com",
    "DATABASE_URL": "postgresql://sms_app:x@ep-a.neon.tech/neondb",
    "MIGRATE_DATABASE_URL": "postgresql://neondb_owner:y@ep-a.neon.tech/neondb",
    "REDIS_URL": "rediss://default:z@example.upstash.io:6379",
}


def test_valid_production_settings_pass():
    assert find_config_errors(GOOD) == []


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("DJANGO_SETTINGS_MODULE", "config.settings.dev"),
        ("DJANGO_SECRET_KEY", "change-me-in-production"),
        ("DJANGO_SECRET_KEY", ""),
        ("DJANGO_ALLOWED_HOSTS", "*"),
        ("DATABASE_URL", ""),
        ("DATABASE_URL", "postgresql://sms_app:x@ep-a-pooler.neon.tech/neondb"),
        ("DATABASE_URL", GOOD["MIGRATE_DATABASE_URL"]),
        ("MIGRATE_DATABASE_URL", ""),
        ("REDIS_URL", "redis://redis:6379/0"),
    ],
)
def test_unsafe_setting_is_refused_without_showing_its_value(name, value):
    errors = find_config_errors({**GOOD, name: value})
    assert len(errors) == 1 and name in errors[0]
    assert "x@ep" not in errors[0] and "change-me" not in errors[0]
