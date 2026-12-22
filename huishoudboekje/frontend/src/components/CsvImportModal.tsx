import { useState } from "react";
import { X } from "lucide-react";
import { api } from "../api";
import type { Account, Category, HaEntity, Person } from "../types";

export function CsvImportModal({
  accounts,
  categories,
  onClose,
  onImported,
}: {
  accounts: Account[];
  categories: Category[];
  persons?: Person[];
  onClose: () => void;
  onImported: () => void;
}) {
  const [content, setContent] = useState("");
  const [preview, setPreview] = useState<{
    headers: string[];
    row_count: number;
    sample_rows: Record<string, string>[];
    suggested_mapping: Record<string, string | null>;
  } | null>(null);
  const [accountId, setAccountId] = useState(accounts[0]?.id ?? "");
  const [defaultCategoryId, setDefaultCategoryId] = useState("");
  const [dateCol, setDateCol] = useState("");
  const [nameCol, setNameCol] = useState("");
  const [amountCol, setAmountCol] = useState("");
  const [directionCol, setDirectionCol] = useState("");
  const [notesCol, setNotesCol] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadCsv = async (text: string) => {
    setContent(text);
    setError(null);
    if (!text.trim()) {
      setPreview(null);
      return;
    }
    try {
      const p = await api.previewCsv(text);
      setPreview(p);
      setDateCol(p.suggested_mapping.date ?? p.headers[0] ?? "");
      setNameCol(p.suggested_mapping.name ?? p.headers[1] ?? "");
      setAmountCol(p.suggested_mapping.amount ?? p.headers[2] ?? "");
      setDirectionCol(p.suggested_mapping.direction ?? "");
      setNotesCol(p.suggested_mapping.notes ?? "");
    } catch (err) {
      setError(err instanceof Error ? err.message : "CSV kon niet gelezen worden");
    }
  };

  const handleFile = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => loadCsv(String(reader.result ?? ""));
    reader.readAsText(file, "utf-8");
  };

  const commit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!accountId || !dateCol || !nameCol || !amountCol) return;
    setLoading(true);
    setError(null);
    try {
      await api.commitCsv({
        content,
        account_id: accountId,
        date_col: dateCol,
        name_col: nameCol,
        amount_col: amountCol,
        direction_col: directionCol || null,
        notes_col: notesCol || null,
        default_category_id: defaultCategoryId || null,
      });
      onImported();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Importeren mislukt");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 overflow-y-auto">
      <div className="w-full max-w-2xl rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-2xl p-6 my-8">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-lg font-semibold">Bank-CSV importeren (ING / Rabobank / ABN / Algemeen)</h3>
          <button type="button" onClick={onClose} className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800">
            <X size={18} />
          </button>
        </div>

        <form onSubmit={commit} className="space-y-4">
          {error && <div className="p-3 rounded-lg bg-red-50 dark:bg-red-950/40 text-red-700 dark:text-red-300 text-sm">{error}</div>}

          <div>
            <label className="block text-xs font-medium text-slate-500 mb-1">Kies een CSV-bestand</label>
            <input
              type="file"
              accept=".csv,text/csv"
              onChange={handleFile}
              className="block w-full text-sm file:mr-3 file:py-2 file:px-4 file:rounded-lg file:border-0 file:bg-sky-50 file:text-sky-700 dark:file:bg-sky-950 dark:file:text-sky-300 file:font-medium"
            />
          </div>

          {preview && (
            <>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-slate-500 mb-1">Rekening</label>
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
                <div>
                  <label className="block text-xs font-medium text-slate-500 mb-1">Standaardcategorie (optioneel)</label>
                  <select
                    value={defaultCategoryId}
                    onChange={(e) => setDefaultCategoryId(e.target.value)}
                    className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800"
                  >
                    <option value="">Geen standaardcategorie</option>
                    {categories.map((c) => (
                      <option key={c.id} value={c.id}>{c.name}</option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
                {[
                  { label: "Datum kolom", val: dateCol, set: setDateCol, req: true },
                  { label: "Omschrijving kolom", val: nameCol, set: setNameCol, req: true },
                  { label: "Bedrag kolom", val: amountCol, set: setAmountCol, req: true },
                  { label: "Af/Bij kolom (optioneel)", val: directionCol, set: setDirectionCol, req: false },
                  { label: "Notities kolom (optioneel)", val: notesCol, set: setNotesCol, req: false },
                ].map((m) => (
                  <div key={m.label}>
                    <label className="block text-xs font-medium text-slate-500 mb-1">{m.label}</label>
                    <select
                      required={m.req}
                      value={m.val}
                      onChange={(e) => m.set(e.target.value)}
                      className="w-full px-2.5 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800"
                    >
                      {!m.req && <option value="">Niet gebruiken</option>}
                      {preview.headers.map((h) => (
                        <option key={h} value={h}>{h}</option>
                      ))}
                    </select>
                  </div>
                ))}
              </div>

              <div className="text-xs text-slate-500">
                Gevonden rijen (voorbeeld): {preview.row_count} regels gedetecteerd.
              </div>
            </>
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
              disabled={!preview || loading}
              className="px-4 py-2 text-sm font-semibold rounded-lg bg-sky-500 hover:bg-sky-600 text-white disabled:opacity-50"
            >
              {loading ? "Importeren..." : "Importeer transacties"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// Keep unused HaEntity type import guard clean
export type { HaEntity };
