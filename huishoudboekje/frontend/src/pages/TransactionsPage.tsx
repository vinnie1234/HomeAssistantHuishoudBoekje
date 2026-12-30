import { useMemo, useState } from "react";
import { ChevronLeft, ChevronRight, Download, FileText, Pencil, Plus, Search, Trash2, Upload } from "lucide-react";
import { api, formatDateNl, formatMoney, formatMonthLabel } from "../api";
import type { Account, Category, Person, Transaction } from "../types";
import { IconBadge } from "../components/IconBadge";

export function TransactionsPage({
  transactions,
  accounts,
  categories,
  persons,
  monthKey,
  currency,
  onChangeMonth,
  onNewTransaction,
  onEditTransaction,
  onOpenCsvImport,
  onOpenPdfImport,
  onRefresh,
}: {
  transactions: Transaction[];
  accounts: Account[];
  categories: Category[];
  persons: Person[];
  monthKey: string;
  currency: string;
  onChangeMonth: (delta: number) => void;
  onNewTransaction: () => void;
  onEditTransaction: (tx: Transaction) => void;
  onOpenCsvImport: () => void;
  onOpenPdfImport: () => void;
  onRefresh: () => void;
}) {
  const [search, setSearch] = useState("");
  const [accountId, setAccountId] = useState("");
  const [personId, setPersonId] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [kind, setKind] = useState("");

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return transactions.filter((tx) => {
      if (accountId && tx.account_id !== accountId && tx.to_account_id !== accountId) return false;
      if (categoryId && tx.category_id !== categoryId) return false;
      if (kind && tx.kind !== kind) return false;
      if (personId) {
        const acc = accounts.find((a) => a.id === tx.account_id);
        const accMatches = acc?.persons.some((p) => p.person_id === personId);
        if (!accMatches) return false;
        if (tx.person_id && tx.person_id !== personId) return false;
      }
      if (q) {
        const hay = `${tx.name} ${tx.notes ?? ""} ${tx.account_name ?? ""} ${tx.category_name ?? ""}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [transactions, accounts, search, accountId, personId, categoryId, kind]);

  const remove = async (tx: Transaction) => {
    if (tx.is_virtual) {
      if (!tx.recurring_rule_id || !tx.occurrence_date) return;
      await api.overrideOccurrence({
        recurring_rule_id: tx.recurring_rule_id,
        occurrence_date: tx.occurrence_date,
        status: "skipped",
        amount: tx.amount,
        date: tx.date,
      });
    } else {
      await api.deleteTransaction(tx.id);
    }
    onRefresh();
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => onChangeMonth(-1)}
            className="p-2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900"
          >
            <ChevronLeft size={18} />
          </button>
          <span className="px-4 py-2 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-sm font-bold capitalize">
            {formatMonthLabel(monthKey)}
          </span>
          <button
            type="button"
            onClick={() => onChangeMonth(1)}
            className="p-2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900"
          >
            <ChevronRight size={18} />
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <a
            href={`./api/transactions/export.csv?month=${encodeURIComponent(monthKey)}`}
            className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-semibold rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <Download size={14} /> CSV Export
          </a>
          <button
            type="button"
            onClick={onOpenPdfImport}
            className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-semibold rounded-xl border border-sky-200 dark:border-sky-800 bg-sky-50 dark:bg-sky-950/60 text-sky-700 dark:text-sky-300 hover:bg-sky-100 dark:hover:bg-sky-900/70"
          >
            <FileText size={14} /> Rabobank PDF
          </button>
          <button
            type="button"
            onClick={onOpenCsvImport}
            className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-semibold rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <Upload size={14} /> CSV Import
          </button>
          <button
            type="button"
            onClick={onNewTransaction}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-semibold rounded-xl bg-sky-500 hover:bg-sky-600 text-white"
          >
            <Plus size={15} /> Nieuwe boeking
          </button>
        </div>
      </div>

      {/* Filters */}
      <div className="p-3 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-2">
        <div className="relative">
          <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Zoek omschrijving..."
            className="w-full pl-9 pr-3 py-2 text-xs rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800"
          />
        </div>
        <select
          value={accountId}
          onChange={(e) => setAccountId(e.target.value)}
          className="px-3 py-2 text-xs rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800"
        >
          <option value="">Alle rekeningen</option>
          {accounts.map((a) => (
            <option key={a.id} value={a.id}>{a.name}</option>
          ))}
        </select>
        <select
          value={personId}
          onChange={(e) => setPersonId(e.target.value)}
          className="px-3 py-2 text-xs rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800"
        >
          <option value="">Alle personen</option>
          {persons.map((p) => (
            <option key={p.id} value={p.id}>{p.name}</option>
          ))}
        </select>
        <select
          value={categoryId}
          onChange={(e) => setCategoryId(e.target.value)}
          className="px-3 py-2 text-xs rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800"
        >
          <option value="">Alle categorieën</option>
          {categories.map((c) => (
            <option key={c.id} value={c.id}>{c.name}</option>
          ))}
        </select>
        <select
          value={kind}
          onChange={(e) => setKind(e.target.value)}
          className="px-3 py-2 text-xs rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800"
        >
          <option value="">Alle types</option>
          <option value="expense">Uitgaven</option>
          <option value="income">Inkomsten</option>
          <option value="transfer">Overboekingen</option>
        </select>
      </div>

      {/* List */}
      <div className="rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 overflow-hidden shadow-sm">
        {filtered.length === 0 ? (
          <div className="p-10 text-center text-sm text-slate-500">Geen transacties gevonden voor deze selectie.</div>
        ) : (
          <div className="divide-y divide-slate-100 dark:divide-slate-800">
            {filtered.map((tx) => (
              <div
                key={tx.id}
                className="px-4 py-3 flex items-center justify-between gap-3 hover:bg-slate-50 dark:hover:bg-slate-800/40"
              >
                <div className="flex items-center gap-3 min-w-0">
                  <IconBadge icon={tx.category_icon} color={tx.category_color} size="md" />
                  <div className="min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="font-medium text-sm truncate">{tx.name}</span>
                      {tx.source === "entity" && (
                        <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-purple-100 dark:bg-purple-950 text-purple-700 dark:text-purple-300">
                          Entity
                        </span>
                      )}
                      {tx.source === "recurring" && (
                        <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-sky-100 dark:bg-sky-950 text-sky-700 dark:text-sky-300">
                          Terugkerend
                        </span>
                      )}
                      {tx.source === "pdf_import" && (
                        <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-indigo-100 dark:bg-indigo-950 text-indigo-700 dark:text-indigo-300">
                          PDF
                        </span>
                      )}
                      {tx.status === "planned" && (
                        <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-amber-100 dark:bg-amber-950 text-amber-700 dark:text-amber-300">
                          Gepland
                        </span>
                      )}
                    </div>
                    <div className="text-xs text-slate-500 truncate">
                      {formatDateNl(tx.date)} · {tx.account_name}
                      {tx.to_account_name ? ` → ${tx.to_account_name}` : ""}
                      {tx.category_name ? ` · ${tx.category_name}` : ""}
                      {tx.person_name ? ` · ${tx.person_name}` : ""}
                    </div>
                  </div>
                </div>

                <div className="flex items-center gap-3 shrink-0">
                  <span
                    className={`text-sm font-bold tabular-nums ${
                      tx.kind === "income"
                        ? "text-emerald-600 dark:text-emerald-400"
                        : tx.kind === "transfer"
                          ? "text-sky-600 dark:text-sky-400"
                          : "text-slate-900 dark:text-slate-100"
                    }`}
                  >
                    {tx.kind === "income" ? "+" : tx.kind === "expense" ? "-" : ""}
                    {formatMoney(tx.amount, currency)}
                  </span>
                  <button
                    type="button"
                    onClick={() => onEditTransaction(tx)}
                    title="Bewerken"
                    className="p-1.5 rounded-lg hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-500"
                  >
                    <Pencil size={15} />
                  </button>
                  <button
                    type="button"
                    onClick={() => remove(tx)}
                    title={tx.is_virtual ? "Deze maand overslaan" : "Verwijderen"}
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
    </div>
  );
}
