"""Unit tests for the Discord heartbeat."""

from unittest.mock import MagicMock, patch

from notify.discord_notifier import send_discord_heartbeat


def test_heartbeat_posts_summary():
    stats = {"collected": 10, "new": 4, "prefilter_passed": 2, "matched": 0, "notified": 0, "errors": 0}
    with patch("notify.discord_notifier.requests.post", return_value=MagicMock()) as post:
        assert send_discord_heartbeat(stats, "google", webhook_url="https://example.com/hook") is True
    content = post.call_args.kwargs["json"]["content"]
    assert "collected 10" in content and "matched 0" in content


def test_heartbeat_skips_without_webhook(monkeypatch):
    monkeypatch.delenv("DISCORD_WEBHOOK_URL", raising=False)
    assert send_discord_heartbeat({}, "google") is False
