"""Tests for the recurrence date generator, period bounds, and Dutch schedule descriptions."""

from __future__ import annotations

from datetime import date

from app.recurrence import (
    current_month_key,
    describe_rule_nl,
    monthly_equivalent,
    next_occurrence,
    occurrences_in_range,
    period_bounds,
)


def test_daily_and_weekly_occurrences():
    daily_rule = {
        "frequency": "daily",
        "interval": 3,
        "start_date": "2026-12-01",
        "end_date": "2026-12-12",
        "is_active": 1,
    }
    hits = occurrences_in_range(daily_rule, date(2026, 12, 1), date(2026, 12, 31))
    assert hits == [
        date(2026, 12, 1),
        date(2026, 12, 4),
        date(2026, 12, 7),
        date(2026, 12, 10),
    ]
    assert describe_rule_nl(daily_rule) == "Elke 3 dagen"

    weekly_rule = {
        "frequency": "weekly",
        "interval": 2,
        "weekdays": [0, 4],  # Mon & Fri
        "start_date": "2026-12-01",
        "is_active": 1,
    }
    whits = occurrences_in_range(weekly_rule, date(2026, 12, 1), date(2026, 12, 20))
    # 2026-12-01 is Tuesday; week of 2026-11-30 hits Fri Dec 4, then 2 weeks later Mon Dec 14 & Fri Dec 18
    assert whits == [date(2026, 12, 4), date(2026, 12, 14), date(2026, 12, 18)]
    assert describe_rule_nl(weekly_rule) == "Elke 2 weken op ma, vr"


def test_monthly_day_of_month_clamping_and_modes():
    # Always on the 31st -> clamps to Feb 28 / Feb 29 / Apr 30
    rule_31 = {
        "frequency": "monthly",
        "interval": 1,
        "monthly_mode": "day_of_month",
        "day_of_month": 31,
        "start_date": "2026-01-31",
        "is_active": 1,
    }
    hits = occurrences_in_range(rule_31, date(2026, 1, 1), date(2026, 4, 30))
    assert hits == [
        date(2026, 1, 31),
        date(2026, 2, 28),
        date(2026, 3, 31),
        date(2026, 4, 30),
    ]
    assert describe_rule_nl(rule_31) == "Elke maand op de 31e"

    # Last weekday (e.g. last Friday)
    rule_nth = {
        "frequency": "monthly",
        "interval": 1,
        "monthly_mode": "nth_weekday",
        "nth_week": -1,
        "nth_weekday": 4,
        "start_date": "2026-12-01",
        "is_active": 1,
    }
    nhits = occurrences_in_range(rule_nth, date(2026, 12, 1), date(2026, 12, 31))
    assert nhits == [date(2026, 12, 25)]
    assert describe_rule_nl(rule_nth) == "Elke maand op de laatste vrijdag"


def test_yearly_and_monthly_equivalent():
    yearly = {
        "frequency": "yearly",
        "interval": 1,
        "month_of_year": 5,
        "day_of_month": 15,
        "start_date": "2025-05-15",
        "is_active": 1,
    }
    hits = occurrences_in_range(yearly, date(2026, 1, 1), date(2027, 12, 31))
    assert hits == [date(2026, 5, 15), date(2027, 5, 15)]
    assert monthly_equivalent(yearly, 1200.0) == 100.0
    assert next_occurrence(yearly, date(2026, 6, 1)) == date(2027, 5, 15)
    assert describe_rule_nl(yearly) == "Elk jaar op 15 mei"


def test_payday_period_bounds():
    assert period_bounds("2026-12", month_start_day=1) == (date(2026, 12, 1), date(2026, 12, 31))
    assert period_bounds("2026-12", month_start_day=25) == (date(2026, 11, 25), date(2026, 12, 24))
    assert current_month_key(date(2026, 11, 26), month_start_day=25) == "2026-12"
    assert current_month_key(date(2026, 12, 20), month_start_day=25) == "2026-12"
