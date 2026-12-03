import asyncio
from datetime import datetime, timedelta, timezone

from app.news.calendar_provider import FinnhubCalendarProvider


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self.payload


class FakeAsyncClient:
    def __init__(self, response, calls):
        self.response = response
        self.calls = calls

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_value, traceback):
        return False

    async def get(self, url, *, params):
        self.calls.append({"url": url, "params": params})
        return self.response


def test_finnhub_calendar_filters_to_upcoming_us_medium_or_high_events(monkeypatch):
    soon = (datetime.now(timezone.utc) + timedelta(hours=2)).replace(microsecond=0)
    past = (datetime.now(timezone.utc) - timedelta(hours=1)).replace(microsecond=0)
    calls = []
    monkeypatch.setattr(
        "app.news.calendar_provider.httpx.AsyncClient",
        lambda **kwargs: FakeAsyncClient(
            FakeResponse({
                "economicCalendar": [
                    {"country": "US", "impact": 3, "event": "CPI", "time": soon.isoformat()},
                    {"country": "US", "impact": 1, "event": "Low impact", "time": soon.isoformat()},
                    {"country": "GB", "impact": 3, "event": "UK CPI", "time": soon.isoformat()},
                    {"country": "US", "impact": 3, "event": "Past event", "time": past.isoformat()},
                ]
            }),
            calls,
        ),
    )

    events = asyncio.run(FinnhubCalendarProvider("test-calendar-key").retrieve())

    assert len(events) == 1
    assert events[0].event == "CPI"
    assert events[0].impact == "High"
    assert events[0].scheduled_at == soon
    assert calls[0]["url"] == FinnhubCalendarProvider.endpoint
    assert calls[0]["params"]["token"] == "test-calendar-key"


def test_finnhub_calendar_requires_a_configured_key():
    try:
        asyncio.run(FinnhubCalendarProvider("").retrieve())
    except RuntimeError as exc:
        assert "missing" in str(exc)
    else:
        raise AssertionError("A missing key must be reported")
