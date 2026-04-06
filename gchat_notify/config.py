"""
Configuration management for gchat_notify.

Environment variables (set in .env or shell):
    GCHAT_WEBHOOK_URL   - Google Chat Incoming Webhook URL (required for sending)
    GCHAT_BOT_PORT      - Port for the two-way bot server (default: 8080)
    GCHAT_APP_NAME      - Label shown in all messages (default: "App")
"""

import os
from pathlib import Path
from typing import Optional

# Try to load from a .env file if present in the caller's CWD or its parents
def _load_dotenv():
    try:
        from dotenv import load_dotenv
        # Walk up from cwd to find .env
        cwd = Path.cwd()
        for parent in [cwd] + list(cwd.parents):
            env_file = parent / ".env"
            if env_file.exists():
                load_dotenv(env_file)
                return
        # Also try the package's own directory
        pkg_env = Path(__file__).parent.parent / ".env"
        if pkg_env.exists():
            load_dotenv(pkg_env)
    except ImportError:
        pass  # python-dotenv not installed; rely on shell env vars


_load_dotenv()


def get_webhook_url() -> Optional[str]:
    return os.environ.get("GCHAT_WEBHOOK_URL")


def get_bot_port() -> int:
    return int(os.environ.get("GCHAT_BOT_PORT", 8080))


def get_app_name() -> str:
    return os.environ.get("GCHAT_APP_NAME", "App")
