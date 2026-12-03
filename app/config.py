import os
from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    telegram_bot_token: str = Field(default="", validation_alias="TELEGRAM_BOT_TOKEN")
    telegram_channel_username: str = Field(default="@XAU_Scalelab", validation_alias="TELEGRAM_CHANNEL_USERNAME")
    telegram_channel_username_alias: str = Field(default="", validation_alias="CHANNEL_USERNAME")
    telegram_channel_id: str = Field(default="", validation_alias="TELEGRAM_CHANNEL_ID")
    telegram_admin_ids: str = Field(default="", validation_alias="TELEGRAM_ADMIN_IDS")
    admin_user_id_alias: str = Field(default="", validation_alias="ADMIN_USER_ID")
    twelve_data_api_key: str = Field(default="", validation_alias="TWELVE_DATA_API_KEY")
    news_api_key: str = Field(default="", validation_alias="NEWS_API_KEY")
    economic_calendar_api_key: str = Field(default="", validation_alias="ECONOMIC_CALENDAR_API_KEY")
    database_url: str = Field(default="sqlite+aiosqlite:///./data/xau_scalelab.db", validation_alias="DATABASE_URL")
    market_data_provider: str = Field(default="twelvedata", validation_alias="MARKET_DATA_PROVIDER")
    mt5_symbols: str = Field(default="XAUUSD,XAUUSDm,XAUUSD.a", validation_alias="MT5_SYMBOLS")
    news_provider: str = Field(default="newsapi", validation_alias="NEWS_PROVIDER")
    timezone: str = Field(default="Africa/Nairobi", validation_alias="TIMEZONE")
    market_freshness_seconds: int = Field(default=300, ge=1, validation_alias="MARKET_FRESHNESS_SECONDS")
    content_enabled: bool = Field(default=True, validation_alias="CONTENT_ENABLED")
    publishing_paused: bool = Field(default=False, validation_alias="PUBLISHING_PAUSED")
    min_post_interval_minutes: int = Field(default=30, ge=1, validation_alias="MIN_POST_INTERVAL_MINUTES")
    max_posts_per_hour: int = Field(default=2, ge=1, validation_alias="MAX_POSTS_PER_HOUR")
    max_posts_per_day: int = Field(default=12, ge=1, validation_alias="MAX_POSTS_PER_DAY")
    quiet_hours_start: int = Field(default=23, ge=0, le=23, validation_alias="QUIET_HOURS_START")
    quiet_hours_end: int = Field(default=6, ge=0, le=23, validation_alias="QUIET_HOURS_END")

    @property
    def channel(self) -> str:
        return self.telegram_channel_username or self.telegram_channel_username_alias

    @property
    def admin_ids(self) -> set[int]:
        raw = f"{self.telegram_admin_ids},{self.admin_user_id_alias}".strip(",")
        return {int(value.strip()) for value in raw.split(",") if value.strip().isdigit()}


@lru_cache
def get_settings() -> Settings:
    return Settings()
