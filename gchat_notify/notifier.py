"""
Core Notifier class — sends messages to Google Chat via Incoming Webhooks.
"""

from __future__ import annotations

import time
import traceback as tb
from typing import Optional
import requests

from .config import get_webhook_url, get_app_name


# Color constants for cards
_COLOR_BLUE = "#4285F4"
_COLOR_GREEN = "#34A853"
_COLOR_RED = "#EA4335"
_COLOR_YELLOW = "#FBBC05"


def _progress_bar(step: int, total: int, width: int = 10) -> str:
    filled = round((step / total) * width) if total else 0
    return "█" * filled + "░" * (width - filled)


class Notifier:
    """
    Universal Google Chat notifier. Sends rich card messages via Incoming Webhook.

    Args:
        webhook_url: Override the GCHAT_WEBHOOK_URL env var.
        app_name:    Override the GCHAT_APP_NAME env var.

    Examples:
        >>> from gchat_notify import Notifier
        >>> n = Notifier()
        >>> n.send_progress("ETL Job", step=2, total=5, detail="Transforming records")
        >>> n.send_error("ETL Job", RuntimeError("Connection lost"))
        >>> n.send_completion("ETL Job", summary="Processed 1,200 records", duration=42.3)
    """

    def __init__(
        self,
        webhook_url: Optional[str] = None,
        app_name: Optional[str] = None,
    ):
        self.webhook_url = webhook_url or get_webhook_url()
        self.app_name = app_name or get_app_name()
        self._start_times: dict[str, float] = {}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def send_message(self, text: str) -> bool:
        """Send a plain text message."""
        return self._post({"text": text})

    def send_progress(
        self,
        task: str,
        step: int,
        total: int,
        detail: Optional[str] = None,
    ) -> bool:
        """Send a progress update card."""
        pct = int((step / total) * 100) if total else 0
        bar = _progress_bar(step, total)
        subtitle = detail or f"Step {step} of {total}"

        card = self._build_card(
            title=f"⏳ {task}",
            subtitle=subtitle,
            color=_COLOR_BLUE,
            fields=[
                ("Progress", f"{bar}  {pct}% ({step}/{total})"),
                ("App", self.app_name),
            ],
        )
        return self._post({"cardsV2": [card]})

    def send_error(
        self,
        task: str,
        error: Exception | str,
        traceback: Optional[str] = None,
    ) -> bool:
        """Send an error alert card."""
        err_str = str(error)
        if isinstance(error, Exception) and traceback is None:
            traceback = tb.format_exc()

        fields = [
            ("Error", err_str),
            ("App", self.app_name),
        ]
        if traceback and traceback.strip() != "NoneType: None":
            # Truncate long tracebacks
            tb_short = traceback.strip()[-600:]
            fields.append(("Traceback", f"```\n{tb_short}\n```"))

        card = self._build_card(
            title=f"🔴 Error in {task}",
            subtitle="An error occurred",
            color=_COLOR_RED,
            fields=fields,
        )
        return self._post({"cardsV2": [card]})

    def send_completion(
        self,
        task: str,
        summary: Optional[str] = None,
        duration: Optional[float] = None,
    ) -> bool:
        """Send a completion success card."""
        fields = [("App", self.app_name)]
        if summary:
            fields.insert(0, ("Summary", summary))
        if duration is not None:
            fields.append(("Duration", _fmt_duration(duration)))

        card = self._build_card(
            title=f"✅ {task} — Complete",
            subtitle=summary or "Task finished successfully",
            color=_COLOR_GREEN,
            fields=fields,
        )
        return self._post({"cardsV2": [card]})

    def send_warning(self, task: str, message: str) -> bool:
        """Send a warning card."""
        card = self._build_card(
            title=f"⚠️ Warning: {task}",
            subtitle=message,
            color=_COLOR_YELLOW,
            fields=[("App", self.app_name)],
        )
        return self._post({"cardsV2": [card]})

    # Timer helpers — track task start times
    def start_timer(self, task: str):
        self._start_times[task] = time.monotonic()

    def elapsed(self, task: str) -> Optional[float]:
        start = self._start_times.get(task)
        return (time.monotonic() - start) if start is not None else None

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _build_card(
        self,
        title: str,
        subtitle: str,
        color: str,
        fields: list[tuple[str, str]],
    ) -> dict:
        widgets = []
        for label, value in fields:
            widgets.append({
                "decoratedText": {
                    "topLabel": label,
                    "text": value,
                    "wrapText": True,
                }
            })

        return {
            "cardId": "gchat_notify_card",
            "card": {
                "header": {
                    "title": title,
                    "subtitle": subtitle,
                    "imageUrl": _color_icon(color),
                    "imageType": "CIRCLE",
                },
                "sections": [{"widgets": widgets}],
            },
        }

    def _post(self, payload: dict) -> bool:
        if not self.webhook_url:
            print(
                "[gchat_notify] WARNING: GCHAT_WEBHOOK_URL not set. "
                "Message not sent."
            )
            return False
        try:
            resp = requests.post(self.webhook_url, json=payload, timeout=10)
            resp.raise_for_status()
            return True
        except Exception as exc:
            print(f"[gchat_notify] Failed to send message: {exc}")
            return False


# ------------------------------------------------------------------
# Utilities
# ------------------------------------------------------------------

def _fmt_duration(seconds: float) -> str:
    if seconds < 60:
        return f"{seconds:.1f}s"
    elif seconds < 3600:
        m, s = divmod(int(seconds), 60)
        return f"{m}m {s}s"
    else:
        h, rem = divmod(int(seconds), 3600)
        m, s = divmod(rem, 60)
        return f"{h}h {m}m {s}s"


def _color_icon(color: str) -> str:
    # Returns a placeholder icon URL (Google Chat requires a real URL for images)
    # We encode the color as a query param so cards are visually distinct
    icons = {
        "#4285F4": "https://fonts.gstatic.com/s/i/googlematerialicons/info/v4/white-24dp/1x/gm_info_white_24dp.png",
        "#34A853": "https://fonts.gstatic.com/s/i/googlematerialicons/check_circle/v6/white-24dp/1x/gm_check_circle_white_24dp.png",
        "#EA4335": "https://fonts.gstatic.com/s/i/googlematerialicons/error/v4/white-24dp/1x/gm_error_white_24dp.png",
        "#FBBC05": "https://fonts.gstatic.com/s/i/googlematerialicons/warning/v5/white-24dp/1x/gm_warning_white_24dp.png",
    }
    return icons.get(color, icons["#4285F4"])
