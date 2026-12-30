"""Smart bank import matching: account detection, transfer linking, duplicate detection,
recurring rule reconciliation, and Dutch merchant auto-categorization."""

from __future__ import annotations

import re
import sqlite3
from collections import Counter, defaultdict
from datetime import date, timedelta
from difflib import SequenceMatcher
from typing import Any

from .ledger import effective_rule_amount, fetch_accounts_with_persons
from .recurrence import occurrences_in_range

STOP_WORDS = {
    "bv",
    "b.v",
    "nv",
    "n.v",
    "nl",
    "sepa",
    "incasso",
    "ideal",
    "betaalautomaat",
    "overboeking",
    "betaling",
    "van",
    "naar",
    "via",
    "inz",
    "eur",
    "the",
    "nederland",
    "amsterdam",
    "rotterdam",
    "utrecht",
    "eindhoven",
}

# Canonical category ID -> (fallback category name keywords, merchant/description keywords)
CATEGORY_KEYWORD_RULES: list[tuple[str, tuple[str, ...], tuple[str, ...]]] = [
    (
        "cat_boodschappen",
        ("boodschappen", "supermarkt", "eten", "groceries"),
        (
            "albert heijn",
            "ah to go",
            "ah ",
            "jumbo",
            "lidl",
            "aldi",
            "plus ",
            "dirk",
            "vomar",
            "hoogvliet",
            "dekamarkt",
            "picnic",
            "crisp",
            "ekoplaza",
            "spar ",
            "coop ",
            "bakker",
            "slager",
            "gall & gall",
            "gall&gall",
            "poiesz",
            "boni ",
            "nettorama",
            "flink",
            "gorillas",
            "getir",
            "ochama",
            "marqt",
            "odin",
            "supermarkt",
            "toko",
            "avondwinkel",
            "groenteboer",
            "visboer",
            "kaasboer",
        ),
    ),
    (
        "cat_vervoer",
        ("vervoer", "brandstof", "auto", "transport"),
        (
            "shell",
            "esso",
            "bp ",
            "totalenergies",
            "total ",
            "tinq",
            "tango",
            "texaco",
            "q8 ",
            "fastned",
            "tesla supercharger",
            "allego",
            "vattenfall incharge",
            "ns ",
            "ns-",
            "ov-chipkaart",
            "ovpay",
            "translink",
            "connexxion",
            "arriva",
            "gvb",
            "ret ",
            "htm ",
            "parkeer",
            "q-park",
            "parkmobile",
            "easypark",
            "yellowbrick",
            "anwb",
            "rdw",
            "cjib",
            "uber trip",
        ),
    ),
    (
        "cat_energie",
        ("energie", "water", "gas", "stroom", "utilities"),
        (
            "vattenfall",
            "eneco",
            "essent",
            "greenchoice",
            "vandebron",
            "budget energie",
            "frank energie",
            "tibber",
            "nextenergy",
            "pure energie",
            "oxxio",
            "energiedirect",
            "anwb energie",
            "zonneplan",
            "engie",
            "vrijopnaam",
            "energie",
            "vitens",
            "evides",
            "waternet",
            "dunea",
            "pwn ",
            "brabant water",
            "wml",
            "oasen",
        ),
    ),
    (
        "cat_wonen",
        ("wonen", "hypotheek", "huur", "woning"),
        (
            "hypotheek",
            "huur",
            "vesteda",
            "woonbedrijf",
            "ymere",
            "rochdale",
            "stadgenoot",
            "eigen haard",
            "woonstad",
            "vve",
            "gemeente",
            "waterschap",
            "belastingdienst woning",
            "florius",
            "obvion",
            "rabohypotheek",
            "aegon hypotheek",
        ),
    ),
    (
        "cat_verzekeringen",
        ("verzekering", "insurance"),
        (
            "zilveren kruis",
            "cz ",
            "vgz",
            "menzis",
            "unive",
            "univé",
            "centraal beheer",
            "nationale-nederlanden",
            "nationale nederlanden",
            "aegon",
            "asr ",
            "a.s.r.",
            "ohra",
            "fbto",
            "inshared",
            "interpolis",
            "ditzo",
            "allianz",
            "anwb verzeker",
            "verzekering",
            "zorgverzekering",
            "autoverzekering",
            "inboedel",
        ),
    ),
    (
        "cat_abonnementen",
        ("abonnement", "internet", "telecom", "telefoon", "media"),
        (
            "kpn",
            "ziggo",
            "odido",
            "t-mobile",
            "vodafone",
            "simyo",
            "ben ",
            "youfone",
            "hollandsnieuwe",
            "lebara",
            "netflix",
            "spotify",
            "disney+",
            "disney plus",
            "videoland",
            "viaplay",
            "hbo max",
            "apple.com/bill",
            "itunes",
            "google play",
            "google one",
            "google cloud",
            "google workspace",
            "google storage",
            "youtube",
            "microsoft",
            "adobe",
            "amazon prime",
            "basic-fit",
            "sportcity",
        ),
    ),
    (
        "cat_kansspelen",
        ("kansspel", "loterij", "gokken", "casino"),
        (
            "vriendenloterij",
            "vrienden loterij",
            "postcodeloterij",
            "postcode loterij",
            "staatsloterij",
            "nederlandse loterij",
            "bankgiroloterij",
            "bankgiro loterij",
            "zorgloterij",
            "loterij",
            "lotto",
            "eurojackpot",
            "toto ",
            "holland casino",
            "krasloten",
            "unibet",
            "betcity",
            "kansino",
            "circus",
            "jacks",
            "bet365",
        ),
    ),
    (
        "cat_rente",
        ("rente", "bankkosten", "financieel"),
        (
            "debetrente",
            "creditrente",
            "debet rente",
            "rente ",
        ),
    ),
    (
        "cat_bankkosten",
        ("bankkosten", "bank", "financieel"),
        (
            "rabo standaard",
            "rabo basispakket",
            "rabo totaalpakket",
            "rabo directpakket",
            "rabo jongerenpakket",
            "rabo studentenpakket",
            "rabo oranjepakket",
            "rabo plus",
            "vervangen betaalpas",
            "betaalpas",
            "bankkosten",
            "rabobank kosten",
            "incassokosten",
            "administratiekosten",
        ),
    ),
    (
        "cat_zorg",
        ("zorg", "gezondheid", "apotheek", "medisch"),
        (
            "apotheek",
            "benu",
            "service apotheek",
            "tandarts",
            "huisarts",
            "ziekenhuis",
            "fysio",
            "infomedics",
            "famed",
            "kruidvat",
            "etos",
            "da drogist",
            "trekpleister",
            "holland & barrett",
            "specsavers",
            "pearle",
            "hans anders",
        ),
    ),
    (
        "cat_vrije_tijd",
        ("uit eten", "vrije tijd", "horeca", "restaurant", "reizen"),
        (
            "thuisbezorgd",
            "uber eats",
            "ubereats",
            "deliveroo",
            "restaurant",
            "eetcafe",
            "eetcafé",
            "bistro",
            "brasserie",
            "mcdonald",
            "burger king",
            "kfc",
            "domino",
            "new york pizza",
            "starbucks",
            "bagels",
            "anne&max",
            "pathe",
            "pathé",
            "vue ",
            "kinepolis",
            "efteling",
            "booking.com",
            "airbnb",
            "center parcs",
            "landal",
            "cafe ",
            "café ",
            "bar ",
            "bioscoop",
            "ticketmaster",
            "febo",
            "snackbar",
            "cafetaria",
            "friet",
            "pizzeria",
            "sushi",
            "shawarma",
            "shoarma",
            "doner",
            "kebab",
            "subway",
            "five guys",
            "dunkin",
            "la place",
            "smullers",
            "stadion",
            "arena",
            "ziggo dome",
            "afas live",
            "paradiso",
            "melkweg",
            "tivoli",
            "ajax",
            "feyenoord",
            "psv ",
            "knvb",
            "museum",
            "dierentuin",
            "artis",
            "blijdorp",
            "walibi",
            "concert",
            "festival",
        ),
    ),
    (
        "cat_vakantie",
        ("vakantie", "reizen", "vrije tijd"),
        (
            "vakantie",
            "corendon",
            "tui ",
            "transavia",
            "klm ",
            "easyjet",
            "ryanair",
            "schiphol",
            "eurostar",
        ),
    ),
    (
        "cat_winkelen",
        ("kleding", "winkelen", "shopping", "huis & tuin"),
        (
            "bol.com",
            "coolblue",
            "mediamarkt",
            "amazon",
            "hema",
            "action",
            "ikea",
            "zalando",
            "h&m",
            "zara",
            "wehkamp",
            "decathlon",
            "gamma",
            "praxis",
            "karwei",
            "hornbach",
            "blokker",
            "primark",
            "intratuin",
            "xenos",
            "zeeman",
            "wibra",
            "c&a",
            "sissy-boy",
            "bijenkorf",
            "rituals",
            "douglas",
        ),
    ),
    (
        "cat_sparen",
        ("sparen", "beleggen"),
        (
            "degiro",
            "meesman",
            "brand new day",
            "peaks",
            "bux",
            "beleggen",
            "beleggersrekening",
            "rabo beleggersrekening",
            "rabo spaarrekening",
            "rabo doelsparen",
            "spaarrekening",
            "spaarpot",
            "slimme overboeking",
            "semmie",
            "raisin",
            "bitvavo",
            "etoro",
            "trading 212",
        ),
    ),
]

