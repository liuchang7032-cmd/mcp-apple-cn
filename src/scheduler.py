from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from src.config import REFRESH_HOUR, TIMEZONE


def create_scheduler() -> AsyncIOScheduler:
    from src import fetcher

    scheduler = AsyncIOScheduler(timezone=TIMEZONE)
    scheduler.add_job(
        fetcher.fetch_all,
        CronTrigger(hour=REFRESH_HOUR, minute=0, timezone=TIMEZONE),
        id="daily_refresh",
        misfire_grace_time=3600,
    )
    return scheduler
