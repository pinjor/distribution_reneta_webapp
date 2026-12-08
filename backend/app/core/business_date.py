"""Business dates are local Bangladesh time (UTC+6, no daylight saving).

Use these instead of date.today()/datetime.utcnow().date() for anything a user sees as
"today": delivery dates, daily number sequences, day-end closing, report filters.
"""
from datetime import date, datetime, timedelta, timezone

BUSINESS_TZ = timezone(timedelta(hours=6), name="Asia/Dhaka")


def business_now() -> datetime:
    """Aware datetime in Bangladesh time."""
    return datetime.now(BUSINESS_TZ)


def business_today() -> date:
    return business_now().date()
