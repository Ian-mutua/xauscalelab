from datetime import datetime
from zoneinfo import ZoneInfo


def eat_now(timezone_name: str = "Africa/Nairobi") -> datetime:
    return datetime.now(ZoneInfo(timezone_name))


def format_eat(value: datetime, timezone_name: str = "Africa/Nairobi") -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=ZoneInfo("UTC"))
    return value.astimezone(ZoneInfo(timezone_name)).strftime("%Y-%m-%d %H:%M EAT")
