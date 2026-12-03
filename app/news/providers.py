from __future__ import annotations
from datetime import datetime, timedelta, timezone
import httpx


class NewsProvider:
    def __init__(self, api_key: str):
        self.api_key = api_key

    async def retrieve(self) -> list[dict]:
        if not self.api_key:
            raise RuntimeError("NEWS_API_KEY is missing")
        query = "(gold OR XAUUSD OR Federal Reserve OR USD) AND (market OR central bank OR inflation)"
        published_after = (datetime.now(timezone.utc) - timedelta(days=2)).date().isoformat()
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.get(
                "https://newsapi.org/v2/everything",
                params={
                    "q": query,
                    "language": "en",
                    "sortBy": "publishedAt",
                    "pageSize": 30,
                    "from": published_after,
                },
                headers={"X-Api-Key": self.api_key},
            )
            response.raise_for_status()
            payload = response.json()
        if payload.get("status") != "ok":
            raise RuntimeError(payload.get("message", "News provider returned an error"))
        return payload.get("articles", [])
