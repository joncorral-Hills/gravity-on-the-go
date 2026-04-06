#!/usr/bin/env python3
"""
gravity_runner.py — Gravity on the Go
======================================
A Google Chat bot that routes every message through Gemini 2.5 Flash,
giving you a persistent AI conversation partner right inside Google Chat.

Features:
  • Free-form conversation with Gemini (per-space history)
  • /reset   — clear conversation history for this space
  • /status  — show service health
  • /help    — list commands

Setup:
  1. Run this script: python gravity_runner.py
  2. Start ngrok in another terminal: ./ngrok http 8080
  3. Copy the ngrok HTTPS URL
  4. In Google Cloud Console → Chat API → App URL → paste the ngrok URL
  5. Add the bot to a Google Chat space and start chatting!
"""

import os
import sys
import json
import threading
import requests
from datetime import datetime
from collections import defaultdict
from typing import Optional

# ── Make local package importable ────────────────────────────────────────────
sys.path.insert(0, os.path.dirname(__file__))

from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

from gchat_notify import Notifier, BotServer

# ── Config ────────────────────────────────────────────────────────────────────
GOOGLE_API_KEY   = os.environ.get("GOOGLE_API_KEY", "")
WEBHOOK_URL      = os.environ.get("GCHAT_WEBHOOK_URL", "")
BOT_PORT         = int(os.environ.get("GCHAT_BOT_PORT", 8080))
GEMINI_MODEL     = "gemini-2.5-flash"
GEMINI_ENDPOINT  = (
    f"https://generativelanguage.googleapis.com/v1beta/models/"
    f"{GEMINI_MODEL}:generateContent?key={GOOGLE_API_KEY}"
)

SYSTEM_PROMPT = """You are Gravity, an AI assistant by Jon Corral running inside Google Chat.
You are helpful, concise, and direct. You can assist with:
- Writing and editing copy (marketing, product, emails)
- Data analysis and strategy questions
- Coding and technical problems
- General questions and brainstorming

Keep responses concise — this is a chat interface, not a document editor.
Use Google Chat formatting: *bold*, _italic_, `code`, ```code blocks```.
Never use Markdown headings (###) or [text](url) links — use <url|text> format instead.
"""

# ── Conversation history (per space) ─────────────────────────────────────────
_history: dict[str, list[dict]] = defaultdict(list)
_history_lock = threading.Lock()
MAX_HISTORY_TURNS = 20  # keep last 20 exchanges per space


