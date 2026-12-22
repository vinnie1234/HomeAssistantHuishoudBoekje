import { useState } from "react";
import { X } from "lucide-react";
import { api } from "../api";
import type { Account, Category, Person, Transaction, TransactionKind, TransactionStatus } from "../types";

export function TransactionModal({
  transaction,
  accounts,
  categories,
  persons,
  defaultKind = "expense",
  onClose,
  onSaved,
}: {
  transaction: Transaction | null;
  accounts: Account[];
  categories: Category[];
  persons: Person[];
  defaultKind?: TransactionKind;
  onClose: () => void;
  onSaved: () => void;
}) {
  const todayIso = new Date().toISOString().slice(0, 10);
  const [kind, setKind] = useState<TransactionKind>(transaction?.kind ?? defaultKind);
  const [name, setName] = useState(transaction?.name ?? "");
  const [amount, setAmount] = useState(transaction ? String(transaction.amount) : "");
  const [date, setDate] = useState(transaction?.date ?? todayIso);
  const [accountId, setAccountId] = useState(transaction?.account_id ?? accounts[0]?.id ?? "");
  const [toAccountId, setToAccountId] = useState(transaction?.to_account_id ?? accounts[1]?.id ?? "");
  const [categoryId, setCategoryId] = useState(transaction?.category_id ?? "");
  const [personId, setPersonId] = useState(transaction?.person_id ?? "");
  const [status, setStatus] = useState<TransactionStatus>(transaction?.status ?? "booked");
  const [notes, setNotes] = useState(transaction?.notes ?? "");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const filteredCategories = categories.filter((c) => c.kind === "both" || c.kind === kind);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!accountId) {
      setError("Maak eerst een rekening aan bij Instellingen.");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      if (transaction?.is_virtual && transaction.recurring_rule_id && transaction.occurrence_date) {
        await api.overrideOccurrence({
          recurring_rule_id: transaction.recurring_rule_id,
          occurrence_date: transaction.occurrence_date,
          status,
          amount: Number(amount),
          date,
          notes: notes.trim() || undefined,
        });
      } else if (transaction) {
        await api.updateTransaction(transaction.id, {
          name: name.trim(),
          kind,
          amount: Number(amount),
          date,
          account_id: accountId,
          to_account_id: kind === "transfer" ? toAccountId || null : null,
          category_id: kind === "transfer" ? null : categoryId || null,
          person_id: personId || null,
          status,
          notes: notes.trim() || null,
        });
      } else {
        await api.createTransaction({
          name: name.trim(),
          kind,
          amount: Number(amount),
          date,
          account_id: accountId,
          to_account_id: kind === "transfer" ? toAccountId || null : null,
          category_id: kind === "transfer" ? null : categoryId || null,
          person_id: personId || null,
          status,
          notes: notes.trim() || null,
        });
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
          <h3 className="text-lg font-semibold">
            {transaction?.is_virtual
              ? "Terugkerende boeking (deze maand) aanpassen"
              : transaction
                ? "Transactie bewerken"
                : "Nieuwe transactie"}
          </h3>
          <button type="button" onClick={onClose} className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800">
            <X size={18} />
          </button>
        </div>

        <form onSubmit={submit} className="space-y-4">
          {error && <div className="p-3 rounded-lg bg-red-50 dark:bg-red-950/40 text-red-700 dark:text-red-300 text-sm">{error}</div>}

          {!transaction?.is_virtual && (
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
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="sm:col-span-2">
              <label className="block text-xs font-medium text-slate-500 mb-1">Omschrijving</label>
              <input
                required
                disabled={Boolean(transaction?.is_virtual)}
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="bijv. Albert Heijn, Salaris, Tankbeurt"
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 disabled:opacity-60"
              />
            </div>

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
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 tabular-nums"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">Datum</label>
              <input
                required
                type="date"
                value={date}
                onChange={(e) => setDate(e.target.value)}
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">
                {kind === "transfer" ? "Van rekening" : "Rekening"}
              </label>
              <select
                required
                disabled={Boolean(transaction?.is_virtual)}
                value={accountId}
                onChange={(e) => setAccountId(e.target.value)}
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 disabled:opacity-60"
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
                  disabled={Boolean(transaction?.is_virtual)}
                  value={categoryId}
                  onChange={(e) => setCategoryId(e.target.value)}
                  className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 disabled:opacity-60"
                >
                  <option value="">Geen categorie</option>
                  {filteredCategories.map((c) => (
                    <option key={c.id} value={c.id}>{c.name}</option>
                  ))}
                </select>
              </div>
            )}

            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">Persoon (optioneel)</label>
              <select
                disabled={Boolean(transaction?.is_virtual)}
                value={personId}
                onChange={(e) => setPersonId(e.target.value)}
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 disabled:opacity-60"
              >
                <option value="">Automatisch via rekening</option>
                {persons.map((p) => (
                  <option key={p.id} value={p.id}>{p.name}</option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">Status</label>
              <select
                value={status}
                onChange={(e) => setStatus(e.target.value as TransactionStatus)}
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800"
              >
                <option value="booked">Geboekt / Betaald</option>
                <option value="planned">Gepland / Verwacht</option>
                {transaction?.is_virtual && <option value="skipped">Overslaan deze maand</option>}
              </select>
            </div>

            <div className="sm:col-span-2">
              <label className="block text-xs font-medium text-slate-500 mb-1">Notities (optioneel)</label>
              <input
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Extra toelichting..."
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800"
              />
            </div>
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
