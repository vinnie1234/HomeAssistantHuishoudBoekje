"""Ledger engine: monthly projections, balances, breakdowns by account/person/category, and analytics."""

from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from datetime import date
from typing import Any

from .recurrence import (
    add_months,
    current_month_key,
    describe_rule_nl,
    monthly_equivalent,
    next_occurrence,
    occurrences_in_range,
    period_bounds,
)


def effective_rule_amount(rule: dict[str, Any]) -> float:
    """Return the active EUR amount for a rule (manual amount or transformed entity value)."""
    if rule.get("source_type") == "entity":
        raw = rule.get("last_entity_value")
        if raw is None:
            return round(float(rule.get("amount") or 0.0), 2)
        mult = float(rule.get("entity_multiplier") if rule.get("entity_multiplier") is not None else 1.0)
        offset = float(rule.get("entity_offset") or 0.0)
        return round(max(0.0, float(raw) * mult + offset), 2)
    return round(float(rule.get("amount") or 0.0), 2)


def serialize_rule(rule_row: sqlite3.Row | dict[str, Any], today: date) -> dict[str, Any]:
    rule = dict(rule_row)
    weekdays = rule.get("weekdays", "[]")
    if isinstance(weekdays, str):
        try:
            weekdays = json.loads(weekdays)
        except json.JSONDecodeError:
            weekdays = []
    rule["weekdays"] = weekdays
    rule["is_active"] = bool(rule.get("is_active", 1))
    eff = effective_rule_amount(rule)
    rule["effective_amount"] = eff
    rule["monthly_equivalent"] = monthly_equivalent(rule, eff)
    nxt = next_occurrence(rule, today)
    rule["next_occurrence"] = nxt.isoformat() if nxt else None
    rule["schedule_label"] = describe_rule_nl(rule)
    return rule


def fetch_accounts_with_persons(
    conn: sqlite3.Connection, live_states: dict[str, float | None] | None = None
) -> list[dict[str, Any]]:
    live_states = live_states or {}
    accounts = [
        dict(row)
        for row in conn.execute("SELECT * FROM accounts ORDER BY is_archived ASC, sort_order ASC, name ASC").fetchall()
    ]
    links = conn.execute(
        """
        SELECT ap.account_id, ap.person_id, ap.share_percentage,
               p.name, p.avatar_url, p.entity_id
        FROM account_persons ap
        JOIN persons p ON p.id = ap.person_id
        ORDER BY p.name ASC
        """
    ).fetchall()
    by_account: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in links:
        by_account[row["account_id"]].append(
            {
                "person_id": row["person_id"],
                "share_percentage": float(row["share_percentage"]),
                "name": row["name"],
                "avatar_url": row["avatar_url"],
                "entity_id": row["entity_id"],
            }
        )

    # Compute ledger balance from booked transactions up to today
    today_iso = date.today().isoformat()
    tx_rows = conn.execute(
        "SELECT kind, amount, account_id, to_account_id FROM transactions WHERE status = 'booked' AND date <= ?",
        (today_iso,),
    ).fetchall()
    deltas: dict[str, float] = defaultdict(float)
    for tx in tx_rows:
        amt = float(tx["amount"])
        if tx["kind"] == "income":
            deltas[tx["account_id"]] += amt
        elif tx["kind"] == "expense":
            deltas[tx["account_id"]] -= amt
        elif tx["kind"] == "transfer":
            deltas[tx["account_id"]] -= amt
            if tx["to_account_id"]:
                deltas[tx["to_account_id"]] += amt

    for acc in accounts:
        acc["is_archived"] = bool(acc["is_archived"])
        acc["persons"] = by_account.get(acc["id"], [])
        bal_ent = acc.get("balance_entity_id")
        acc["live_balance"] = live_states.get(bal_ent) if bal_ent else None
        acc["computed_balance"] = round(float(acc["initial_balance"]) + deltas.get(acc["id"], 0.0), 2)
    return accounts


