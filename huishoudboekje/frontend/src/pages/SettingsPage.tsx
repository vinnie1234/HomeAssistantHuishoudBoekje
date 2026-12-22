import { useEffect, useState } from "react";
import { Download, Pencil, Plus, Trash2, UserPlus } from "lucide-react";
import { api, formatMoney } from "../api";
import type { Account, AppSettings, Category, Person } from "../types";
import { IconBadge } from "../components/IconBadge";

const ACCOUNT_TYPE_LABELS: Record<Account["account_type"], string> = {
  checking: "Betaalrekening",
  savings: "Spaarrekening",
  creditcard: "Creditcard",
  cash: "Contant",
};

export function SettingsPage({
  accounts,
  persons,
  categories,
  settings,
  currency,
  onNewAccount,
  onEditAccount,
  onNewCategory,
  onEditCategory,
  onRefresh,
}: {
  accounts: Account[];
  persons: Person[];
  categories: Category[];
  settings: AppSettings | null;
  currency: string;
  onNewAccount: () => void;
  onEditAccount: (acc: Account) => void;
  onNewCategory: () => void;
  onEditCategory: (cat: Category) => void;
  onRefresh: () => void;
}) {
  const [newPersonName, setNewPersonName] = useState("");
  const [monthStartDay, setMonthStartDay] = useState(String(settings?.month_start_day ?? 1));
  const [publishSensors, setPublishSensors] = useState(settings?.publish_ha_sensors ?? true);
  const [trackBalance, setTrackBalance] = useState(settings?.track_balance ?? false);
  const [syncInterval, setSyncInterval] = useState(String(settings?.sync_interval_seconds ?? 60));
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!settings) return;
    setMonthStartDay(String(settings.month_start_day));
    setPublishSensors(settings.publish_ha_sensors);
    setTrackBalance(settings.track_balance);
    setSyncInterval(String(settings.sync_interval_seconds));
  }, [settings]);

  const toggleTrackBalance = async (next: boolean) => {
    setTrackBalance(next);
    await api.updateSettings({ track_balance: next });
    onRefresh();
  };

  const addPerson = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newPersonName.trim()) return;
    await api.createPerson({ name: newPersonName.trim() });
    setNewPersonName("");
    onRefresh();
  };

  const deletePerson = async (id: string) => {
    await api.deletePerson(id);
    onRefresh();
  };

  const deleteAccount = async (id: string) => {
    await api.deleteAccount(id);
    onRefresh();
  };

  const deleteCategory = async (id: string) => {
    await api.deleteCategory(id);
    onRefresh();
  };

  const saveAppSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    await api.updateSettings({
      month_start_day: Number(monthStartDay) || 1,
      publish_ha_sensors: publishSensors,
      track_balance: trackBalance,
      sync_interval_seconds: Number(syncInterval) || 60,
    });
    setSavedMsg("Instellingen opgeslagen!");
    onRefresh();
  };

  return (
    <div className="space-y-6">
      {/* Rekeningen */}
      <div className="p-5 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="font-semibold text-base">Rekeningen & gekoppelde personen</h3>
            <p className="text-xs text-slate-500">
              Koppel elke rekening aan 1 persoon of meerdere personen (gezamenlijke rekening).
            </p>
          </div>
          <div className="flex items-center gap-3">
            <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-600 dark:text-slate-300 cursor-pointer px-3 py-1.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/60">
              <input
                type="checkbox"
                checked={trackBalance}
                onChange={(e) => void toggleTrackBalance(e.target.checked)}
                className="rounded border-slate-300"
              />
              Saldo bijhouden
            </label>
            <button
              type="button"
              onClick={onNewAccount}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-sky-500 hover:bg-sky-600 text-white text-xs font-semibold"
            >
              <Plus size={15} /> Rekening
            </button>
          </div>
        </div>

        {accounts.length === 0 ? (
          <p className="text-sm text-slate-500">Nog geen rekeningen aangemaakt.</p>
        ) : (
          <div className="divide-y divide-slate-100 dark:divide-slate-800">
            {accounts.map((acc) => (
              <div key={acc.id} className="py-3 flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-3">
                  <IconBadge icon={acc.icon} color={acc.color} size="md" />
                  <div>
                    <div className="font-semibold text-sm">
                      {acc.name}
                      {acc.iban_last4 ? <span className="text-xs text-slate-500 ml-1.5">•••• {acc.iban_last4}</span> : null}
                    </div>
                    <div className="text-xs text-slate-500 flex items-center gap-1.5 flex-wrap">
                      {trackBalance ? (
                        <span>
                          Saldo: {formatMoney(acc.live_balance !== null ? acc.live_balance : acc.computed_balance, currency)}
                        </span>
                      ) : (
                        <span>{ACCOUNT_TYPE_LABELS[acc.account_type]}</span>
                      )}
                      {acc.persons.length > 0 && (
                        <span>
                          · {acc.persons.map((p) => `${p.name} (${p.share_percentage}%)`).join(", ")}
                        </span>
                      )}
                    </div>
                  </div>
                </div>
                <div className="flex items-center gap-1">
                  <button
                    type="button"
                    onClick={() => onEditAccount(acc)}
                    className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-500"
                  >
                    <Pencil size={15} />
                  </button>
                  <button
                    type="button"
                    onClick={() => deleteAccount(acc.id)}
                    className="p-1.5 rounded-lg hover:bg-rose-50 dark:hover:bg-rose-950/50 text-rose-500"
                  >
                    <Trash2 size={15} />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Personen */}
      <div className="p-5 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-sm space-y-4">
        <div>
          <h3 className="font-semibold text-base">Personen</h3>
          <p className="text-xs text-slate-500">
            Home Assistant personen (`person.*`) worden automatisch gesynchroniseerd; je kan ook handmatig personen toevoegen.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          {persons.map((p) => (
            <div
              key={p.id}
              className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/60 text-xs font-medium"
            >
              {p.avatar_url && <img src={p.avatar_url} alt="" className="w-4 h-4 rounded-full object-cover" />}
              <span>{p.name}</span>
              {p.is_ha_person ? (
                <span className="text-[10px] text-sky-600 dark:text-sky-400 font-semibold">HA</span>
              ) : (
                <button
                  type="button"
                  onClick={() => deletePerson(p.id)}
                  className="text-slate-400 hover:text-rose-500"
                >
                  <Trash2 size={12} />
                </button>
              )}
            </div>
          ))}
        </div>

        <form onSubmit={addPerson} className="flex gap-2 max-w-sm">
          <input
            value={newPersonName}
            onChange={(e) => setNewPersonName(e.target.value)}
            placeholder="Naam extra persoon..."
            className="flex-1 px-3 py-2 text-xs rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800"
          />
          <button
            type="submit"
            className="inline-flex items-center gap-1 px-3 py-2 rounded-xl bg-slate-900 dark:bg-slate-100 text-white dark:text-slate-900 text-xs font-semibold"
          >
            <UserPlus size={14} /> Toevoegen
          </button>
        </form>
      </div>

      {/* Categorieën & Maandbudgetten */}
      <div className="p-5 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-sm space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="font-semibold text-base">Categorieën & Maandbudgetten</h3>
            <p className="text-xs text-slate-500">Stel optioneel per uitgavencategorie een maandbudget in.</p>
          </div>
          <button
            type="button"
            onClick={onNewCategory}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-sky-500 hover:bg-sky-600 text-white text-xs font-semibold"
          >
            <Plus size={15} /> Categorie
          </button>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
          {categories.map((cat) => (
            <div
              key={cat.id}
              className="p-3 rounded-xl border border-slate-200 dark:border-slate-800 flex items-center justify-between gap-2"
            >
              <div className="flex items-center gap-2.5 min-w-0">
                <IconBadge icon={cat.icon} color={cat.color} size="sm" />
                <div className="min-w-0">
                  <div className="text-xs font-semibold truncate">{cat.name}</div>
                  <div className="text-[11px] text-slate-500">
                    {cat.kind === "income" ? "Inkomsten" : cat.kind === "both" ? "Beide" : "Uitgaven"}
                    {cat.monthly_budget !== null ? ` · Budget ${formatMoney(cat.monthly_budget, currency)}` : ""}
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-1 shrink-0">
                <button
                  type="button"
                  onClick={() => onEditCategory(cat)}
                  className="p-1 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-500"
                >
                  <Pencil size={13} />
                </button>
                <button
                  type="button"
                  onClick={() => deleteCategory(cat.id)}
                  className="p-1 rounded-lg hover:bg-rose-50 dark:hover:bg-rose-950/50 text-rose-500"
                >
                  <Trash2 size={13} />
                </button>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* App Instellingen & Backup */}
      <div className="p-5 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-sm space-y-4">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <h3 className="font-semibold text-base">App-instellingen & Backup</h3>
          <a
            href="./api/settings/backup"
            download="huishoudboekje-backup.json"
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-slate-200 dark:border-slate-700 text-xs font-semibold hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <Download size={14} /> JSON Backup downloaden
          </a>
        </div>

        <form onSubmit={saveAppSettings} className="grid grid-cols-1 sm:grid-cols-3 gap-4 items-end">
          <div>
            <label className="block text-xs font-medium text-slate-500 mb-1">
              Startdag van budgetmaand (1 = kalendermaand, bijv. 25 = salaris)
            </label>
            <input
              type="number"
              min={1}
              max={28}
              value={monthStartDay}
              onChange={(e) => setMonthStartDay(e.target.value)}
              className="w-full px-3 py-2 text-sm rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 tabular-nums"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-500 mb-1">Entity sync-interval (seconden)</label>
            <input
              type="number"
              min={10}
              max={3600}
              value={syncInterval}
              onChange={(e) => setSyncInterval(e.target.value)}
              className="w-full px-3 py-2 text-sm rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 tabular-nums"
            />
          </div>
          <label className="flex items-center gap-2 text-sm pb-2 cursor-pointer">
            <input
              type="checkbox"
              checked={publishSensors}
              onChange={(e) => setPublishSensors(e.target.checked)}
              className="rounded border-slate-300"
            />
            Sensoren pushen naar Home Assistant
          </label>
          <label className="flex items-center gap-2 text-sm cursor-pointer sm:col-span-3">
            <input
              type="checkbox"
              checked={trackBalance}
              onChange={(e) => setTrackBalance(e.target.checked)}
              className="rounded border-slate-300"
            />
            Saldo bijhouden (startsaldo en live saldo per rekening tonen)
          </label>
          <div className="sm:col-span-3 flex items-center gap-3">
            <button
              type="submit"
              className="px-4 py-2 rounded-xl bg-sky-500 hover:bg-sky-600 text-white text-xs font-semibold"
            >
              Instellingen opslaan
            </button>
            {savedMsg && <span className="text-xs text-emerald-600 dark:text-emerald-400">{savedMsg}</span>}
          </div>
        </form>
      </div>
    </div>
  );
}
