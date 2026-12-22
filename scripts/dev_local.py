"""Run or test the whole stack locally, cut off from Supabase, email and chat alerts.

    uv run --project backend python scripts/dev_local.py          # backend :8000 + frontend :3000
    uv run --project backend python scripts/dev_local.py --test   # every test suite
    uv run --project backend python scripts/dev_local.py --copy-prod  # prod data -> local

Real environment variables override the .env files, so the files are left untouched.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB_FILE = Path.home() / ".stridealytics" / "local.db"  # outside the repository

# Blank means "not configured" to every module.
BLANK = (
    "DATABASE_URL",
    "SUPABASE_URL",
    "SUPABASE_KEY",
    "SUPABASE_ANON_KEY",
    "SUPABASE_SERVICE_ROLE_KEY",
    "SUPABASE_JWT_SECRET",
    "SUPABASE_JWKS_URL",
    "SENDGRID_API_KEY",
    "SLACK_WEBHOOK",
    "SLACK_WEBHOOK_URL",
    "DISCORD_WEBHOOK_URL",
    "GOOGLE_SERVICE_ACCOUNT_JSON",
    "GOOGLE_SHEETS_SPREADSHEET_ID",
)


def local_env() -> dict[str, str]:
    env = dict(os.environ)
    env.pop("VIRTUAL_ENV", None)  # each module has its own .venv
    env.update(dict.fromkeys(BLANK, ""))
    env.update(
        ENVIRONMENT="development",
        ALPHA_DRY_RUN="1",
        INGEST_LIVE="0",
        CORS_ORIGINS="http://localhost:3000,http://localhost:5173",
        VITE_API_URL="http://localhost:8000",
        VITE_DEV_AUTH_BYPASS="true",
    )
    return env


def command(name: str, *args: str) -> list[str]:
    path = shutil.which(name)
    if not path:
        sys.exit(f"{name} is not on PATH.")
    return [path, *args]


def run_tests() -> int:
    suites = [
        ("backend", command("uv", "run", "pytest", "tests", "-q")),
        ("alpha", command("uv", "run", "pytest", "tests", "-q")),
        ("scheduler", command("uv", "run", "pytest", "tests", "-q")),
        ("frontend", command("npm", "run", "verify")),
        ("frontend", command("npm", "test")),
    ]
    env = local_env()
    # The frontend tests stub their own settings.
    env.pop("VITE_API_URL")
    env.pop("VITE_DEV_AUTH_BYPASS")
    failed = [
        f"{module}: {' '.join(cmd[1:])}"
        for module, cmd in suites
        if subprocess.run(cmd, cwd=ROOT / module, env=env).returncode != 0
    ]
    print("\nFailed: " + "; ".join(failed) if failed else "\nAll suites passed.")
    return 1 if failed else 0


def stop(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    if os.name == "nt":  # also stop the reloader and node child processes
        subprocess.run(
            ["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True
        )
    else:
        process.terminate()


def copy_prod() -> int:
    """Replace the local database with production rows. Production is only read."""
    DB_FILE.parent.mkdir(exist_ok=True)
    copy = command("uv", "run", "python", "scripts/copy_to_local.py", "--ask")
    # High enough for the whole options table; a --limit typed by hand still wins.
    copy += ["--target", str(DB_FILE), "--limit", "100000", *sys.argv[2:]]
    return subprocess.run(copy, cwd=ROOT / "backend", env=local_env()).returncode


def serve() -> int:
    DB_FILE.parent.mkdir(exist_ok=True)
    if not (ROOT / "frontend" / "node_modules").exists():
        if subprocess.run(command("npm", "ci"), cwd=ROOT / "frontend").returncode:
            sys.exit("Installing the frontend packages failed.")
    env = local_env()
    env["DATABASE_URL"] = f"sqlite+aiosqlite:///{DB_FILE.as_posix()}"
    # `python -m` avoids the uvicorn.exe launcher, which Windows Application
    # Control policies can block.
    backend = command(
        "uv", "run", "python", "-m", "uvicorn", "app.main:app", "--reload", "--port", "8000"
    )
    frontend = command("npm", "run", "dev")
    print(
        f"Database: {DB_FILE}\nApp: http://localhost:3000   API docs: http://localhost:8000/docs"
    )
    processes = [
        subprocess.Popen(backend, cwd=ROOT / "backend", env=env),
        subprocess.Popen(frontend, cwd=ROOT / "frontend", env=env),
    ]
    try:
        while all(p.poll() is None for p in processes):
            time.sleep(1)
        return 1  # one server exited on its own
    except KeyboardInterrupt:
        return 0
    finally:
        for process in processes:
            stop(process)


if __name__ == "__main__":
    modes = {"--test": run_tests, "--copy-prod": copy_prod}
    sys.exit(modes.get(next(iter(sys.argv[1:]), ""), serve)())
