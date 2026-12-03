import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace

from app.workers.content_worker import canonical_url, fingerprint
from app.workers import content_worker


def test_fingerprint_normalizes_case_and_whitespace():
    assert fingerprint("education", "Market structure  lesson") == fingerprint(
        "education", " MARKET   STRUCTURE LESSON "
    )
    assert fingerprint("news", "Market structure lesson") != fingerprint(
        "education", "Market structure lesson"
    )


def test_news_url_identity_ignores_tracking_query_parameters():
    assert canonical_url("https://example.com/story/?utm_source=feed") == canonical_url(
        "https://EXAMPLE.com/story"
    )


def test_published_rows_normalize_sqlite_naive_timestamps_to_utc(monkeypatch):
    row = SimpleNamespace(published_at=datetime(2026, 12, 3, 10, 0))

    class FakeSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc_value, traceback):
            return False

        async def scalars(self, statement):
            return [row]

    monkeypatch.setattr(content_worker, "SessionLocal", FakeSession)

    result = asyncio.run(content_worker._published_rows(datetime(2026, 12, 2, tzinfo=timezone.utc)))

    assert result[0].published_at == datetime(2026, 12, 3, 10, 0, tzinfo=timezone.utc)
