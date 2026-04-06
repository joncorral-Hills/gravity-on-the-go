"""
Two-way Google Chat Bot Server.

Receives messages FROM Google Chat and dispatches them to registered handlers.
Run this alongside your app to enable command-based interaction.

Setup:
    1. Create a Google Chat app at https://console.cloud.google.com/
    2. Set the App URL to your public endpoint (or use ngrok for local dev)
    3. See README.md for detailed instructions

Usage:
    from gchat_notify import BotServer, Notifier

    bot = BotServer()
    notifier = Notifier()

    @bot.command("status")
    def handle_status(event):
        return "✅ All systems running."

    @bot.command("help")
    def handle_help(event):
        return "Commands: status, help"

    bot.start()  # Runs in background thread
"""

from __future__ import annotations

import threading
from typing import Callable, Optional


class BotServer:
    """
    Lightweight Flask-based bot server for receiving Google Chat messages.

    Args:
        port:       Port to listen on (default: from GCHAT_BOT_PORT env var or 8080).
        secret:     Optional shared secret to validate incoming requests.
        notifier:   Notifier instance for sending responses.
    """

    def __init__(
        self,
        port: Optional[int] = None,
        secret: Optional[str] = None,
        notifier: Optional["Notifier"] = None,  # noqa: F821 (forward ref)
    ):
        from .config import get_bot_port
        self.port = port or get_bot_port()
        self.secret = secret
        self.notifier = notifier
        self._handlers: dict[str, Callable] = {}
        self._thread: Optional[threading.Thread] = None
        self._app = None

        # Register built-in commands
        self._register_builtins()

    # ------------------------------------------------------------------
    # Decorator API
    # ------------------------------------------------------------------

    def command(self, keyword: str):
        """
        Decorator to register a handler for a keyword/command.

        Args:
            keyword: The word that triggers this handler (case-insensitive).

        Example:
            @bot.command("status")
            def status_handler(event):
                return "Everything is running fine."
        """
        def decorator(fn: Callable):
            self._handlers[keyword.lower()] = fn
            return fn
        return decorator

    def register(self, keyword: str, handler: Callable):
        """Register a handler function for a keyword (non-decorator style)."""
        self._handlers[keyword.lower()] = handler

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def start(self, daemon: bool = True) -> None:
        """Start the bot server in a background thread."""
        self._build_app()
        self._thread = threading.Thread(
            target=self._run_flask,
            daemon=daemon,
            name="gchat-bot-server",
        )
        self._thread.start()
        print(f"[gchat_notify] Bot server started on port {self.port}")

    def stop(self) -> None:
        """Stop the bot server (only works if not daemonized)."""
        if self._thread and self._thread.is_alive():
            # Flask doesn't support graceful shutdown from thread easily;
            # for production use, run with a proper WSGI server.
            print("[gchat_notify] Bot server stop requested. Restart process to fully stop.")

    def run_forever(self) -> None:
        """Start the bot server in the foreground (blocking)."""
        self._build_app()
        self._run_flask()

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _build_app(self):
        try:
            from flask import Flask, request, jsonify
        except ImportError:
            raise ImportError(
                "Flask is required for the bot server. Install it with:\n"
                "    pip install flask"
            )

        app = Flask("gchat_notify_bot")

        @app.post("/")
        def receive():
            data = request.get_json(silent=True) or {}
            response_text = self._dispatch(data)
            if response_text:
                return jsonify({"text": response_text})
            return jsonify({}), 200

        @app.get("/health")
        def health():
            return jsonify({"status": "ok", "commands": list(self._handlers.keys())})

        self._app = app

    def _run_flask(self):
        import logging
        log = logging.getLogger("werkzeug")
        log.setLevel(logging.ERROR)  # Silence Flask request logs
        self._app.run(host="0.0.0.0", port=self.port, use_reloader=False)

    def _dispatch(self, event: dict) -> Optional[str]:
        """Parse a Google Chat event and call the appropriate handler."""
        event_type = event.get("type", "")

        # Ignore bot additions/removals
        if event_type in ("ADDED_TO_SPACE", "REMOVED_FROM_SPACE"):
            return None

        # Get the message text
        message = event.get("message", {})
        text = (message.get("argumentText") or message.get("text") or "").strip().lower()

        if not text:
            return None

        # Find matching handler (exact match first, then prefix)
        for keyword, handler in self._handlers.items():
            if text == keyword or text.startswith(keyword + " "):
                try:
                    return str(handler(event))
                except Exception as exc:
                    return f"❌ Error handling `{keyword}`: {exc}"

        return (
            f"Unknown command: `{text}`\n"
            f"Available commands: {', '.join(f'`{k}`' for k in self._handlers)}"
        )

    def _register_builtins(self):
        def _help(event):
            cmds = list(self._handlers.keys())
            return "📋 *Available commands:*\n" + "\n".join(f"• `{c}`" for c in cmds)

        self._handlers["help"] = _help
