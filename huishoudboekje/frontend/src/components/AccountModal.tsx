import { useState } from "react";
import { X } from "lucide-react";
import { api } from "../api";
import type { Account, AccountPersonLink, AccountType, HaEntity, Person } from "../types";
import { EntitySelect } from "./EntitySelect";
import { AVAILABLE_ICONS, IconBadge } from "./IconBadge";

const ACCOUNT_TYPES: { value: AccountType; label: string }[] = [
  { value: "checking", label: "Betaalrekening" },
  { value: "savings", label: "Spaarrekening" },
  { value: "creditcard", label: "Creditcard" },
  { value: "cash", label: "Contant" },
];

const COLORS = ["#03a9f4", "#10b981", "#8b5cf6", "#f59e0b", "#ef4444", "#ec4899", "#06b6d4", "#64748b"];

export function AccountModal({
  account,
  persons,
  entities,
  trackBalance,
  onClose,
  onSaved,
  onRefreshEntities,
}: {
  account: Account | null;
  persons: Person[];
  entities: HaEntity[];
  trackBalance: boolean;
  onClose: () => void;
  onSaved: () => void;
  onRefreshEntities: () => void;
}) {
  const [name, setName] = useState(account?.name ?? "");
  const [accountType, setAccountType] = useState<AccountType>(account?.account_type ?? "checking");
  const [ibanLast4, setIbanLast4] = useState(account?.iban_last4 ?? "");
  const [color, setColor] = useState(account?.color ?? "#03a9f4");
  const [icon, setIcon] = useState(account?.icon ?? "landmark");
  const [initialBalance, setInitialBalance] = useState(String(account?.initial_balance ?? 0));
  const [balanceEntityId, setBalanceEntityId] = useState(account?.balance_entity_id ?? "");
  const [linkedPersons, setLinkedPersons] = useState<AccountPersonLink[]>(
    account?.persons.map((p) => ({ person_id: p.person_id, share_percentage: p.share_percentage })) ?? []
  );
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const togglePerson = (personId: string) => {
    setLinkedPersons((prev) => {
      const exists = prev.some((p) => p.person_id === personId);
      const next = exists ? prev.filter((p) => p.person_id !== personId) : [...prev, { person_id: personId, share_percentage: 100 }];
      if (next.length > 0) {
        const even = Math.round((100 / next.length) * 10) / 10;
        return next.map((p) => ({ ...p, share_percentage: even }));
      }
      return next;
    });
  };

  const setShare = (personId: string, pct: number) => {
    setLinkedPersons((prev) =>
      prev.map((p) => (p.person_id === personId ? { ...p, share_percentage: Math.max(0, Math.min(100, pct)) } : p))
    );
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const payload = {
        name: name.trim(),
        account_type: accountType,
        iban_last4: ibanLast4.trim() || null,
        color,
        icon,
        initial_balance: Number(initialBalance) || 0,
        balance_entity_id: balanceEntityId.trim() || null,
        persons: linkedPersons,
      };
      if (account) {
        await api.updateAccount(account.id, payload);
      } else {
        await api.createAccount(payload);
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
      <div className="w-full max-w-lg rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-2xl p-6 my-8">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-lg font-semibold">{account ? "Rekening bewerken" : "Nieuwe rekening"}</h3>
          <button type="button" onClick={onClose} className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800">
            <X size={18} />
          </button>
        </div>

        <form onSubmit={submit} className="space-y-4">
          {error && <div className="p-3 rounded-lg bg-red-50 dark:bg-red-950/40 text-red-700 dark:text-red-300 text-sm">{error}</div>}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="sm:col-span-2">
              <label className="block text-xs font-medium text-slate-500 mb-1">Naam rekening</label>
              <input
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="bijv. Gezamenlijke Betaalrekening"
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">Type</label>
              <select
                value={accountType}
                onChange={(e) => setAccountType(e.target.value as AccountType)}
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800"
              >
                {ACCOUNT_TYPES.map((t) => (
                  <option key={t.value} value={t.value}>{t.label}</option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">Laatste 4 cijfers IBAN (optioneel)</label>
              <input
                value={ibanLast4}
                onChange={(e) => setIbanLast4(e.target.value)}
                placeholder="bijv. 4821"
                maxLength={10}
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-500 mb-1.5">
              Gekoppelde personen (1 of meerdere voor gezamenlijke rekeningen)
            </label>
            {persons.length === 0 ? (
              <p className="text-xs text-slate-500 p-2.5 rounded-lg bg-slate-50 dark:bg-slate-800">
                Nog geen personen gevonden. Voeg bij Instellingen personen toe of synchroniseer met Home Assistant.
              </p>
            ) : (
              <div className="space-y-2">
                <div className="flex flex-wrap gap-2">
                  {persons.map((p) => {
                    const active = linkedPersons.some((lp) => lp.person_id === p.id);
                    return (
                      <button
                        key={p.id}
                        type="button"
                        onClick={() => togglePerson(p.id)}
                        className={`inline-flex items-center gap-2 px-3 py-1.5 rounded-full text-xs font-medium border transition ${
                          active
                            ? "bg-sky-50 dark:bg-sky-950/60 border-sky-500 text-sky-700 dark:text-sky-300"
                            : "border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800"
                        }`}
                      >
                        {p.avatar_url && <img src={p.avatar_url} alt="" className="w-4 h-4 rounded-full object-cover" />}
                        {p.name}
                      </button>
                    );
                  })}
                </div>
                {linkedPersons.length > 1 && (
                  <div className="p-2.5 rounded-lg bg-slate-50 dark:bg-slate-800/70 space-y-1.5">
                    <div className="text-xs font-medium text-slate-500">Verdeling tussen personen (%)</div>
                    {linkedPersons.map((lp) => {
                      const person = persons.find((p) => p.id === lp.person_id);
                      return (
                        <div key={lp.person_id} className="flex items-center justify-between gap-2 text-xs">
                          <span>{person?.name ?? lp.person_id}</span>
                          <div className="flex items-center gap-1">
                            <input
                              type="number"
                              min={0}
                              max={100}
                              step={5}
                              value={lp.share_percentage}
                              onChange={(e) => setShare(lp.person_id, Number(e.target.value))}
                              className="w-16 px-2 py-1 rounded border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-right tabular-nums"
                            />
                            <span>%</span>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            )}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {trackBalance && (
              <div>
                <label className="block text-xs font-medium text-slate-500 mb-1">Startsaldo (€)</label>
                <input
                  type="number"
                  step="0.01"
                  value={initialBalance}
                  onChange={(e) => setInitialBalance(e.target.value)}
                  className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 tabular-nums"
                />
              </div>
            )}
            <div className={trackBalance ? "" : "sm:col-span-2"}>
              <label className="block text-xs font-medium text-slate-500 mb-1">Kleur</label>
              <div className="flex flex-wrap gap-1.5 pt-1">
                {COLORS.map((c) => (
                  <button
                    key={c}
                    type="button"
                    onClick={() => setColor(c)}
                    className={`w-6 h-6 rounded-full border-2 ${color === c ? "border-slate-900 dark:border-white scale-110" : "border-transparent"}`}
                    style={{ backgroundColor: c }}
                  />
                ))}
              </div>
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-500 mb-1">Icoon</label>
            <div className="flex flex-wrap gap-1.5">
              {AVAILABLE_ICONS.slice(0, 12).map((ic) => (
                <button
                  key={ic}
                  type="button"
                  onClick={() => setIcon(ic)}
                  className={`p-1 rounded-xl border ${icon === ic ? "border-sky-500 bg-sky-50 dark:bg-sky-950/40" : "border-transparent hover:bg-slate-100 dark:hover:bg-slate-800"}`}
                >
                  <IconBadge icon={ic} color={color} size="sm" />
                </button>
              ))}
            </div>
          </div>

          {trackBalance && (
            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">
                Live saldo entity uit Home Assistant (optioneel)
              </label>
              <EntitySelect
                entities={entities}
                value={balanceEntityId}
                onChange={setBalanceEntityId}
                onRefresh={onRefreshEntities}
                allowEmpty
                placeholder="Optioneel: bijv. sensor.ing_saldo"
              />
            </div>
          )}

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
