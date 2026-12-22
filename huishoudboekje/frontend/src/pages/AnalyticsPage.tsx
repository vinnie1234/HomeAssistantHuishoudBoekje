import { formatMoney, formatMonthLabel } from "../api";
import type { YearlyAnalytics } from "../types";
import { IconBadge } from "../components/IconBadge";

export function AnalyticsPage({
  yearly,
  currency,
}: {
  yearly: YearlyAnalytics | null;
  currency: string;
}) {
  if (!yearly) {
    return <div className="py-12 text-center text-slate-500">Jaaranalyse laden...</div>;
  }

  const maxBar = Math.max(
    100,
    ...yearly.months.flatMap((m) => [m.income, m.expenses])
  );
  const totalYearCat = yearly.categories.reduce((s, c) => s + c.total_spent, 0);

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-lg font-bold">Jaaroverzicht & Trends (12 maanden)</h2>
        <p className="text-xs text-slate-500">
          Maandelijkse vergelijking van inkomsten, uitgaven en gemiddelde lasten per categorie.
        </p>
      </div>

      {/* Averages */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="p-4 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
          <div className="text-xs text-slate-500">Gem. inkomsten per maand</div>
          <div className="mt-1 text-xl font-bold text-emerald-600 dark:text-emerald-400 tabular-nums">
            {formatMoney(yearly.averages.income, currency)}
          </div>
        </div>
        <div className="p-4 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
          <div className="text-xs text-slate-500">Gem. uitgaven per maand</div>
          <div className="mt-1 text-xl font-bold text-rose-600 dark:text-rose-400 tabular-nums">
            {formatMoney(yearly.averages.expenses, currency)}
          </div>
        </div>
        <div className="p-4 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
          <div className="text-xs text-slate-500">Gem. netto per maand</div>
          <div className="mt-1 text-xl font-bold tabular-nums">
            {formatMoney(yearly.averages.net, currency)}
          </div>
        </div>
      </div>

      {/* 12-month Bar Chart */}
      <div className="p-5 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-sm">
        <div className="flex items-center justify-between mb-4 flex-wrap gap-2">
          <h3 className="font-semibold text-base">Inkomsten vs. Uitgaven per maand</h3>
          <div className="flex items-center gap-4 text-xs">
            <span className="inline-flex items-center gap-1.5">
              <span className="w-3 h-3 rounded-sm bg-emerald-500" /> Inkomsten
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="w-3 h-3 rounded-sm bg-rose-500" /> Uitgaven
            </span>
          </div>
        </div>

        <div className="h-60 flex items-end gap-2 pt-4 overflow-x-auto">
          {yearly.months.map((m) => {
            const incH = Math.round((m.income / maxBar) * 180);
            const expH = Math.round((m.expenses / maxBar) * 180);
            return (
              <div key={m.month_key} className="flex-1 min-w-[46px] flex flex-col items-center gap-1.5 group">
                <div className="text-[10px] text-slate-500 tabular-nums opacity-0 group-hover:opacity-100 transition">
                  {formatMoney(m.net, currency)}
                </div>
                <div className="w-full flex items-end justify-center gap-1 h-[184px]">
                  <div
                    title={`Inkomsten: ${formatMoney(m.income, currency)}`}
                    className="w-3.5 sm:w-4 rounded-t-md bg-emerald-500 transition-all"
                    style={{ height: `${Math.max(2, incH)}px` }}
                  />
                  <div
                    title={`Uitgaven: ${formatMoney(m.expenses, currency)}`}
                    className="w-3.5 sm:w-4 rounded-t-md bg-rose-500 transition-all"
                    style={{ height: `${Math.max(2, expH)}px` }}
                  />
                </div>
                <div className="text-[11px] font-medium text-slate-500 capitalize">
                  {formatMonthLabel(m.month_key).slice(0, 3)}
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Category breakdown over 12 months */}
      <div className="p-5 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-sm">
        <h3 className="font-semibold text-base mb-4">Totaal & maandgemiddelde per categorie</h3>
        {yearly.categories.length === 0 ? (
          <p className="text-sm text-slate-500">Nog onvoldoende gegevens.</p>
        ) : (
          <div className="space-y-3">
            {yearly.categories.map((cat) => {
              const pct = totalYearCat > 0 ? Math.round((cat.total_spent / totalYearCat) * 100) : 0;
              return (
                <div key={cat.category_id} className="space-y-1">
                  <div className="flex items-center justify-between text-sm gap-2">
                    <div className="flex items-center gap-2 min-w-0">
                      <IconBadge icon={cat.icon} color={cat.color} size="sm" />
                      <span className="font-medium truncate">{cat.name}</span>
                      <span className="text-xs text-slate-500">({pct}%)</span>
                    </div>
                    <div className="text-right tabular-nums shrink-0">
                      <span className="font-semibold">{formatMoney(cat.total_spent, currency)}</span>
                      <span className="text-xs text-slate-500">
                        {" "}
                        · gem. {formatMoney(cat.avg_monthly, currency)}/mnd
                      </span>
                    </div>
                  </div>
                  <div className="h-2 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                    <div
                      className="h-full rounded-full"
                      style={{ width: `${pct}%`, backgroundColor: cat.color }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
