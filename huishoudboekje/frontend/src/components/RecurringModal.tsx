import { useState } from "react";
import { X } from "lucide-react";
import { api, formatMoney } from "../api";
import type {
  Account,
  Category,
  EntityMode,
  Frequency,
  HaEntity,
  MonthlyMode,
  Person,
  RecurringRule,
  SourceType,
  TransactionKind,
} from "../types";
import { EntitySelect } from "./EntitySelect";

const WEEKDAYS = [
  { idx: 0, label: "Ma" },
  { idx: 1, label: "Di" },
  { idx: 2, label: "Wo" },
  { idx: 3, label: "Do" },
  { idx: 4, label: "Vr" },
  { idx: 5, label: "Za" },
  { idx: 6, label: "Zo" },
];

const MONTHS = [
  "Januari",
  "Februari",
  "Maart",
  "April",
  "Mei",
  "Juni",
  "Juli",
  "Augustus",
  "September",
  "Oktober",
  "November",
  "December",
];

const ENTITY_MODES: { value: EntityMode; label: string; help: string }[] = [
  {
    value: "scheduled_value",
    label: "Op terugkeermoment uitlezen",
    help: "Leest het bedrag van de entity op elke gekozen dag/week/maand/jaar en boekt dit vast.",
  },
  {
    value: "monthly_running",
    label: "Lopende maandteller (bijv. energie / AH deze maand)",
    help: "Toont live de actuele maandwaarde uit de entity en bewaart per maand een snapshot.",
  },
  {
    value: "delta_on_change",
    label: "Automatisch boeken bij toename (total_increasing)",
    help: "Elke keer dat de sensor stijgt, wordt alleen het verschil als transactie geboekt.",
  },
  {
    value: "value_on_change",
    label: "Automatisch boeken bij wijziging",
    help: "Elke keer dat de sensor/input_number wijzigt, wordt de nieuwe waarde geboekt.",
  },
];