INCOME_KEYWORD_RULES: list[tuple[str, tuple[str, ...], tuple[str, ...]]] = [
    (
        "cat_salaris",
        ("salaris", "loon", "inkomen"),
        ("salaris", "loon", "maandsalaris", "vakantiegeld", "payroll", "salarisbetaling"),
    ),
    (
        "cat_toeslagen",
        ("toeslag", "teruggave", "belasting"),
        ("belastingdienst", "zorgtoeslag", "huurtoeslag", "kinderopvangtoeslag", "kinderbijslag", "svb", "uwv"),
    ),
    (
        "cat_bijverdienste",
        ("freelance", "verkoop", "bijverdienste"),
        ("tikkie", "betaalverzoek", "marktplaats", "vinted", "factuur"),
    ),
    (
        "cat_overig_in",
        ("rente", "sparen", "overige inkomsten"),
        ("creditrente", "spaarrente", "rente "),
    ),
]

FALLBACK_CANONICAL_CATS: dict[str, str] = {
    "cat_kansspelen": "cat_vrije_tijd",
    "cat_vakantie": "cat_vrije_tijd",
    "cat_rente": "cat_overig_uit",
    "cat_bankkosten": "cat_overig_uit",
}


MERCHANT_ALIASES: dict[str, str] = {
    "appie": "albert heijn",
    "ah": "albert heijn",
    "mac": "mcdonald",
    "maccie": "mcdonald",
    "bol": "bol com",
    "nn": "nationale nederlanden",
    "ns": "nederlandse spoorwegen",
}


