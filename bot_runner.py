#!/Users/JonCorral/Documents/pdp-copy-optimizer/venv/bin/python3
"""
gchat_notify — Standalone Bot Runner
=====================================
Run this script to start the two-way Google Chat bot server.
It runs in the foreground, so keep this terminal open.

Setup:
  1. Copy .env.example to .env and set GCHAT_WEBHOOK_URL
  2. Start ngrok in another terminal: ngrok http 8080
  3. Run: python bot_runner.py

Then in Google Chat, type: @YourBot status
"""

import os
import sys

# Make sure gchat_notify is importable even if not pip-installed
sys.path.insert(0, os.path.dirname(__file__))

from gchat_notify import Notifier, BotServer, TaskTracker

# ─── Configuration ────────────────────────────────────────────────────────────
# Loaded from .env automatically. You can also override here:
# os.environ["GCHAT_WEBHOOK_URL"] = "https://..."
# os.environ["GCHAT_APP_NAME"] = "My Bot"

notifier = Notifier()
bot = BotServer(port=8080, notifier=notifier)

# ─── Register Commands ─────────────────────────────────────────────────────────

@bot.command("status")
def cmd_status(event):
    """Reply with current system status."""
    app_name = os.environ.get("GCHAT_APP_NAME", "App")
    return (
        f"✅ *{app_name} — Online*\n"
        f"Bot server is running and ready."
    )


@bot.command("ping")
def cmd_ping(event):
    """Simple ping/pong to verify the bot is alive."""
    return "🏓 Pong! Bot is alive."


@bot.command("notify")
def cmd_notify(event):
    """
    Send a test notification to this space.
    Usage: @Bot notify
    """
    notifier.send_message("📢 Test notification sent from bot_runner.py")
    return "Notification sent to the webhook!"


@bot.command("run")
def cmd_run(event):
    """
    Trigger a demo task with progress notifications.
    Usage: @Bot run
    """
    import threading

    def demo_task():
        with TaskTracker("Demo Task", total_steps=3, notifier=notifier) as task:
            import time
            task.step("Step 1: Loading data")
            time.sleep(1)
            task.step("Step 2: Processing")
            time.sleep(1)
            task.step("Step 3: Saving results")
            time.sleep(1)

    threading.Thread(target=demo_task, daemon=True).start()
    return "🚀 Demo task started! Watch for progress cards."


# ─── Add your own commands below ──────────────────────────────────────────────
# @bot.command("your_command")
# def cmd_your_command(event):
#     return "Your response"


# ─── Start ────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    app_name = os.environ.get("GCHAT_APP_NAME", "App")
    port = int(os.environ.get("GCHAT_BOT_PORT", 8080))

    print(f"╔══════════════════════════════════════════╗")
    print(f"║   gchat_notify Bot Runner                ║")
    print(f"╚══════════════════════════════════════════╝")
    print(f"  App : {app_name}")
    print(f"  Port: {port}")
    print(f"  Registered commands: {', '.join(bot._handlers.keys())}")
    print()

    if not os.environ.get("GCHAT_WEBHOOK_URL"):
        print("⚠️  WARNING: GCHAT_WEBHOOK_URL not set — outbound notifications disabled.")
        print("   Set it in .env or export it in your shell.\n")
    else:
        print("✅ Webhook URL configured — outbound notifications enabled.")
        notifier.send_message(f"🤖 *{app_name} Bot* is starting up on port {port}...")
        print()

    print(f"Listening on http://0.0.0.0:{port}/")
    print("Make sure ngrok is running: ngrok http " + str(port))
    print("Press Ctrl+C to stop.\n")

    bot.run_forever()
