import { useState } from "react";
import { Cpu, Pencil, Plus, RefreshCw, Radio } from "lucide-react";
import { api, formatMoney } from "../api";
import type { Account, AppSettings, Category, EntitySnapshot, HaEntity, RecurringRule } from "../types";
import { IconBadge } from "../components/IconBadge";

export function EntitiesPage({
  rules,
  accounts,
  categories,
  entities,
  snapshots,
  settings,
  currency,
  onNewEntityRule,
  onEditRule,
  onSynced,
}: {
  rules: RecurringRule[];
  accounts: Account[];
  categories: Category[];
  entities: HaEntity[];
  snapshots: EntitySnapshot[];
  settings: AppSettings | null;
  currency: string;
  onNewEntityRule: () => void;
  onEditRule: (rule: RecurringRule) => void;
  onSynced: () => void;
}) {
  const [syncing, setSyncing] = useState(false);
  const [syncMsg, setSyncMsg] = useState<string | null>(null);

  const entityRules = rules.filter((r) => r.source_type === "entity");

  const runSync = async () => {
    setSyncing(true);
    setSyncMsg(null);
    try {
      const res = await api.syncHa();
      setSyncMsg(
        res.connected
          ? `Gesynchroniseerd: ${res.persons_synced} personen, ${res.updated_rules} entity-regels, ${res.created_transactions} nieuwe boekingen.`
          : "Home Assistant API niet verbonden (draait lokaal/buiten HA)."
      );
      onSynced();
    } catch (err) {
      setSyncMsg(err instanceof Error ? err.message : "Synchronisatie mislukt");
    } finally {
      setSyncing(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold">Home Assistant Entity-koppelingen</h2>
          <p className="text-xs text-slate-500">
            Koppel sensoren (energie, boodschappen, laadpaal, salaris) zodat kosten en inkomsten automatisch worden bijgehouden.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={runSync}
            disabled={syncing}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 hover:bg-slate-100 dark:hover:bg-slate-800 text-xs font-semibold"
          >
            <RefreshCw size={14} className={syncing ? "animate-spin" : ""} /> Nu synchroniseren
          </button>
          <button
            type="button"
            onClick={onNewEntityRule}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-sky-500 hover:bg-sky-600 text-white text-xs font-semibold"
          >
            <Plus size={15} /> Entity koppelen
          </button>
        </div>
      </div>

      {syncMsg && (
        <div className="p-3 rounded-xl bg-sky-50 dark:bg-sky-950/40 border border-sky-200 dark:border-sky-800 text-xs text-sky-900 dark:text-sky-200">
          {syncMsg}
        </div>
      )}

      {/* Gekoppelde Entity-regels */}
      <div className="p-5 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-sm space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="font-semibold text-base flex items-center gap-2">
            <Cpu size={17} className="text-purple-500" /> Gekoppelde inkomsten & kosten ({entityRules.length})
          </h3>
          <span className="text-xs text-slate-500">
            HA Status: {settings?.ha_connected ? "Verbonden" : "Offline / Lokaal"} ({entities.length} numerieke entities)
          </span>
        </div>

        {entityRules.length === 0 ? (
          <p className="text-sm text-slate-500 py-4">
            Nog geen entities gekoppeld. Klik op "Entity koppelen" om bijv. je energiekosten, Albert Heijn-sensor of laadpaalkosten automatisch mee te tellen.
          </p>
        ) : (
          <div className="divide-y divide-slate-100 dark:divide-slate-800">
            {entityRules.map((r) => {
              const acc = accounts.find((a) => a.id === r.account_id);
              const cat = categories.find((c) => c.id === r.category_id);
              const live = entities.find((e) => e.entity_id === r.entity_id);
              return (
                <div key={r.id} className="py-3 flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-3 min-w-0">
                    <IconBadge icon={cat?.icon ?? "zap"} color={cat?.color ?? "#8b5cf6"} size="md" />
                    <div className="min-w-0">
                      <div className="font-semibold text-sm flex items-center gap-2 flex-wrap">
                        <span>{r.name}</span>
                        <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-purple-100 dark:bg-purple-950 text-purple-700 dark:text-purple-300">
                          {r.schedule_label}
                        </span>
                      </div>
                      <div className="text-xs text-slate-500 truncate">
                        {r.entity_id} · {acc?.name}
                        {live ? ` · Live HA: ${live.state} ${live.unit_of_measurement ?? ""}` : ""}
                      </div>
                    </div>
                  </div>

                  <div className="flex items-center gap-3">
                    <div className="text-right tabular-nums">
                      <div className="text-sm font-bold">{formatMoney(r.effective_amount, currency)}</div>
                      <div className="text-[11px] text-slate-500">
                        {r.last_entity_synced_at ? `Sync: ${r.last_entity_synced_at.slice(0, 16).replace("T", " ")}` : "Nog niet gesynct"}
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => onEditRule(r)}
                      className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-500"
                    >
                      <Pencil size={15} />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Maand-snapshots */}
      {snapshots.length > 0 && (
        <div className="p-5 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-sm">
          <h3 className="font-semibold text-base mb-3">Opgeslagen maand-snapshots (lopende tellers)</h3>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
            {snapshots.slice(0, 12).map((s) => (
              <div key={s.id} className="p-3 rounded-xl border border-slate-100 dark:border-slate-800 text-xs flex justify-between items-center">
                <div className="min-w-0">
                  <div className="font-semibold truncate">{s.rule_name}</div>
                  <div className="text-slate-500">{s.month_key} · {s.entity_id}</div>
                </div>
                <div className="font-bold tabular-nums">{formatMoney(s.value, currency)}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Gepubliceerde HA Sensoren */}
      <div className="p-5 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-sm">
        <div className="flex items-center justify-between mb-3">
          <h3 className="font-semibold text-base flex items-center gap-2">
            <Radio size={17} className="text-sky-500" /> Sensoren in Home Assistant
          </h3>
          <span className="text-xs text-slate-500">
            {settings?.publish_ha_sensors ? "Automatisch gepubliceerd" : "Uitgeschakeld bij Instellingen"}
          </span>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
          {(settings?.published_sensors ?? []).map((s) => (
            <div
              key={s.entity_id}
              className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/50 border border-slate-100 dark:border-slate-800 flex items-center justify-between gap-2 text-xs"
            >
              <div className="min-w-0">
                <div className="font-semibold truncate">{s.friendly_name}</div>
                <code className="text-[11px] text-slate-500 break-all">{s.entity_id}</code>
              </div>
              <span className="font-bold tabular-nums shrink-0">
                {s.unit === "EUR" ? formatMoney(Number(s.state) || 0, currency) : `${s.state} ${s.unit ?? ""}`}
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
