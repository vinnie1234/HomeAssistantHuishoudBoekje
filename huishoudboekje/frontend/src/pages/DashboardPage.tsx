import {
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  CalendarClock,
  Check,
  ChevronLeft,
  ChevronRight,
  Plus,
  SkipForward,
  Wallet,
} from "lucide-react";
import { api, formatDateNl, formatMoney, formatMonthLabel } from "../api";
import type { MonthlySummary, Person, Transaction } from "../types";
import { IconBadge } from "../components/IconBadge";

export function DashboardPage({
  summary,
  persons,
  monthKey,
  currency,
  trackBalance,
  selectedAccountId,
  selectedPersonId,
  onChangeMonth,
  onResetToday,
  onSelectAccount,
  onSelectPerson,
  onNewTransaction,
  onEditTransaction,
  onOpenSettingsAccounts,
  onRefresh,
}: {
  summary: MonthlySummary | null;
  persons: Person[];
  monthKey: string;
  currency: string;
  trackBalance: boolean;
  selectedAccountId: string;
  selectedPersonId: string;
  onChangeMonth: (delta: number) => void;
  onResetToday: () => void;
  onSelectAccount: (id: string) => void;
  onSelectPerson: (id: string) => void;
  onNewTransaction: (kind: "expense" | "income") => void;
  onEditTransaction: (tx: Transaction) => void;
  onOpenSettingsAccounts: () => void;
  onRefresh: () => void;
}) {
  if (!summary) {
    return <div className="py-12 text-center text-slate-500">Gegevens laden...</div>;
  }

  const t = summary.totals;
  const fixedShare = t.expenses > 0 ? Math.round((t.fixed_expenses / t.expenses) * 100) : 0;

  const confirmOccurrence = async (tx: Transaction) => {
    if (!tx.recurring_rule_id || !tx.occurrence_date) return;
    await api.overrideOccurrence({
      recurring_rule_id: tx.recurring_rule_id,
      occurrence_date: tx.occurrence_date,
      status: "booked",
      amount: tx.amount,
      date: tx.date,
    });
    onRefresh();
  };

  const skipOccurrence = async (tx: Transaction) => {
    if (!tx.recurring_rule_id || !tx.occurrence_date) return;
    await api.overrideOccurrence({
      recurring_rule_id: tx.recurring_rule_id,
      occurrence_date: tx.occurrence_date,
      status: "skipped",
      amount: tx.amount,
      date: tx.date,
    });
    onRefresh();
  };

  return (
    <div className="space-y-6">
      {/* Header Controls */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => onChangeMonth(-1)}
            className="p-2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <ChevronLeft size={18} />
          </button>
          <div className="px-4 py-1.5 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-center min-w-[170px]">
            <div className="text-sm font-bold capitalize">{formatMonthLabel(monthKey)}</div>
            <div className="text-[11px] text-slate-500">
              {formatDateNl(summary.range_start)} – {formatDateNl(summary.range_end)}
            </div>
          </div>
          <button
            type="button"
            onClick={() => onChangeMonth(1)}
            className="p-2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <ChevronRight size={18} />
          </button>
          <button
            type="button"
            onClick={onResetToday}
            className="px-3 py-2 text-xs font-semibold rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            Deze maand
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={selectedAccountId}
            onChange={(e) => onSelectAccount(e.target.value)}
            className="px-3 py-2 text-xs font-medium rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900"
          >
            <option value="">Alle rekeningen</option>
            {summary.accounts.map((a) => (
              <option key={a.id} value={a.id}>{a.name}</option>
            ))}
          </select>

          <select
            value={selectedPersonId}
            onChange={(e) => onSelectPerson(e.target.value)}
            className="px-3 py-2 text-xs font-medium rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900"
          >
            <option value="">Alle personen</option>
            {persons.map((p) => (
              <option key={p.id} value={p.id}>{p.name}</option>
            ))}
          </select>

          <button
            type="button"
            onClick={() => onNewTransaction("expense")}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-sky-500 hover:bg-sky-600 text-white text-xs font-semibold shadow-sm"
          >
            <Plus size={15} /> Uitgave
          </button>
          <button
            type="button"
            onClick={() => onNewTransaction("income")}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold shadow-sm"
          >
            <Plus size={15} /> Inkomst
          </button>
        </div>
      </div>

      {/* Onboarding CTA when no accounts exist yet */}
      {summary.accounts.length === 0 && (
        <div className="p-6 rounded-2xl border-2 border-dashed border-sky-300 dark:border-sky-800 bg-sky-50/50 dark:bg-sky-950/20 flex flex-wrap items-center justify-between gap-4">
          <div>
            <h3 className="font-semibold text-base">Welkom bij je Home Assistant Huishoudboekje!</h3>
            <p className="text-sm text-slate-600 dark:text-slate-400 mt-1">
              Begin met het aanmaken van je eerste bankrekening (bijv. Gezamenlijke rekening of Privérekening) en koppel deze aan 1 of meerdere personen.
            </p>
          </div>
          <button
            type="button"
            onClick={onOpenSettingsAccounts}
            className="px-4 py-2.5 rounded-xl bg-sky-500 hover:bg-sky-600 text-white text-sm font-semibold"
          >
            Eerste rekening toevoegen
          </button>
        </div>
      )}

      {/* Budget Alert Banner */}
      {summary.exceeded_budgets.length > 0 && (
        <div className="p-4 rounded-2xl bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800 flex items-start gap-3">
          <AlertTriangle size={20} className="text-amber-600 dark:text-amber-400 shrink-0 mt-0.5" />
          <div className="text-sm">
            <span className="font-semibold text-amber-900 dark:text-amber-200">
              Budget overschreden in {summary.exceeded_budgets.length}{" "}
              {summary.exceeded_budgets.length === 1 ? "categorie" : "categorieën"}:
            </span>{" "}
            <span className="text-amber-800 dark:text-amber-300">
              {summary.exceeded_budgets
                .map((b) => `${b.category} (+${formatMoney(b.over_by, currency)})`)
                .join(", ")}
            </span>
          </div>
        </div>
      )}

      {/* 4 KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="p-5 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-sm">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>INKOMSTEN</span>
            <ArrowUpRight size={16} className="text-emerald-500" />
          </div>
          <div className="mt-2 text-2xl font-bold text-emerald-600 dark:text-emerald-400 tabular-nums">
            {formatMoney(t.income, currency)}
          </div>
          <div className="mt-1 text-xs text-slate-500 tabular-nums">
            Ontvangen: {formatMoney(t.booked_income, currency)} · Verwacht: {formatMoney(t.planned_income, currency)}
          </div>
        </div>

        <div className="p-5 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-sm">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>UITGAVEN</span>
            <ArrowDownRight size={16} className="text-rose-500" />
          </div>
          <div className="mt-2 text-2xl font-bold text-rose-600 dark:text-rose-400 tabular-nums">
            {formatMoney(t.expenses, currency)}
          </div>
          <div className="mt-1 text-xs text-slate-500 tabular-nums">
            Betaald: {formatMoney(t.booked_expenses, currency)} · Nog te gaan: {formatMoney(t.planned_expenses, currency)}
          </div>
        </div>

        <div className="p-5 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-sm">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>NETTO RESULTAAT</span>
            <span className="px-2 py-0.5 rounded-full text-[11px] font-semibold bg-slate-100 dark:bg-slate-800">
              Spaarquote {t.savings_rate}%
            </span>
          </div>
          <div
            className={`mt-2 text-2xl font-bold tabular-nums ${
              t.net >= 0 ? "text-slate-900 dark:text-white" : "text-rose-600 dark:text-rose-400"
            }`}
          >
            {formatMoney(t.net, currency)}
          </div>
          <div className="mt-1 text-xs text-slate-500 tabular-nums">
            Vast: {formatMoney(t.fixed_expenses, currency)} ({fixedShare}%) · Variabel: {formatMoney(t.variable_expenses, currency)}
          </div>
        </div>

        <div className="p-5 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-sm">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>VRIJ TE BESTEDEN</span>
            <Wallet size={16} className="text-sky-500" />
          </div>
          <div
            className={`mt-2 text-2xl font-bold tabular-nums ${
              t.disposable_remaining >= 0 ? "text-sky-600 dark:text-sky-400" : "text-rose-600 dark:text-rose-400"
            }`}
          >
            {formatMoney(t.disposable_remaining, currency)}
          </div>
          <div className="mt-1 text-xs text-slate-500">
            Over na alle geboekte en verwachte vaste posten
          </div>
        </div>
      </div>

      {/* Per Rekening & Per Persoon */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 p-5 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-sm">
          <div className="flex items-center justify-between mb-4">
            <h3 className="font-semibold text-base">
              {trackBalance ? "Uitgaven & saldo per rekening" : "Inkomsten & uitgaven per rekening"}
            </h3>
            <span className="text-xs text-slate-500">Klik op een rekening om te filteren</span>
          </div>
          {summary.accounts.length === 0 ? (
            <p className="text-sm text-slate-500">Nog geen rekeningen ingesteld.</p>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {summary.accounts.map((acc) => {
                const isSelected = selectedAccountId === acc.id;
                const displayBalance = acc.live_balance !== null ? acc.live_balance : acc.computed_balance;
                return (
                  <button
                    key={acc.id}
                    type="button"
                    onClick={() => onSelectAccount(isSelected ? "" : acc.id)}
                    className={`p-4 rounded-xl border text-left transition ${
                      isSelected
                        ? "border-sky-500 bg-sky-50/70 dark:bg-sky-950/30 ring-1 ring-sky-500"
                        : "border-slate-200 dark:border-slate-800 hover:border-slate-300 dark:hover:border-slate-700"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="flex items-center gap-2.5 min-w-0">
                        <IconBadge icon={acc.icon} color={acc.color} size="md" />
                        <div className="min-w-0">
                          <div className="font-semibold text-sm truncate">{acc.name}</div>
                          <div className="text-xs text-slate-500 flex items-center gap-1 flex-wrap mt-0.5">
                            {acc.persons.length === 0 ? (
                              <span>Geen persoon gekoppeld</span>
                            ) : (
                              acc.persons.map((p) => (
                                <span
                                  key={p.person_id}
                                  className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800 text-[11px]"
                                >
                                  {p.avatar_url && (
                                    <img src={p.avatar_url} alt="" className="w-3.5 h-3.5 rounded-full object-cover" />
                                  )}
                                  {p.name}
                                </span>
                              ))
                            )}
                          </div>
                        </div>
                      </div>
                      {trackBalance && (
                        <div className="text-right shrink-0">
                          <div className="text-xs text-slate-500">{acc.live_balance !== null ? "Live saldo" : "Saldo"}</div>
                          <div className="text-sm font-bold tabular-nums">{formatMoney(displayBalance, currency)}</div>
                        </div>
                      )}
                    </div>

                    <div className="mt-3 pt-3 border-t border-slate-100 dark:border-slate-800 grid grid-cols-3 gap-2 text-xs tabular-nums">
                      <div>
                        <div className="text-slate-500">In</div>
                        <div className="font-semibold text-emerald-600 dark:text-emerald-400">
                          {formatMoney(acc.income, currency)}
                        </div>
                      </div>
                      <div>
                        <div className="text-slate-500">Uit</div>
                        <div className="font-semibold text-rose-600 dark:text-rose-400">
                          {formatMoney(acc.expenses, currency)}
                        </div>
                      </div>
                      <div>
                        <div className="text-slate-500">Netto</div>
                        <div className="font-semibold">{formatMoney(acc.net, currency)}</div>
                      </div>
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </div>

        {/* Per Persoon */}
        <div className="p-5 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-sm">
          <h3 className="font-semibold text-base mb-4">Overzicht per persoon</h3>
          {summary.persons.length === 0 ? (
            <p className="text-sm text-slate-500">Nog geen personen gekoppeld.</p>
          ) : (
            <div className="space-y-3">
              {summary.persons.map((p) => {
                const isSelected = selectedPersonId === p.person_id;
                return (
                  <button
                    key={p.person_id}
                    type="button"
                    onClick={() => onSelectPerson(isSelected ? "" : p.person_id)}
                    className={`w-full p-3 rounded-xl border text-left transition ${
                      isSelected
                        ? "border-sky-500 bg-sky-50/70 dark:bg-sky-950/30"
                        : "border-slate-200 dark:border-slate-800 hover:bg-slate-50 dark:hover:bg-slate-800/40"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2.5">
                        {p.avatar_url ? (
                          <img src={p.avatar_url} alt="" className="w-8 h-8 rounded-full object-cover" />
                        ) : (
                          <div className="w-8 h-8 rounded-full bg-sky-100 dark:bg-sky-900/50 text-sky-700 dark:text-sky-300 flex items-center justify-center text-xs font-bold">
                            {p.name.slice(0, 2).toUpperCase()}
                          </div>
                        )}
                        <div>
                          <div className="text-sm font-semibold">{p.name}</div>
                          <div className="text-[11px] text-slate-500">
                            In {formatMoney(p.income, currency)} · Uit {formatMoney(p.expenses, currency)}
                          </div>
                        </div>
                      </div>
                      <div
                        className={`text-sm font-bold tabular-nums ${
                          p.net >= 0 ? "text-emerald-600 dark:text-emerald-400" : "text-rose-600 dark:text-rose-400"
                        }`}
                      >
                        {formatMoney(p.net, currency)}
                      </div>
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* Categorieën & Komende posten */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="p-5 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-sm">
          <h3 className="font-semibold text-base mb-4">Uitgaven & budgetten per categorie</h3>
          {summary.categories.length === 0 ? (
            <p className="text-sm text-slate-500">Nog geen uitgaven in deze maand.</p>
          ) : (
            <div className="space-y-3.5">
              {summary.categories.map((cat) => {
                const maxShare = t.expenses > 0 ? Math.min(100, (cat.spent / t.expenses) * 100) : 0;
                const budgetPct = cat.budget_percentage;
                const barWidth = budgetPct !== null ? Math.min(100, budgetPct) : maxShare;
                const barColor =
                  budgetPct !== null
                    ? budgetPct > 100
                      ? "#ef4444"
                      : budgetPct >= 80
                        ? "#f59e0b"
                        : "#10b981"
                    : cat.color;

                return (
                  <div key={cat.category_id} className="space-y-1.5">
                    <div className="flex items-center justify-between text-sm gap-2">
                      <div className="flex items-center gap-2 min-w-0">
                        <IconBadge icon={cat.icon} color={cat.color} size="sm" />
                        <span className="font-medium truncate">{cat.name}</span>
                      </div>
                      <div className="text-right tabular-nums shrink-0">
                        <span className="font-semibold">{formatMoney(cat.spent, currency)}</span>
                        {cat.monthly_budget !== null && (
                          <span className="text-xs text-slate-500"> / {formatMoney(cat.monthly_budget, currency)}</span>
                        )}
                      </div>
                    </div>
                    <div className="h-2 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                      <div
                        className="h-full rounded-full transition-all"
                        style={{ width: `${barWidth}%`, backgroundColor: barColor }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Komende posten deze maand */}
        <div className="p-5 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-sm">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2">
              <CalendarClock size={18} className="text-sky-500" />
              <h3 className="font-semibold text-base">Nog verwacht deze maand</h3>
            </div>
            <span className="text-xs text-slate-500">{summary.upcoming.length} posten</span>
          </div>
          {summary.upcoming.length === 0 ? (
            <p className="text-sm text-slate-500">Geen openstaande geplande posten meer in deze maand.</p>
          ) : (
            <div className="space-y-2 max-h-96 overflow-y-auto pr-1">
              {summary.upcoming.map((tx) => (
                <div
                  key={tx.id}
                  className="p-3 rounded-xl border border-slate-100 dark:border-slate-800 flex items-center justify-between gap-2 hover:bg-slate-50 dark:hover:bg-slate-800/40"
                >
                  <div className="flex items-center gap-2.5 min-w-0">
                    <IconBadge icon={tx.category_icon} color={tx.category_color} size="sm" />
                    <div className="min-w-0">
                      <button
                        type="button"
                        onClick={() => onEditTransaction(tx)}
                        className="text-sm font-medium truncate hover:underline block text-left"
                      >
                        {tx.name}
                      </button>
                      <div className="text-xs text-slate-500 truncate">
                        {formatDateNl(tx.date)} · {tx.account_name}
                      </div>
                    </div>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <span
                      className={`text-sm font-bold tabular-nums ${
                        tx.kind === "income" ? "text-emerald-600 dark:text-emerald-400" : "text-slate-900 dark:text-slate-100"
                      }`}
                    >
                      {tx.kind === "income" ? "+" : "-"}
                      {formatMoney(tx.amount, currency)}
                    </span>
                    {tx.is_virtual && (
                      <div className="flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() => confirmOccurrence(tx)}
                          title="Als betaald/geboekt markeren"
                          className="p-1.5 rounded-lg hover:bg-emerald-50 dark:hover:bg-emerald-950/50 text-emerald-600"
                        >
                          <Check size={14} />
                        </button>
                        <button
                          type="button"
                          onClick={() => skipOccurrence(tx)}
                          title="Deze maand overslaan"
                          className="p-1.5 rounded-lg hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-500"
                        >
                          <SkipForward size={14} />
                        </button>
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