def _normalize_text(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9\s]", " ", (text or "").lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def _expand_aliases(text: str) -> str:
    tokens = _normalize_text(text).split()
    expanded: list[str] = []
    for t in tokens:
        rep = MERCHANT_ALIASES.get(t)
        if rep:
            expanded.extend(rep.split())
        else:
            expanded.append(t)
    return " ".join(expanded)


def _significant_tokens(text: str) -> set[str]:
    tokens = _expand_aliases(text).split()
    return {t for t in tokens if len(t) >= 2 and not t.isdigit() and t not in STOP_WORDS}


def _merchant_key(text: str) -> str:
    tokens = [t for t in _expand_aliases(text).split() if not t.isdigit() and t not in STOP_WORDS]
    return " ".join(tokens[:3])


def _name_similarity(a: str, b: str, a_raw: str = "", b_notes: str | None = None) -> float:
    na = _expand_aliases(a)
    nb = _expand_aliases(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    if (len(na) >= 4 and na in nb) or (len(nb) >= 4 and nb in na):
        return 0.85

    ta = _significant_tokens(a)
    tb = _significant_tokens(b)
    if ta and tb:
        overlap = len(ta & tb) / min(len(ta), len(tb))
        if overlap >= 0.5:
            return max(overlap, 0.7)

    # Also check raw description / notes in case merchant name was abbreviated differently
    if a_raw and nb and len(nb) >= 4 and nb in _expand_aliases(a_raw):
        return 0.75
    if b_notes and na and len(na) >= 4 and na in _expand_aliases(b_notes):
        return 0.75

    return round(SequenceMatcher(None, na, nb).ratio(), 3)


def _keyword_matches(raw_kw: str, haystack: str) -> bool:
    nkw = _normalize_text(raw_kw)
    if not nkw:
        return False
    if raw_kw.endswith((" ", "-", "*")) or len(nkw) <= 4:
        return f" {nkw} " in haystack
    return nkw in haystack


def _clean_description_for_category(raw_description: str) -> str:
    """Remove payment-terminal noise (Google Pay Token, Pas, Terminal, Van:) before keyword matching."""
    cleaned = re.sub(r"google\s+pay\s+token\s*:?\s*\S*", " ", raw_description or "", flags=re.IGNORECASE)
    cleaned = re.sub(r"\b(?:pas|terminal|appr\s*cd|verwerkingsdatum)\s*:?\s*\S*", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\bvan\s*:\s*[^\n]+?(?=\s+naar\s*:|$)", " ", cleaned, flags=re.IGNORECASE)
    return _normalize_text(cleaned)


def _match_category_id(
    name: str,
    raw_description: str,
    kind: str,
    categories: list[dict[str, Any]],
    history_map: dict[str, str],
) -> tuple[str | None, str | None]:
    if kind == "transfer":
        return None, None

    valid_cats = {c["id"]: c for c in categories if c["kind"] in ("both", kind)}

    # 1. Historical merchant lookup from user's own previous transactions & recurring rules
    mkey = _merchant_key(name)
    if mkey and mkey in history_map and history_map[mkey] in valid_cats:
        cid = history_map[mkey]
        return cid, f"Herkend via eerdere boeking ({valid_cats[cid]['name']})"

    norm_name = _expand_aliases(name)
    for hist_key, cid in history_map.items():
        if len(hist_key) >= 4 and hist_key in norm_name and cid in valid_cats:
            return cid, f"Herkend via eerdere boeking ({valid_cats[cid]['name']})"

    # 2. Built-in Dutch merchant/keyword classifier (check clean name first, then stripped description)
    # Pick the most specific (longest) matching keyword so e.g. 'anwb energie' beats 'anwb',
    # and 'vattenfall incharge' beats 'vattenfall'.
    name_haystack = f" {_normalize_text(name)} "
    desc_haystack = f" {_clean_description_for_category(raw_description)} "
    rules = INCOME_KEYWORD_RULES if kind == "income" else CATEGORY_KEYWORD_RULES

    for haystack in (name_haystack, f"{name_haystack} {desc_haystack}"):
        best_match: tuple[int, dict[str, Any], str] | None = None
        for canonical_id, cat_name_hints, keywords in rules:
            matching_kws = [kw for kw in keywords if _keyword_matches(kw, haystack)]
            if not matching_kws:
                continue
            longest_kw = max(matching_kws, key=lambda k: len(_normalize_text(k)))

            # Find matching category in DB: canonical ID first, then name hints, then fallback
            target_cat = valid_cats.get(canonical_id)
            if not target_cat:
                for hint in cat_name_hints:
                    for c in valid_cats.values():
                        if hint in c["name"].lower():
                            target_cat = c
                            break
                    if target_cat:
                        break
            if not target_cat and canonical_id in FALLBACK_CANONICAL_CATS:
                target_cat = valid_cats.get(FALLBACK_CANONICAL_CATS[canonical_id])
            if target_cat:
                score = len(_normalize_text(longest_kw))
                if best_match is None or score > best_match[0]:
                    best_match = (score, target_cat, longest_kw)

        if best_match is not None:
            _, target_cat, matched_kw = best_match
            return target_cat["id"], f"Automatisch herkend op '{matched_kw.strip()}' ({target_cat['name']})"

    # 3. Direct match against user's own category names (e.g. custom category 'Kansspelen', 'Sport', 'Rente')
    combined_haystack = f"{name_haystack} {desc_haystack}"
    for c in valid_cats.values():
        if c["id"] in ("cat_overig_uit", "cat_overig_in"):
            continue
        cat_tokens = [t for t in _normalize_text(c["name"]).split() if len(t) >= 4 and t not in STOP_WORDS]
        for ct in cat_tokens:
            if f" {ct} " in combined_haystack or ct in combined_haystack:
                return c["id"], f"Herkend op categorienaam '{c['name']}'"

    return None, None


def _build_history_category_map(conn: sqlite3.Connection) -> dict[str, str]:
    counts: dict[str, Counter[str]] = defaultdict(Counter)
    for row in conn.execute("SELECT name, category_id FROM transactions WHERE category_id IS NOT NULL").fetchall():
        key = _merchant_key(row["name"])
        if key:
            counts[key][row["category_id"]] += 1
    for row in conn.execute("SELECT name, category_id FROM recurring_rules WHERE category_id IS NOT NULL").fetchall():
        key = _merchant_key(row["name"])
        if key:
            counts[key][row["category_id"]] += 2
    return {k: counter.most_common(1)[0][0] for k, counter in counts.items()}


def detect_account_for_pdf(
    accounts: list[dict[str, Any]],
    metadata: dict[str, Any],
) -> tuple[str | None, str | None]:
    active = [a for a in accounts if not a.get("is_archived")]
    pdf_last4 = (metadata.get("iban_last4") or "").strip()
    if pdf_last4:
        matches = [
            a
            for a in active
            if (a.get("iban_last4") or "").strip()
            and (
                (a.get("iban_last4") or "").strip()[-4:] == pdf_last4
                or pdf_last4 == (a.get("iban_last4") or "").strip()
            )
        ]
        if len(matches) == 1:
            return matches[0]["id"], f"Automatisch gekoppeld via IBAN (****{pdf_last4})"
        if len(matches) > 1:
            return matches[0]["id"], f"Meerdere rekeningen met ****{pdf_last4}; controleer gekozen rekening"
        if active:
            return (
                active[0]["id"],
                f"Geen rekening met ****{pdf_last4} gevonden; '{active[0]['name']}' gekozen — controleer rekening",
            )
        return None, f"Geen rekening gevonden met IBAN eindigend op {pdf_last4} — maak eerst een rekening aan"

    if len(active) == 1:
        return active[0]["id"], f"Enige actieve rekening gekozen ({active[0]['name']})"
    if active:
        return active[0]["id"], f"IBAN niet in PDF gevonden; '{active[0]['name']}' gekozen — controleer rekening"
    return None, "Geen actieve rekening gevonden"


def match_imported_transactions(
    conn: sqlite3.Connection,
    raw_items: list[dict[str, Any]],
    *,
    account_id: str | None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Enrich parsed bank transactions with transfer detection, duplicate checks,
    recurring rule matching, category prediction, and explicit ambiguity flags."""
    metadata = metadata or {}
    accounts = fetch_accounts_with_persons(conn)
    active_accounts = [a for a in accounts if not a.get("is_archived")]
    accounts_map = {a["id"]: a for a in accounts}

    detected_account_id, account_match_reason = detect_account_for_pdf(accounts, metadata)
    target_account_id = account_id if account_id in accounts_map else detected_account_id

    categories = [
        dict(r) for r in conn.execute("SELECT * FROM categories ORDER BY sort_order ASC, name ASC").fetchall()
    ]
    history_map = _build_history_category_map(conn)

    # Index other accounts by iban_last4 and normalized name for transfer detection
    other_by_last4: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for acc in active_accounts:
        if acc["id"] == target_account_id:
            continue
        last4 = re.sub(r"\D", "", (acc.get("iban_last4") or ""))[-4:]
        if last4:
            other_by_last4[last4].append(acc)

    # Date window for existing transactions & recurring occurrences
    parsed_dates = []
    for item in raw_items:
        try:
            parsed_dates.append(date.fromisoformat(item["date"]))
        except (KeyError, ValueError):
            continue
    min_d = (min(parsed_dates) - timedelta(days=5)) if parsed_dates else date.today() - timedelta(days=35)
    max_d = (max(parsed_dates) + timedelta(days=5)) if parsed_dates else date.today() + timedelta(days=5)

    existing_txs = [
        dict(r)
        for r in conn.execute(
            """
            SELECT t.*, a.name AS account_name
            FROM transactions t
            LEFT JOIN accounts a ON a.id = t.account_id
            WHERE t.date >= ? AND t.date <= ?
            ORDER BY t.date DESC
            """,
            (min_d.isoformat(), max_d.isoformat()),
        ).fetchall()
    ]
    overridden_occ_keys = {
        (r["recurring_rule_id"], r["occurrence_date"])
        for r in existing_txs
        if r.get("recurring_rule_id") and r.get("occurrence_date")
    }

    all_rules = [dict(r) for r in conn.execute("SELECT * FROM recurring_rules WHERE is_active = 1").fetchall()]
    proj_rules = [
        r
        for r in all_rules
        if not (
            r.get("source_type") == "entity"
            and r.get("entity_mode") in ("monthly_running", "delta_on_change", "value_on_change")
        )
    ]

    # Precompute rule occurrences inside the window
    rule_occurrences: list[tuple[dict[str, Any], date, float]] = []
    for rule in proj_rules:
        eff_amt = effective_rule_amount(rule)
        for occ in occurrences_in_range(rule, min_d, max_d):
            if (rule["id"], occ.isoformat()) in overridden_occ_keys:
                continue
            rule_occurrences.append((rule, occ, eff_amt))

    consumed_tx_ids: set[str] = set()
    consumed_occ_keys: set[tuple[str, str]] = set()
    candidates: list[dict[str, Any]] = []

    for idx, item in enumerate(raw_items):
        row_date_str = item["date"]
        row_date = date.fromisoformat(row_date_str)
        row_amount = round(float(item["amount"]), 2)
        row_kind = item.get("kind") or "expense"
        row_name = (item.get("name") or "Rabobank boeking").strip()
        raw_desc = item.get("raw_description") or row_name
        cp_iban = item.get("counterparty_iban")
        tx_code = item.get("transaction_code")
        notes = item.get("notes")
        parse_warnings = list(item.get("parse_warnings") or [])

        review_reasons: list[str] = list(parse_warnings)
        row_acc_id = target_account_id
        to_acc_id: str | None = None

        # 1. Transfer detection to/from another own account
        if target_account_id:
            matched_other: dict[str, Any] | None = None
            if cp_iban:
                cp_last4 = re.sub(r"\D", "", cp_iban)[-4:]
                matches = other_by_last4.get(cp_last4, [])
                if len(matches) == 1:
                    matched_other = matches[0]
                elif len(matches) > 1:
                    review_reasons.append(
                        f"Tegenrekening ****{cp_last4} komt overeen met meerdere eigen rekeningen; kies doelrekening"
                    )

            if not matched_other and (
                tx_code == "tb"
                or any(k in raw_desc.lower() for k in ("eigen rekening", "naar spaarrekening", "van spaarrekening"))
            ):
                # Try matching another account by name
                low_all = f"{row_name} {raw_desc}".lower()
                name_matches = [
                    a for a in active_accounts if a["id"] != target_account_id and a["name"].lower() in low_all
                ]
                if len(name_matches) == 1:
                    matched_other = name_matches[0]
                elif len(other_by_last4) == 0 and any(
                    a["account_type"] == "savings" for a in active_accounts if a["id"] != target_account_id
                ):
                    savings = [
                        a for a in active_accounts if a["id"] != target_account_id and a["account_type"] == "savings"
                    ]
                    if len(savings) == 1:
                        matched_other = savings[0]
                    else:
                        review_reasons.append("Lijkt op eigen overboeking — controleer of doelrekening klopt")
                else:
                    review_reasons.append("Lijkt op eigen overboeking — controleer type en doelrekening")

            if matched_other:
                if row_kind == "income":
                    row_acc_id = matched_other["id"]
                    to_acc_id = target_account_id
                else:
                    row_acc_id = target_account_id
                    to_acc_id = matched_other["id"]
                row_kind = "transfer"

        # 2. Duplicate check against existing stored transactions
        exact_dup: dict[str, Any] | None = None
        possible_dups: list[dict[str, Any]] = []

        if target_account_id:
            for tx in existing_txs:
                if tx["id"] in consumed_tx_ids:
                    continue
                if abs(float(tx["amount"]) - row_amount) > 0.01:
                    continue
                tx_date = date.fromisoformat(tx["date"])
                day_diff = abs((tx_date - row_date).days)
                if day_diff > 4:
                    continue

                # Account compatibility (including reverse/transfer representations)
                same_acc = tx["account_id"] == row_acc_id or (
                    tx["kind"] == "transfer"
                    and row_kind == "transfer"
                    and {tx["account_id"], tx.get("to_account_id")} == {row_acc_id, to_acc_id}
                )
                # Also catch an inbound PDF transfer if outbound side was already booked on the PDF account
                if not same_acc and row_kind == "transfer" and tx["account_id"] == target_account_id:
                    same_acc = True
                if not same_acc and row_kind == "transfer" and tx.get("to_account_id") == target_account_id:
                    same_acc = True
                if not same_acc:
                    # Cross-account exact name+amount+date match -> warn as possible duplicate
                    sim_cross = _name_similarity(row_name, tx["name"], raw_desc, tx.get("notes"))
                    if day_diff <= 1 and sim_cross >= 0.45 and tx["kind"] == row_kind:
                        possible_dups.append(
                            {
                                "id": tx["id"],
                                "date": tx["date"],
                                "name": tx["name"],
                                "amount": float(tx["amount"]),
                                "kind": tx["kind"],
                                "source": tx["source"],
                                "account_name": tx.get("account_name"),
                                "score": sim_cross,
                                "reason": (
                                    f"Al geboekt op rekening '{tx.get('account_name') or 'andere rekening'}' "
                                    f"op {tx['date']} (€ {row_amount:.2f})"
                                ),
                            }
                        )
                    continue

                kind_compatible = tx["kind"] == row_kind or (
                    row_kind == "transfer" and tx["kind"] in ("expense", "income")
                )
                if not kind_compatible:
                    continue

                sim = _name_similarity(row_name, tx["name"], raw_desc, tx.get("notes"))

                is_same_import = tx.get("source") in ("pdf_import", "csv_import") and day_diff == 0
                is_transfer_dup = row_kind == "transfer" and tx["kind"] == "transfer"
                if day_diff <= 1 and (sim >= 0.45 or is_same_import or is_transfer_dup):
                    exact_dup = tx
                    break
                else:
                    reason = (
                        f"Zelfde bedrag (€ {row_amount:.2f}) op {tx['date']}"
                        if day_diff == 0
                        else f"Zelfde bedrag (€ {row_amount:.2f}), {day_diff} dag(en) verschil ({tx['date']})"
                    )
                    possible_dups.append(
                        {
                            "id": tx["id"],
                            "date": tx["date"],
                            "name": tx["name"],
                            "amount": float(tx["amount"]),
                            "kind": tx["kind"],
                            "source": tx["source"],
                            "account_name": tx.get("account_name"),
                            "score": sim,
                            "reason": reason,
                        }
                    )

        # 3. Recurring rule match (if not already an exact duplicate)
        matched_rec: dict[str, Any] | None = None
        possible_recs: list[dict[str, Any]] = []

        if exact_dup is None and row_acc_id:
            best_rec_score = 0.0
            for rule, occ, eff_amt in rule_occurrences:
                occ_iso = occ.isoformat()
                if (rule["id"], occ_iso) in consumed_occ_keys:
                    continue
                if rule["account_id"] != row_acc_id:
                    continue
                if rule["kind"] != row_kind:
                    continue
                day_diff = abs((occ - row_date).days)
                if day_diff > 5:
                    continue

                sim = _name_similarity(row_name, rule["name"], raw_desc, rule.get("notes"))
                amt_diff = abs(eff_amt - row_amount)
                amt_rel = amt_diff / max(eff_amt, 1.0)

                if sim >= 0.45 and (amt_diff <= 2.0 or amt_rel <= 0.05):
                    score = sim + (1.0 - min(amt_rel, 1.0)) - (day_diff * 0.02)
                    if score > best_rec_score:
                        best_rec_score = score
                        matched_rec = {
                            "recurring_rule_id": rule["id"],
                            "rule_name": rule["name"],
                            "occurrence_date": occ_iso,
                            "expected_amount": eff_amt,
                            "kind": rule["kind"],
                            "category_id": rule.get("category_id"),
                            "person_id": rule.get("person_id"),
                        }
                elif (amt_diff <= 0.01 and day_diff <= 4) or (sim >= 0.45 and amt_rel <= 0.35):
                    possible_recs.append(
                        {
                            "recurring_rule_id": rule["id"],
                            "rule_name": rule["name"],
                            "occurrence_date": occ_iso,
                            "expected_amount": eff_amt,
                            "kind": rule["kind"],
                            "category_id": rule.get("category_id"),
                            "person_id": rule.get("person_id"),
                            "reason": (
                                f"Verwacht € {eff_amt:.2f} op {occ_iso}"
                                if amt_diff > 0.01
                                else f"Zelfde bedrag (€ {eff_amt:.2f}) als terugkerende post '{rule['name']}'"
                            ),
                        }
                    )

        # 4. Decide status, default action, category, and review flags
        category_id: str | None = None
        category_reason: str | None = None
        person_id: str | None = None
        action = "import"
        match_status = "new"
        confidence = "high"
        needs_review = False
        matched_tx_info: dict[str, Any] | None = None
        matched_rec_info: dict[str, Any] | None = None

        if exact_dup is not None:
            consumed_tx_ids.add(exact_dup["id"])
            action = "skip"
            match_status = "duplicate"
            confidence = "high"
            needs_review = False
            category_id = exact_dup.get("category_id")
            person_id = exact_dup.get("person_id")
            matched_tx_info = {
                "id": exact_dup["id"],
                "date": exact_dup["date"],
                "name": exact_dup["name"],
                "amount": float(exact_dup["amount"]),
                "kind": exact_dup["kind"],
                "source": exact_dup["source"],
                "account_name": exact_dup.get("account_name"),
            }
        elif matched_rec is not None:
            consumed_occ_keys.add((matched_rec["recurring_rule_id"], matched_rec["occurrence_date"]))
            action = "match_recurring"
            match_status = "recurring_match"
            confidence = "high"
            category_id = matched_rec.get("category_id")
            person_id = matched_rec.get("person_id")
            if category_id:
                category_reason = f"Overgenomen van '{matched_rec['rule_name']}'"
            matched_rec_info = {
                "recurring_rule_id": matched_rec["recurring_rule_id"],
                "rule_name": matched_rec["rule_name"],
                "occurrence_date": matched_rec["occurrence_date"],
                "expected_amount": matched_rec["expected_amount"],
                "kind": matched_rec["kind"],
            }
            if parse_warnings:
                needs_review = True
                confidence = "medium"
        else:
            category_id, category_reason = _match_category_id(row_name, raw_desc, row_kind, categories, history_map)

            if possible_dups:
                match_status = "possible_duplicate"
                needs_review = True
                confidence = "low"
                # Same-day exact amount is very likely a duplicate -> safer to default to skip while flagging clearly
                same_day_dup = any(d["date"] == row_date_str for d in possible_dups)
                action = "skip" if same_day_dup else "import"
                top_dup = possible_dups[0]
                review_reasons.append(
                    f"Mogelijk al geboekt als '{top_dup['name']}' ({top_dup['reason']}) — controleer of koppel"
                )
            elif possible_recs:
                match_status = "ambiguous_recurring"
                needs_review = True
                confidence = "medium"
                action = "import"
                top_rec = possible_recs[0]
                review_reasons.append(
                    f"Lijkt op terugkerende post '{top_rec['rule_name']}' ({top_rec['reason']}) — zelf koppelen?"
                )
            elif row_kind != "transfer" and category_id is None:
                match_status = "unclear"
                needs_review = True
                confidence = "medium"
                review_reasons.append("Geen categorie automatisch herkend — kies zelf een categorie")
            elif parse_warnings:
                match_status = "unclear"
                needs_review = True
                confidence = "low"

        if review_reasons and not needs_review and match_status != "duplicate":
            needs_review = True
            confidence = "medium"

        candidates.append(
            {
                "row_index": idx,
                "date": row_date_str,
                "name": row_name,
                "raw_description": raw_desc,
                "kind": row_kind,
                "amount": row_amount,
                "account_id": row_acc_id,
                "to_account_id": to_acc_id,
                "category_id": category_id,
                "category_reason": category_reason,
                "person_id": person_id,
                "notes": notes,
                "counterparty_iban": cp_iban,
                "transaction_code": tx_code,
                "balance_after": item.get("balance_after"),
                "parse_warnings": parse_warnings,
                "action": action,
                "match_status": match_status,
                "confidence": confidence,
                "needs_review": needs_review,
                "review_reasons": review_reasons,
                "matched_transaction": matched_tx_info,
                "possible_duplicates": possible_dups[:3],
                "matched_recurring": matched_rec_info,
                "possible_recurring": possible_recs[:3],
            }
        )

    summary = {
        "total": len(candidates),
        "new_count": sum(1 for c in candidates if c["match_status"] == "new"),
        "duplicate_count": sum(1 for c in candidates if c["match_status"] == "duplicate"),
        "recurring_match_count": sum(1 for c in candidates if c["match_status"] == "recurring_match"),
        "needs_review_count": sum(1 for c in candidates if c["needs_review"]),
        "transfer_count": sum(1 for c in candidates if c["kind"] == "transfer"),
    }

    available_rules = [
        {
            "id": r["id"],
            "name": r["name"],
            "kind": r["kind"],
            "account_id": r["account_id"],
            "category_id": r.get("category_id"),
            "person_id": r.get("person_id"),
            "effective_amount": effective_rule_amount(r),
        }
        for r in proj_rules
    ]
    nearby_txs = [
        {
            "id": t["id"],
            "date": t["date"],
            "name": t["name"],
            "amount": float(t["amount"]),
            "kind": t["kind"],
            "account_id": t["account_id"],
            "account_name": t.get("account_name"),
            "source": t["source"],
        }
        for t in existing_txs
        if not target_account_id or t["account_id"] == target_account_id or t.get("to_account_id") == target_account_id
    ]

    return {
        "detected_account_id": target_account_id,
        "account_match_reason": account_match_reason,
        "summary": summary,
        "candidates": candidates,
        "available_recurring_rules": available_rules,
        "nearby_transactions": nearby_txs[:50],
    }
