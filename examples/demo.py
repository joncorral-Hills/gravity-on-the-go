"""
Demo script — sends sample notifications to Google Chat.

Setup:
    1. Copy .env.example to .env and set GCHAT_WEBHOOK_URL
    2. Run: python examples/demo.py
"""

import sys
import os
import time

# Allow running from the project root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from gchat_notify import Notifier, TaskTracker, notify_on_error, notify_on_completion

notifier = Notifier(app_name="Demo Script")


def demo_direct():
    """Direct API usage."""
    print("Sending progress message...")
    notifier.send_progress("Demo Task", step=1, total=3, detail="Loading data")
    time.sleep(1)

    notifier.send_progress("Demo Task", step=2, total=3, detail="Processing records")
    time.sleep(1)

    notifier.send_progress("Demo Task", step=3, total=3, detail="Saving results")
    time.sleep(1)

    notifier.send_completion("Demo Task", summary="Processed 1,200 records", duration=3.0)
    print("✅ Progress + completion sent!")


def demo_context_manager():
    """TaskTracker context manager usage."""
    print("\nRunning TaskTracker demo...")
    with TaskTracker("Context Manager Demo", total_steps=3, notifier=notifier) as task:
        task.step("Fetching data from API")
        time.sleep(0.5)

        task.step("Running AI analysis")
        time.sleep(0.5)

        task.step("Writing results to spreadsheet")
        time.sleep(0.5)
    print("✅ TaskTracker demo complete!")


def demo_error():
    """Error notification."""
    print("\nSending error notification...")
    try:
        raise ValueError("Example error: database connection timed out")
    except ValueError as e:
        notifier.send_error("Error Demo", e)
    print("✅ Error card sent!")


@notify_on_error("Decorator Demo", reraise=False)
@notify_on_completion("Decorator Demo")
def demo_decorator():
    """Decorator usage."""
    print("\nRunning decorator demo...")
    time.sleep(0.5)
    return "Finished processing 500 items"


if __name__ == "__main__":
    print("=== gchat_notify Demo ===\n")

    if not os.environ.get("GCHAT_WEBHOOK_URL"):
        print("⚠️  GCHAT_WEBHOOK_URL not set. Messages will be printed to console only.")
        print("   Copy .env.example to .env and set your webhook URL, then re-run.\n")

    demo_direct()
    demo_context_manager()
    demo_error()
    demo_decorator()

    print("\n✅ All demos complete! Check your Google Chat space.")
