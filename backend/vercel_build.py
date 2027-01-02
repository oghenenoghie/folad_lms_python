"""Vercel build step for the Django app. See VERCEL_DEPLOYMENT.md.

Vercel installs the dependencies before this and runs collectstatic after it.
Production builds also apply pending migrations; preview builds never do.
"""
import hashlib
import os
import stat
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

APP_DIR = Path(__file__).resolve().parent / "django_app"

# Same Tailwind release as infrastructure/docker/backend.Dockerfile.
TAILWIND_URL = (
    "https://github.com/tailwindlabs/tailwindcss/releases/download/v3.4.13/tailwindcss-linux-x64"
)
TAILWIND_SHA256 = "c91ccc8642f79d7db5538e8d686a4dc18e00a93180f5377208a9a93c7efb9b6a"


def find_config_errors(env) -> list[str]:
    """Settings that would make a production deployment unsafe or unusable.

    Names only: values must never reach the build log.
    """
    errors = []
    if env.get("DJANGO_SETTINGS_MODULE") != "config.settings.prod":
        errors.append("DJANGO_SETTINGS_MODULE must be config.settings.prod")

    # The values in .env.example are public, and this key signs login tokens.
    secret = env.get("DJANGO_SECRET_KEY", "")
    if len(secret) < 32 or "change-me" in secret:
        errors.append("DJANGO_SECRET_KEY must be a private value of at least 32 characters")

    if "*" in env.get("DJANGO_ALLOWED_HOSTS", "*").split(","):
        errors.append("DJANGO_ALLOWED_HOSTS must list the real host names")

    for name in ("DATABASE_URL", "MIGRATE_DATABASE_URL"):
        host = urlsplit(env.get(name, "")).hostname or ""
        if not host or host == "localhost":
            errors.append(f"{name} is missing")
        elif "-pooler" in host:
            errors.append(f"{name} must be Neon's direct address, not the -pooler one")
    app_user = urlsplit(env.get("DATABASE_URL", "")).username
    if app_user and app_user == urlsplit(env.get("MIGRATE_DATABASE_URL", "")).username:
        # The owner role bypasses row-level security, so schools would see each other's data.
        errors.append("DATABASE_URL must use the restricted role, not the one that runs migrations")

    if (urlsplit(env.get("REDIS_URL", "")).hostname or "localhost") in ("localhost", "redis"):
        errors.append("REDIS_URL is missing. Login needs it")
    return errors


def build_css() -> None:
    with urllib.request.urlopen(TAILWIND_URL, timeout=120) as response:
        binary = response.read()
    if hashlib.sha256(binary).hexdigest() != TAILWIND_SHA256:
        sys.exit("The Tailwind download does not match its expected checksum.")
    with tempfile.TemporaryDirectory() as folder:
        tailwind = Path(folder) / "tailwindcss"
        tailwind.write_bytes(binary)
        tailwind.chmod(tailwind.stat().st_mode | stat.S_IXUSR)
        subprocess.run(
            [
                str(tailwind), "-i", "theme_src/input.css", "-o", "static/css/app.css",
                "-c", "theme_src/tailwind.config.js", "--minify",
            ],
            cwd=APP_DIR,
            check=True,
        )


def migrate(env) -> None:
    # Migrations need the table-owning role; the running app keeps the restricted one.
    subprocess.run(
        [sys.executable, "manage.py", "migrate", "--noinput"],
        cwd=APP_DIR,
        env={
            **env,
            "DATABASE_URL": env["MIGRATE_DATABASE_URL"],
            "DIRECT_DATABASE_URL": "",
        },
        check=True,
    )


def main() -> None:
    production = os.environ.get("VERCEL_ENV") == "production"
    if production:
        errors = find_config_errors(os.environ)
        if errors:
            sys.exit("Not deploying. Fix these Vercel settings:\n- " + "\n- ".join(errors))
    build_css()
    if production:
        migrate(os.environ)


if __name__ == "__main__":
    main()
