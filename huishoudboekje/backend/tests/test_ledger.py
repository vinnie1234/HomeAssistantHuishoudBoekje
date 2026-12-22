"""Tests for ledger aggregation: shared accounts, persons, budgets, overrides, and yearly trends."""

from __future__ import annotations

from datetime import date

from app.database import Database, now_iso
from app.ledger import compute_monthly_summary, compute_yearly_analytics


def _seed_sample_data(db: Database) -> None:
    now = now_iso()
    with db.session() as conn:
        conn.execute(
            "INSERT INTO persons (id, name, entity_id, is_ha_person, created_at) VALUES (?, ?, ?, 1, ?)",
            ("person.vincent", "Vincent", "person.vincent", now),
        )
        conn.execute(
            "INSERT INTO persons (id, name, entity_id, is_ha_person, created_at) VALUES (?, ?, ?, 1, ?)",
            ("person.lisa", "Lisa", "person.lisa", now),
        )
        # Joint account 50/50 + personal account for Vincent
        conn.execute(
            "INSERT INTO accounts (id, name, initial_balance, created_at) VALUES (?, ?, ?, ?)",
            ("acc_joint", "Gezamenlijke Rekening", 1000.0, now),
        )
        conn.execute(
            "INSERT INTO account_persons (account_id, person_id, share_percentage) VALUES (?, ?, ?)",
            ("acc_joint", "person.vincent", 50.0),
        )
        conn.execute(
            "INSERT INTO account_persons (account_id, person_id, share_percentage) VALUES (?, ?, ?)",
            ("acc_joint", "person.lisa", 50.0),
        )
        conn.execute(
            "INSERT INTO accounts (id, name, initial_balance, created_at) VALUES (?, ?, ?, ?)",
            ("acc_vincent", "Privé Vincent", 500.0, now),
        )
        conn.execute(
            "INSERT INTO account_persons (account_id, person_id, share_percentage) VALUES (?, ?, ?)",
            ("acc_vincent", "person.vincent", 100.0),
        )

        # Recurring salary on 25th + recurring mortgage on 1st
        conn.execute(
            """
            INSERT INTO recurring_rules (
                id, name, kind, account_id, category_id, source_type, amount,
                frequency, interval, monthly_mode, day_of_month, start_date, is_active, created_at
            ) VALUES (?, ?, ?, ?, ?, 'manual', ?, 'monthly', 1, 'day_of_month', ?, ?, 1, ?)
            """,
            ("rule_sal", "Salaris Vincent", "income", "acc_joint", "cat_salaris", 3000.0, 25, "2026-01-25", now),
        )
        conn.execute(
            """
            INSERT INTO recurring_rules (
                id, name, kind, account_id, category_id, source_type, amount,
                frequency, interval, monthly_mode, day_of_month, start_date, is_active, created_at
            ) VALUES (?, ?, ?, ?, ?, 'manual', ?, 'monthly', 1, 'day_of_month', ?, ?, 1, ?)
            """,
            ("rule_hyp", "Hypotheek", "expense", "acc_joint", "cat_wonen", 1200.0, 1, "2026-01-01", now),
        )

        # Manual groceries exceeding 600 EUR budget on joint account + coffee on Vincent's account
        conn.execute(
            """
            INSERT INTO transactions (
                id, date, name, kind, amount, account_id, category_id, source, status, created_at
            ) VALUES (?, ?, ?, 'expense', ?, ?, ?, 'manual', 'booked', ?)
            """,
            ("tx_ah", "2026-12-10", "Albert Heijn", 650.0, "acc_joint", "cat_boodschappen", now),
        )
        conn.execute(
            """
            INSERT INTO transactions (
                id, date, name, kind, amount, account_id, category_id, source, status, created_at
            ) VALUES (?, ?, ?, 'expense', ?, ?, ?, 'manual', 'booked', ?)
            """,
            ("tx_coffee", "2026-12-12", "Koffie", 20.0, "acc_vincent", "cat_vrije_tijd", now),
        )


def test_monthly_summary_accounts_persons_and_budgets(db: Database):
    _seed_sample_data(db)
    today = date(2026, 12, 15)
    with db.session() as conn:
        summary = compute_monthly_summary(conn, "2026-12", today=today)

    totals = summary["totals"]
    assert totals["income"] == 3000.0
    assert totals["booked_income"] == 0.0
    assert totals["planned_income"] == 3000.0
    assert totals["expenses"] == 1870.0  # 1200 + 650 + 20
    assert totals["fixed_expenses"] == 1200.0
    assert totals["variable_expenses"] == 670.0
    assert totals["net"] == 1130.0

    # Budget alert for Boodschappen (650 > 600)
    assert len(summary["exceeded_budgets"]) == 1
    assert summary["exceeded_budgets"][0]["category"] == "Boodschappen"
    assert summary["exceeded_budgets"][0]["over_by"] == 50.0

    # Person attribution: Joint (3000 in, 1850 out) split 50/50 -> 1500 in, 925 out each; Vincent +20 personal
    by_person = {p["person_id"]: p for p in summary["persons"]}
    assert by_person["person.lisa"]["income"] == 1500.0
    assert by_person["person.lisa"]["expenses"] == 925.0
    assert by_person["person.vincent"]["income"] == 1500.0
    assert by_person["person.vincent"]["expenses"] == 945.0


def test_yearly_analytics(db: Database):
    _seed_sample_data(db)
    today = date(2026, 12, 15)
    with db.session() as conn:
        yearly = compute_yearly_analytics(conn, "2026-12", months_count=3, today=today)
    assert len(yearly["months"]) == 3
    assert [m["month_key"] for m in yearly["months"]] == ["2026-10", "2026-11", "2026-12"]
    assert yearly["months"][0]["income"] == 3000.0
    assert yearly["months"][0]["expenses"] == 1200.0
