"""End-to-end FastAPI API tests."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_full_api_workflow(client: TestClient):
    # Health
    assert client.get("/api/health").status_code == 200

    # Create two persons
    p1 = client.post("/api/persons", json={"name": "Vincent"}).json()
    p2 = client.post("/api/persons", json={"name": "Lisa"}).json()

    # Create account linked to both persons
    acc = client.post(
        "/api/accounts",
        json={
            "name": "Gezamenlijk",
            "account_type": "checking",
            "initial_balance": 500.0,
            "persons": [
                {"person_id": p1["id"], "share_percentage": 50},
                {"person_id": p2["id"], "share_percentage": 50},
            ],
        },
    )
    assert acc.status_code == 201
    acc_id = acc.json()["id"]
    assert len(acc.json()["persons"]) == 2

    # Create recurring income + expense
    r_inc = client.post(
        "/api/recurring",
        json={
            "name": "Salaris",
            "kind": "income",
            "account_id": acc_id,
            "category_id": "cat_salaris",
            "source_type": "manual",
            "amount": 3200.0,
            "frequency": "monthly",
            "interval": 1,
            "monthly_mode": "day_of_month",
            "day_of_month": 25,
            "start_date": "2026-12-01",
        },
    )
    assert r_inc.status_code == 201

    r_exp = client.post(
        "/api/recurring",
        json={
            "name": "Huur",
            "kind": "expense",
            "account_id": acc_id,
            "category_id": "cat_wonen",
            "source_type": "manual",
            "amount": 1100.0,
            "frequency": "monthly",
            "interval": 1,
            "monthly_mode": "day_of_month",
            "day_of_month": 1,
            "start_date": "2026-12-01",
        },
    )
    assert r_exp.status_code == 201
    exp_id = r_exp.json()["id"]

    # Add manual transaction
    tx = client.post(
        "/api/transactions",
        json={
            "date": "2026-12-10",
            "name": "Weekboodschappen",
            "kind": "expense",
            "amount": 120.0,
            "account_id": acc_id,
            "category_id": "cat_boodschappen",
        },
    )
    assert tx.status_code == 201

    # Override Huur for December to 1150
    ov = client.post(
        "/api/transactions/override",
        json={
            "recurring_rule_id": exp_id,
            "occurrence_date": "2026-12-01",
            "status": "booked",
            "amount": 1150.0,
        },
    )
    assert ov.status_code == 200

    # Check monthly summary
    summary = client.get("/api/analytics/monthly?month=2026-12").json()
    assert summary["totals"]["income"] == 3200.0
    assert summary["totals"]["expenses"] == 1270.0  # 1150 + 120
    assert summary["totals"]["net"] == 1930.0

    # CSV Export
    csv_resp = client.get("/api/transactions/export.csv?month=2026-12")
    assert csv_resp.status_code == 200
    assert "Weekboodschappen" in csv_resp.text

    # CSV Preview & Import
    csv_sample = "Datum;Naam;Bedrag;Af Bij\n2026-12-11;Bakkerij;12,50;Af\n"
    prev = client.post("/api/transactions/import/preview", json={"content": csv_sample}).json()
    assert prev["row_count"] == 1
    imp = client.post(
        "/api/transactions/import/commit",
        json={
            "content": csv_sample,
            "account_id": acc_id,
            "date_col": "Datum",
            "name_col": "Naam",
            "amount_col": "Bedrag",
            "direction_col": "Af Bij",
        },
    ).json()
    assert imp["imported"] == 1

    # Backup endpoint
    backup = client.get("/api/settings/backup").json()
    assert len(backup["accounts"]) == 1

    # Balance tracking toggle (off by default, optional to enable)
    s_default = client.get("/api/settings").json()
    assert s_default["track_balance"] is False
    s_updated = client.put("/api/settings", json={"track_balance": True}).json()
    assert s_updated["track_balance"] is True


def test_static_spa_serving(tmp_path):
    from fastapi.testclient import TestClient

    from app.config import AppConfig
    from app.main import create_app

    static_dir = tmp_path / "dist"
    (static_dir / "assets").mkdir(parents=True)
    (static_dir / "index.html").write_text("<html><body>Huishoudboekje</body></html>", encoding="utf-8")
    (static_dir / "assets" / "app.js").write_text("console.log('ok');", encoding="utf-8")

    cfg = AppConfig(
        db_path=tmp_path / "spa.db",
        static_dir=static_dir,
        options_path=tmp_path / "options.json",
        supervisor_token=None,
        ha_url="",
        ha_token=None,
        publish_ha_sensors=False,
        sync_interval_seconds=60,
        currency="EUR",
        default_month_start_day=1,
    )
    with TestClient(create_app(cfg)) as c:
        r = c.get("/")
        assert r.status_code == 200
        assert "Huishoudboekje" in r.text
        a = c.get("/assets/app.js")
        assert a.status_code == 200
        assert "console.log" in a.text
        assert c.get("/api/nonexistent").status_code == 404
