"""Automated tests for midnight, month-end, leap-year, year-end, weekly, and timezone boundaries."""

from __future__ import annotations

from datetime import datetime, timezone

from app.utils.date_utils import (
    get_daily_bounds,
    get_monthly_bounds,
    get_weekly_bounds,
    normalize_to_local_date,
)


def test_midnight_transition():
    before_midnight = datetime(2026, 12, 13, 23, 59, 59)
    after_midnight = datetime(2026, 12, 14, 0, 0, 1)

    b1 = get_daily_bounds(before_midnight)
    b2 = get_daily_bounds(after_midnight)
    assert b1.period_key == "2026-12-13"
    assert b2.period_key == "2026-12-14"
    assert b1.period_key != b2.period_key


def test_month_end_and_leap_year_transitions():
    feb_non_leap = get_monthly_bounds("2025-02-28")
    assert feb_non_leap.start_str == "2025-02-01"
    assert feb_non_leap.end_str == "2025-02-28"

    feb_leap = get_monthly_bounds("2024-02-15")
    assert feb_leap.start_str == "2024-02-01"
    assert feb_leap.end_str == "2024-02-29"

    mar = get_monthly_bounds("2024-03-01")
    assert mar.period_key == "2024-03"
    assert mar.period_key != feb_leap.period_key


def test_year_end_and_iso_weekly_continuity():
    # 2026-12-31 is Thursday; 2027-01-01 is Friday (same ISO week 2026-W53!)
    dec31_w = get_weekly_bounds("2026-12-31")
    jan01_w = get_weekly_bounds("2027-01-01")
    assert dec31_w.period_key == jan01_w.period_key
    assert dec31_w.start_str == "2026-12-28"
    assert jan01_w.end_str == "2027-01-03"

    # Monthly keys must differ across year-end
    dec31_m = get_monthly_bounds("2026-12-31")
    jan01_m = get_monthly_bounds("2027-01-01")
    assert dec31_m.period_key == "2026-12"
    assert jan01_m.period_key == "2027-01"


def test_weekly_period_transition_and_custom_start():
    sun = get_weekly_bounds("2026-12-13", week_start=0)  # Sunday
    mon = get_weekly_bounds("2026-12-14", week_start=0)  # Monday
    assert sun.end_str == "2026-12-13"
    assert mon.start_str == "2026-12-14"
    assert sun.period_key != mon.period_key

    # With Sunday week_start=6, Sunday Dec 13 starts a NEW week with Monday Dec 14
    sun_custom = get_weekly_bounds("2026-12-13", week_start=6)
    mon_custom = get_weekly_bounds("2026-12-14", week_start=6)
    assert sun_custom.period_key == mon_custom.period_key
    assert sun_custom.start_str == "2026-12-13"


def test_timezone_conversion_across_midnight():
    # 2026-12-13 20:00:00 UTC is 2026-12-14 01:30:00 IST (Asia/Kolkata, +05:30)
    utc_dt = datetime(2026, 12, 13, 20, 0, 0, tzinfo=timezone.utc)
    ist_date = normalize_to_local_date(utc_dt, tz_name="Asia/Kolkata")
    utc_date = normalize_to_local_date(utc_dt, tz_name="UTC")
    assert utc_date.isoformat() == "2026-12-13"
    assert ist_date.isoformat() == "2026-12-14"
