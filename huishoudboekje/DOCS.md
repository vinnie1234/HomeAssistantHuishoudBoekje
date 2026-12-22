# Huishoudboekje — Handleiding

## Eerste gebruik

1. Open **Huishoudboekje** in de Home Assistant zijbalk.
2. Ga naar **Instellingen** en maak je rekeningen aan (bijv. *Gezamenlijke Betaalrekening*, *Privérekening*, *Spaarrekening*).
3. Koppel aan elke rekening één of meerdere Home Assistant personen (`person.*`).
4. Voeg onder **Terugkerend** vaste inkomsten (zoals salaris op de 25e) en vaste lasten (hypotheek/huur, verzekeringen, abonnementen) toe.
5. Wil je kosten automatisch via een Home Assistant entity laten lopen? Kies bij **Bron van bedrag** voor **Via Home Assistant Entity** (of gebruik het tabblad **Entities**).

## Configuratie-opties

| Optie | Standaard | Uitleg |
| --- | --- | --- |
| `publish_ha_sensors` | `true` | Maakt automatisch `sensor.huishoudboekje_*` en `binary_sensor.huishoudboekje_budget_overschreden` aan in Home Assistant. |
| `sync_interval_seconds` | `60` | Interval in seconden waarop Home Assistant entities worden uitgelezen. |
| `currency` | `EUR` | Valutacode voor weergave en sensoren. |
| `default_month_start_day` | `1` | Startdag van de budgetmaand (`1` = kalendermaand, bijv. `25` = van salaris tot salaris). |