# ── Gemini API call ───────────────────────────────────────────────────────────
def ask_gemini(space_id: str, user_text: str) -> str:
    """Send user_text to Gemini with conversation history, return response."""
    if not GOOGLE_API_KEY:
        return "❌ GOOGLE_API_KEY not set — cannot reach Gemini."

    with _history_lock:
        history = list(_history[space_id])

    # Build contents array: system + history + new user message
    contents = []

    # Prepend system instruction as first user turn (Gemini v1beta approach)
    contents.append({"role": "user", "parts": [{"text": SYSTEM_PROMPT}]})
    contents.append({"role": "model", "parts": [{"text": "Got it. I'm Gravity, ready to help."}]})

    # Add conversation history
    for turn in history[-MAX_HISTORY_TURNS:]:
        contents.append(turn)

    # Add new user message
    contents.append({"role": "user", "parts": [{"text": user_text}]})

    payload = {
        "contents": contents,
        "generationConfig": {
            "temperature": 0.7,
            "maxOutputTokens": 1024,
        }
    }

    try:
        resp = requests.post(GEMINI_ENDPOINT, json=payload, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        reply = data["candidates"][0]["content"]["parts"][0]["text"].strip()

        # Save to history
        with _history_lock:
            _history[space_id].append({"role": "user", "parts": [{"text": user_text}]})
            _history[space_id].append({"role": "model", "parts": [{"text": reply}]})
            # Trim history
            if len(_history[space_id]) > MAX_HISTORY_TURNS * 2:
                _history[space_id] = _history[space_id][-MAX_HISTORY_TURNS * 2:]

        return reply

    except requests.exceptions.Timeout:
        return "⏱ Gemini timed out — try again in a moment."
    except Exception as exc:
        return f"❌ Gemini error: {exc}"


# ── Card builder for Gemini replies ──────────────────────────────────────────
def gemini_card(reply_text: str, space_id: str) -> dict:
    """Wrap Gemini reply in a clean cardsV2 card."""
    turn_count = len(_history.get(space_id, [])) // 2
    return {
        "cardsV2": [{
            "cardId": f"gravity-reply-{datetime.now().timestamp():.0f}",
            "card": {
                "header": {
                    "title": "🪐 Gravity",
                    "subtitle": f"Turn {turn_count} · {datetime.now().strftime('%H:%M')}",
                    "imageUrl": "https://fonts.gstatic.com/s/i/googlematerialicons/smart_toy/v1/googlematerialicons-smart_toy-48dp.png",
                    "imageType": "CIRCLE",
                },
                "sections": [{
                    "widgets": [
                        {"textParagraph": {"text": reply_text}},
                    ]
                }]
            }
        }]
    }


# ── Bot setup ─────────────────────────────────────────────────────────────────
notifier = Notifier()
bot = BotServer(port=BOT_PORT, notifier=notifier)


@bot.command("/reset")
def cmd_reset(event):
    space_id = event.get("space", {}).get("name", "default")
    with _history_lock:
        _history[space_id] = []
    return "🔄 Conversation history cleared. Starting fresh!"


@bot.command("/status")
def cmd_status(event):
    gemini_ok = bool(GOOGLE_API_KEY)
    webhook_ok = bool(WEBHOOK_URL)
    lines = [
        f"*Gravity on the Go — Status*",
        f"{'✅' if gemini_ok else '❌'} Gemini 2.5 Flash: {'Connected' if gemini_ok else 'No API key'}",
        f"{'✅' if webhook_ok else '❌'} Google Chat webhook: {'Configured' if webhook_ok else 'Missing'}",
        f"🕐 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
    ]
    return "\n".join(lines)


@bot.command("/help")
def cmd_help(event):
    return (
        "*🪐 Gravity — Commands*\n"
        "Just type anything to start a conversation with Gemini.\n\n"
        "• `/reset` — clear this space's conversation history\n"
        "• `/status` — check service health\n"
        "• `/help` — show this message"
    )


# ── Catch-all: route everything else to Gemini ───────────────────────────────
# Monkey-patch _dispatch to add a catch-all Gemini fallback
_original_dispatch = bot._dispatch

def _gemini_dispatch(event: dict) -> Optional[str]:
    """Override dispatch: handle slash commands, send everything else to Gemini."""
    event_type = event.get("type", "")
    if event_type in ("ADDED_TO_SPACE", "REMOVED_FROM_SPACE"):
        if event_type == "ADDED_TO_SPACE":
            return (
                "👋 *Hi! I'm Gravity.*\n"
                "Ask me anything — I'm powered by Gemini 2.5 Flash.\n"
                "Type `/help` for commands."
            )
        return None

    message = event.get("message", {})
    raw_text = (message.get("argumentText") or message.get("text") or "").strip()
    space_id = event.get("space", {}).get("name", "default")

    if not raw_text:
        return None

    # Handle slash commands
    lower = raw_text.lower()
    for keyword, handler in bot._handlers.items():
        if lower == keyword or lower.startswith(keyword + " "):
            try:
                return str(handler(event))
            except Exception as exc:
                return f"❌ Error in `{keyword}`: {exc}"

    # Everything else → Gemini
    reply = ask_gemini(space_id, raw_text)

    # Post as a card via webhook (richer than plain text HTTP response)
    if WEBHOOK_URL:
        try:
            requests.post(WEBHOOK_URL, json=gemini_card(reply, space_id), timeout=10)
            return None  # Card already sent via webhook
        except Exception:
            pass

    # Fallback: return as plain text if webhook fails
    return reply


bot._dispatch = _gemini_dispatch


# ── Main ──────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("╔══════════════════════════════════════════╗")
    print("║   🪐 Gravity on the Go — Chat Bot        ║")
    print("╚══════════════════════════════════════════╝")
    print(f"  Port   : {BOT_PORT}")
    print(f"  Gemini : {'✅ Connected' if GOOGLE_API_KEY else '❌ No API key'}")
    print(f"  Webhook: {'✅ Set' if WEBHOOK_URL else '❌ Not set'}")
    print()
    print("  Next step:")
    print("  1. Run ngrok in another terminal: ./ngrok http 8080")
    print("  2. Copy the HTTPS URL from ngrok")
    print("  3. Paste it in Google Cloud Console → Chat API → App URL")
    print()
    print(f"  Listening on http://0.0.0.0:{BOT_PORT}/")
    print("  Press Ctrl+C to stop.\n")

    if WEBHOOK_URL:
        notifier.send_message(
            f"🪐 *Gravity is online* — Gemini 2.5 Flash connected.\n"
            f"Start chatting or type `/help` for commands."
        )

    bot.run_forever()
