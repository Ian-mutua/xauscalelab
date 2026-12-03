import asyncio
from types import SimpleNamespace

from app.telegram import publisher as publisher_module
from app.telegram.publisher import TelegramPublisher
from app.workers import content_worker


def test_news_visual_falls_back_to_infographic_when_photo_and_chart_fail(monkeypatch):
    statuses = {}

    async def set_status(key, value):
        statuses[key] = value

    async def unavailable_chart(price_service):
        raise RuntimeError("no verified OHLC")

    async def no_editorial_image(self, query):
        return None

    class FakePriceService:
        pass

    monkeypatch.setattr(content_worker, "set_setting", set_status)
    monkeypatch.setattr(content_worker, "xauusd_context_chart", unavailable_chart)
    monkeypatch.setattr(content_worker.EditorialImageProvider, "find_relevant_image", no_editorial_image)
    candidate = content_worker.ContentCandidate(
        "news",
        "Gold market update",
        "📰 Gold update. Source: Example.",
        "https://example.com/gold-news",
        visual_query="Gold market update",
        visual_summary="A source-attributed gold market development.",
        visual_publisher="Example",
        visual_published_at="2026-12-03T10:00:00Z",
    )

    result = asyncio.run(content_worker._prepare_news_visual(candidate, FakePriceService()))

    assert result.image_bytes.startswith(b"\x89PNG")
    assert result.image_source == "Generated source-attributed news infographic"
    assert "no unverified market data" in result.text
    assert statuses["image_retrieval_status"] == "available_no_relevant_image"
    assert statuses["chart_generation_status"] == "infographic_generated_from_source_attributed_news"
    assert statuses["news_image_status"] == "source_attributed_news_infographic"


def test_licensed_relevant_image_is_preferred_over_chart(monkeypatch):
    async def set_status(key, value):
        pass

    async def editorial_image(self, query):
        return b"licensed-image-bytes", "Image by Artist, CC BY 4.0"

    async def chart_must_not_run(price_service):
        raise AssertionError("OHLC chart should only run when no licensed image is available")

    monkeypatch.setattr(content_worker, "set_setting", set_status)
    monkeypatch.setattr(content_worker.EditorialImageProvider, "find_relevant_image", editorial_image)
    monkeypatch.setattr(content_worker, "xauusd_context_chart", chart_must_not_run)
    candidate = content_worker.ContentCandidate(
        "news",
        "Gold market update",
        "📰 Gold update. Source: Example.",
        "https://example.com/gold-news",
    )

    result = asyncio.run(content_worker._prepare_news_visual(candidate, object()))

    assert result.image_bytes == b"licensed-image-bytes"
    assert result.image_source == "Image by Artist, CC BY 4.0"
    assert "Image by Artist" in result.text


def test_news_stays_text_only_if_all_visual_fallbacks_fail(monkeypatch):
    async def set_status(key, value):
        pass

    async def no_chart(price_service):
        raise RuntimeError("chart unavailable")

    async def no_photo(self, query):
        raise RuntimeError("image service unavailable")

    monkeypatch.setattr(content_worker, "set_setting", set_status)
    monkeypatch.setattr(content_worker, "xauusd_context_chart", no_chart)
    monkeypatch.setattr(content_worker.EditorialImageProvider, "find_relevant_image", no_photo)
    monkeypatch.setattr(
        content_worker,
        "news_infographic",
        lambda *args: (_ for _ in ()).throw(RuntimeError("renderer unavailable")),
    )
    candidate = content_worker.ContentCandidate(
        "news",
        "Gold market update",
        "📰 Gold update. Source: Example.",
        "https://example.com/gold-news",
    )

    result = asyncio.run(content_worker._prepare_news_visual(candidate, object()))

    assert result.image_bytes is None
    assert result.text == candidate.text


def test_generated_photo_failure_falls_back_to_caption_text(monkeypatch):
    sent_text = []

    class FakeBot:
        async def send_photo(self, *args, **kwargs):
            raise RuntimeError("photo upload failed")

        async def send_message(self, chat_id, text, **kwargs):
            sent_text.append(text)
            return SimpleNamespace(message_id=42)

    monkeypatch.setattr(
        publisher_module,
        "get_settings",
        lambda: SimpleNamespace(publishing_paused=False, channel="@test-channel"),
    )
    publisher = TelegramPublisher(FakeBot())

    message_id = asyncio.run(publisher.photo_bytes(b"not-a-real-image", "caption fallback"))

    assert message_id == 42
    assert sent_text == ["caption fallback"]
    assert publisher.last_photo_succeeded is False