def build_period_entries(
    conn: sqlite3.Connection,
    month_key: str,
    month_start_day: int = 1,
    today: date | None = None,
    include_skipped: bool = False,
) -> dict[str, Any]:
    """Return all realized, projected recurring, and monthly_running entries for a YYYY-MM period."""
    today = today or date.today()
    range_start, range_end = period_bounds(month_key, month_start_day)
    start_iso, end_iso = range_start.isoformat(), range_end.isoformat()

    accounts = {a["id"]: a for a in fetch_accounts_with_persons(conn)}
    categories = {c["id"]: dict(c) for c in conn.execute("SELECT * FROM categories").fetchall()}
    persons = {p["id"]: dict(p) for p in conn.execute("SELECT * FROM persons").fetchall()}
    rules = [dict(r) for r in conn.execute("SELECT * FROM recurring_rules").fetchall()]

    # Stored transactions inside the period
    stored_rows = conn.execute(
        "SELECT * FROM transactions WHERE date >= ? AND date <= ? ORDER BY date DESC, created_at DESC",
        (start_iso, end_iso),
    ).fetchall()

    # Also track overrides keyed by (recurring_rule_id, occurrence_date) even if shifted slightly across boundary
    override_rows = conn.execute(
        """
        SELECT recurring_rule_id, occurrence_date
        FROM transactions
        WHERE recurring_rule_id IS NOT NULL AND occurrence_date IS NOT NULL
          AND occurrence_date >= ? AND occurrence_date <= ?
        """,
        (start_iso, end_iso),
    ).fetchall()
    overridden_keys = {(r["recurring_rule_id"], r["occurrence_date"]) for r in override_rows}

    entries: list[dict[str, Any]] = []

    def _enrich(item: dict[str, Any]) -> dict[str, Any]:
        acc = accounts.get(item["account_id"])
        to_acc = accounts.get(item["to_account_id"]) if item.get("to_account_id") else None
        cat = categories.get(item["category_id"]) if item.get("category_id") else None
        per = persons.get(item["person_id"]) if item.get("person_id") else None
        item["account_name"] = acc["name"] if acc else "Onbekend"
        item["to_account_name"] = to_acc["name"] if to_acc else None
        item["category_name"] = cat["name"] if cat else None
        item["category_color"] = cat["color"] if cat else "#64748b"
        item["category_icon"] = cat["icon"] if cat else "tag"
        item["person_name"] = per["name"] if per else None
        return item

    for row in stored_rows:
        item = dict(row)
        if not include_skipped and item["status"] == "skipped":
            continue
        item["is_virtual"] = False
        entries.append(_enrich(item))

    # Project recurring rules (manual and scheduled_value entity rules)
    for rule in rules:
        if not rule.get("is_active"):
            continue
        if rule.get("source_type") == "entity" and rule.get("entity_mode") == "monthly_running":
            continue
        if rule.get("source_type") == "entity" and rule.get("entity_mode") in (
            "delta_on_change",
            "value_on_change",
        ):
            continue

        occ_dates = occurrences_in_range(rule, range_start, range_end)
        eff_amount = effective_rule_amount(rule)
        for occ in occ_dates:
            occ_iso = occ.isoformat()
            if (rule["id"], occ_iso) in overridden_keys:
                continue
            status = "booked" if occ <= today else "planned"
            entries.append(
                _enrich(
                    {
                        "id": f"virt:{rule['id']}:{occ_iso}",
                        "date": occ_iso,
                        "name": rule["name"],
                        "kind": rule["kind"],
                        "amount": eff_amount,
                        "account_id": rule["account_id"],
                        "to_account_id": rule.get("to_account_id"),
                        "category_id": rule.get("category_id"),
                        "person_id": rule.get("person_id"),
                        "recurring_rule_id": rule["id"],
                        "occurrence_date": occ_iso,
                        "source": "entity" if rule.get("source_type") == "entity" else "recurring",
                        "entity_id": rule.get("entity_id"),
                        "status": status,
                        "notes": rule.get("notes"),
                        "created_at": rule["created_at"],
                        "is_virtual": True,
                    }
                )
            )

    # Monthly running entity snapshots (e.g. sensor.albert_heijn_spent_this_month)
    active_mk = current_month_key(today, month_start_day)
    snapshots = {
        r["recurring_rule_id"]: dict(r)
        for r in conn.execute("SELECT * FROM entity_monthly_snapshots WHERE month_key = ?", (month_key,)).fetchall()
    }
    for rule in rules:
        if not rule.get("is_active"):
            continue
        if rule.get("source_type") == "entity" and rule.get("entity_mode") == "monthly_running":
            snap = snapshots.get(rule["id"])
            if snap is not None:
                val = round(float(snap["value"]), 2)
                updated_date = snap["updated_at"][:10]
            elif month_key == active_mk:
                val = effective_rule_amount(rule)
                updated_date = today.isoformat()
            else:
                continue
            # Clamp display date inside period
            disp_date = min(max(updated_date, start_iso), end_iso)
            entries.append(
                _enrich(
                    {
                        "id": f"running:{rule['id']}:{month_key}",
                        "date": disp_date,
                        "name": rule["name"],
                        "kind": rule["kind"],
                        "amount": val,
                        "account_id": rule["account_id"],
                        "to_account_id": rule.get("to_account_id"),
                        "category_id": rule.get("category_id"),
                        "person_id": rule.get("person_id"),
                        "recurring_rule_id": rule["id"],
                        "occurrence_date": month_key,
                        "source": "entity",
                        "entity_id": rule.get("entity_id"),
                        "status": "booked",
                        "notes": rule.get("notes"),
                        "created_at": rule["created_at"],
                        "is_virtual": True,
                    }
                )
            )

    entries.sort(key=lambda e: (e["date"], e["created_at"]), reverse=True)
    return {
        "month_key": month_key,
        "range_start": start_iso,
        "range_end": end_iso,
        "entries": entries,
        "accounts": list(accounts.values()),
        "categories": list(categories.values()),
        "persons": list(persons.values()),
    }


