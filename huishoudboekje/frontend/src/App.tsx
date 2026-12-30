import { useCallback, useEffect, useState } from "react";
import {
  BarChart3,
  Cpu,
  LayoutDashboard,
  ListOrdered,
  Moon,
  Repeat,
  Settings,
  Sun,
  Wallet,
} from "lucide-react";
import { api, defaultMonthKey, shiftMonthKey } from "./api";
import type {
  Account,
  AppSettings,
  Category,
  EntitySnapshot,
  HaEntity,
  MonthlySummary,
  Person,
  RecurringRule,
  SourceType,
  Transaction,
  TransactionKind,
  YearlyAnalytics,
} from "./types";
import { AccountModal } from "./components/AccountModal";
import { CategoryModal } from "./components/CategoryModal";
import { CsvImportModal } from "./components/CsvImportModal";
import { PdfImportModal } from "./components/PdfImportModal";
import { RecurringModal } from "./components/RecurringModal";
import { TransactionModal } from "./components/TransactionModal";
import { AnalyticsPage } from "./pages/AnalyticsPage";
import { DashboardPage } from "./pages/DashboardPage";
import { EntitiesPage } from "./pages/EntitiesPage";
import { RecurringPage } from "./pages/RecurringPage";
import { SettingsPage } from "./pages/SettingsPage";
import { TransactionsPage } from "./pages/TransactionsPage";

type TabId = "dashboard" | "transactions" | "recurring" | "entities" | "analytics" | "settings";

const TABS: { id: TabId; label: string; icon: typeof LayoutDashboard }[] = [
  { id: "dashboard", label: "Overzicht", icon: LayoutDashboard },
  { id: "transactions", label: "Transacties", icon: ListOrdered },
  { id: "recurring", label: "Terugkerend", icon: Repeat },
  { id: "entities", label: "Entities", icon: Cpu },
  { id: "analytics", label: "Analyse", icon: BarChart3 },
  { id: "settings", label: "Instellingen", icon: Settings },
];

