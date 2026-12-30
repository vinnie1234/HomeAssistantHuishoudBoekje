"""Tests for Rabobank PDF parser, smart matching, deduplication, and PDF import API."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.rabobank_pdf import parse_rabobank_pdf


def _escape_pdf_text(s: str) -> str:
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _build_pdf(pages_items: list[list[tuple[float, float, str]]]) -> bytes:
    """Create a valid minimal multi-page PDF with positioned text items (x, y_from_bottom, text)."""
    objects: list[bytes] = []

    # 1: Catalog, 2: Pages (placeholders filled below)
    objects.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")

    page_ids: list[int] = []
    # Reserve obj 2 for Pages, obj 3 for Font
    font_obj_id = 3
    next_id = 4

    page_objs: list[tuple[int, int, bytes]] = []
    for items in pages_items:
        stream_lines = ["BT", "/F1 9 Tf"]
        for x, y, text in items:
            stream_lines.append(f"1 0 0 1 {x:.2f} {y:.2f} Tm ({_escape_pdf_text(text)}) Tj")
        stream_lines.append("ET")
        stream_bytes = ("\n".join(stream_lines) + "\n").encode("latin-1", errors="replace")

        content_id = next_id
        page_id = next_id + 1
        next_id += 2
        page_ids.append(page_id)
        page_objs.append((content_id, page_id, stream_bytes))

    kids_str = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects.append(f"2 0 obj\n<< /Type /Pages /Kids [{kids_str}] /Count {len(page_ids)} >>\nendobj\n".encode())
    objects.append(b"3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n")

    for content_id, page_id, stream_bytes in page_objs:
        objects.append(
            f"{content_id} 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode()
            + stream_bytes
            + b"endstream\nendobj\n"
        )
        objects.append(
            (
                f"{page_id} 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
                f"/Resources << /Font << /F1 {font_obj_id} 0 R >> >> /Contents {content_id} 0 R >>\nendobj\n"
            ).encode()
        )

    out = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for obj in objects:
        offsets.append(len(out))
        out.extend(obj)

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n".encode())
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode())
    out.extend(f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode())
    return bytes(out)


def test_parse_rabobank_rekeningafschrift_layout():
    pdf_bytes = _build_pdf(
        [
            [
                (40, 800, "Rabobank"),
                (40, 782, "Rekeningafschrift Betaalrekening"),
                (40, 765, "Rekeningnummer (IBAN): NL91 RABO 0312 3456 78"),
                (40, 750, "Periode: 01-12-2026 t/m 31-12-2026"),
                (40, 735, "Beginsaldo: 1.500,00 CR"),
                # Table Header
                (40, 705, "Datum"),
                (95, 705, "Code"),
                (130, 705, "Omschrijving"),
                (380, 705, "Debet"),
                (450, 705, "Credit"),
                (520, 705, "Saldo"),
                # Row 1: Huur (expense in Debet column)
                (40, 680, "01-12"),
                (95, 680, "ei"),
                (130, 680, "NL12 RABO 0306 1111 22 Nationale-Nederlanden"),
                (380, 680, "1.100,00"),
                (520, 680, "400,00 CR"),
                (130, 668, "HYPOTHEKEN INZ LENING 105176"),
                (130, 656, "Verwerkingsdatum: 01-12-2026"),
                # Row 2: Albert Heijn (expense)
                (40, 635, "10-12"),
                (95, 635, "bc"),
                (130, 635, "Albert Heijn 1234 Amsterdam"),
                (380, 635, "42,10"),
                (520, 635, "357,90 CR"),
                (130, 623, "Betaalautomaat 14:32 pasnr. 021"),
                # Row 3: Salaris (income in Credit column)
                (40, 600, "25-12"),
                (95, 600, "cb"),
                (130, 600, "NL88 INGB 0001 2345 67 Werkgever B.V."),
                (450, 600, "3.200,00"),
                (520, 600, "3.557,90 CR"),
                (130, 588, "Salaris december 2026"),
                # Footer
                (40, 550, "Eindsaldo: 3.557,90 CR"),
                (40, 535, "Blad 1 van 1"),
            ]
        ]
    )

    parsed = parse_rabobank_pdf(pdf_bytes)
    assert parsed.metadata["iban"] == "NL91RABO0312345678"
    assert parsed.metadata["iban_last4"] == "5678"
    assert parsed.metadata["opening_balance"] == 1500.0
    assert parsed.metadata["closing_balance"] == 3557.9
    assert parsed.metadata["balance_check_ok"] is True
    assert len(parsed.transactions) == 3

    t0, t1, t2 = parsed.transactions
    assert t0["date"] == "2026-12-01"
    assert t0["kind"] == "expense"
    assert t0["amount"] == 1100.0
    assert "Nationale-Nederlanden" in t0["name"]
    assert t0["counterparty_iban"] == "NL12RABO0306111122"

    assert t1["date"] == "2026-12-10"
    assert t1["kind"] == "expense"
    assert t1["amount"] == 42.10
    assert t1["name"] == "Albert Heijn 1234 Amsterdam"
    assert "Betaalautomaat" in (t1["notes"] or "")

    assert t2["date"] == "2026-12-25"
    assert t2["kind"] == "income"
    assert t2["amount"] == 3200.0
    assert "Werkgever" in t2["name"]


def test_parse_rabobank_transactieoverzicht_year_wrap_and_signed_amounts():
    pdf_bytes = _build_pdf(
        [
            [
                (40, 800, "Rabobank Transactieoverzicht"),
                (40, 784, "NL44 RABO 0999 8888 77"),
                (40, 768, "Periode: 15-12-2026 t/m 14-01-2027"),
                (40, 740, "Datum"),
                (120, 740, "Omschrijving"),
                (420, 740, "Bedrag"),
                (40, 715, "28-12"),
                (120, 715, "Vattenfall Klantenservice"),
                (420, 715, "- 165,50"),
                (40, 690, "03-01"),
                (120, 690, "Belastingdienst Toeslagen"),
                (420, 690, "+ 120,00"),
            ]
        ]
    )

    parsed = parse_rabobank_pdf(pdf_bytes)
    assert len(parsed.transactions) == 2
    assert parsed.transactions[0]["date"] == "2026-12-28"
    assert parsed.transactions[0]["kind"] == "expense"
    assert parsed.transactions[0]["amount"] == 165.50
    assert parsed.transactions[1]["date"] == "2027-01-03"
    assert parsed.transactions[1]["kind"] == "income"
    assert parsed.transactions[1]["amount"] == 120.00


def test_pdf_import_preview_match_dedup_recurring_and_commit(client: TestClient):
    # Setup accounts: checking (iban_last4=5678) and savings (iban_last4=9999)
    acc_chk = client.post(
        "/api/accounts",
        json={"name": "Rabobank Betaal", "account_type": "checking", "iban_last4": "5678"},
    ).json()
    acc_sav = client.post(
        "/api/accounts",
        json={"name": "Rabobank Sparen", "account_type": "savings", "iban_last4": "9999"},
    ).json()
    chk_id = acc_chk["id"]
    sav_id = acc_sav["id"]

    # Active recurring rule: Huur €1.100 on 1st of Dec
    client.post(
        "/api/recurring",
        json={
            "name": "Huur",
            "kind": "expense",
            "account_id": chk_id,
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

    # Pre-existing transactions:
    # 1) Exact duplicate already booked
    client.post(
        "/api/transactions",
        json={
            "date": "2026-12-10",
            "name": "Albert Heijn",
            "kind": "expense",
            "amount": 42.10,
            "account_id": chk_id,
            "category_id": "cat_boodschappen",
        },
    )
    # 2) Manual generic entry with same date & amount as an unclear PDF row
    client.post(
        "/api/transactions",
        json={
            "date": "2026-12-12",
            "name": "Etentje",
            "kind": "expense",
            "amount": 35.00,
            "account_id": chk_id,
            "category_id": "cat_vrije_tijd",
        },
    )

    # Build Rabobank PDF with 6 transactions:
    # 1. Huur (matches recurring rule!)
    # 2. Albert Heijn €42.10 on 10-12 (exact duplicate -> skip!)
    # 3. De Kleine Bakker €35.00 on 12-12 (same date & amount as "Etentje" -> possible_duplicate / needs_review!)
    # 4. Transfer to savings IBAN ****9999 -> auto-detected as transfer!
    # 5. Jumbo Supermarkt €28.40 -> new + auto-categorized as Boodschappen!
    # 6. Onbekende Vriend Tikkie €19.50 -> new + needs_review (no category)!
    pdf_bytes = _build_pdf(
        [
            [
                (40, 800, "Rabobank Rekeningafschrift"),
                (40, 782, "NL91 RABO 0312 3456 78"),
                (40, 766, "Periode: 01-12-2026 t/m 31-12-2026"),
                (40, 740, "Datum"),
                (95, 740, "Code"),
                (130, 740, "Omschrijving"),
                (380, 740, "Debet"),
                (460, 740, "Credit"),
                # 1. Huur (recurring match)
                (40, 715, "02-12"),
                (95, 715, "ei"),
                (130, 715, "Huur Woningbeheer"),
                (380, 715, "1.100,00"),
                # 2. Albert Heijn (exact duplicate)
                (40, 690, "10-12"),
                (95, 690, "bc"),
                (130, 690, "Albert Heijn 1234"),
                (380, 690, "42,10"),
                # 3. Possible duplicate with "Etentje"
                (40, 665, "12-12"),
                (95, 665, "bc"),
                (130, 665, "Cafe De Hoek"),
                (380, 665, "35,00"),
                # 4. Transfer to savings
                (40, 640, "15-12"),
                (95, 640, "tb"),
                (130, 640, "NL44 RABO 0111 2299 99 Spaarrekening"),
                (380, 640, "250,00"),
                # 5. Jumbo (auto category Boodschappen)
                (40, 615, "18-12"),
                (95, 615, "bc"),
                (130, 615, "Jumbo Supermarkt"),
                (380, 615, "28,40"),
                # 6. Unknown merchant (needs_review)
                (40, 590, "20-12"),
                (95, 590, "id"),
                (130, 590, "J. Jansen"),
                (380, 590, "19,50"),
            ]
        ]
    )

    resp = client.post(
        "/api/transactions/import/pdf/preview",
        files={"file": ("afschrift.pdf", pdf_bytes, "application/pdf")},
    )
    assert resp.status_code == 200, resp.text
    prev = resp.json()

    # Auto-matched account via iban_last4
    assert prev["detected_account_id"] == chk_id
    cands = prev["candidates"]
    assert len(cands) == 6

    # 1. Recurring match
    assert cands[0]["action"] == "match_recurring"
    assert cands[0]["match_status"] == "recurring_match"
    assert cands[0]["matched_recurring"]["rule_name"] == "Huur"
    assert cands[0]["matched_recurring"]["occurrence_date"] == "2026-12-01"

    # 2. Exact duplicate
    assert cands[1]["action"] == "skip"
    assert cands[1]["match_status"] == "duplicate"

    # 3. Possible duplicate
    assert cands[2]["match_status"] == "possible_duplicate"
    assert cands[2]["needs_review"] is True
    assert len(cands[2]["possible_duplicates"]) == 1
    assert cands[2]["possible_duplicates"][0]["name"] == "Etentje"

    # 4. Transfer to savings
    assert cands[3]["kind"] == "transfer"
    assert cands[3]["account_id"] == chk_id
    assert cands[3]["to_account_id"] == sav_id
    assert cands[3]["action"] == "import"

    # 5. Jumbo auto-categorized
    assert cands[4]["action"] == "import"
    assert cands[4]["category_id"] == "cat_boodschappen"
    assert cands[4]["needs_review"] is False

    # 6. Unknown J. Jansen -> needs_review
    assert cands[5]["match_status"] == "unclear"
    assert cands[5]["needs_review"] is True
    assert cands[5]["category_id"] is None

    # Commit items (user resolves J. Jansen category and skips Cafe De Hoek)
    commit_items = []
    for c in cands:
        item = {
            "action": c["action"],
            "date": c["date"],
            "name": c["name"],
            "kind": c["kind"],
            "amount": c["amount"],
            "account_id": c["account_id"],
            "to_account_id": c["to_account_id"],
            "category_id": "cat_overig_uit" if c["row_index"] == 5 else c["category_id"],
            "notes": c["notes"],
            "recurring_rule_id": c["matched_recurring"]["recurring_rule_id"] if c["matched_recurring"] else None,
            "occurrence_date": c["matched_recurring"]["occurrence_date"] if c["matched_recurring"] else None,
        }
        commit_items.append(item)

    commit_resp = client.post(
        "/api/transactions/import/pdf/commit",
        json={"account_id": chk_id, "items": commit_items},
    )
    assert commit_resp.status_code == 200, commit_resp.text
    res = commit_resp.json()
    assert res == {"imported": 3, "matched_recurring": 1, "updated": 0, "skipped": 2}

    # Verify ledger has NO duplicate Huur and NO duplicate Albert Heijn!
    txs = client.get("/api/transactions?month=2026-12").json()
    huur_rows = [t for t in txs if "Huur" in t["name"]]
    assert len(huur_rows) == 1
    assert huur_rows[0]["is_virtual"] is False
    assert huur_rows[0]["date"] == "2026-12-02"

    ah_rows = [t for t in txs if "Albert Heijn" in t["name"]]
    assert len(ah_rows) == 1

    # Re-uploading the exact same PDF now recognizes ALL previously imported items as duplicates!
    resp2 = client.post(
        "/api/transactions/import/pdf/preview",
        files={"file": ("afschrift.pdf", pdf_bytes, "application/pdf")},
    )
    assert resp2.status_code == 200
    prev2 = resp2.json()
    assert prev2["summary"]["duplicate_count"] == 5
    assert prev2["summary"]["new_count"] == 0


def test_real_rabobank_rente_datum_header_bolcom_and_appie_alias(client: TestClient):
    # Two accounts, neither has iban_last4 set yet!
    acc1 = client.post(
        "/api/accounts",
        json={"name": "Gezamenlijke Rekening", "account_type": "checking"},
    ).json()
    client.post(
        "/api/accounts",
        json={"name": "Spaarrekening", "account_type": "savings"},
    )
    acc1_id = acc1["id"]

    # User already booked "Appie" manually for 24.90 on 2026-11-01
    client.post(
        "/api/transactions",
        json={
            "date": "2026-11-01",
            "name": "Appie",
            "kind": "expense",
            "amount": 24.90,
            "account_id": acc1_id,
            "category_id": "cat_boodschappen",
        },
    )

    # Exact Rabobank layout from user's statement:
    # Page 1: wrapped "Rente\ndatum", "Bedrag af (debet)", "Bedrag bij (credit)", no Saldo column
    # Page 2: continues transactions without repeating header
    pdf_bytes = _build_pdf(
        [
            [
                (40, 800, "NL96 RABO 0355 1394 80 EUR"),
                (260, 800, "RABONL2U"),
                (380, 800, "3.449,87"),
                (500, 800, "2.904,00"),
                # Wrapped 2-line column header
                (35, 760, "Rente"),
                (70, 760, "Type"),
                (105, 760, "Tegenrekening"),
                (210, 760, "Naam/omschrijving"),
                (400, 760, "Bedrag af (debet)"),
                (500, 760, "Bedrag bij (credit)"),
                (35, 749, "datum"),
                # Row 1: Albert Heijn 1254 (debet 24,90 -> matches existing "Appie"!)
                (35, 725, "01-11"),
                (70, 725, "bc"),
                (210, 725, "Albert Heijn 1254"),
                (455, 725, "24,90"),
                (210, 713, "VEENENDAAL, 3905SH, NLD, 15:27"),
                (210, 701, ". Pas: 5xxxx2099 Terminal: CT980294"),
                (210, 689, "Verwerkingsdatum: 01-11-2026"),
                # Row 2: bol.com (debet 6,49 -> auto-categorized as Kleding & Winkelen!)
                (35, 665, "02-11"),
                (70, 665, "id"),
                (210, 665, "bol.com"),
                (458, 665, "6,49"),
                (210, 653, "Verwerkingsdatum: 02-11-2026"),
            ],
            [
                # Page 2 without repeated table header: Credit transaction (Salaris)
                (35, 760, "25-11"),
                (70, 760, "cb"),
                (210, 760, "Werkgever Salaris"),
                (540, 760, "2.904,00"),
                (210, 748, "Verwerkingsdatum: 25-11-2026"),
            ],
        ]
    )

    resp = client.post(
        "/api/transactions/import/pdf/preview",
        files={"file": ("rabo.pdf", pdf_bytes, "application/pdf")},
    )
    assert resp.status_code == 200, resp.text
    prev = resp.json()

    # Fallback account selected automatically -> duplicate matching runs!
    assert prev["detected_account_id"] == acc1_id
    cands = prev["candidates"]
    assert len(cands) == 3

    # 1. Albert Heijn 1254: Af/Bij clear (no warning!), matched to "Appie" as duplicate!
    assert cands[0]["kind"] == "expense"
    assert cands[0]["amount"] == 24.90
    assert cands[0]["parse_warnings"] == []
    assert cands[0]["match_status"] == "duplicate"
    assert cands[0]["action"] == "skip"
    assert cands[0]["matched_transaction"]["name"] == "Appie"

    # 2. bol.com: Af/Bij clear, auto-categorized as cat_winkelen!
    assert cands[1]["kind"] == "expense"
    assert cands[1]["amount"] == 6.49
    assert cands[1]["category_id"] == "cat_winkelen"
    assert cands[1]["needs_review"] is False

    # 3. Page 2 Credit: column layout carried over from Page 1 -> income, auto-categorized as cat_salaris!
    assert cands[2]["kind"] == "income"
    assert cands[2]["amount"] == 2904.00
    assert cands[2]["category_id"] == "cat_salaris"
    assert cands[2]["needs_review"] is False


def test_rabobank_db_bank_fees_interest_and_kansspelen_categories(client: TestClient):
    client.post("/api/accounts", json={"name": "Rabo", "account_type": "checking", "iban_last4": "9480"})
    cat_kans = client.post(
        "/api/categories",
        json={"name": "Kansspelen", "kind": "expense", "icon": "ticket", "color": "#f59e0b"},
    ).json()
    cat_bank = client.post(
        "/api/categories",
        json={"name": "Bankkosten & Rente", "kind": "expense", "icon": "landmark", "color": "#64748b"},
    ).json()

    pdf_bytes = _build_pdf(
        [
            [
                (40, 800, "NL96 RABO 0355 1394 80 EUR"),
                (35, 760, "Rente"),
                (70, 760, "Type"),
                (105, 760, "Tegenrekening"),
                (210, 760, "Naam/omschrijving"),
                (400, 760, "Bedrag af (debet)"),
                (500, 760, "Bedrag bij (credit)"),
                (35, 749, "datum"),
                # 1. Debetrente with own IBAN printed in Tegenrekening
                (35, 725, "01-11"),
                (70, 725, "db"),
                (105, 725, "NL96 RABO 0355 1394 80"),
                (210, 725, "Rabobank"),
                (458, 725, "2,69"),
                (210, 713, "Debetrente"),
                (210, 701, "Periode 01-10-2026 t/m 31-10-2026"),
                (210, 689, "Verwerkingsdatum: 02-11-2026"),
                # 2. Vervangen betaalpas
                (35, 665, "01-11"),
                (70, 665, "db"),
                (105, 665, "NL96 RABO 0355 1394 80"),
                (210, 665, "Rabobank"),
                (458, 665, "4,95"),
                (210, 653, "Kosten"),
                (210, 641, "Vervangen betaalpas(sen)"),
                (210, 629, "Verwerkingsdatum: 02-11-2026"),
                # 3. Rabo Standaard
                (35, 605, "01-11"),
                (70, 605, "db"),
                (105, 605, "NL96 RABO 0355 1394 80"),
                (210, 605, "Rabobank"),
                (458, 605, "3,60"),
                (210, 593, "Kosten"),
                (210, 581, "Rabo Standaard"),
                (210, 569, "Verwerkingsdatum: 02-11-2026"),
                # 4. VriendenLoterij -> Kansspelen
                (35, 545, "02-11"),
                (70, 545, "ei"),
                (210, 545, "VriendenLoterij"),
                (458, 545, "16,00"),
                (210, 533, "Verwerkingsdatum: 02-11-2026"),
            ]
        ]
    )

    resp = client.post(
        "/api/transactions/import/pdf/preview",
        files={"file": ("rabo.pdf", pdf_bytes, "application/pdf")},
    )
    assert resp.status_code == 200, resp.text
    cands = resp.json()["candidates"]
    assert len(cands) == 4

    assert cands[0]["name"] == "Rabobank - Debetrente"
    assert cands[0]["category_id"] == cat_bank["id"]

    assert cands[1]["name"] == "Rabobank - Vervangen betaalpas(sen)"
    assert cands[1]["category_id"] == cat_bank["id"]

    assert cands[2]["name"] == "Rabobank - Rabo Standaard"
    assert cands[2]["category_id"] == cat_bank["id"]

    assert cands[3]["name"] == "VriendenLoterij"
    assert cands[3]["category_id"] == cat_kans["id"]
    assert cands[3]["needs_review"] is False


def test_google_pay_token_does_not_override_categories_and_new_merchants(client: TestClient):
    client.post("/api/accounts", json={"name": "Rabo", "account_type": "checking", "iban_last4": "9480"})

    pdf_bytes = _build_pdf(
        [
            [
                (40, 800, "NL96 RABO 0355 1394 80 EUR"),
                (35, 760, "Rente"),
                (70, 760, "Type"),
                (105, 760, "Tegenrekening"),
                (210, 760, "Naam/omschrijving"),
                (400, 760, "Bedrag af (debet)"),
                (500, 760, "Bedrag bij (credit)"),
                (35, 749, "datum"),
                # 1. Flink BV
                (35, 725, "09-11"),
                (70, 725, "id"),
                (210, 725, "Flink BV"),
                (458, 725, "27,34"),
                # 2. Cafe BaCo BV with Google Pay Token
                (35, 700, "13-11"),
                (70, 700, "bc"),
                (210, 700, "Cafe BaCo BV"),
                (458, 700, "7,50"),
                (210, 688, ". Appr Cd: 461C38 Google Pay Token: 5xxxx0760"),
                # 3. FEBO Arena with Google Pay Token
                (35, 665, "13-11"),
                (70, 665, "bc"),
                (210, 665, "FEBO Arena"),
                (458, 665, "4,00"),
                (210, 653, ". Appr Cd: 461C38 Google Pay Token: 5xxxx0760"),
                # 4. Stadion Amsterdam B.V. with Google Pay Token
                (35, 630, "14-11"),
                (70, 630, "bc"),
                (210, 630, "Stadion Amsterdam B.V."),
                (458, 630, "22,95"),
                (210, 618, ". Appr Cd: 461C38 Google Pay Token: 5xxxx0760"),
                # 5. Birlik Supermarkt with Google Pay Token
                (35, 595, "21-11"),
                (70, 595, "bc"),
                (210, 595, "Birlik Supermarkt"),
                (458, 595, "41,17"),
                (210, 583, ". Appr Cd: 461C38 Google Pay Token: 5xxxx0760"),
                # 6. Vakantie (slimme overboeking Van: Rabo Standaard)
                (35, 560, "23-11"),
                (70, 560, "bg"),
                (210, 560, "Vakantie"),
                (458, 560, "125,00"),
                (210, 548, "Uitgevoerde slimme overboeking: 'Vakantie' Van: Rabo Standaard Naar: Vakantie"),
                # 7. Rabo BeleggersRekening
                (35, 525, "23-11"),
                (70, 525, "bg"),
                (210, 525, "Rabo BeleggersRekening"),
                (458, 525, "200,00"),
                (
                    210,
                    513,
                    "Uitgevoerde slimme overboeking: 'Beleggen' Van: Rabo Standaard Naar: Rabo BeleggersRekening",
                ),
                # 8. ANWB Energie B.V. -> Energie & Water (not Vervoer!)
                (35, 490, "27-11"),
                (70, 490, "ei"),
                (210, 490, "ANWB Energie B.V."),
                (458, 490, "56,48"),
            ]
        ]
    )

    resp = client.post(
        "/api/transactions/import/pdf/preview",
        files={"file": ("rabo.pdf", pdf_bytes, "application/pdf")},
    )
    assert resp.status_code == 200, resp.text
    cands = resp.json()["candidates"]
    assert len(cands) == 8

    assert cands[0]["category_id"] == "cat_boodschappen"  # Flink BV
    assert cands[1]["category_id"] == "cat_vrije_tijd"  # Cafe BaCo BV
    assert cands[2]["category_id"] == "cat_vrije_tijd"  # FEBO Arena
    assert cands[3]["category_id"] == "cat_vrije_tijd"  # Stadion Amsterdam B.V.
    assert cands[4]["category_id"] == "cat_boodschappen"  # Birlik Supermarkt
    assert cands[5]["category_id"] == "cat_vrije_tijd"  # Vakantie (not cat_bankkosten!)
    assert cands[6]["category_id"] == "cat_sparen"  # Rabo BeleggersRekening
    assert cands[7]["category_id"] == "cat_energie"  # ANWB Energie B.V.