def compute_monthly_summary(
    conn: sqlite3.Connection,
    month_key: str,
    month_start_day: int = 1,
    account_id: str | None = None,
    person_id: str | None = None,
    today: date | None = None,
    live_states: dict[str, float | None] | None = None,
) -> dict[str, Any]:
    """Compute complete dashboard metrics for a period."""
    today = today or date.today()
    data = build_period_entries(conn, month_key, month_start_day, today=today, include_skipped=False)
    accounts = fetch_accounts_with_persons(conn, live_states=live_states)
    accounts_map = {a["id"]: a for a in accounts}
    categories_map = {c["id"]: c for c in data["categories"]}

    # Account IDs matching optional person filter
    allowed_accounts: set[str] | None = None
    if account_id:
        allowed_accounts = {account_id}
    elif person_id:
        allowed_accounts = {a["id"] for a in accounts if any(p["person_id"] == person_id for p in a["persons"])}

    entries = data["entries"]
    if allowed_accounts is not None:
        entries = [
            e for e in entries if e["account_id"] in allowed_accounts or e.get("to_account_id") in allowed_accounts
        ]
    if person_id:
        # Further filter entries explicitly attributed to a different person on a shared account
        entries = [e for e in entries if e.get("person_id") is None or e.get("person_id") == person_id]

    total_income = 0.0
    booked_income = 0.0
    planned_income = 0.0
    total_expenses = 0.0
    booked_expenses = 0.0
    planned_expenses = 0.0
    fixed_expenses = 0.0
    variable_expenses = 0.0

    by_account: dict[str, dict[str, float]] = defaultdict(
        lambda: {"income": 0.0, "expenses": 0.0, "booked_expenses": 0.0, "planned_expenses": 0.0}
    )
    by_category: dict[str, dict[str, Any]] = {}
    by_person: dict[str, dict[str, Any]] = {
        p["id"]: {
            "person_id": p["id"],
            "name": p["name"],
            "avatar_url": p.get("avatar_url"),
            "income": 0.0,
            "expenses": 0.0,
            "net": 0.0,
        }
        for p in data["persons"]
    }

    for e in entries:
        if e["status"] == "skipped":
            continue
        amt = float(e["amount"])
        kind = e["kind"]
        is_planned = e["status"] == "planned"
        is_fixed = bool(e.get("recurring_rule_id"))

        if kind == "income":
            total_income += amt
            if is_planned:
                planned_income += amt
            else:
                booked_income += amt
            by_account[e["account_id"]]["income"] += amt
        elif kind == "expense":
            total_expenses += amt
            if is_planned:
                planned_expenses += amt
                by_account[e["account_id"]]["planned_expenses"] += amt
            else:
                booked_expenses += amt
                by_account[e["account_id"]]["booked_expenses"] += amt
            by_account[e["account_id"]]["expenses"] += amt
            if is_fixed:
                fixed_expenses += amt
            else:
                variable_expenses += amt

            cid = e.get("category_id") or "uncategorized"
            if cid not in by_category:
                cat = categories_map.get(cid)
                by_category[cid] = {
                    "category_id": cid,
                    "name": cat["name"] if cat else "Zonder categorie",
                    "color": cat["color"] if cat else "#64748b",
                    "icon": cat["icon"] if cat else "tag",
                    "monthly_budget": cat["monthly_budget"] if cat else None,
                    "spent": 0.0,
                    "booked": 0.0,
                    "planned": 0.0,
                    "count": 0,
                }
            by_category[cid]["spent"] += amt
            if is_planned:
                by_category[cid]["planned"] += amt
            else:
                by_category[cid]["booked"] += amt
            by_category[cid]["count"] += 1

        # Person attribution (direct person_id if set, otherwise split across account's linked persons)
        if kind in ("income", "expense"):
            if e.get("person_id") and e["person_id"] in by_person:
                by_person[e["person_id"]]["income" if kind == "income" else "expenses"] += amt
            else:
                acc = accounts_map.get(e["account_id"])
                linked = acc["persons"] if acc else []
                total_share = sum(p["share_percentage"] for p in linked) if linked else 0.0
                if linked and total_share > 0:
                    for link in linked:
                        pid = link["person_id"]
                        if pid in by_person:
                            ratio = link["share_percentage"] / total_share
                            by_person[pid]["income" if kind == "income" else "expenses"] += amt * ratio

    # Include categories that have a budget set even if spent == 0
    for cid, cat in categories_map.items():
        if cat["kind"] in ("expense", "both") and cat["monthly_budget"] is not None and cid not in by_category:
            by_category[cid] = {
                "category_id": cid,
                "name": cat["name"],
                "color": cat["color"],
                "icon": cat["icon"],
                "monthly_budget": cat["monthly_budget"],
                "spent": 0.0,
                "booked": 0.0,
                "planned": 0.0,
                "count": 0,
            }

    category_list = []
    exceeded_budgets = []
    for item in by_category.values():
        item["spent"] = round(item["spent"], 2)
        item["booked"] = round(item["booked"], 2)
        item["planned"] = round(item["planned"], 2)
        budget = item["monthly_budget"]
        if budget and budget > 0:
            pct = round((item["spent"] / budget) * 100.0, 1)
            item["budget_percentage"] = pct
            item["remaining_budget"] = round(budget - item["spent"], 2)
            if item["spent"] > budget:
                exceeded_budgets.append(
                    {
                        "category": item["name"],
                        "spent": item["spent"],
                        "budget": budget,
                        "over_by": round(item["spent"] - budget, 2),
                    }
                )
        else:
            item["budget_percentage"] = None
            item["remaining_budget"] = None
        category_list.append(item)
    category_list.sort(key=lambda c: c["spent"], reverse=True)

    account_breakdown = []
    for acc in accounts:
        if acc["is_archived"]:
            continue
        stats = by_account[acc["id"]]
        inc = round(stats["income"], 2)
        exp = round(stats["expenses"], 2)
        account_breakdown.append(
            {
                **acc,
                "income": inc,
                "expenses": exp,
                "net": round(inc - exp, 2),
                "booked_expenses": round(stats["booked_expenses"], 2),
                "planned_expenses": round(stats["planned_expenses"], 2),
            }
        )

    person_breakdown = []
    for p in by_person.values():
        p["income"] = round(p["income"], 2)
        p["expenses"] = round(p["expenses"], 2)
        p["net"] = round(p["income"] - p["expenses"], 2)
        person_breakdown.append(p)
    person_breakdown.sort(key=lambda p: p["expenses"], reverse=True)

    net = round(total_income - total_expenses, 2)
    savings_rate = round((net / total_income) * 100.0, 1) if total_income > 0 else 0.0

    # Vrij te besteden: expected total income minus already-booked expenses minus remaining planned fixed costs
    disposable_remaining = round(total_income - booked_expenses - planned_expenses, 2)

    upcoming = sorted(
        [e for e in entries if e["status"] == "planned"],
        key=lambda e: e["date"],
    )

    return {
        "month_key": month_key,
        "range_start": data["range_start"],
        "range_end": data["range_end"],
        "totals": {
            "income": round(total_income, 2),
            "booked_income": round(booked_income, 2),
            "planned_income": round(planned_income, 2),
            "expenses": round(total_expenses, 2),
            "booked_expenses": round(booked_expenses, 2),
            "planned_expenses": round(planned_expenses, 2),
            "fixed_expenses": round(fixed_expenses, 2),
            "variable_expenses": round(variable_expenses, 2),
            "net": net,
            "savings_rate": savings_rate,
            "disposable_remaining": disposable_remaining,
        },
        "accounts": account_breakdown,
        "categories": category_list,
        "persons": person_breakdown,
        "exceeded_budgets": exceeded_budgets,
        "upcoming": upcoming,
        "recent_transactions": entries[:25],
    }


