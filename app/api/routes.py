from fastapi import APIRouter
from app.config import get_settings

router = APIRouter()


@router.get("/health")
async def health():
    settings = get_settings()
    return {
        "status": "online",
        "channel_configured": bool(settings.channel),
        "market_provider": settings.market_data_provider,
        "news_provider": settings.news_provider,
        "content_enabled": settings.content_enabled,
        "publishing_paused": settings.publishing_paused,
    }


@router.get("/settings")
async def settings():
    value = get_settings()
    return {
        "timezone": value.timezone,
        "market_provider": value.market_data_provider,
        "news_provider": value.news_provider,
        "content_enabled": value.content_enabled,
        "publishing_paused": value.publishing_paused,
        "channel": value.channel,
    }
