"""Tests for Home Assistant entity sync modes, person sync, and sensor publishing."""

from __future__ import annotations

from datetime import date

import pytest

from app.database import Database, now_iso
from app.ha_client import HomeAssistantBridge
from app.ledger import compute_monthly_summary


def _setup_account(db: Database) -> None:
    now = now_iso()
    with db.session() as conn:
        conn.execute(
            "INSERT INTO accounts (id, name, initial_balance, created_at) VALUES (?, ?, ?, ?)",
            ("acc1", "Betaalrekening", 0.0, now),
        )


def test_person_sync_and_all_entity_modes(db: Database, bridge: HomeAssistantBridge):
    _setup_account(db)
    now = now_iso()

    # Simulate HA states
    states = [
        {
            "entity_id": "person.vincent",
            "state": "home",
            "attributes": {"friendly_name": "Vincent", "entity_picture": "/api/person_profile/123"},
        },
        {
            "entity_id": "sensor.ah_maand",
            "state": "184.50",
            "attributes": {"friendly_name": "AH Deze Maand", "unit_of_measurement": "EUR"},
        },
        {
            "entity_id": "sensor.energie_vast",
            "state": "140.00",
            "attributes": {"friendly_name": "Energie Maand", "unit_of_measurement": "EUR"},
        },
        {
            "entity_id": "sensor.laadpaal_totaal",
            "state": "100.00",
            "attributes": {"friendly_name": "Laadpaal Totaal", "unit_of_measurement": "EUR"},
        },
        {
            "entity_id": "input_number.losse_uitgave",
            "state": "10.00",
            "attributes": {"friendly_name": "Losse Uitgave"},
        },
    ]

    assert bridge.sync_persons_from_states(states) == 1
    bridge.states_by_id = {s["entity_id"]: s for s in states}
    bridge.numeric_values = {
        "sensor.ah_maand": 184.50,
        "sensor.energie_vast": 140.0,
        "sensor.laadpaal_totaal": 100.0,
        "input_number.losse_uitgave": 10.0,
    }

    with db.session() as conn:
        # 1. monthly_running
        conn.execute(
            """
            INSERT INTO recurring_rules (
                id, name, kind, account_id, category_id, source_type, entity_id,
                entity_mode, frequency, interval, start_date, is_active, created_at
            ) VALUES (?, ?, 'expense', 'acc1', 'cat_boodschappen', 'entity', 'sensor.ah_maand',
                      'monthly_running', 'monthly', 1, '2026-12-01', 1, ?)
            """,
            ("r_running", "Albert Heijn (entity)", now),
        )
        # 2. scheduled_value on 10th of month
        conn.execute(
            """
            INSERT INTO recurring_rules (
                id, name, kind, account_id, category_id, source_type, entity_id,
                entity_mode, frequency, interval, monthly_mode, day_of_month, start_date, is_active, created_at
            ) VALUES (?, ?, 'expense', 'acc1', 'cat_energie', 'entity', 'sensor.energie_vast',
                      'scheduled_value', 'monthly', 1, 'day_of_month', 10, '2026-12-01', 1, ?)
            """,
            ("r_sched", "Energie (entity)", now),
        )
        # 3. delta_on_change (pre-seeded baseline = 100 -> next poll 125 books 25)
        conn.execute(
            """
            INSERT INTO recurring_rules (
                id, name, kind, account_id, category_id, source_type, entity_id,
                entity_mode, last_entity_value, frequency, interval, start_date, is_active, created_at
            ) VALUES (?, ?, 'expense', 'acc1', 'cat_vervoer', 'entity', 'sensor.laadpaal_totaal',
                      'delta_on_change', 100.0, 'monthly', 1, '2026-12-01', 1, ?)
            """,
            ("r_delta", "Laadpaal (delta)", now),
        )
        # 4. value_on_change (pre-seeded = 10 -> next poll 35 books 35)
        conn.execute(
            """
            INSERT INTO recurring_rules (
                id, name, kind, account_id, category_id, source_type, entity_id,
                entity_mode, last_entity_value, frequency, interval, start_date, is_active, created_at
            ) VALUES (?, ?, 'expense', 'acc1', 'cat_overig_uit', 'entity', 'input_number.losse_uitgave',
                      'value_on_change', 10.0, 'monthly', 1, '2026-12-01', 1, ?)
            """,
            ("r_val", "Snelle uitgave", now),
        )

    bridge.numeric_values["sensor.laadpaal_totaal"] = 125.0
    bridge.numeric_values["input_number.losse_uitgave"] = 35.0

    today = date(2026, 12, 15)
    res = bridge.sync_entity_rules(today=today)
    assert res["updated_rules"] == 4
    # 1 scheduled_value materialized (Dec 10) + 1 delta (25) + 1 value_on_change (35) = 3 transactions
    assert res["created_transactions"] == 3

    # Second sync with same values must NOT double-book!
    res2 = bridge.sync_entity_rules(today=today)
    assert res2["created_transactions"] == 0

    with db.session() as conn:
        summary = compute_monthly_summary(conn, "2026-12", today=today)
    # 184.50 + 140.00 + 25.00 + 35.00 = 384.50
    assert summary["totals"]["expenses"] == 384.50


@pytest.mark.asyncio
async def test_publish_sensors_computes_payloads(db: Database, bridge: HomeAssistantBridge):
    _setup_account(db)
    sensors = await bridge.publish_sensors(today=date(2026, 12, 15))
    ids = {s["entity_id"] for s in sensors}
    assert "sensor.huishoudboekje_inkomsten_deze_maand" in ids
    assert "sensor.huishoudboekje_uitgaven_deze_maand" in ids
    assert "sensor.huishoudboekje_vrij_te_besteden" in ids
    assert "binary_sensor.huishoudboekje_budget_overschreden" in ids
    assert "sensor.huishoudboekje_rekening_betaalrekening_uitgaven" in ids
