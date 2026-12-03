from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

import httpx


@dataclass(frozen=True)
class CalendarEvent:
    event: str
    country: str
    impact: str
    scheduled_at: datetime
    actual: str | None
    estimate: str | None
    previous: str | None


class FinnhubCalendarProvider:
    endpoint = "https://finnhub.io/api/v1/calendar/economic"

    def __init__(self, api_key: str):
        self.api_key = api_key

    async def retrieve(self) -> list[CalendarEvent]:
        if not self.api_key:
            raise RuntimeError("ECONOMIC_CALENDAR_API_KEY is missing")
        now = datetime.now(timezone.utc)
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.get(
                self.endpoint,
                params={
                    "from": now.date().isoformat(),
                    "to": (now + timedelta(days=1)).date().isoformat(),
                    "token": self.api_key,
                },
            )
            response.raise_for_status()
            payload = response.json()
        if payload.get("error"):
            raise RuntimeError("Economic calendar provider returned an error")

        events = []
        for item in payload.get("economicCalendar", []):
            country = str(item.get("country") or "").upper()
            impact = self._impact(item.get("impact"))
            name = str(item.get("event") or "").strip()
            scheduled_at = self._parse_time(item.get("time"))
            if (
                country != "US"
                or impact not in ("Medium", "High")
                or not name
                or scheduled_at is None
                or scheduled_at < now
                or scheduled_at > now + timedelta(hours=24)
            ):
                continue
            events.append(CalendarEvent(
                name,
                country,
                impact,
                scheduled_at,
                self._value(item.get("actual")),
                self._value(item.get("estimate")),
                self._value(item.get("prev")),
            ))
        return sorted(events, key=lambda event: event.scheduled_at)

    @staticmethod
    def _impact(value: object) -> str:
        if isinstance(value, str) and value.casefold() in ("high", "medium", "low"):
            return value.capitalize()
        try:
            numeric = int(value)
        except (TypeError, ValueError):
            return "Unknown"
        return {3: "High", 2: "Medium", 1: "Low"}.get(numeric, "Unknown")

    @staticmethod
    def _parse_time(value: object) -> datetime | None:
        if not isinstance(value, str) or not value.strip():
            return None
        try:
            parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)

    @staticmethod
    def _value(value: object) -> str | None:
        return None if value in (None, "") else str(value)
