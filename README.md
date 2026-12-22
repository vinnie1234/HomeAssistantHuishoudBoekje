# Home Assistant Huishoudboekje (App)

Een compleet **Huishoudboekje als Home Assistant App** (voorheen Add-on) met Ingress-interface in de zijbalk, eigen SQLite-database, koppeling met Home Assistant personen & entities, en automatische terugkoppeling van sensoren naar Home Assistant.

## Functies

- **Maandoverzicht & Budgetten**: Direct inzicht in inkomsten, uitgaven, netto resultaat, spaarquote, vaste vs. variabele lasten en wat er deze maand nog vrij te besteden is.
- **Rekeningen & Personen**: Maak rekeningen aan (betaal, spaar, creditcard, contant) en koppel ze aan **1 of meerdere Home Assistant personen** (`person.*`) met instelbare verdeelsleutel (bijv. 50/50) en optionele live saldo-entity.
- **Terugkerende kosten & inkomsten**:
  - Frequentie per **dag**, **week** (gekozen weekdagen), **maand** (*altijd de X-e van de maand*, *laatste dag*, of *N-e weekdag*), of **jaar**.
  - Projectie van verwachte inkomsten en nog komende vaste lasten, met de mogelijkheid om per maand een boeking aan te passen of over te slaan.
- **Koppeling met Home Assistant Entities**:
  - Gebruik in plaats van een handmatig vast bedrag een Home Assistant `sensor.*` of `input_number.*` in 4 standen:
    1. *Op terugkeermoment uitlezen* (bijv. maandelijkse variabele energierekening op de 25e)
    2. *Lopende maandteller* (bijv. `sensor.albert_heijn_deze_maand`, incl. automatische maand-snapshots)
    3. *Automatisch boeken bij toename* (voor `total_increasing` sensoren zoals laadpaalkosten)
    4. *Automatisch boeken bij wijziging*
- **Sensoren terug in Home Assistant**:
  - `sensor.huishoudboekje_inkomsten_deze_maand`
  - `sensor.huishoudboekje_uitgaven_deze_maand`
  - `sensor.huishoudboekje_netto_deze_maand`
  - `sensor.huishoudboekje_vaste_lasten_deze_maand`
  - `sensor.huishoudboekje_vrij_te_besteden`
  - `sensor.huishoudboekje_spaarquote_deze_maand`
  - `binary_sensor.huishoudboekje_budget_overschreden`
  - Per rekening: `sensor.huishoudboekje_rekening_<naam>_uitgaven` & `..._netto`
- **CSV Import & Export**: Importeer bankafschriften (ING, Rabobank, ABN AMRO, algemeen) en exporteer maandoverzichten naar CSV of JSON-backup.
- **12-maanden Analyse**: Trendgrafieken en gemiddelde maandkosten per categorie.

## Installatie in Home Assistant

1. Ga in Home Assistant naar **Instellingen → Apps → App-winkel** (of **Add-ons → Add-on Store**).
2. Klik rechtsboven op het menu (**⋮**) → **Opslagplaatsen** (*Repositories*).
3. Voeg deze repository toe:
   ```
   https://github.com/vinnie1234/HomeAssistantHuishoudBoekje
   ```
4. Zoek **Huishoudboekje**, klik op **Installeren** en daarna op **Starten**.
5. Zet **Weergeven in zijbalk** (*Show in sidebar*) aan en klik op **Open web-UI** (via Ingress).

## Lokaal ontwikkelen / testen

### Backend
```bash
cd huishoudboekje/backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt pytest pytest-asyncio ruff
uvicorn app.main:app --reload --port 8099
```

### Frontend
```bash
cd huishoudboekje/frontend
npm install
npm run dev
```
