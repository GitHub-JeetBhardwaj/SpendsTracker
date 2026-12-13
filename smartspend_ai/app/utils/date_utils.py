"""Date, time, timezone, and budget period boundary utilities."""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Optional
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class PeriodBounds:
    """Represents a closed local date range [start_date, end_date] and unique period key."""

    period_type: str
    period_key: str
    start_date: date
    end_date: date

    @property
    def start_str(self) -> str:
        return self.start_date.isoformat()

    @property
    def end_str(self) -> str:
        return self.end_date.isoformat()


def get_local_now(
    ref_dt: Optional[datetime] = None,
    tz_name: Optional[str] = None,
) -> datetime:
    """Return a timezone-aware local datetime.

    If `ref_dt` is naive and `tz_name` is given, attach `ZoneInfo(tz_name)`.
    If `ref_dt` is aware and `tz_name` is given, convert it to `ZoneInfo(tz_name)`.
    If `ref_dt` is None, use current wall-clock time in `tz_name` or system local tz.
    """
    target_tz = ZoneInfo(tz_name) if tz_name else datetime.now().astimezone().tzinfo
    if ref_dt is None:
        return datetime.now(tz=target_tz)
    if ref_dt.tzinfo is None:
        return ref_dt.replace(tzinfo=target_tz)
    return ref_dt.astimezone(target_tz)


def normalize_to_local_date(
    ref: Optional[date | datetime | str] = None,
    tz_name: Optional[str] = None,
) -> date:
    """Convert date, datetime, or YYYY-MM-DD string to a local `date`."""
    if ref is None:
        return get_local_now(tz_name=tz_name).date()
    if isinstance(ref, datetime):
        return get_local_now(ref, tz_name=tz_name).date()
    if isinstance(ref, date):
        return ref
    if isinstance(ref, str):
        cleaned = ref.strip()
        if "T" in cleaned or " " in cleaned:
            dt = datetime.fromisoformat(cleaned)
            return get_local_now(dt, tz_name=tz_name).date()
        return date.fromisoformat(cleaned)
    raise TypeError(f"Unsupported reference date type: {type(ref)!r}")


def get_daily_bounds(
    ref: Optional[date | datetime | str] = None,
    tz_name: Optional[str] = None,
) -> PeriodBounds:
    """Return daily bounds and YYYY-MM-DD key for the local date."""
    d = normalize_to_local_date(ref, tz_name=tz_name)
    return PeriodBounds(
        period_type="daily",
        period_key=d.isoformat(),
        start_date=d,
        end_date=d,
    )


def get_weekly_bounds(
    ref: Optional[date | datetime | str] = None,
    week_start: int = 0,
    tz_name: Optional[str] = None,
) -> PeriodBounds:
    """Return weekly bounds and period key.

    `week_start`: 0=Monday .. 6=Sunday (default Monday).
    For default Monday start, uses ISO week-year (`%G-W%V`) so Dec 31 and Jan 1
    in the same calendar week share the exact same `period_key`.
    For custom week starts, keys by the week's `start_date` (`W-YYYY-MM-DD`).
    """
    if not 0 <= week_start <= 6:
        raise ValueError("week_start must be between 0 (Monday) and 6 (Sunday)")
    d = normalize_to_local_date(ref, tz_name=tz_name)
    offset = (d.weekday() - week_start) % 7
    start = d - timedelta(days=offset)
    end = start + timedelta(days=6)
    if week_start == 0:
        iso_year, iso_week, _ = d.isocalendar()
        key = f"{iso_year}-W{iso_week:02d}"
    else:
        key = f"W-{start.isoformat()}"
    return PeriodBounds(
        period_type="weekly",
        period_key=key,
        start_date=start,
        end_date=end,
    )


def get_monthly_bounds(
    ref: Optional[date | datetime | str] = None,
    tz_name: Optional[str] = None,
) -> PeriodBounds:
    """Return monthly bounds (1st through last day of month) and YYYY-MM key."""
    d = normalize_to_local_date(ref, tz_name=tz_name)
    _, last_day = calendar.monthrange(d.year, d.month)
    start = date(d.year, d.month, 1)
    end = date(d.year, d.month, last_day)
    return PeriodBounds(
        period_type="monthly",
        period_key=f"{d.year:04d}-{d.month:02d}",
        start_date=start,
        end_date=end,
    )


def get_period_bounds(
    period_type: str,
    ref: Optional[date | datetime | str] = None,
    week_start: int = 0,
    tz_name: Optional[str] = None,
) -> PeriodBounds:
    """Dispatch helper returning PeriodBounds for daily, weekly, monthly, or category_monthly."""
    if period_type == "daily":
        return get_daily_bounds(ref, tz_name=tz_name)
    if period_type == "weekly":
        return get_weekly_bounds(ref, week_start=week_start, tz_name=tz_name)
    if period_type in ("monthly", "category_monthly"):
        bounds = get_monthly_bounds(ref, tz_name=tz_name)
        return PeriodBounds(
            period_type=period_type,
            period_key=bounds.period_key,
            start_date=bounds.start_date,
            end_date=bounds.end_date,
        )
    raise ValueError(f"Unsupported period_type: {period_type!r}")


def parse_date_str(value: str) -> date:
    """Parse YYYY-MM-DD date string strictly."""
    cleaned = (value or "").strip()
    if not cleaned:
        raise ValueError("Date cannot be empty.")
    try:
        return datetime.strptime(cleaned, "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValueError("Date must be in YYYY-MM-DD format.") from exc


def parse_time_str(value: str) -> time:
    """Parse HH:MM or HH:MM:SS time string strictly."""
    cleaned = (value or "").strip()
    if not cleaned:
        raise ValueError("Time cannot be empty.")
    for fmt in ("%H:%M:%S", "%H:%M"):
        try:
            return datetime.strptime(cleaned, fmt).time()
        except ValueError:
            continue
    raise ValueError("Time must be in HH:MM or HH:MM:SS format (24-hour).")
