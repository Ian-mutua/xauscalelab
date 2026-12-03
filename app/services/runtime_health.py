from datetime import datetime, timezone


application_started_at = datetime.now(timezone.utc)
_scheduler_running = False
_last_error: str | None = None


def set_scheduler_running(running: bool) -> None:
    global _scheduler_running
    _scheduler_running = running


def scheduler_running() -> bool:
    return _scheduler_running


def set_last_error(error: str | None) -> None:
    global _last_error
    _last_error = error


def last_error() -> str | None:
    return _last_error


def uptime_seconds() -> int:
    return int((datetime.now(timezone.utc) - application_started_at).total_seconds())
