"""
gchat_notify — Universal Google Chat notification library.

Usage:
    from gchat_notify import Notifier, TaskTracker
    from gchat_notify import notify_on_error, notify_on_completion

    notifier = Notifier()
    notifier.send_progress("My Task", step=1, total=5, detail="Loading data")
"""

from .notifier import Notifier
from .decorators import notify_on_error, notify_on_completion, notify_progress
from .context_managers import TaskTracker
from .bot import BotServer

__version__ = "1.0.0"
__all__ = [
    "Notifier",
    "TaskTracker",
    "BotServer",
    "notify_on_error",
    "notify_on_completion",
    "notify_progress",
]
