"""Recurrence engine: exact occurrence dates, budget period bounds, and Dutch schedule descriptions."""

from __future__ import annotations

import calendar
import json
from datetime import date, timedelta
from typing import Any

WEEKDAYS_SHORT_NL = ("ma", "di", "wo", "do", "vr", "za", "zo")
WEEKDAYS_FULL_NL = (
    "maandag",
    "dinsdag",
    "woensdag",
    "donderdag",
    "vrijdag",
    "zaterdag",
    "zondag",
)
MONTHS_NL = (
    "",
    "januari",
    "februari",
    "maart",
    "april",
    "mei",
    "juni",
    "juli",
    "augustus",
    "september",
    "oktober",
    "november",
    "december",
)


def parse_date(value: str | date) -> date:
    if isinstance(value, date):
        return value
    return date.fromisoformat(value)


def last_day_of_month(year: int, month: int) -> int:
    return calendar.monthrange(year, month)[1]


def add_months(year: int, month: int, delta: int) -> tuple[int, int]:
    total = (year * 12 + (month - 1)) + delta
    return total // 12, (total % 12) + 1


def nth_weekday_of_month(year: int, month: int, nth: int, weekday: int) -> date:
    last_day = last_day_of_month(year, month)
    if nth == -1:
        d = date(year, month, last_day)
        diff = (d.weekday() - weekday) % 7
        return d - timedelta(days=diff)
    first = date(year, month, 1)
    diff = (weekday - first.weekday()) % 7
    day_num = 1 + diff + (nth - 1) * 7
    day_num = min(day_num, last_day)
    return date(year, month, day_num)


def period_bounds(month_key: str, month_start_day: int = 1) -> tuple[date, date]:
    """Return inclusive [start, end] dates for a YYYY-MM budget period.

    When month_start_day == 1, YYYY-MM is the calendar month.
    When month_start_day > 1 (e.g. 25 = payday-to-payday), period 2026-12 runs
    from 2026-11-25 through 2026-12-24.
    """
    year_s, month_s = month_key.split("-")
    year, month = int(year_s), int(month_s)
    if month_start_day <= 1:
        return date(year, month, 1), date(year, month, last_day_of_month(year, month))

    prev_y, prev_m = add_months(year, month, -1)
    start = date(prev_y, prev_m, min(month_start_day, last_day_of_month(prev_y, prev_m)))
    end_anchor = date(year, month, min(month_start_day, last_day_of_month(year, month)))
    end = end_anchor - timedelta(days=1)
    return start, end


def current_month_key(today: date, month_start_day: int = 1) -> str:
    """Return the active YYYY-MM key containing `today`."""
    if month_start_day <= 1:
        return f"{today.year:04d}-{today.month:02d}"
    if today.day >= month_start_day:
        ny, nm = add_months(today.year, today.month, 1)
        return f"{ny:04d}-{nm:02d}"
    return f"{today.year:04d}-{today.month:02d}"


def _parse_weekdays(raw: Any, fallback_date: date) -> list[int]:
    if isinstance(raw, str):
        try:
            items = json.loads(raw)
        except json.JSONDecodeError:
            items = []
    elif isinstance(raw, list):
        items = raw
    else:
        items = []
    cleaned = sorted({int(x) for x in items if isinstance(x, int | str) and 0 <= int(x) <= 6})
    return cleaned or [fallback_date.weekday()]


def occurrences_in_range(rule: dict[str, Any], range_start: date, range_end: date) -> list[date]:
    """Generate all scheduled occurrence dates for a recurring rule within [range_start, range_end]."""
    if not rule.get("is_active", 1):
        return []
    if rule.get("source_type") == "entity" and rule.get("entity_mode") in (
        "monthly_running",
        "delta_on_change",
        "value_on_change",
    ):
        return []

    start_date = parse_date(rule["start_date"])
    end_date = parse_date(rule["end_date"]) if rule.get("end_date") else None

    effective_start = max(range_start, start_date)
    effective_end = min(range_end, end_date) if end_date else range_end
    if effective_start > effective_end:
        return []

    freq = rule["frequency"]
    interval = max(1, int(rule.get("interval") or 1))
    results: list[date] = []

    if freq == "daily":
        offset_days = (effective_start - start_date).days
        remainder = offset_days % interval
        first_hit = effective_start if remainder == 0 else effective_start + timedelta(days=interval - remainder)
        cur = first_hit
        while cur <= effective_end:
            results.append(cur)
            cur += timedelta(days=interval)

    elif freq == "weekly":
        weekdays = _parse_weekdays(rule.get("weekdays"), start_date)
        start_monday = start_date - timedelta(days=start_date.weekday())
        eff_monday = effective_start - timedelta(days=effective_start.weekday())
        weeks_diff = (eff_monday - start_monday).days // 7
        rem = weeks_diff % interval
        cur_monday = eff_monday if rem == 0 else eff_monday + timedelta(weeks=interval - rem)
        while cur_monday <= effective_end:
            for wd in weekdays:
                cand = cur_monday + timedelta(days=wd)
                if effective_start <= cand <= effective_end:
                    results.append(cand)
            cur_monday += timedelta(weeks=interval)

    elif freq == "monthly":
        monthly_mode = rule.get("monthly_mode") or "day_of_month"
        target_day = int(rule.get("day_of_month") or start_date.day)
        nth_week = int(rule.get("nth_week") or 1)
        nth_wd = int(rule.get("nth_weekday") if rule.get("nth_weekday") is not None else start_date.weekday())

        start_ym = start_date.year * 12 + (start_date.month - 1)
        eff_ym = effective_start.year * 12 + (effective_start.month - 1)
        end_ym = effective_end.year * 12 + (effective_end.month - 1)

        rem = (eff_ym - start_ym) % interval
        cur_ym = eff_ym if rem == 0 else eff_ym + (interval - rem)

        while cur_ym <= end_ym:
            y, m = cur_ym // 12, (cur_ym % 12) + 1
            if monthly_mode == "last_day":
                cand = date(y, m, last_day_of_month(y, m))
            elif monthly_mode == "nth_weekday":
                cand = nth_weekday_of_month(y, m, nth_week, nth_wd)
            else:
                cand = date(y, m, min(target_day, last_day_of_month(y, m)))
            if effective_start <= cand <= effective_end:
                results.append(cand)
            cur_ym += interval

    elif freq == "yearly":
        target_month = int(rule.get("month_of_year") or start_date.month)
        target_day = int(rule.get("day_of_month") or start_date.day)
        rem = (effective_start.year - start_date.year) % interval
        cur_y = effective_start.year if rem == 0 else effective_start.year + (interval - rem)
        while cur_y <= effective_end.year:
            cand = date(cur_y, target_month, min(target_day, last_day_of_month(cur_y, target_month)))
            if effective_start <= cand <= effective_end:
                results.append(cand)
            cur_y += interval

    results.sort()
    return results


