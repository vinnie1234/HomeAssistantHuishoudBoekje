import type {
  Account,
  AppSettings,
  Category,
  EntitySnapshot,
  HaEntity,
  MonthlySummary,
  PdfCommitItem,
  PdfCommitResult,
  PdfImportPreviewResponse,
  PdfMetadata,
  Person,
  PublishedSensor,
  RecurringRule,
  Transaction,
  YearlyAnalytics,
} from "./types";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`./api${path}`, {
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    ...init,
  });
  if (!res.ok) {
    let msg = `Fout (${res.status})`;
    try {
      const body = await res.json();
      if (body?.detail) msg = String(body.detail);
    } catch {
      // ignore non-json
    }
    throw new Error(msg);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export const api = {
  getPersons: () => request<Person[]>("/persons"),
  createPerson: (data: { name: string }) =>
    request<Person>("/persons", { method: "POST", body: JSON.stringify(data) }),
  deletePerson: (id: string) =>
    request<void>(`/persons/${encodeURIComponent(id)}`, { method: "DELETE" }),

  getAccounts: () => request<Account[]>("/accounts"),
  createAccount: (data: Partial<Account>) =>
    request<Account>("/accounts", { method: "POST", body: JSON.stringify(data) }),
  updateAccount: (id: string, data: Partial<Account>) =>
    request<Account>(`/accounts/${encodeURIComponent(id)}`, { method: "PUT", body: JSON.stringify(data) }),
  deleteAccount: (id: string) =>
    request<void>(`/accounts/${encodeURIComponent(id)}`, { method: "DELETE" }),

  getCategories: () => request<Category[]>("/categories"),
  createCategory: (data: Partial<Category>) =>
    request<Category>("/categories", { method: "POST", body: JSON.stringify(data) }),
  updateCategory: (id: string, data: Partial<Category> & { clear_budget?: boolean }) =>
    request<Category>(`/categories/${encodeURIComponent(id)}`, { method: "PUT", body: JSON.stringify(data) }),
  deleteCategory: (id: string) =>
    request<void>(`/categories/${encodeURIComponent(id)}`, { method: "DELETE" }),

  getRecurring: () => request<RecurringRule[]>("/recurring"),
  createRecurring: (data: Partial<RecurringRule>) =>
    request<RecurringRule>("/recurring", { method: "POST", body: JSON.stringify(data) }),
  updateRecurring: (id: string, data: Partial<RecurringRule>) =>
    request<RecurringRule>(`/recurring/${encodeURIComponent(id)}`, { method: "PUT", body: JSON.stringify(data) }),
  deleteRecurring: (id: string) =>
    request<void>(`/recurring/${encodeURIComponent(id)}`, { method: "DELETE" }),

  getTransactions: (params: Record<string, string | boolean | undefined>) => {
    const q = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "") q.set(k, String(v));
    });
    return request<Transaction[]>(`/transactions?${q.toString()}`);
  },
  createTransaction: (data: Partial<Transaction>) =>
    request<Transaction>("/transactions", { method: "POST", body: JSON.stringify(data) }),
  updateTransaction: (id: string, data: Partial<Transaction>) =>
    request<Transaction>(`/transactions/${encodeURIComponent(id)}`, { method: "PUT", body: JSON.stringify(data) }),
  deleteTransaction: (id: string) =>
    request<void>(`/transactions/${encodeURIComponent(id)}`, { method: "DELETE" }),
  overrideOccurrence: (data: {
    recurring_rule_id: string;
    occurrence_date: string;
    status: "booked" | "planned" | "skipped";
    amount?: number;
    date?: string;
    notes?: string;
  }) => request<Transaction>("/transactions/override", { method: "POST", body: JSON.stringify(data) }),

  previewCsv: (content: string) =>
    request<{
      delimiter: string;
      headers: string[];
      row_count: number;
      sample_rows: Record<string, string>[];
      suggested_mapping: Record<string, string | null>;
    }>("/transactions/import/preview", { method: "POST", body: JSON.stringify({ content }) }),
  commitCsv: (data: {
    content: string;
    account_id: string;
    date_col: string;
    name_col: string;
    amount_col: string;
    direction_col?: string | null;
    notes_col?: string | null;
    default_category_id?: string | null;
  }) => request<{ imported: number }>("/transactions/import/commit", { method: "POST", body: JSON.stringify(data) }),

  previewPdf: async (file: File, accountId?: string): Promise<PdfImportPreviewResponse> => {
    const form = new FormData();
    form.append("file", file);
    if (accountId) form.append("account_id", accountId);
    const res = await fetch("./api/transactions/import/pdf/preview", {
      method: "POST",
      body: form,
    });
    if (!res.ok) {
      let msg = `Fout (${res.status})`;
      try {
        const body = await res.json();
        if (body?.detail) msg = String(body.detail);
      } catch {
        // ignore non-json
      }
      throw new Error(msg);
    }
    return res.json() as Promise<PdfImportPreviewResponse>;
  },

  matchPdf: (data: { account_id: string | null; metadata: PdfMetadata; items: Record<string, unknown>[] }) =>
    request<Omit<PdfImportPreviewResponse, "file_name" | "metadata" | "parsed_items">>("/transactions/import/pdf/match", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  commitPdf: (data: {
    account_id: string;
    iban_last4?: string | null;
    save_iban_last4?: boolean;
    items: PdfCommitItem[];
  }) =>
    request<PdfCommitResult>("/transactions/import/pdf/commit", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  getMonthlySummary: (params: { month?: string; account_id?: string; person_id?: string }) => {
    const q = new URLSearchParams();
    if (params.month) q.set("month", params.month);
    if (params.account_id) q.set("account_id", params.account_id);
    if (params.person_id) q.set("person_id", params.person_id);
    return request<MonthlySummary>(`/analytics/monthly?${q.toString()}`);
  },
  getYearlyAnalytics: (params: { end_month?: string; months?: number; account_id?: string; person_id?: string }) => {
    const q = new URLSearchParams();
    if (params.end_month) q.set("end_month", params.end_month);
    if (params.months) q.set("months", String(params.months));
    if (params.account_id) q.set("account_id", params.account_id);
    if (params.person_id) q.set("person_id", params.person_id);
    return request<YearlyAnalytics>(`/analytics/yearly?${q.toString()}`);
  },

  getHaEntities: (refresh = false) =>
    request<{ connected: boolean; error: string | null; entities: HaEntity[] }>(
      `/ha/entities?refresh=${refresh ? "true" : "false"}`
    ),
  syncHa: () =>
    request<{ connected: boolean; persons_synced: number; updated_rules: number; created_transactions: number; sensors_count: number }>(
      "/ha/sync",
      { method: "POST" }
    ),
  getHaSensors: () => request<PublishedSensor[]>("/ha/sensors"),
  getEntitySnapshots: () => request<EntitySnapshot[]>("/ha/snapshots"),

  getSettings: () => request<AppSettings>("/settings"),
  updateSettings: (data: Partial<AppSettings>) =>
    request<AppSettings>("/settings", { method: "PUT", body: JSON.stringify(data) }),
};

export function formatMoney(amount: number, currency = "EUR"): string {
  return new Intl.NumberFormat("nl-NL", {
    style: "currency",
    currency,
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(amount);
}

const MONTHS_NL = [
  "januari",
  "februari",
  "maart",
  "april",
  "mei",
  "juni",
  "juli",
  "augustus",
  "september",
  "oktober",
  "november",
  "december",
];

export function formatMonthLabel(monthKey: string): string {
  const [y, m] = monthKey.split("-");
  const idx = Number(m) - 1;
  return `${MONTHS_NL[idx] ?? m} ${y}`;
}

export function formatDateNl(iso: string): string {
  const [y, m, d] = iso.split("-");
  if (!y || !m || !d) return iso;
  return `${Number(d)} ${(MONTHS_NL[Number(m) - 1] ?? m).slice(0, 3)}`;
}

export function shiftMonthKey(monthKey: string, delta: number): string {
  const [yStr, mStr] = monthKey.split("-");
  const total = Number(yStr) * 12 + (Number(mStr) - 1) + delta;
  const ny = Math.floor(total / 12);
  const nm = (total % 12) + 1;
  return `${String(ny).padStart(4, "0")}-${String(nm).padStart(2, "0")}`;
}

export function defaultMonthKey(): string {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
}