def compute_yearly_analytics(
    conn: sqlite3.Connection,
    end_month_key: str,
    months_count: int = 12,
    month_start_day: int = 1,
    account_id: str | None = None,
    person_id: str | None = None,
    today: date | None = None,
) -> dict[str, Any]:
    """Compute a 12-month trend series and annual category totals."""
    today = today or date.today()
    y_s, m_s = end_month_key.split("-")
    end_y, end_m = int(y_s), int(m_s)

    series = []
    category_totals: dict[str, dict[str, Any]] = {}
    for i in range(months_count - 1, -1, -1):
        y, m = add_months(end_y, end_m, -i)
        mk = f"{y:04d}-{m:02d}"
        summary = compute_monthly_summary(
            conn,
            mk,
            month_start_day=month_start_day,
            account_id=account_id,
            person_id=person_id,
            today=today,
        )
        t = summary["totals"]
        series.append(
            {
                "month_key": mk,
                "income": t["income"],
                "expenses": t["expenses"],
                "fixed_expenses": t["fixed_expenses"],
                "variable_expenses": t["variable_expenses"],
                "net": t["net"],
                "savings_rate": t["savings_rate"],
            }
        )
        for cat in summary["categories"]:
            cid = cat["category_id"]
            if cid not in category_totals:
                category_totals[cid] = {
                    "category_id": cid,
                    "name": cat["name"],
                    "color": cat["color"],
                    "icon": cat["icon"],
                    "total_spent": 0.0,
                    "avg_monthly": 0.0,
                }
            category_totals[cid]["total_spent"] += cat["spent"]

    cats = []
    for c in category_totals.values():
        c["total_spent"] = round(c["total_spent"], 2)
        c["avg_monthly"] = round(c["total_spent"] / max(1, months_count), 2)
        if c["total_spent"] > 0:
            cats.append(c)
    cats.sort(key=lambda x: x["total_spent"], reverse=True)

    avg_income = round(sum(s["income"] for s in series) / max(1, len(series)), 2)
    avg_expenses = round(sum(s["expenses"] for s in series) / max(1, len(series)), 2)

    return {
        "months": series,
        "categories": cats,
        "averages": {
            "income": avg_income,
            "expenses": avg_expenses,
            "net": round(avg_income - avg_expenses, 2),
        },
    }