export function RecurringModal({
  rule,
  accounts,
  categories,
  persons,
  entities,
  defaultSourceType = "manual",
  onClose,
  onSaved,
  onRefreshEntities,
}: {
  rule: RecurringRule | null;
  accounts: Account[];
  categories: Category[];
  persons: Person[];
  entities: HaEntity[];
  defaultSourceType?: SourceType;
  onClose: () => void;
  onSaved: () => void;
  onRefreshEntities: () => void;
}) {
  const todayIso = new Date().toISOString().slice(0, 10);
  const [kind, setKind] = useState<TransactionKind>(rule?.kind ?? "expense");
  const [name, setName] = useState(rule?.name ?? "");
  const [accountId, setAccountId] = useState(rule?.account_id ?? accounts[0]?.id ?? "");
  const [toAccountId, setToAccountId] = useState(rule?.to_account_id ?? accounts[1]?.id ?? "");
  const [categoryId, setCategoryId] = useState(rule?.category_id ?? "");
  const [personId, setPersonId] = useState(rule?.person_id ?? "");
  const [sourceType, setSourceType] = useState<SourceType>(rule?.source_type ?? defaultSourceType);
  const [amount, setAmount] = useState(rule ? String(rule.amount) : "");
  const [entityId, setEntityId] = useState(rule?.entity_id ?? "");
  const [entityMode, setEntityMode] = useState<EntityMode>(rule?.entity_mode ?? "scheduled_value");
  const [entityMultiplier, setEntityMultiplier] = useState(String(rule?.entity_multiplier ?? 1));
  const [entityOffset, setEntityOffset] = useState(String(rule?.entity_offset ?? 0));

  const [frequency, setFrequency] = useState<Frequency>(rule?.frequency ?? "monthly");
  const [interval, setInterval] = useState(String(rule?.interval ?? 1));
  const [weekdays, setWeekdays] = useState<number[]>(rule?.weekdays.length ? rule.weekdays : [0]);
  const [monthlyMode, setMonthlyMode] = useState<MonthlyMode>(rule?.monthly_mode ?? "day_of_month");
  const [dayOfMonth, setDayOfMonth] = useState(String(rule?.day_of_month ?? 1));
  const [nthWeek, setNthWeek] = useState(String(rule?.nth_week ?? 1));
  const [nthWeekday, setNthWeekday] = useState(String(rule?.nth_weekday ?? 0));
  const [monthOfYear, setMonthOfYear] = useState(String(rule?.month_of_year ?? new Date().getMonth() + 1));
  const [startDate, setStartDate] = useState(rule?.start_date ?? todayIso);
  const [endDate, setEndDate] = useState(rule?.end_date ?? "");
  const [notes, setNotes] = useState(rule?.notes ?? "");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const filteredCategories = categories.filter((c) => c.kind === "both" || c.kind === kind);
  const selectedEntity = entities.find((e) => e.entity_id === entityId);
  const previewEntityValue =
    selectedEntity?.numeric_value !== null && selectedEntity?.numeric_value !== undefined
      ? Math.max(0, selectedEntity.numeric_value * (Number(entityMultiplier) || 1) + (Number(entityOffset) || 0))
      : null;

  const needsSchedule = sourceType === "manual" || entityMode === "scheduled_value";

  const toggleWeekday = (wd: number) => {
    setWeekdays((prev) =>
      prev.includes(wd) ? (prev.length > 1 ? prev.filter((x) => x !== wd) : prev) : [...prev, wd].sort()
    );
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!accountId) {
      setError("Maak eerst een rekening aan bij Instellingen.");
      return;
    }
    if (sourceType === "entity" && !entityId.trim()) {
      setError("Kies of vul een Home Assistant entity in.");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const payload = {
        name: name.trim(),
        kind,
        account_id: accountId,
        to_account_id: kind === "transfer" ? toAccountId || null : null,
        category_id: kind === "transfer" ? null : categoryId || null,
        person_id: personId || null,
        source_type: sourceType,
        amount: sourceType === "manual" ? Number(amount) || 0 : 0,
        entity_id: sourceType === "entity" ? entityId.trim() : null,
        entity_mode: entityMode,
        entity_multiplier: Number(entityMultiplier) || 1,
        entity_offset: Number(entityOffset) || 0,
        frequency,
        interval: Math.max(1, Number(interval) || 1),
        weekdays,
        monthly_mode: monthlyMode,
        day_of_month: Math.max(1, Math.min(31, Number(dayOfMonth) || 1)),
        nth_week: Number(nthWeek) || 1,
        nth_weekday: Number(nthWeekday) || 0,
        month_of_year: Math.max(1, Math.min(12, Number(monthOfYear) || 1)),
        start_date: startDate,
        end_date: endDate || null,
        is_active: rule?.is_active ?? true,
        notes: notes.trim() || null,
      };
      if (rule) {
        await api.updateRecurring(rule.id, payload);
      } else {
        await api.createRecurring(payload);
      }
      onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Opslaan mislukt");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 overflow-y-auto">
      <div className="w-full max-w-2xl rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-2xl p-6 my-8">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-lg font-semibold">
            {rule ? "Terugkerende post / entity bewerken" : "Nieuwe terugkerende post of entity-koppeling"}
          </h3>
          <button type="button" onClick={onClose} className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800">
            <X size={18} />
          </button>
        </div>

        <form onSubmit={submit} className="space-y-4">
          {error && <div className="p-3 rounded-lg bg-red-50 dark:bg-red-950/40 text-red-700 dark:text-red-300 text-sm">{error}</div>}

          <div className="grid grid-cols-3 gap-1 p-1 rounded-xl bg-slate-100 dark:bg-slate-800">
            {(
              [
                { id: "expense", label: "Uitgave" },
                { id: "income", label: "Inkomst" },
                { id: "transfer", label: "Overboeking" },
              ] as const
            ).map((opt) => (
              <button
                key={opt.id}
                type="button"
                onClick={() => setKind(opt.id)}
                className={`py-2 text-xs font-semibold rounded-lg transition ${
                  kind === opt.id
                    ? "bg-white dark:bg-slate-900 shadow text-sky-600 dark:text-sky-400"
                    : "text-slate-600 dark:text-slate-400"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="sm:col-span-2">
              <label className="block text-xs font-medium text-slate-500 mb-1">Naam</label>
              <input
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="bijv. Hypotheek, Salaris, Energiekosten via sensor"
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">
                {kind === "transfer" ? "Van rekening" : "Rekening"}
              </label>
              <select
                required
                value={accountId}
                onChange={(e) => setAccountId(e.target.value)}
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800"
              >
                {accounts.map((a) => (
                  <option key={a.id} value={a.id}>{a.name}</option>
                ))}
              </select>
            </div>

            {kind === "transfer" ? (
              <div>
                <label className="block text-xs font-medium text-slate-500 mb-1">Naar rekening</label>
                <select
                  required
                  value={toAccountId}
                  onChange={(e) => setToAccountId(e.target.value)}
                  className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800"
                >
                  <option value="">Kies doelrekening...</option>
                  {accounts
                    .filter((a) => a.id !== accountId)
                    .map((a) => (
                      <option key={a.id} value={a.id}>{a.name}</option>
                    ))}
                </select>
              </div>
            ) : (
              <div>
                <label className="block text-xs font-medium text-slate-500 mb-1">Categorie</label>
                <select
                  value={categoryId}
                  onChange={(e) => setCategoryId(e.target.value)}
                  className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800"
                >
                  <option value="">Geen categorie</option>
                  {filteredCategories.map((c) => (
                    <option key={c.id} value={c.id}>{c.name}</option>
                  ))}
                </select>
              </div>
            )}
          </div>

          {/* Bron: Handmatig vs HA Entity */}
          <div className="p-4 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-800/40 space-y-3">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">Bron van bedrag</span>
              <div className="inline-flex rounded-lg bg-slate-200/70 dark:bg-slate-800 p-0.5">
                <button
                  type="button"
                  onClick={() => setSourceType("manual")}
                  className={`px-3 py-1 text-xs font-semibold rounded-md ${
                    sourceType === "manual" ? "bg-white dark:bg-slate-900 shadow text-sky-600 dark:text-sky-400" : "text-slate-600 dark:text-slate-400"
                  }`}
                >
                  Vast bedrag
                </button>
                <button
                  type="button"
                  onClick={() => setSourceType("entity")}
                  className={`px-3 py-1 text-xs font-semibold rounded-md ${
                    sourceType === "entity" ? "bg-white dark:bg-slate-900 shadow text-sky-600 dark:text-sky-400" : "text-slate-600 dark:text-slate-400"
                  }`}
                >
                  Via Home Assistant Entity
                </button>
              </div>
            </div>

            {sourceType === "manual" ? (
              <div>
                <label className="block text-xs font-medium text-slate-500 mb-1">Bedrag (€)</label>
                <input
                  required
                  type="number"
                  min={0}
                  step="0.01"
                  value={amount}
                  onChange={(e) => setAmount(e.target.value)}
                  placeholder="0.00"
                  className="w-full sm:w-48 px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 tabular-nums"
                />
              </div>
            ) : (
              <div className="space-y-3">
                <div>
                  <label className="block text-xs font-medium text-slate-500 mb-1">Home Assistant Entity</label>
                  <EntitySelect
                    entities={entities}
                    value={entityId}
                    onChange={setEntityId}
                    onRefresh={onRefreshEntities}
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium text-slate-500 mb-1">Hoe wordt deze entity verwerkt?</label>
                  <select
                    value={entityMode}
                    onChange={(e) => setEntityMode(e.target.value as EntityMode)}
                    className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900"
                  >
                    {ENTITY_MODES.map((m) => (
                      <option key={m.value} value={m.value}>{m.label}</option>
                    ))}
                  </select>
                  <p className="mt-1 text-xs text-slate-500">
                    {ENTITY_MODES.find((m) => m.value === entityMode)?.help}
                  </p>
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 items-end">
                  <div>
                    <label className="block text-xs font-medium text-slate-500 mb-1">Vermenigvuldiger</label>
                    <input
                      type="number"
                      step="0.01"
                      value={entityMultiplier}
                      onChange={(e) => setEntityMultiplier(e.target.value)}
                      className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 tabular-nums"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-500 mb-1">Vaste opslag (€)</label>
                    <input
                      type="number"
                      step="0.01"
                      value={entityOffset}
                      onChange={(e) => setEntityOffset(e.target.value)}
                      className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 tabular-nums"
                    />
                  </div>
                  <div className="col-span-2 sm:col-span-1 text-xs p-2 rounded-lg bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700">
                    <div className="text-slate-500">Huidige berekende waarde</div>
                    <div className="font-semibold text-sm tabular-nums">
                      {previewEntityValue !== null ? formatMoney(previewEntityValue) : "Nog onbekend"}
                    </div>
                  </div>
                </div>
              </div>
            )}
          </div>

          {/* Terugkeer-schema */}
          {needsSchedule && (
            <div className="p-4 rounded-xl border border-slate-200 dark:border-slate-800 space-y-3">
              <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">Terugkeerschema</div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                {(
                  [
                    { id: "daily", label: "Dag" },
                    { id: "weekly", label: "Week" },
                    { id: "monthly", label: "Maand" },
                    { id: "yearly", label: "Jaar" },
                  ] as const
                ).map((f) => (
                  <button
                    key={f.id}
                    type="button"
                    onClick={() => setFrequency(f.id)}
                    className={`py-2 px-3 rounded-lg text-xs font-semibold border transition ${
                      frequency === f.id
                        ? "border-sky-500 bg-sky-50 dark:bg-sky-950/60 text-sky-700 dark:text-sky-300"
                        : "border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800"
                    }`}
                  >
                    {f.label}
                  </button>
                ))}
              </div>

              <div className="flex flex-wrap items-center gap-3 text-sm">
                <span>Elke</span>
                <input
                  type="number"
                  min={1}
                  max={365}
                  value={interval}
                  onChange={(e) => setInterval(e.target.value)}
                  className="w-20 px-2.5 py-1.5 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 tabular-nums"
                />
                <span>
                  {frequency === "daily"
                    ? "dag(en)"
                    : frequency === "weekly"
                      ? "week/weken"
                      : frequency === "monthly"
                        ? "maand(en)"
                        : "jaar"}
                </span>
              </div>

              {frequency === "weekly" && (
                <div>
                  <div className="text-xs text-slate-500 mb-1.5">Op welke dag(en) van de week?</div>
                  <div className="flex flex-wrap gap-1.5">
                    {WEEKDAYS.map((w) => (
                      <button
                        key={w.idx}
                        type="button"
                        onClick={() => toggleWeekday(w.idx)}
                        className={`px-3 py-1.5 rounded-lg text-xs font-semibold border ${
                          weekdays.includes(w.idx)
                            ? "border-sky-500 bg-sky-500 text-white"
                            : "border-slate-200 dark:border-slate-700"
                        }`}
                      >
                        {w.label}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {frequency === "monthly" && (
                <div className="space-y-2">
                  <div className="flex flex-wrap gap-2">
                    <label className="inline-flex items-center gap-1.5 text-xs cursor-pointer">
                      <input
                        type="radio"
                        checked={monthlyMode === "day_of_month"}
                        onChange={() => setMonthlyMode("day_of_month")}
                      />
                      Altijd de X-e van de maand
                    </label>
                    <label className="inline-flex items-center gap-1.5 text-xs cursor-pointer">
                      <input
                        type="radio"
                        checked={monthlyMode === "last_day"}
                        onChange={() => setMonthlyMode("last_day")}
                      />
                      Laatste dag van de maand
                    </label>
                    <label className="inline-flex items-center gap-1.5 text-xs cursor-pointer">
                      <input
                        type="radio"
                        checked={monthlyMode === "nth_weekday"}
                        onChange={() => setMonthlyMode("nth_weekday")}
                      />
                      N-e weekdag (bijv. laatste vrijdag)
                    </label>
                  </div>

                  {monthlyMode === "day_of_month" && (
                    <div className="flex items-center gap-2 text-sm">
                      <span>Altijd op de</span>
                      <input
                        type="number"
                        min={1}
                        max={31}
                        value={dayOfMonth}
                        onChange={(e) => setDayOfMonth(e.target.value)}
                        className="w-20 px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 tabular-nums"
                      />
                      <span>e van de maand (in kortere maanden op de laatste dag)</span>
                    </div>
                  )}

                  {monthlyMode === "nth_weekday" && (
                    <div className="flex flex-wrap items-center gap-2 text-sm">
                      <select
                        value={nthWeek}
                        onChange={(e) => setNthWeek(e.target.value)}
                        className="px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800"
                      >
                        <option value="1">1e</option>
                        <option value="2">2e</option>
                        <option value="3">3e</option>
                        <option value="4">4e</option>
                        <option value="-1">Laatste</option>
                      </select>
                      <select
                        value={nthWeekday}
                        onChange={(e) => setNthWeekday(e.target.value)}
                        className="px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800"
                      >
                        {WEEKDAYS.map((w) => (
                          <option key={w.idx} value={w.idx}>{w.label}</option>
                        ))}
                      </select>
                      <span>van de maand</span>
                    </div>
                  )}
                </div>
              )}

              {frequency === "yearly" && (
                <div className="flex flex-wrap items-center gap-2 text-sm">
                  <span>Elk jaar op</span>
                  <input
                    type="number"
                    min={1}
                    max={31}
                    value={dayOfMonth}
                    onChange={(e) => setDayOfMonth(e.target.value)}
                    className="w-16 px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 tabular-nums"
                  />
                  <select
                    value={monthOfYear}
                    onChange={(e) => setMonthOfYear(e.target.value)}
                    className="px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800"
                  >
                    {MONTHS.map((m, idx) => (
                      <option key={m} value={idx + 1}>{m}</option>
                    ))}
                  </select>
                </div>
              )}
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">Startdatum</label>
              <input
                required
                type="date"
                value={startDate}
                onChange={(e) => setStartDate(e.target.value)}
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">Einddatum (optioneel)</label>
              <input
                type="date"
                value={endDate}
                onChange={(e) => setEndDate(e.target.value)}
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">Persoon (optioneel)</label>
              <select
                value={personId}
                onChange={(e) => setPersonId(e.target.value)}
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800"
              >
                <option value="">Via rekening</option>
                {persons.map((p) => (
                  <option key={p.id} value={p.id}>{p.name}</option>
                ))}
              </select>
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-500 mb-1">Notities (optioneel)</label>
            <input
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Contractnummer, opmerking..."
              className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800"
            />
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 text-sm font-medium rounded-lg border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              Annuleren
            </button>
            <button
              type="submit"
              disabled={saving}
              className="px-4 py-2 text-sm font-semibold rounded-lg bg-sky-500 hover:bg-sky-600 text-white disabled:opacity-50"
            >
              {saving ? "Opslaan..." : "Opslaan"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
