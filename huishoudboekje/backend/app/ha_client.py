"""Home Assistant REST API bridge: person sync, numeric entity discovery, auto-booking, and sensor publishing."""

from __future__ import annotations

import logging
import re
import sqlite3
from datetime import date
from typing import Any

import httpx

from .config import AppConfig
from .database import Database, new_id, now_iso
from .ledger import compute_monthly_summary
from .recurrence import current_month_key, occurrences_in_range, period_bounds

_LOGGER = logging.getLogger(__name__)

NUMERIC_DOMAINS = ("sensor", "input_number", "number", "counter")


def slugify_entity(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    return slug or "rekening"


def parse_numeric_state(state_obj: dict[str, Any]) -> float | None:
    raw = str(state_obj.get("state", "")).strip()
    if not raw or raw.lower() in ("unknown", "unavailable", "none", "nan"):
        return None
    try:
        return float(raw)
    except ValueError:
        return None


class HomeAssistantBridge:
    """Manages communication with Home Assistant Core/Supervisor API."""

    def __init__(self, config: AppConfig, db: Database) -> None:
        self.config = config
        self.db = db
        self.connected: bool = False
        self.last_error: str | None = None
        self.states_by_id: dict[str, dict[str, Any]] = {}
        self.numeric_values: dict[str, float | None] = {}
        self.published_sensors: list[dict[str, Any]] = []

    @property
    def is_configured(self) -> bool:
        return bool(self.config.ha_url and self.config.ha_token)

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.config.ha_token}",
            "Content-Type": "application/json",
        }

    def get_effective_settings(self) -> dict[str, Any]:
        currency = self.db.get_setting("currency", self.config.currency) or self.config.currency
        month_start_raw = self.db.get_setting("month_start_day", str(self.config.default_month_start_day))
        publish_raw = self.db.get_setting("publish_ha_sensors", "1" if self.config.publish_ha_sensors else "0")
        interval_raw = self.db.get_setting("sync_interval_seconds", str(self.config.sync_interval_seconds))
        track_balance_raw = self.db.get_setting("track_balance", "0")
        return {
            "currency": currency,
            "month_start_day": max(1, min(28, int(month_start_raw or 1))),
            "publish_ha_sensors": publish_raw in ("1", "true", "True"),
            "sync_interval_seconds": max(10, min(3600, int(interval_raw or 60))),
            "track_balance": track_balance_raw in ("1", "true", "True"),
        }

    async def fetch_states(self) -> list[dict[str, Any]]:
        if not self.is_configured:
            self.connected = False
            return []
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(f"{self.config.ha_url}/states", headers=self._headers())
                resp.raise_for_status()
                states = resp.json()
        except Exception as err:
            self.connected = False
            self.last_error = str(err)
            _LOGGER.warning("Home Assistant states fetch failed: %s", err)
            return []

        self.connected = True
        self.last_error = None
        self.states_by_id = {s["entity_id"]: s for s in states if isinstance(s, dict) and "entity_id" in s}
        self.numeric_values = {eid: parse_numeric_state(st) for eid, st in self.states_by_id.items()}
        return states

    async def fetch_avatar(self, entity_id: str) -> tuple[bytes, str] | None:
        if not self.is_configured:
            return None
        state = self.states_by_id.get(entity_id)
        if not state:
            return None
        pic = state.get("attributes", {}).get("entity_picture")
        if not pic:
            return None
        # Supervisor core API root vs base URL
        base = self.config.ha_url
        root = base[:-4] if base.endswith("/api") else base
        url = pic if pic.startswith("http") else f"{root}{pic}"
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(url, headers={"Authorization": f"Bearer {self.config.ha_token}"})
                resp.raise_for_status()
                content_type = resp.headers.get("content-type", "image/jpeg")
                return resp.content, content_type
        except Exception:
            return None

    def list_candidate_entities(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for eid, st in self.states_by_id.items():
            domain = eid.split(".", 1)[0]
            if domain not in NUMERIC_DOMAINS:
                continue
            attrs = st.get("attributes", {})
            num = self.numeric_values.get(eid)
            items.append(
                {
                    "entity_id": eid,
                    "domain": domain,
                    "friendly_name": attrs.get("friendly_name") or eid,
                    "state": st.get("state"),
                    "numeric_value": num,
                    "unit_of_measurement": attrs.get("unit_of_measurement"),
                    "device_class": attrs.get("device_class"),
                    "state_class": attrs.get("state_class"),
                }
            )
        items.sort(key=lambda x: (x["unit_of_measurement"] not in ("EUR", "€"), x["friendly_name"].lower()))
        return items

    def sync_persons_from_states(self, states: list[dict[str, Any]]) -> int:
        count = 0
        now = now_iso()
        with self.db.session() as conn:
            for st in states:
                eid = st.get("entity_id", "")
                if not eid.startswith("person."):
                    continue
                attrs = st.get("attributes", {})
                name = str(attrs.get("friendly_name") or eid.split(".", 1)[1].replace("_", " ").title())
                has_pic = bool(attrs.get("entity_picture"))
                avatar_url = f"./api/ha/avatar/{eid}" if has_pic else None
                conn.execute(
                    """
                    INSERT INTO persons (id, name, entity_id, avatar_url, is_ha_person, created_at)
                    VALUES (?, ?, ?, ?, 1, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        name = excluded.name,
                        avatar_url = excluded.avatar_url
                    """,
                    (eid, name, eid, avatar_url, now),
                )
                count += 1
        return count

    def sync_entity_rules(self, today: date | None = None) -> dict[str, int]:
        """Process all active entity-backed rules against latest HA states."""
        today = today or date.today()
        settings = self.get_effective_settings()
        month_start_day = settings["month_start_day"]
        active_mk = current_month_key(today, month_start_day)
        range_start, _ = period_bounds(active_mk, month_start_day)
        now = now_iso()

        updated_rules = 0
        created_transactions = 0

        with self.db.session() as conn:
            rules = conn.execute(
                "SELECT * FROM recurring_rules WHERE is_active = 1 AND source_type = 'entity' AND entity_id IS NOT NULL"
            ).fetchall()

            for row in rules:
                rule = dict(row)
                eid = rule["entity_id"]
                raw_val = self.numeric_values.get(eid)
                if raw_val is None:
                    continue

                mult = float(rule.get("entity_multiplier") if rule.get("entity_multiplier") is not None else 1.0)
                offset = float(rule.get("entity_offset") or 0.0)
                transformed = round(max(0.0, raw_val * mult + offset), 2)
                mode = rule.get("entity_mode") or "scheduled_value"
                prev_val = rule.get("last_entity_value")

                if mode == "monthly_running":
                    conn.execute(
                        """
                        INSERT INTO entity_monthly_snapshots (
                            id, recurring_rule_id, month_key, value, raw_state, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?)
                        ON CONFLICT(recurring_rule_id, month_key) DO UPDATE SET
                            value = excluded.value,
                            raw_state = excluded.raw_state,
                            updated_at = excluded.updated_at
                        """,
                        (new_id(), rule["id"], active_mk, transformed, str(raw_val), now),
                    )
                    conn.execute(
                        "UPDATE recurring_rules SET last_entity_value = ?, last_entity_synced_at = ? WHERE id = ?",
                        (raw_val, now, rule["id"]),
                    )
                    updated_rules += 1

                elif mode == "scheduled_value":
                    conn.execute(
                        "UPDATE recurring_rules SET last_entity_value = ?, last_entity_synced_at = ? WHERE id = ?",
                        (raw_val, now, rule["id"]),
                    )
                    updated_rules += 1
                    # Materialize past/due occurrences up to today inside active period
                    occ_dates = occurrences_in_range(rule, range_start, today)
                    for occ in occ_dates:
                        occ_iso = occ.isoformat()
                        exists = conn.execute(
                            "SELECT 1 FROM transactions WHERE recurring_rule_id = ? AND occurrence_date = ?",
                            (rule["id"], occ_iso),
                        ).fetchone()
                        if not exists:
                            self._insert_entity_tx(conn, rule, occ_iso, transformed, now)
                            created_transactions += 1

                elif mode == "delta_on_change":
                    if prev_val is not None and raw_val > float(prev_val):
                        delta = round(max(0.0, (raw_val - float(prev_val)) * mult + offset), 2)
                        if delta > 0:
                            self._insert_entity_tx(conn, rule, today.isoformat(), delta, now, occurrence_date=None)
                            created_transactions += 1
                    conn.execute(
                        "UPDATE recurring_rules SET last_entity_value = ?, last_entity_synced_at = ? WHERE id = ?",
                        (raw_val, now, rule["id"]),
                    )
                    updated_rules += 1

                elif mode == "value_on_change":
                    if prev_val is not None and raw_val != float(prev_val) and transformed > 0:
                        self._insert_entity_tx(conn, rule, today.isoformat(), transformed, now, occurrence_date=None)
                        created_transactions += 1
                    conn.execute(
                        "UPDATE recurring_rules SET last_entity_value = ?, last_entity_synced_at = ? WHERE id = ?",
                        (raw_val, now, rule["id"]),
                    )
                    updated_rules += 1

        return {"updated_rules": updated_rules, "created_transactions": created_transactions}

    def _insert_entity_tx(
        self,
        conn: sqlite3.Connection,
        rule: dict[str, Any],
        tx_date: str,
        amount: float,
        created_at: str,
        occurrence_date: str | None = "USE_TX_DATE",
    ) -> None:
        occ = tx_date if occurrence_date == "USE_TX_DATE" else occurrence_date
        conn.execute(
            """
            INSERT INTO transactions (
                id, date, name, kind, amount, account_id, to_account_id, category_id,
                person_id, recurring_rule_id, occurrence_date, source, entity_id, status, notes, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'entity', ?, 'booked', ?, ?)
            """,
            (
                new_id(),
                tx_date,
                rule["name"],
                rule["kind"],
                amount,
                rule["account_id"],
                rule.get("to_account_id"),
                rule.get("category_id"),
                rule.get("person_id"),
                rule["id"],
                occ,
                rule.get("entity_id"),
                rule.get("notes"),
                created_at,
            ),
        )

    async def publish_sensors(self, today: date | None = None) -> list[dict[str, Any]]:
        today = today or date.today()
        settings = self.get_effective_settings()
        currency = settings["currency"]
        mk = current_month_key(today, settings["month_start_day"])

        with self.db.session() as conn:
            summary = compute_monthly_summary(
                conn,
                mk,
                month_start_day=settings["month_start_day"],
                today=today,
                live_states=self.numeric_values,
            )

        t = summary["totals"]
        exceeded = summary["exceeded_budgets"]
        payloads: list[tuple[str, Any, dict[str, Any]]] = [
            (
                "sensor.huishoudboekje_inkomsten_deze_maand",
                t["income"],
                {
                    "friendly_name": "Huishoudboekje Inkomsten deze maand",
                    "unit_of_measurement": currency,
                    "device_class": "monetary",
                    "state_class": "measurement",
                    "icon": "mdi:cash-plus",
                    "month": mk,
                    "booked_income": t["booked_income"],
                    "planned_income": t["planned_income"],
                },
            ),
            (
                "sensor.huishoudboekje_uitgaven_deze_maand",
                t["expenses"],
                {
                    "friendly_name": "Huishoudboekje Uitgaven deze maand",
                    "unit_of_measurement": currency,
                    "device_class": "monetary",
                    "state_class": "measurement",
                    "icon": "mdi:cash-minus",
                    "month": mk,
                    "booked_expenses": t["booked_expenses"],
                    "planned_expenses": t["planned_expenses"],
                    "fixed_expenses": t["fixed_expenses"],
                    "variable_expenses": t["variable_expenses"],
                },
            ),
            (
                "sensor.huishoudboekje_netto_deze_maand",
                t["net"],
                {
                    "friendly_name": "Huishoudboekje Netto deze maand",
                    "unit_of_measurement": currency,
                    "device_class": "monetary",
                    "state_class": "measurement",
                    "icon": "mdi:scale-balance",
                    "month": mk,
                    "savings_rate": t["savings_rate"],
                },
            ),
            (
                "sensor.huishoudboekje_vaste_lasten_deze_maand",
                t["fixed_expenses"],
                {
                    "friendly_name": "Huishoudboekje Vaste lasten deze maand",
                    "unit_of_measurement": currency,
                    "device_class": "monetary",
                    "state_class": "measurement",
                    "icon": "mdi:calendar-sync",
                    "month": mk,
                },
            ),
            (
                "sensor.huishoudboekje_vrij_te_besteden",
                t["disposable_remaining"],
                {
                    "friendly_name": "Huishoudboekje Vrij te besteden",
                    "unit_of_measurement": currency,
                    "device_class": "monetary",
                    "state_class": "measurement",
                    "icon": "mdi:wallet-outline",
                    "month": mk,
                },
            ),
            (
                "sensor.huishoudboekje_spaarquote_deze_maand",
                t["savings_rate"],
                {
                    "friendly_name": "Huishoudboekje Spaarquote deze maand",
                    "unit_of_measurement": "%",
                    "state_class": "measurement",
                    "icon": "mdi:piggy-bank-outline",
                    "month": mk,
                },
            ),
            (
                "binary_sensor.huishoudboekje_budget_overschreden",
                "on" if exceeded else "off",
                {
                    "friendly_name": "Huishoudboekje Budget overschreden",
                    "device_class": "problem",
                    "icon": "mdi:alert-circle-outline" if exceeded else "mdi:check-circle-outline",
                    "month": mk,
                    "exceeded_count": len(exceeded),
                    "exceeded_categories": exceeded,
                },
            ),
        ]

        for acc in summary["accounts"]:
            slug = slugify_entity(acc["name"])
            person_names = [p["name"] for p in acc["persons"]]
            acc_attrs: dict[str, Any] = {
                "friendly_name": f"Huishoudboekje {acc['name']} Uitgaven",
                "unit_of_measurement": currency,
                "device_class": "monetary",
                "state_class": "measurement",
                "icon": "mdi:bank-transfer-out",
                "month": mk,
                "income": acc["income"],
                "net": acc["net"],
                "persons": person_names,
            }
            if settings["track_balance"]:
                acc_attrs["computed_balance"] = acc["computed_balance"]
                acc_attrs["live_balance"] = acc["live_balance"]
            payloads.append(
                (
                    f"sensor.huishoudboekje_rekening_{slug}_uitgaven",
                    acc["expenses"],
                    acc_attrs,
                )
            )
            payloads.append(
                (
                    f"sensor.huishoudboekje_rekening_{slug}_netto",
                    acc["net"],
                    {
                        "friendly_name": f"Huishoudboekje {acc['name']} Netto",
                        "unit_of_measurement": currency,
                        "device_class": "monetary",
                        "state_class": "measurement",
                        "icon": "mdi:bank",
                        "month": mk,
                        "persons": person_names,
                    },
                )
            )

        self.published_sensors = [
            {
                "entity_id": eid,
                "state": state,
                "friendly_name": attrs["friendly_name"],
                "unit": attrs.get("unit_of_measurement"),
            }
            for eid, state, attrs in payloads
        ]

        if not settings["publish_ha_sensors"] or not self.is_configured:
            return self.published_sensors

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                for eid, state, attrs in payloads:
                    await client.post(
                        f"{self.config.ha_url}/states/{eid}",
                        headers=self._headers(),
                        json={"state": state, "attributes": attrs},
                    )
        except Exception as err:
            _LOGGER.warning("Failed to publish Home Assistant sensors: %s", err)

        return self.published_sensors

    async def full_sync(self) -> dict[str, Any]:
        states = await self.fetch_states()
        persons_synced = self.sync_persons_from_states(states) if states else 0
        rules_result = self.sync_entity_rules() if states else {"updated_rules": 0, "created_transactions": 0}
        sensors = await self.publish_sensors()
        return {
            "connected": self.connected,
            "persons_synced": persons_synced,
            **rules_result,
            "sensors_count": len(sensors),
        }