export function App() {
  const [tab, setTab] = useState<TabId>("dashboard");
  const [monthKey, setMonthKey] = useState<string>(defaultMonthKey());
  const [selectedAccountId, setSelectedAccountId] = useState("");
  const [selectedPersonId, setSelectedPersonId] = useState("");

  const [dark, setDark] = useState<boolean>(() => {
    const saved = localStorage.getItem("hb_theme");
    if (saved) return saved === "dark";
    return window.matchMedia?.("(prefers-color-scheme: dark)").matches ?? false;
  });

  const [persons, setPersons] = useState<Person[]>([]);
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [rules, setRules] = useState<RecurringRule[]>([]);
  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [summary, setSummary] = useState<MonthlySummary | null>(null);
  const [yearly, setYearly] = useState<YearlyAnalytics | null>(null);
  const [entities, setEntities] = useState<HaEntity[]>([]);
  const [snapshots, setSnapshots] = useState<EntitySnapshot[]>([]);
  const [settings, setSettings] = useState<AppSettings | null>(null);

  // Modals
  const [txModal, setTxModal] = useState<{ open: boolean; tx: Transaction | null; kind: TransactionKind }>({
    open: false,
    tx: null,
    kind: "expense",
  });
  const [ruleModal, setRuleModal] = useState<{ open: boolean; rule: RecurringRule | null; sourceType: SourceType }>({
    open: false,
    rule: null,
    sourceType: "manual",
  });
  const [accModal, setAccModal] = useState<{ open: boolean; account: Account | null }>({
    open: false,
    account: null,
  });
  const [catModal, setCatModal] = useState<{ open: boolean; category: Category | null }>({
    open: false,
    category: null,
  });
  const [csvOpen, setCsvOpen] = useState(false);
  const [pdfOpen, setPdfOpen] = useState(false);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    localStorage.setItem("hb_theme", dark ? "dark" : "light");
  }, [dark]);

  const loadAll = useCallback(async () => {
    const [p, a, c, r, s, sum, txs, snaps] = await Promise.all([
      api.getPersons(),
      api.getAccounts(),
      api.getCategories(),
      api.getRecurring(),
      api.getSettings(),
      api.getMonthlySummary({
        month: monthKey,
        account_id: selectedAccountId || undefined,
        person_id: selectedPersonId || undefined,
      }),
      api.getTransactions({ month: monthKey }),
      api.getEntitySnapshots(),
    ]);
    setPersons(p);
    setAccounts(a);
    setCategories(c);
    setRules(r);
    setSettings(s);
    setSummary(sum);
    setTransactions(txs);
    setSnapshots(snaps);
  }, [monthKey, selectedAccountId, selectedPersonId]);

  const loadEntities = useCallback(async (refresh = false) => {
    try {
      const res = await api.getHaEntities(refresh);
      setEntities(res.entities);
    } catch {
      // offline fallback
    }
  }, []);

  const loadYearly = useCallback(async () => {
    const y = await api.getYearlyAnalytics({
      end_month: monthKey,
      months: 12,
      account_id: selectedAccountId || undefined,
      person_id: selectedPersonId || undefined,
    });
    setYearly(y);
  }, [monthKey, selectedAccountId, selectedPersonId]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  useEffect(() => {
    void loadEntities(false);
  }, [loadEntities]);

  useEffect(() => {
    if (tab === "analytics") {
      void loadYearly();
    }
  }, [tab, loadYearly]);

  const currency = settings?.currency ?? "EUR";

  return (
    <div className="min-h-screen flex flex-col">
      {/* Top Bar */}
      <header className="sticky top-0 z-30 border-b border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-slate-900/90 backdrop-blur">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-14 flex items-center justify-between gap-4">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-xl bg-sky-500 text-white flex items-center justify-center shadow-sm">
              <Wallet size={18} />
            </div>
            <div>
              <h1 className="text-sm font-bold leading-tight">Huishoudboekje</h1>
              <div className="text-[11px] text-slate-500 flex items-center gap-1.5">
                <span
                  className={`w-1.5 h-1.5 rounded-full ${
                    settings?.ha_connected ? "bg-emerald-500" : "bg-amber-400"
                  }`}
                />
                {settings?.ha_connected ? "Verbonden met Home Assistant" : "Lokale modus"}
              </div>
            </div>
          </div>

          <nav className="hidden md:flex items-center gap-1">
            {TABS.map((t) => {
              const Icon = t.icon;
              const active = tab === t.id;
              return (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setTab(t.id)}
                  className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold transition ${
                    active
                      ? "bg-sky-50 dark:bg-sky-950/60 text-sky-600 dark:text-sky-400"
                      : "text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800"
                  }`}
                >
                  <Icon size={15} />
                  {t.label}
                </button>
              );
            })}
          </nav>

          <button
            type="button"
            onClick={() => setDark((d) => !d)}
            title="Thema wisselen"
            className="p-2 rounded-xl border border-slate-200 dark:border-slate-800 hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-600 dark:text-slate-300"
          >
            {dark ? <Sun size={16} /> : <Moon size={16} />}
          </button>
        </div>

        {/* Mobile Bottom-style Scroll Tabs */}
        <div className="md:hidden border-t border-slate-200 dark:border-slate-800 px-2 py-1.5 flex gap-1 overflow-x-auto">
          {TABS.map((t) => {
            const Icon = t.icon;
            const active = tab === t.id;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => setTab(t.id)}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold whitespace-nowrap ${
                  active
                    ? "bg-sky-50 dark:bg-sky-950/60 text-sky-600 dark:text-sky-400"
                    : "text-slate-600 dark:text-slate-400"
                }`}
              >
                <Icon size={14} />
                {t.label}
              </button>
            );
          })}
        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 py-6">
        {tab === "dashboard" && (
          <DashboardPage
            summary={summary}
            persons={persons}
            monthKey={monthKey}
            currency={currency}
            trackBalance={settings?.track_balance ?? false}
            selectedAccountId={selectedAccountId}
            selectedPersonId={selectedPersonId}
            onChangeMonth={(delta) => setMonthKey((m) => shiftMonthKey(m, delta))}
            onResetToday={() => setMonthKey(defaultMonthKey())}
            onSelectAccount={setSelectedAccountId}
            onSelectPerson={setSelectedPersonId}
            onNewTransaction={(kind) => setTxModal({ open: true, tx: null, kind })}
            onEditTransaction={(tx) => setTxModal({ open: true, tx, kind: tx.kind })}
            onOpenSettingsAccounts={() => {
              setTab("settings");
              setAccModal({ open: true, account: null });
            }}
            onRefresh={() => void loadAll()}
          />
        )}

        {tab === "transactions" && (
          <TransactionsPage
            transactions={transactions}
            accounts={accounts}
            categories={categories}
            persons={persons}
            monthKey={monthKey}
            currency={currency}
            onChangeMonth={(delta) => setMonthKey((m) => shiftMonthKey(m, delta))}
            onNewTransaction={() => setTxModal({ open: true, tx: null, kind: "expense" })}
            onEditTransaction={(tx) => setTxModal({ open: true, tx, kind: tx.kind })}
            onOpenCsvImport={() => setCsvOpen(true)}
            onOpenPdfImport={() => setPdfOpen(true)}
            onRefresh={() => void loadAll()}
          />
        )}

        {tab === "recurring" && (
          <RecurringPage
            rules={rules}
            accounts={accounts}
            categories={categories}
            currency={currency}
            onNewRule={() => setRuleModal({ open: true, rule: null, sourceType: "manual" })}
            onEditRule={(rule) => setRuleModal({ open: true, rule, sourceType: rule.source_type })}
            onRefresh={() => void loadAll()}
          />
        )}

        {tab === "entities" && (
          <EntitiesPage
            rules={rules}
            accounts={accounts}
            categories={categories}
            entities={entities}
            snapshots={snapshots}
            settings={settings}
            currency={currency}
            onNewEntityRule={() => setRuleModal({ open: true, rule: null, sourceType: "entity" })}
            onEditRule={(rule) => setRuleModal({ open: true, rule, sourceType: rule.source_type })}
            onSynced={() => {
              void loadAll();
              void loadEntities(true);
            }}
          />
        )}

        {tab === "analytics" && <AnalyticsPage yearly={yearly} currency={currency} />}

        {tab === "settings" && (
          <SettingsPage
            accounts={accounts}
            persons={persons}
            categories={categories}
            settings={settings}
            currency={currency}
            onNewAccount={() => setAccModal({ open: true, account: null })}
            onEditAccount={(account) => setAccModal({ open: true, account })}
            onNewCategory={() => setCatModal({ open: true, category: null })}
            onEditCategory={(category) => setCatModal({ open: true, category })}
            onRefresh={() => void loadAll()}
          />
        )}
      </main>

      {/* Modals */}
      {txModal.open && (
        <TransactionModal
          transaction={txModal.tx}
          accounts={accounts}
          categories={categories}
          persons={persons}
          defaultKind={txModal.kind}
          onClose={() => setTxModal({ open: false, tx: null, kind: "expense" })}
          onSaved={() => {
            setTxModal({ open: false, tx: null, kind: "expense" });
            void loadAll();
          }}
        />
      )}

      {ruleModal.open && (
        <RecurringModal
          rule={ruleModal.rule}
          accounts={accounts}
          categories={categories}
          persons={persons}
          entities={entities}
          defaultSourceType={ruleModal.sourceType}
          onRefreshEntities={() => void loadEntities(true)}
          onClose={() => setRuleModal({ open: false, rule: null, sourceType: "manual" })}
          onSaved={() => {
            setRuleModal({ open: false, rule: null, sourceType: "manual" });
            void loadAll();
          }}
        />
      )}

      {accModal.open && (
        <AccountModal
          account={accModal.account}
          persons={persons}
          entities={entities}
          trackBalance={settings?.track_balance ?? false}
          onRefreshEntities={() => void loadEntities(true)}
          onClose={() => setAccModal({ open: false, account: null })}
          onSaved={() => {
            setAccModal({ open: false, account: null });
            void loadAll();
          }}
        />
      )}

      {catModal.open && (
        <CategoryModal
          category={catModal.category}
          onClose={() => setCatModal({ open: false, category: null })}
          onSaved={() => {
            setCatModal({ open: false, category: null });
            void loadAll();
          }}
        />
      )}

      {csvOpen && (
        <CsvImportModal
          accounts={accounts}
          categories={categories}
          onClose={() => setCsvOpen(false)}
          onImported={() => {
            setCsvOpen(false);
            void loadAll();
          }}
        />
      )}

      {pdfOpen && (
        <PdfImportModal
          accounts={accounts}
          categories={categories}
          persons={persons}
          currency={currency}
          onClose={() => setPdfOpen(false)}
          onImported={() => {
            setPdfOpen(false);
            void loadAll();
          }}
        />
      )}
    </div>
  );
}
