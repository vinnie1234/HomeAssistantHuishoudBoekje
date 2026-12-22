import { useMemo, useState } from "react";
import { RefreshCw, Search } from "lucide-react";
import type { HaEntity } from "../types";

export function EntitySelect({
  entities,
  value,
  onChange,
  onRefresh,
  placeholder = "Zoek een Home Assistant entity (bijv. sensor.energie...)",
  allowEmpty = false,
}: {
  entities: HaEntity[];
  value: string;
  onChange: (entityId: string) => void;
  onRefresh?: () => void;
  placeholder?: string;
  allowEmpty?: boolean;
}) {
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);

  const selected = entities.find((e) => e.entity_id === value);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    const list = q
      ? entities.filter(
          (e) =>
            e.entity_id.toLowerCase().includes(q) ||
            e.friendly_name.toLowerCase().includes(q)
        )
      : entities;
    return list.slice(0, 60);
  }, [entities, query]);

  return (
    <div className="relative">
      <div className="flex gap-2">
        <div className="relative flex-1">
          <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input
            type="text"
            value={open ? query : selected ? `${selected.friendly_name} (${selected.entity_id})` : value}
            onFocus={() => {
              setOpen(true);
              setQuery("");
            }}
            onChange={(e) => {
              setQuery(e.target.value);
              if (!open) setOpen(true);
            }}
            placeholder={placeholder}
            className="w-full pl-9 pr-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 focus:outline-none focus:ring-2 focus:ring-sky-500"
          />
        </div>
        {allowEmpty && value && (
          <button
            type="button"
            onClick={() => {
              onChange("");
              setQuery("");
              setOpen(false);
            }}
            className="px-3 py-2 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            Wis
          </button>
        )}
        {onRefresh && (
          <button
            type="button"
            onClick={onRefresh}
            title="Entities verversen uit Home Assistant"
            className="px-2.5 py-2 rounded-lg border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-600 dark:text-slate-300"
          >
            <RefreshCw size={15} />
          </button>
        )}
      </div>

      {open && (
        <div className="absolute z-30 mt-1 w-full max-h-60 overflow-y-auto rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 shadow-xl">
          {filtered.length === 0 ? (
            <div className="p-3 text-xs text-slate-500">
              {entities.length === 0
                ? "Geen HA-entities geladen (of handmatig invullen: typ bijv. sensor.mijn_sensor)."
                : "Geen overeenkomende entities gevonden."}
              {query.includes(".") && (
                <button
                  type="button"
                  onClick={() => {
                    onChange(query.trim());
                    setOpen(false);
                  }}
                  className="mt-2 block text-sky-600 dark:text-sky-400 font-medium hover:underline"
                >
                  Gebruik "{query.trim()}"
                </button>
              )}
            </div>
          ) : (
            filtered.map((e) => (
              <button
                key={e.entity_id}
                type="button"
                onClick={() => {
                  onChange(e.entity_id);
                  setOpen(false);
                }}
                className="w-full px-3 py-2 text-left flex items-center justify-between gap-2 hover:bg-sky-50 dark:hover:bg-slate-800 border-b border-slate-100 dark:border-slate-800 last:border-0"
              >
                <div className="min-w-0">
                  <div className="text-sm font-medium truncate">{e.friendly_name}</div>
                  <div className="text-xs text-slate-500 truncate">{e.entity_id}</div>
                </div>
                <span className="text-xs font-semibold tabular-nums px-2 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800 shrink-0">
                  {e.state} {e.unit_of_measurement ?? ""}
                </span>
              </button>
            ))
          )}
          <div className="p-1.5 border-t border-slate-100 dark:border-slate-800 flex justify-end">
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="px-2.5 py-1 text-xs text-slate-500 hover:text-slate-800 dark:hover:text-slate-200"
            >
              Sluiten
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
