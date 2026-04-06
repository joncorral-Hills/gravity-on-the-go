"""
Tests for gchat_notify — runs without a real webhook (mocked).

Run with: pytest tests/ -v
"""

import pytest
from unittest.mock import patch, MagicMock

# ─── Fixtures ─────────────────────────────────────────────────────────────────

@pytest.fixture
def mock_post():
    """Patches requests.post so no real HTTP calls are made."""
    with patch("gchat_notify.notifier.requests.post") as mock:
        mock.return_value = MagicMock(status_code=200, raise_for_status=lambda: None)
        yield mock


@pytest.fixture
def notifier(mock_post):
    from gchat_notify import Notifier
    return Notifier(webhook_url="https://fake-webhook.example.com", app_name="TestApp")


# ─── Notifier Tests ───────────────────────────────────────────────────────────

class TestNotifier:
    def test_send_message(self, notifier, mock_post):
        notifier.send_message("Hello World")
        mock_post.assert_called_once()
        payload = mock_post.call_args.kwargs["json"]
        assert payload["text"] == "Hello World"

    def test_send_progress(self, notifier, mock_post):
        notifier.send_progress("My Task", step=2, total=5, detail="Processing")
        mock_post.assert_called_once()
        payload = mock_post.call_args.kwargs["json"]
        assert "cardsV2" in payload

    def test_send_error(self, notifier, mock_post):
        notifier.send_error("My Task", ValueError("something broke"))
        mock_post.assert_called_once()
        payload = mock_post.call_args.kwargs["json"]
        assert "cardsV2" in payload

    def test_send_completion(self, notifier, mock_post):
        notifier.send_completion("My Task", summary="Done", duration=12.5)
        mock_post.assert_called_once()
        payload = mock_post.call_args.kwargs["json"]
        assert "cardsV2" in payload

    def test_no_webhook_url_returns_false(self, mock_post):
        from gchat_notify import Notifier
        n = Notifier(webhook_url=None, app_name="TestApp")
        result = n.send_message("test")
        assert result is False
        mock_post.assert_not_called()


# ─── Decorator Tests ──────────────────────────────────────────────────────────

class TestDecorators:
    def test_notify_on_error_fires_on_exception(self, mock_post):
        from gchat_notify import notify_on_error, Notifier
        n = Notifier(webhook_url="https://fake.example.com", app_name="TestApp")

        @notify_on_error("Test Task", notifier=n, reraise=False)
        def bad_fn():
            raise RuntimeError("Boom")

        bad_fn()
        mock_post.assert_called_once()

    def test_notify_on_completion_fires_on_return(self, mock_post):
        from gchat_notify import notify_on_completion, Notifier
        n = Notifier(webhook_url="https://fake.example.com", app_name="TestApp")

        @notify_on_completion("Test Task", notifier=n)
        def good_fn():
            return "Done"

        result = good_fn()
        assert result == "Done"
        mock_post.assert_called_once()

    def test_notify_on_error_reraises_by_default(self, mock_post):
        from gchat_notify import notify_on_error, Notifier
        n = Notifier(webhook_url="https://fake.example.com", app_name="TestApp")

        @notify_on_error("Test Task", notifier=n)
        def bad_fn():
            raise RuntimeError("Boom")

        with pytest.raises(RuntimeError):
            bad_fn()


# ─── TaskTracker Tests ────────────────────────────────────────────────────────

class TestTaskTracker:
    def test_sends_progress_per_step(self, mock_post):
        from gchat_notify import TaskTracker, Notifier
        n = Notifier(webhook_url="https://fake.example.com", app_name="TestApp")

        with TaskTracker("My Job", total_steps=3, notifier=n) as task:
            task.step("Step 1")
            task.step("Step 2")
            task.step("Step 3")

        # 3 progress + 1 completion = 4 calls
        assert mock_post.call_count == 4

    def test_sends_error_on_exception(self, mock_post):
        from gchat_notify import TaskTracker, Notifier
        n = Notifier(webhook_url="https://fake.example.com", app_name="TestApp")

        with pytest.raises(ValueError):
            with TaskTracker("Failing Job", total_steps=2, notifier=n) as task:
                task.step("Step 1")
                raise ValueError("Oops")

        # 1 progress + 1 error = 2 calls (no completion)
        assert mock_post.call_count == 2

    def test_silent_mode_sends_nothing(self, mock_post):
        from gchat_notify import TaskTracker, Notifier
        n = Notifier(webhook_url="https://fake.example.com", app_name="TestApp")

        with TaskTracker("Silent Job", total_steps=2, notifier=n, silent=True) as task:
            task.step("Step 1")
            task.step("Step 2")

        mock_post.assert_not_called()