def next_occurrence(rule: dict[str, Any], after_date: date) -> date | None:
    """Return the next occurrence on or after `after_date` within a 5-year lookahead."""
    if not rule.get("is_active", 1):
        return None
    if rule.get("source_type") == "entity" and rule.get("entity_mode") in (
        "monthly_running",
        "delta_on_change",
        "value_on_change",
    ):
        return None
    horizon = date(after_date.year + 5, after_date.month, min(after_date.day, 28))
    hits = occurrences_in_range(rule, after_date, horizon)
    return hits[0] if hits else None


def monthly_equivalent(rule: dict[str, Any], amount: float) -> float:
    """Normalize any recurrence schedule to an average monthly EUR amount."""
    if not rule.get("is_active", 1):
        return 0.0
    if rule.get("source_type") == "entity" and rule.get("entity_mode") in (
        "monthly_running",
        "delta_on_change",
        "value_on_change",
    ):
        return round(amount, 2)

    freq = rule["frequency"]
    interval = max(1, int(rule.get("interval") or 1))
    if freq == "daily":
        return round(amount * 30.4375 / interval, 2)
    if freq == "weekly":
        start_d = parse_date(rule["start_date"])
        weekdays = _parse_weekdays(rule.get("weekdays"), start_d)
        return round(amount * len(weekdays) * (52.0 / 12.0) / interval, 2)
    if freq == "monthly":
        return round(amount / interval, 2)
    if freq == "yearly":
        return round(amount / (12.0 * interval), 2)
    return round(amount, 2)


def describe_rule_nl(rule: dict[str, Any]) -> str:
    """Human-readable Dutch schedule description."""
    if rule.get("source_type") == "entity":
        mode = rule.get("entity_mode", "scheduled_value")
        if mode == "monthly_running":
            return "Lopende maandteller (entity)"
        if mode == "delta_on_change":
            return "Automatisch bij toename (entity)"
        if mode == "value_on_change":
            return "Automatisch bij wijziging (entity)"

    freq = rule["frequency"]
    interval = max(1, int(rule.get("interval") or 1))
    start_d = parse_date(rule["start_date"])

    if freq == "daily":
        return "Elke dag" if interval == 1 else f"Elke {interval} dagen"

    if freq == "weekly":
        wds = _parse_weekdays(rule.get("weekdays"), start_d)
        wd_str = ", ".join(WEEKDAYS_SHORT_NL[d] for d in wds)
        prefix = "Elke week" if interval == 1 else f"Elke {interval} weken"
        return f"{prefix} op {wd_str}"

    if freq == "monthly":
        prefix = "Elke maand" if interval == 1 else f"Elke {interval} maanden"
        mode = rule.get("monthly_mode") or "day_of_month"
        if mode == "last_day":
            return f"{prefix} op de laatste dag"
        if mode == "nth_weekday":
            nth = int(rule.get("nth_week") or 1)
            wd = int(rule.get("nth_weekday") if rule.get("nth_weekday") is not None else start_d.weekday())
            nth_lbl = "laatste" if nth == -1 else f"{nth}e"
            return f"{prefix} op de {nth_lbl} {WEEKDAYS_FULL_NL[wd]}"
        day = int(rule.get("day_of_month") or start_d.day)
        return f"{prefix} op de {day}e"

    if freq == "yearly":
        m = int(rule.get("month_of_year") or start_d.month)
        d = int(rule.get("day_of_month") or start_d.day)
        prefix = "Elk jaar" if interval == 1 else f"Elke {interval} jaar"
        return f"{prefix} op {d} {MONTHS_NL[m]}"

    return freq
