import { useMemo, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  FileText,
  Link2,
  Repeat,
  SkipForward,
  Upload,
  X,
} from "lucide-react";
import { api, formatDateNl, formatMoney } from "../api";
import type {
  Account,
  Category,
  PdfCommitItem,
  PdfCommitResult,
  PdfImportAction,
  PdfImportCandidate,
  PdfImportPreviewResponse,
  Person,
  TransactionKind,
} from "../types";

type FilterTab = "all" | "review" | "new" | "recurring" | "duplicate";

export function PdfImportModal({
  accounts,
  categories,
  persons,
  currency,
  onClose,
  onImported,
}: {
  accounts: Account[];
  categories: Category[];
  persons: Person[];
  currency: string;
  onClose: () => void;
  onImported: () => void;
}) {
  const [preview, setPreview] = useState<PdfImportPreviewResponse | null>(null);
  const [candidates, setCandidates] = useState<PdfImportCandidate[]>([]);
  const [accountId, setAccountId] = useState<string>(accounts[0]?.id ?? "");
  const [saveIbanLast4, setSaveIbanLast4] = useState(true);
  const [filterTab, setFilterTab] = useState<FilterTab>("all");
  const [expandedRows, setExpandedRows] = useState<Record<number, boolean>>({});
  const [uploading, setUploading] = useState(false);
  const [rematching, setRematching] = useState(false);
  const [committing, setCommitting] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<PdfCommitResult | null>(null);

  const selectedAccount = accounts.find((a) => a.id === accountId);
  const canSaveIban = Boolean(
    preview?.metadata.iban_last4 && selectedAccount && !(selectedAccount.iban_last4 ?? "").trim()
  );

  const handleFile = async (file: File | undefined) => {
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".pdf") && file.type !== "application/pdf") {
      setError("Kies een geldig PDF-bestand (.pdf) van de Rabobank.");
      return;
    }
    setUploading(true);
    setError(null);
    setResult(null);
    try {
      const res = await api.previewPdf(file);
      setPreview(res);
      setCandidates(res.candidates);
      setAccountId(res.detected_account_id ?? accounts[0]?.id ?? "");
      setFilterTab("all");
      setExpandedRows({});
    } catch (err) {
      setError(err instanceof Error ? err.message : "PDF kon niet worden verwerkt");
    } finally {
      setUploading(false);
    }
  };

  const handleAccountChange = async (newAccId: string) => {
    setAccountId(newAccId);
    if (!preview) return;
    setRematching(true);
    setError(null);
    try {
      const res = await api.matchPdf({
        account_id: newAccId || null,
        metadata: preview.metadata,
        items: preview.parsed_items,
      });
      setPreview((prev) =>
        prev
          ? {
              ...prev,
              detected_account_id: res.detected_account_id,
              account_match_reason: res.account_match_reason,
              summary: res.summary,
              candidates: res.candidates,
              available_recurring_rules: res.available_recurring_rules,
              nearby_transactions: res.nearby_transactions,
            }
          : null
      );
      setCandidates(res.candidates);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Opnieuw matchen mislukt");
    } finally {
      setRematching(false);
    }
  };

  const updateCandidate = (rowIndex: number, patch: Partial<PdfImportCandidate>) => {
    setCandidates((prev) =>
      prev.map((c) => {
        if (c.row_index !== rowIndex) return c;
        const next = { ...c, ...patch };
        // Clear category_id if switched to transfer
        if (patch.kind === "transfer") {
          next.category_id = null;
        }
        // Recompute review status when user explicitly resolves action, match, or category
        if (
          patch.action !== undefined ||
          patch.matched_recurring !== undefined ||
          patch.existing_transaction_id !== undefined
        ) {
          const missingCat = next.action === "import" && next.kind !== "transfer" && !next.category_id;
          next.needs_review = missingCat;
          next.review_reasons = missingCat ? ["Kies nog een categorie voor deze boeking"] : [];
        } else if (patch.category_id !== undefined || patch.kind !== undefined) {
          const remainingReasons = next.review_reasons.filter(
            (r) => !r.toLowerCase().includes("categorie") && !(patch.kind !== undefined && r.toLowerCase().includes("richting"))
          );
          if (next.action === "import" && next.kind !== "transfer" && !next.category_id) {
            if (!remainingReasons.some((r) => r.toLowerCase().includes("categorie"))) {
              remainingReasons.push("Geen categorie automatisch herkend — kies zelf een categorie");
            }
          }
          next.review_reasons = remainingReasons;
          next.needs_review = remainingReasons.length > 0;
        }
        return next;
      })
    );
  };

  const toggleExpand = (idx: number) => {
    setExpandedRows((prev) => ({ ...prev, [idx]: !prev[idx] }));
  };

  const counts = useMemo(() => {
    let review = 0;
    let newCount = 0;
    let recurring = 0;
    let duplicate = 0;
    let toImport = 0;
    let toMatchRec = 0;
    let toUpdate = 0;
    let toSkip = 0;

    for (const c of candidates) {
      if (c.needs_review) review++;
      if (c.match_status === "new") newCount++;
      if (c.match_status === "recurring_match" || c.action === "match_recurring") recurring++;
      if (c.match_status === "duplicate") duplicate++;

      if (c.action === "import") toImport++;
      else if (c.action === "match_recurring") toMatchRec++;
      else if (c.action === "update_existing") toUpdate++;
      else toSkip++;
    }
    return { review, newCount, recurring, duplicate, toImport, toMatchRec, toUpdate, toSkip };
  }, [candidates]);

  const filteredCandidates = useMemo(() => {
    return candidates.filter((c) => {
      if (filterTab === "review") return c.needs_review;
      if (filterTab === "new") return c.match_status === "new" || (c.action === "import" && !c.needs_review);
      if (filterTab === "recurring") return c.action === "match_recurring" || c.match_status === "recurring_match";
      if (filterTab === "duplicate") return c.action === "skip" || c.match_status === "duplicate";
      return true;
    });
  }, [candidates, filterTab]);

  const commit = async () => {
    if (!accountId) {
      setError("Kies eerst een rekening.");
      return;
    }
    setCommitting(true);
    setError(null);
    try {
      const items: PdfCommitItem[] = candidates.map((c) => ({
        action: c.action,
        date: c.date,
        name: c.name.trim() || "Rabobank boeking",
        kind: c.kind,
        amount: Number(c.amount) || 0,
        account_id: c.account_id || accountId,
        to_account_id: c.kind === "transfer" ? c.to_account_id || null : null,
        category_id: c.kind === "transfer" ? null : c.category_id || null,
        person_id: c.person_id || null,
        notes: c.notes || null,
        recurring_rule_id: c.matched_recurring?.recurring_rule_id ?? null,
        occurrence_date: c.matched_recurring?.occurrence_date ?? null,
        existing_transaction_id: c.existing_transaction_id ?? c.matched_transaction?.id ?? null,
      }));
      const res = await api.commitPdf({
        account_id: accountId,
        iban_last4: preview?.metadata.iban_last4 ?? null,
        save_iban_last4: canSaveIban && saveIbanLast4,
        items,
      });
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Importeren mislukt");
    } finally {
      setCommitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-3 sm:p-4 overflow-y-auto">
      <div className="w-full max-w-5xl rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-2xl flex flex-col max-h-[92vh]">
        {/* Header */}
        <div className="px-6 py-4 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between shrink-0">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-sky-50 dark:bg-sky-950 text-sky-600 dark:text-sky-400 flex items-center justify-center">
              <FileText size={18} />
            </div>
            <div>
              <h3 className="text-base font-bold">Rabobank PDF importeren</h3>
              <p className="text-xs text-slate-500">
                Herkent automatisch transacties, dubbelen, vaste lasten en categorieën
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={result ? onImported : onClose}
            className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <X size={18} />
          </button>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto p-6 space-y-4">
          {error && (
            <div className="p-3 rounded-xl bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-800 text-rose-700 dark:text-rose-300 text-sm flex items-start gap-2">
              <AlertTriangle size={16} className="shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          {result ? (
            <div className="py-8 text-center space-y-4">
              <div className="w-12 h-12 rounded-2xl bg-emerald-100 dark:bg-emerald-950 text-emerald-600 dark:text-emerald-400 mx-auto flex items-center justify-center">
                <CheckCircle2 size={26} />
              </div>
              <div>
                <h4 className="text-lg font-bold">PDF-import voltooid</h4>
                <p className="text-sm text-slate-500 mt-1">Alle geselecteerde wijzigingen zijn verwerkt.</p>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 max-w-xl mx-auto pt-2">
                <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/70">
                  <div className="text-xl font-bold text-emerald-600 dark:text-emerald-400">{result.imported}</div>
                  <div className="text-xs text-slate-500">Nieuw toegevoegd</div>
                </div>
                <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/70">
                  <div className="text-xl font-bold text-sky-600 dark:text-sky-400">{result.matched_recurring}</div>
                  <div className="text-xs text-slate-500">Terugkerend gekoppeld</div>
                </div>
                <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/70">
                  <div className="text-xl font-bold text-amber-600 dark:text-amber-400">{result.updated}</div>
                  <div className="text-xs text-slate-500">Bestaande bijgewerkt</div>
                </div>
                <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/70">
                  <div className="text-xl font-bold text-slate-600 dark:text-slate-300">{result.skipped}</div>
                  <div className="text-xs text-slate-500">Overgeslagen</div>
                </div>
              </div>
              <div className="pt-4">
                <button
                  type="button"
                  onClick={onImported}
                  className="px-6 py-2.5 rounded-xl bg-sky-500 hover:bg-sky-600 text-white text-sm font-semibold"
                >
                  Terug naar transacties
                </button>
              </div>
            </div>
          ) : !preview ? (
            <div className="space-y-4">
              {accounts.length === 0 && (
                <div className="p-3 rounded-xl bg-amber-50 dark:bg-amber-950/40 text-amber-700 dark:text-amber-300 text-xs">
                  Maak eerst minimaal één rekening aan bij Instellingen voordat je transacties kunt opslaan.
                </div>
              )}
              <label
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragOver(true);
                }}
                onDragLeave={() => setDragOver(false)}
                onDrop={(e) => {
                  e.preventDefault();
                  setDragOver(false);
                  void handleFile(e.dataTransfer.files?.[0]);
                }}
                className={`block cursor-pointer rounded-2xl border-2 border-dashed p-10 text-center transition ${
                  dragOver
                    ? "border-sky-500 bg-sky-50/70 dark:bg-sky-950/30"
                    : "border-slate-300 dark:border-slate-700 hover:border-sky-400 hover:bg-slate-50 dark:hover:bg-slate-800/40"
                }`}
              >
                <input
                  type="file"
                  accept=".pdf,application/pdf"
                  className="hidden"
                  onChange={(e) => void handleFile(e.target.files?.[0])}
                />
                <div className="w-12 h-12 rounded-2xl bg-sky-100 dark:bg-sky-950 text-sky-600 dark:text-sky-400 mx-auto flex items-center justify-center mb-3">
                  <Upload size={22} />
                </div>
                <div className="text-sm font-semibold">
                  {uploading ? "PDF wordt geanalyseerd..." : "Sleep je Rabobank PDF hierheen of klik om te kiezen"}
                </div>
                <p className="text-xs text-slate-500 mt-1.5 max-w-md mx-auto">
                  Ondersteunt Rabobank rekeningafschriften en transactieoverzichten (.pdf). Bestaande betalingen en
                  terugkerende posten worden automatisch herkend.
                </p>
              </label>
            </div>
          ) : (
            <>
              {/* Metadata & Account Matching Bar */}
              <div className="p-4 rounded-2xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700/70 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="space-y-0.5">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="text-sm font-bold">{preview.file_name}</span>
                      {preview.metadata.iban && (
                        <span className="px-2 py-0.5 rounded-full text-[11px] font-mono bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700">
                          {preview.metadata.iban}
                        </span>
                      )}
                      {preview.metadata.balance_check_ok === true && (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-100 dark:bg-emerald-950 text-emerald-700 dark:text-emerald-300">
                          <CheckCircle2 size={12} /> Saldocontrole klopt
                        </span>
                      )}
                      {preview.metadata.balance_check_ok === false && (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-amber-100 dark:bg-amber-950 text-amber-700 dark:text-amber-300">
                          <AlertTriangle size={12} /> Saldo wijkt af
                        </span>
                      )}
                    </div>
                    <div className="text-xs text-slate-500 flex flex-wrap gap-x-3 gap-y-0.5">
                      {preview.metadata.period_start && preview.metadata.period_end && (
                        <span>
                          Periode: {formatDateNl(preview.metadata.period_start)} t/m{" "}
                          {formatDateNl(preview.metadata.period_end)}
                        </span>
                      )}
                      {preview.metadata.opening_balance !== null && (
                        <span>Beginsaldo: {formatMoney(preview.metadata.opening_balance, currency)}</span>
                      )}
                      {preview.metadata.closing_balance !== null && (
                        <span>Eindsaldo: {formatMoney(preview.metadata.closing_balance, currency)}</span>
                      )}
                    </div>
                  </div>

                  <label className="text-xs font-semibold text-sky-600 dark:text-sky-400 hover:underline cursor-pointer">
                    <input
                      type="file"
                      accept=".pdf,application/pdf"
                      className="hidden"
                      onChange={(e) => void handleFile(e.target.files?.[0])}
                    />
                    Andere PDF kiezen
                  </label>
                </div>

                {preview.metadata.parser_warnings.length > 0 && (
                  <div className="p-2.5 rounded-xl bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800 text-xs text-amber-800 dark:text-amber-200 space-y-1">
                    {preview.metadata.parser_warnings.map((w, i) => (
                      <div key={i} className="flex items-start gap-1.5">
                        <AlertTriangle size={14} className="shrink-0 mt-0.5" />
                        <span>{w}</span>
                      </div>
                    ))}
                  </div>
                )}

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 items-end">
                  <div>
                    <label className="block text-xs font-medium text-slate-500 mb-1">
                      Rekening ({preview.account_match_reason ?? "kies rekening"})
                    </label>
                    <select
                      value={accountId}
                      disabled={rematching}
                      onChange={(e) => void handleAccountChange(e.target.value)}
                      className="w-full px-3 py-2 text-sm rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900"
                    >
                      <option value="">Kies een rekening...</option>
                      {accounts.map((a) => (
                        <option key={a.id} value={a.id}>
                          {a.name}
                          {a.iban_last4 ? ` (****${a.iban_last4})` : ""}
                        </option>
                      ))}
                    </select>
                  </div>
                  {canSaveIban && (
                    <label className="flex items-center gap-2 text-xs text-slate-600 dark:text-slate-300 pb-2 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={saveIbanLast4}
                        onChange={(e) => setSaveIbanLast4(e.target.checked)}
                        className="rounded border-slate-300"
                      />
                      Koppel IBAN ****{preview.metadata.iban_last4} automatisch aan deze rekening
                    </label>
                  )}
                </div>
              </div>

              {/* Attention callout */}
              {counts.review > 0 && (
                <div className="p-3 rounded-xl bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800/70 flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 text-xs font-medium text-amber-800 dark:text-amber-200">
                    <AlertTriangle size={15} className="shrink-0" />
                    <span>
                      {counts.review} {counts.review === 1 ? "boeking vraagt" : "boekingen vragen"} om controle of
                      handmatige koppeling.
                    </span>
                  </div>
                  {filterTab !== "review" && (
                    <button
                      type="button"
                      onClick={() => setFilterTab("review")}
                      className="px-2.5 py-1 rounded-lg bg-amber-500 hover:bg-amber-600 text-white text-xs font-semibold"
                    >
                      Toon onduidelijke ({counts.review})
                    </button>
                  )}
                </div>
              )}

              {/* Filter Tabs */}
              <div className="flex flex-wrap gap-1.5">
                {(
                  [
                    { id: "all", label: `Alles (${candidates.length})` },
                    { id: "review", label: `Aandacht nodig (${counts.review})`, warn: counts.review > 0 },
                    { id: "new", label: `Nieuw (${counts.newCount})` },
                    { id: "recurring", label: `Terugkerend (${counts.recurring})` },
                    { id: "duplicate", label: `Al aanwezig / Overslaan (${counts.toSkip})` },
                  ] as const
                ).map((t) => (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => setFilterTab(t.id)}
                    className={`px-3 py-1.5 rounded-xl text-xs font-semibold transition ${
                      filterTab === t.id
                        ? "bg-sky-500 text-white"
                        : "warn" in t && t.warn
                          ? "bg-amber-100 dark:bg-amber-950/60 text-amber-800 dark:text-amber-200 hover:bg-amber-200"
                          : "bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-700"
                    }`}
                  >
                    {t.label}
                  </button>
                ))}
              </div>

              {/* Candidate Rows */}
              <div className="space-y-2.5">
                {filteredCandidates.length === 0 ? (
                  <div className="p-8 text-center text-sm text-slate-500 rounded-xl border border-dashed border-slate-200 dark:border-slate-800">
                    Geen transacties in dit filter.
                  </div>
                ) : (
                  filteredCandidates.map((item) => {
                    const isSkipped = item.action === "skip";
                    const isExpanded = Boolean(expandedRows[item.row_index]);
                    const validCats = categories.filter((cat) => cat.kind === "both" || cat.kind === item.kind);

                    return (
                      <div
                        key={item.row_index}
                        className={`rounded-2xl border p-3.5 transition space-y-2.5 ${
                          item.needs_review
                            ? "border-amber-300 dark:border-amber-700 bg-amber-50/40 dark:bg-amber-950/15"
                            : isSkipped
                              ? "border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-800/30 opacity-80"
                              : "border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900"
                        }`}
                      >
                        {/* Top status & quick match strip */}
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex items-center gap-2 flex-wrap">
                            {item.action === "skip" ? (
                              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-slate-200 dark:bg-slate-700 text-slate-700 dark:text-slate-200">
                                <SkipForward size={12} /> Overgeslagen
                              </span>
                            ) : item.action === "match_recurring" ? (
                              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-sky-100 dark:bg-sky-950 text-sky-700 dark:text-sky-300">
                                <Repeat size={12} /> Gekoppeld:{" "}
                                {item.matched_recurring?.rule_name ?? "Terugkerend"}
                              </span>
                            ) : item.action === "update_existing" ? (
                              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-amber-100 dark:bg-amber-950 text-amber-700 dark:text-amber-300">
                                <Link2 size={12} /> Bestaande bijwerken
                              </span>
                            ) : (
                              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-100 dark:bg-emerald-950 text-emerald-700 dark:text-emerald-300">
                                <CheckCircle2 size={12} /> Nieuw
                              </span>
                            )}

                            {item.kind === "transfer" && (
                              <span className="px-2 py-0.5 rounded-full text-[11px] font-semibold bg-indigo-100 dark:bg-indigo-950 text-indigo-700 dark:text-indigo-300">
                                Eigen overboeking
                              </span>
                            )}

                            {item.matched_transaction && item.match_status === "duplicate" && (
                              <span className="text-xs text-slate-500">
                                Komt overeen met: <strong>{item.matched_transaction.name}</strong> (
                                {formatDateNl(item.matched_transaction.date)},{" "}
                                {formatMoney(item.matched_transaction.amount, currency)})
                              </span>
                            )}

                            {item.category_reason && item.action === "import" && item.kind !== "transfer" && (
                              <span className="text-[11px] text-slate-500">{item.category_reason}</span>
                            )}
                          </div>

                          <div className="flex items-center gap-2">
                            <select
                              value={item.action}
                              onChange={(e) =>
                                updateCandidate(item.row_index, {
                                  action: e.target.value as PdfImportAction,
                                })
                              }
                              className="px-2.5 py-1 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800"
                            >
                              <option value="import">Toevoegen</option>
                              <option value="skip">Overslaan (duplicaat)</option>
                              {item.matched_recurring && (
                                <option value="match_recurring">Koppelen aan terugkerend</option>
                              )}
                              {(item.existing_transaction_id || item.matched_transaction || item.possible_duplicates.length > 0) && (
                                <option value="update_existing">Bestaande bijwerken</option>
                              )}
                            </select>
                            <button
                              type="button"
                              onClick={() => toggleExpand(item.row_index)}
                              className="inline-flex items-center gap-1 px-2 py-1 text-xs rounded-lg border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-600 dark:text-slate-300"
                            >
                              {isExpanded ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
                              Details / Matchen
                            </button>
                          </div>
                        </div>

                        {/* Ambiguity / review reasons + quick resolution buttons */}
                        {item.review_reasons.length > 0 && (
                          <div className="p-2.5 rounded-xl bg-amber-100/70 dark:bg-amber-950/50 text-xs text-amber-900 dark:text-amber-200 space-y-2">
                            <div className="space-y-0.5">
                              {item.review_reasons.map((reason, rIdx) => (
                                <div key={rIdx} className="flex items-start gap-1.5">
                                  <AlertTriangle size={13} className="shrink-0 mt-0.5" />
                                  <span>{reason}</span>
                                </div>
                              ))}
                            </div>
                            <div className="flex flex-wrap gap-1.5">
                              {item.possible_duplicates.map((dup) => (
                                <div key={dup.id} className="flex flex-wrap gap-1.5">
                                  <button
                                    type="button"
                                    onClick={() =>
                                      updateCandidate(item.row_index, {
                                        action: "skip",
                                        matched_transaction: dup,
                                      })
                                    }
                                    className="px-2.5 py-1 rounded-lg bg-white dark:bg-slate-900 border border-amber-300 dark:border-amber-700 font-semibold hover:bg-amber-50"
                                  >
                                    Is dezelfde → Overslaan
                                  </button>
                                  <button
                                    type="button"
                                    onClick={() =>
                                      updateCandidate(item.row_index, {
                                        action: "update_existing",
                                        existing_transaction_id: dup.id,
                                        matched_transaction: dup,
                                      })
                                    }
                                    className="px-2.5 py-1 rounded-lg bg-white dark:bg-slate-900 border border-amber-300 dark:border-amber-700 font-semibold hover:bg-amber-50"
                                  >
                                    Bestaande '{dup.name}' bijwerken
                                  </button>
                                  <button
                                    type="button"
                                    onClick={() =>
                                      updateCandidate(item.row_index, {
                                        action: "import",
                                      })
                                    }
                                    className="px-2.5 py-1 rounded-lg bg-sky-500 text-white font-semibold hover:bg-sky-600"
                                  >
                                    Toch als nieuw toevoegen
                                  </button>
                                </div>
                              ))}

                              {item.possible_recurring.map((rec) => (
                                <div key={`${rec.recurring_rule_id}:${rec.occurrence_date}`} className="flex flex-wrap gap-1.5">
                                  <button
                                    type="button"
                                    onClick={() =>
                                      updateCandidate(item.row_index, {
                                        action: "match_recurring",
                                        matched_recurring: rec,
                                        category_id: rec.category_id ?? item.category_id,
                                        person_id: rec.person_id ?? item.person_id,
                                      })
                                    }
                                    className="px-2.5 py-1 rounded-lg bg-sky-500 text-white font-semibold hover:bg-sky-600"
                                  >
                                    Koppel aan '{rec.rule_name}'
                                  </button>
                                  <button
                                    type="button"
                                    onClick={() => updateCandidate(item.row_index, { action: "import" })}
                                    className="px-2.5 py-1 rounded-lg bg-white dark:bg-slate-900 border border-amber-300 dark:border-amber-700 font-semibold hover:bg-amber-50"
                                  >
                                    Als losse boeking toevoegen
                                  </button>
                                </div>
                              ))}
                            </div>
                          </div>
                        )}

                        {/* Editable Fields */}
                        <div className="grid grid-cols-1 sm:grid-cols-12 gap-2 items-center">
                          <div className="sm:col-span-2">
                            <input
                              type="date"
                              value={item.date}
                              disabled={isSkipped}
                              onChange={(e) => updateCandidate(item.row_index, { date: e.target.value })}
                              className="w-full px-2.5 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 disabled:opacity-60"
                            />
                          </div>

                          <div className="sm:col-span-3">
                            <input
                              type="text"
                              value={item.name}
                              disabled={isSkipped}
                              onChange={(e) => updateCandidate(item.row_index, { name: e.target.value })}
                              className="w-full px-2.5 py-1.5 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 disabled:opacity-60"
                            />
                          </div>

                          <div className="sm:col-span-2">
                            <select
                              value={item.kind}
                              disabled={isSkipped}
                              onChange={(e) =>
                                updateCandidate(item.row_index, { kind: e.target.value as TransactionKind })
                              }
                              className="w-full px-2 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 disabled:opacity-60"
                            >
                              <option value="expense">Uitgave (-)</option>
                              <option value="income">Inkomst (+)</option>
                              <option value="transfer">Overboeking (⇄)</option>
                            </select>
                          </div>

                          <div className="sm:col-span-2">
                            <input
                              type="number"
                              step="0.01"
                              min={0}
                              value={item.amount}
                              disabled={isSkipped}
                              onChange={(e) =>
                                updateCandidate(item.row_index, { amount: Number(e.target.value) || 0 })
                              }
                              className={`w-full px-2.5 py-1.5 text-xs font-bold tabular-nums text-right rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 disabled:opacity-60 ${
                                item.kind === "income"
                                  ? "text-emerald-600 dark:text-emerald-400"
                                  : item.kind === "transfer"
                                    ? "text-sky-600 dark:text-sky-400"
                                    : ""
                              }`}
                            />
                          </div>

                          <div className="sm:col-span-3">
                            {item.kind === "transfer" ? (
                              <select
                                value={item.to_account_id ?? ""}
                                disabled={isSkipped}
                                onChange={(e) =>
                                  updateCandidate(item.row_index, { to_account_id: e.target.value || null })
                                }
                                className="w-full px-2 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 disabled:opacity-60"
                              >
                                <option value="">Kies doelrekening...</option>
                                {accounts
                                  .filter((a) => a.id !== (item.account_id ?? accountId))
                                  .map((a) => (
                                    <option key={a.id} value={a.id}>
                                      → {a.name}
                                    </option>
                                  ))}
                              </select>
                            ) : (
                              <select
                                value={item.category_id ?? ""}
                                disabled={isSkipped}
                                onChange={(e) =>
                                  updateCandidate(item.row_index, { category_id: e.target.value || null })
                                }
                                className={`w-full px-2 py-1.5 text-xs rounded-lg border bg-white dark:bg-slate-800 disabled:opacity-60 ${
                                  !isSkipped && !item.category_id
                                    ? "border-amber-400 dark:border-amber-600"
                                    : "border-slate-200 dark:border-slate-700"
                                }`}
                              >
                                <option value="">Kies categorie...</option>
                                {validCats.map((c) => (
                                  <option key={c.id} value={c.id}>
                                    {c.name}
                                  </option>
                                ))}
                              </select>
                            )}
                          </div>
                        </div>

                        {/* Expanded Manual Matching & Raw Bank Details */}
                        {isExpanded && (
                          <div className="pt-2 border-t border-slate-200/70 dark:border-slate-700/60 space-y-2.5 text-xs">
                            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                              <div>
                                <label className="block text-[11px] text-slate-500 mb-1">
                                  Handmatig koppelen aan terugkerende post
                                </label>
                                <select
                                  value={
                                    item.action === "match_recurring"
                                      ? item.matched_recurring?.recurring_rule_id ?? ""
                                      : ""
                                  }
                                  onChange={(e) => {
                                    const rid = e.target.value;
                                    if (!rid) {
                                      updateCandidate(item.row_index, {
                                        action: "import",
                                        matched_recurring: null,
                                      });
                                      return;
                                    }
                                    const rule = preview.available_recurring_rules.find((r) => r.id === rid);
                                    if (rule) {
                                      updateCandidate(item.row_index, {
                                        action: "match_recurring",
                                        kind: rule.kind,
                                        category_id: rule.category_id ?? item.category_id,
                                        person_id: rule.person_id ?? item.person_id,
                                        matched_recurring: {
                                          recurring_rule_id: rule.id,
                                          rule_name: rule.name,
                                          occurrence_date: item.date,
                                          expected_amount: rule.effective_amount,
                                          kind: rule.kind,
                                        },
                                      });
                                    }
                                  }}
                                  className="w-full px-2 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800"
                                >
                                  <option value="">Geen terugkerende koppeling</option>
                                  {preview.available_recurring_rules.map((r) => (
                                    <option key={r.id} value={r.id}>
                                      {r.name} ({formatMoney(r.effective_amount, currency)})
                                    </option>
                                  ))}
                                </select>
                              </div>

                              <div>
                                <label className="block text-[11px] text-slate-500 mb-1">
                                  Of matchen met bestaande boeking
                                </label>
                                <select
                                  value={
                                    item.action === "update_existing"
                                      ? item.existing_transaction_id ?? ""
                                      : ""
                                  }
                                  onChange={(e) => {
                                    const tid = e.target.value;
                                    if (!tid) {
                                      updateCandidate(item.row_index, {
                                        action: "import",
                                        existing_transaction_id: null,
                                      });
                                      return;
                                    }
                                    const found = preview.nearby_transactions.find((t) => t.id === tid);
                                    updateCandidate(item.row_index, {
                                      action: "update_existing",
                                      existing_transaction_id: tid,
                                      matched_transaction: found
                                        ? {
                                            id: found.id,
                                            date: found.date,
                                            name: found.name,
                                            amount: found.amount,
                                            kind: found.kind,
                                            source: found.source,
                                            account_name: found.account_name,
                                          }
                                        : item.matched_transaction,
                                    });
                                  }}
                                  className="w-full px-2 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800"
                                >
                                  <option value="">Kies bestaande boeking...</option>
                                  {preview.nearby_transactions.map((t) => (
                                    <option key={t.id} value={t.id}>
                                      {formatDateNl(t.date)} · {t.name} ({formatMoney(t.amount, currency)})
                                    </option>
                                  ))}
                                </select>
                              </div>

                              <div>
                                <label className="block text-[11px] text-slate-500 mb-1">Persoon (optioneel)</label>
                                <select
                                  value={item.person_id ?? ""}
                                  onChange={(e) =>
                                    updateCandidate(item.row_index, { person_id: e.target.value || null })
                                  }
                                  className="w-full px-2 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800"
                                >
                                  <option value="">Automatisch via rekening</option>
                                  {persons.map((p) => (
                                    <option key={p.id} value={p.id}>
                                      {p.name}
                                    </option>
                                  ))}
                                </select>
                              </div>
                            </div>

                            <div>
                              <label className="block text-[11px] text-slate-500 mb-1">Notities</label>
                              <input
                                type="text"
                                value={item.notes ?? ""}
                                onChange={(e) => updateCandidate(item.row_index, { notes: e.target.value || null })}
                                className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800"
                              />
                            </div>

                            <div className="p-2 rounded-lg bg-slate-100 dark:bg-slate-800/80 font-mono text-[11px] text-slate-600 dark:text-slate-300 whitespace-pre-wrap">
                              {item.raw_description}
                            </div>
                          </div>
                        )}
                      </div>
                    );
                  })
                )}
              </div>
            </>
          )}
        </div>

        {/* Footer */}
        {!result && (
          <div className="px-6 py-4 border-t border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-3 shrink-0 bg-slate-50/70 dark:bg-slate-900">
            <div className="text-xs text-slate-500">
              {preview ? (
                <span>
                  <strong>{counts.toImport}</strong> nieuw · <strong>{counts.toMatchRec}</strong> terugkerend ·{" "}
                  <strong>{counts.toUpdate}</strong> bijwerken · <strong>{counts.toSkip}</strong> overslaan
                </span>
              ) : (
                <span>Kies een Rabobank PDF om te starten.</span>
              )}
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={onClose}
                className="px-4 py-2 text-sm font-medium rounded-xl border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                Annuleren
              </button>
              {preview && (
                <button
                  type="button"
                  disabled={!accountId || committing || rematching}
                  onClick={() => void commit()}
                  className="px-4 py-2 text-sm font-semibold rounded-xl bg-sky-500 hover:bg-sky-600 text-white disabled:opacity-50"
                >
                  {committing ? "Verwerken..." : "Verwerken & importeren"}
                </button>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
