import { Pause, Pencil, Play, Plus, Repeat, Trash2 } from "lucide-react";
import { api, formatDateNl, formatMoney } from "../api";
import type { Account, Category, RecurringRule } from "../types";
import { IconBadge } from "../components/IconBadge";

export function RecurringPage({
  rules,
  accounts,
  categories,
  currency,
  onNewRule,
  onEditRule,
  onRefresh,
}: {
  rules: RecurringRule[];
  accounts: Account[];
  categories: Category[];
  currency: string;
  onNewRule: () => void;
  onEditRule: (rule: RecurringRule) => void;
  onRefresh: () => void;
}) {
  const activeRules = rules.filter((r) => r.is_active);
  const monthlyExpenseEq = activeRules
    .filter((r) => r.kind === "expense")
    .reduce((sum, r) => sum + r.monthly_equivalent, 0);
  const monthlyIncomeEq = activeRules
    .filter((r) => r.kind === "income")
    .reduce((sum, r) => sum + r.monthly_equivalent, 0);

  const toggleActive = async (rule: RecurringRule) => {
    await api.updateRecurring(rule.id, { is_active: !rule.is_active });
    onRefresh();
  };

  const remove = async (rule: RecurringRule) => {
    await api.deleteRecurring(rule.id);
    onRefresh();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold">Terugkerende kosten & inkomsten</h2>
          <p className="text-xs text-slate-500">
            Vaste lasten en inkomsten per dag, week, X-e van de maand of jaar — handmatig of via een entity.
          </p>
        </div>
        <button
          type="button"
          onClick={onNewRule}
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-sky-500 hover:bg-sky-600 text-white text-xs font-semibold shadow-sm"
        >
          <Plus size={15} /> Nieuwe terugkerende post
        </button>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="p-4 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
          <div className="text-xs text-slate-500">Vaste inkomsten (omgerekend p/m)</div>
          <div className="mt-1 text-xl font-bold text-emerald-600 dark:text-emerald-400 tabular-nums">
            {formatMoney(monthlyIncomeEq, currency)}
          </div>
        </div>
        <div className="p-4 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
          <div className="text-xs text-slate-500">Vaste lasten (omgerekend p/m)</div>
          <div className="mt-1 text-xl font-bold text-rose-600 dark:text-rose-400 tabular-nums">
            {formatMoney(monthlyExpenseEq, currency)}
          </div>
        </div>
        <div className="p-4 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
          <div className="text-xs text-slate-500">Vaste marge per maand</div>
          <div className="mt-1 text-xl font-bold tabular-nums">
            {formatMoney(monthlyIncomeEq - monthlyExpenseEq, currency)}
          </div>
        </div>
      </div>

      {rules.length === 0 ? (
        <div className="p-10 text-center rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
          <Repeat size={28} className="mx-auto text-slate-400 mb-2" />
          <p className="text-sm text-slate-500">Nog geen terugkerende kosten of inkomsten toegevoegd.</p>
        </div>
      ) : (
        <div className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 divide-y divide-slate-100 dark:divide-slate-800 overflow-hidden shadow-sm">
          {rules.map((r) => {
            const acc = accounts.find((a) => a.id === r.account_id);
            const cat = categories.find((c) => c.id === r.category_id);
            return (
              <div
                key={r.id}
                className={`p-4 flex flex-wrap items-center justify-between gap-3 ${!r.is_active ? "opacity-55" : ""}`}
              >
                <div className="flex items-center gap-3 min-w-0">
                  <IconBadge icon={cat?.icon ?? "repeat"} color={cat?.color ?? "#03a9f4"} size="md" />
                  <div className="min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="font-semibold text-sm">{r.name}</span>
                      <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-slate-100 dark:bg-slate-800">
                        {r.schedule_label}
                      </span>
                      {r.source_type === "entity" && (
                        <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-purple-100 dark:bg-purple-950 text-purple-700 dark:text-purple-300">
                          {r.entity_id}
                        </span>
                      )}
                      {!r.is_active && (
                        <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-amber-100 dark:bg-amber-950 text-amber-700 dark:text-amber-300">
                          Gepauzeerd
                        </span>
                      )}
                    </div>
                    <div className="text-xs text-slate-500 mt-0.5">
                      {acc?.name ?? "Onbekende rekening"}
                      {cat ? ` · ${cat.name}` : ""}
                      {r.next_occurrence ? ` · Volgende: ${formatDateNl(r.next_occurrence)}` : ""}
                    </div>
                  </div>
                </div>

                <div className="flex items-center gap-3 shrink-0">
                  <div className="text-right tabular-nums">
                    <div
                      className={`text-sm font-bold ${
                        r.kind === "income"
                          ? "text-emerald-600 dark:text-emerald-400"
                          : r.kind === "transfer"
                            ? "text-sky-600 dark:text-sky-400"
                            : ""
                      }`}
                    >
                      {r.kind === "income" ? "+" : r.kind === "expense" ? "-" : ""}
                      {formatMoney(r.effective_amount, currency)}
                    </div>
                    {r.frequency !== "monthly" && (
                      <div className="text-[11px] text-slate-500">
                        ≈ {formatMoney(r.monthly_equivalent, currency)} / mnd
                      </div>
                    )}
                  </div>

                  <button
                    type="button"
                    onClick={() => toggleActive(r)}
                    title={r.is_active ? "Pauzeren" : "Hervatten"}
                    className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-500"
                  >
                    {r.is_active ? <Pause size={15} /> : <Play size={15} />}
                  </button>
                  <button
                    type="button"
                    onClick={() => onEditRule(r)}
                    title="Bewerken"
                    className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-500"
                  >
                    <Pencil size={15} />
                  </button>
                  <button
                    type="button"
                    onClick={() => remove(r)}
                    title="Verwijderen"
                    className="p-1.5 rounded-lg hover:bg-rose-50 dark:hover:bg-rose-950/50 text-rose-500"
                  >
                    <Trash2 size={15} />
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
