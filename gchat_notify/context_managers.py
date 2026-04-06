"""
Context manager for tracking multi-step tasks with automatic notifications.

Usage:
    from gchat_notify import TaskTracker

    with TaskTracker("PDP Optimization", total_steps=4) as task:
        task.step("Loading product data")
        do_load()

        task.step("Running AI analysis")
        do_analysis()

        task.step("Writing to Google Sheets")
        do_write()

        task.step("Sending report")
        do_report()
    # On exit: sends completion card with duration
    # On exception: sends error card automatically
"""

from __future__ import annotations

import time
from typing import Optional

from .notifier import Notifier


class TaskTracker:
    """
    Context manager that tracks progress of a multi-step task and
    automatically sends Google Chat notifications.

    Args:
        task_name:   Name of the task shown in all cards.
        total_steps: Total number of steps (used for progress bar).
        notifier:    Notifier instance (uses default config if not provided).
        silent:      If True, disables all notifications (useful for testing).

    Example:
        with TaskTracker("My Job", total_steps=3) as task:
            task.step("Step one")
            ...
            task.step("Step two")
            ...
            task.step("Step three")
            ...
    """

    def __init__(
        self,
        task_name: str,
        total_steps: int = 0,
        notifier: Optional[Notifier] = None,
        silent: bool = False,
    ):
        self.task_name = task_name
        self.total_steps = total_steps
        self.notifier = notifier or Notifier()
        self.silent = silent
        self._step = 0
        self._start: float = 0.0
        self._last_detail: str = ""

    def __enter__(self) -> "TaskTracker":
        self._start = time.monotonic()
        self._step = 0
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        duration = time.monotonic() - self._start
        if exc_type is not None:
            if not self.silent:
                import traceback
                tb_str = "".join(traceback.format_exception(exc_type, exc_val, exc_tb))
                self.notifier.send_error(self.task_name, exc_val, traceback=tb_str)
            return False  # Don't suppress the exception
        else:
            if not self.silent:
                self.notifier.send_completion(
                    self.task_name,
                    summary=self._last_detail or None,
                    duration=duration,
                )
        return False

    def step(self, description: str) -> None:
        """
        Advance to the next step and send a progress card.

        Args:
            description: Human-readable description of this step.
        """
        self._step += 1
        self._last_detail = description
        total = self.total_steps or self._step  # If total unknown, use current step
        if not self.silent:
            self.notifier.send_progress(
                self.task_name,
                step=self._step,
                total=total,
                detail=description,
            )

    def warn(self, message: str) -> None:
        """Send a warning card without advancing the step counter."""
        if not self.silent:
            self.notifier.send_warning(self.task_name, message)

    @property
    def current_step(self) -> int:
        return self._step

    @property
    def elapsed(self) -> float:
        return time.monotonic() - self._start
