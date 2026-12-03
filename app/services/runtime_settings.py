from sqlalchemy import select
from app.database.connection import SessionLocal
from app.database.models import RuntimeSetting, utcnow


AUTOMATION_KEY = "automation_enabled"


async def automation_enabled(default: bool = True) -> bool:
    async with SessionLocal() as session:
        setting = await session.get(RuntimeSetting, AUTOMATION_KEY)
        if setting is None:
            setting = RuntimeSetting(key=AUTOMATION_KEY, value="true" if default else "false")
            session.add(setting)
            await session.commit()
            return default
        return setting.value.lower() == "true"


async def set_automation_enabled(enabled: bool) -> None:
    async with SessionLocal.begin() as session:
        setting = await session.get(RuntimeSetting, AUTOMATION_KEY)
        if setting is None:
            setting = RuntimeSetting(key=AUTOMATION_KEY, value="true" if enabled else "false")
            session.add(setting)
        else:
            setting.value = "true" if enabled else "false"
            setting.updated_at = utcnow()


async def get_setting(key: str) -> str | None:
    async with SessionLocal() as session:
        setting = await session.get(RuntimeSetting, key)
        return setting.value if setting else None


async def set_setting(key: str, value: str) -> None:
    async with SessionLocal.begin() as session:
        setting = await session.get(RuntimeSetting, key)
        if setting is None:
            session.add(RuntimeSetting(key=key, value=value))
        else:
            setting.value = value
            setting.updated_at = utcnow()


async def increment_setting(key: str, amount: int = 1) -> int:
    async with SessionLocal.begin() as session:
        setting = await session.get(RuntimeSetting, key)
        current = int(setting.value) if setting and setting.value.isdigit() else 0
        total = current + amount
        if setting is None:
            session.add(RuntimeSetting(key=key, value=str(total)))
        else:
            setting.value = str(total)
            setting.updated_at = utcnow()
        return total
