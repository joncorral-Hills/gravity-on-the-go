"""
Decorators for automatic Google Chat notifications.

Usage:
    from gchat_notify import notify_on_error, notify_on_completion, notify_progress

    @notify_on_error("Data Pipeline")
    def run_pipeline():
        ...

    @notify_on_completion("Model Training")
    def train():
        ...

    @notify_on_error("Batch Job")
    @notify_on_completion("Batch Job")
    def batch_job():
        ...
"""

from __future__ import annotations

import functools
import time
import traceback
from typing import Callable, Optional

from .notifier import Notifier


def notify_on_error(
    task_name: str,
    notifier: Optional[Notifier] = None,
    reraise: bool = True,
):
    """
    Decorator: sends an error card to Google Chat if the wrapped function raises.

    Args:
        task_name: Label shown in the error card title.
        notifier:  Notifier instance (uses default config if not provided).
        reraise:   Whether to re-raise the exception after notifying (default True).
    """
    def decorator(fn: Callable):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            n = notifier or Notifier()
            try:
                return fn(*args, **kwargs)
            except Exception as exc:
                tb_str = traceback.format_exc()
                n.send_error(task_name, exc, traceback=tb_str)
                if reraise:
                    raise
        return wrapper
    return decorator


def notify_on_completion(
    task_name: str,
    notifier: Optional[Notifier] = None,
    include_duration: bool = True,
):
    """
    Decorator: sends a completion card to Google Chat when the function returns.

    Args:
        task_name:        Label shown in the completion card title.
        notifier:         Notifier instance (uses default config if not provided).
        include_duration: Whether to include elapsed time in the card.
    """
    def decorator(fn: Callable):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            n = notifier or Notifier()
            start = time.monotonic()
            result = fn(*args, **kwargs)
            duration = time.monotonic() - start if include_duration else None
            # If the function returns a string, use it as the summary
            summary = result if isinstance(result, str) else None
            n.send_completion(task_name, summary=summary, duration=duration)
            return result
        return wrapper
    return decorator


def notify_progress(
    task_name: str,
    steps: list[str],
    notifier: Optional[Notifier] = None,
):
    """
    Decorator: expects the wrapped function to be a generator that yields
    one item per step. Sends a progress card for each yielded item.

    Example:
        @notify_progress("ETL Job", steps=["Extract", "Transform", "Load"])
        def my_pipeline():
            data = extract()
            yield  # step 1 complete
            data = transform(data)
            yield  # step 2 complete
            load(data)
            # step 3 auto-sent on return

    Args:
        task_name: Label shown in progress cards.
        steps:     List of step descriptions.
        notifier:  Notifier instance (uses default config if not provided).
    """
    total = len(steps)

    def decorator(fn: Callable):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            n = notifier or Notifier()
            gen = fn(*args, **kwargs)
            step = 0
            try:
                while True:
                    try:
                        next(gen)
                        step += 1
                        detail = steps[step - 1] if step <= total else f"Step {step}"
                        n.send_progress(task_name, step=step, total=total, detail=detail)
                    except StopIteration as e:
                        # Final step
                        n.send_progress(task_name, step=total, total=total, detail=steps[-1] if steps else "Done")
                        return e.value
            except Exception as exc:
                n.send_error(task_name, exc)
                raise
        return wrapper
    return decorator
