export type AccountType = "checking" | "savings" | "creditcard" | "cash";
export type CategoryKind = "expense" | "income" | "both";
export type TransactionKind = "expense" | "income" | "transfer";
export type TransactionStatus = "booked" | "planned" | "skipped";
export type TransactionSource = "manual" | "entity" | "recurring" | "csv_import";
export type SourceType = "manual" | "entity";
export type EntityMode = "scheduled_value" | "monthly_running" | "delta_on_change" | "value_on_change";
export type Frequency = "daily" | "weekly" | "monthly" | "yearly";
export type MonthlyMode = "day_of_month" | "last_day" | "nth_weekday";

export interface Person {
  id: string;
  name: string;
  entity_id: string | null;
  avatar_url: string | null;
  is_ha_person: boolean;
  created_at: string;
}

export interface AccountPersonLink {
  person_id: string;
  share_percentage: number;
  name?: string;
  avatar_url?: string | null;
  entity_id?: string | null;
}

export interface Account {
  id: string;
  name: string;
  account_type: AccountType;
  iban_last4: string | null;
  color: string;
  icon: string;
  initial_balance: number;
  balance_entity_id: string | null;
  live_balance: number | null;
  computed_balance: number;
  is_archived: boolean;
  sort_order: number;
  created_at: string;
  persons: AccountPersonLink[];
}

export interface Category {
  id: string;
  name: string;
  kind: CategoryKind;
  icon: string;
  color: string;
  monthly_budget: number | null;
  is_fixed_default: boolean;
  sort_order: number;
}

export interface RecurringRule {
  id: string;
  name: string;
  kind: TransactionKind;
  account_id: string;
  to_account_id: string | null;
  category_id: string | null;
  person_id: string | null;
  source_type: SourceType;
  amount: number;
  entity_id: string | null;
  entity_mode: EntityMode;
  entity_multiplier: number;
  entity_offset: number;
  last_entity_value: number | null;
  last_entity_synced_at: string | null;
  effective_amount: number;
  monthly_equivalent: number;
  next_occurrence: string | null;
  schedule_label: string;
  frequency: Frequency;
  interval: number;
  weekdays: number[];
  monthly_mode: MonthlyMode;
  day_of_month: number | null;
  nth_week: number | null;
  nth_weekday: number | null;
  month_of_year: number | null;
  start_date: string;
  end_date: string | null;
  is_active: boolean;
  notes: string | null;
  created_at: string;
}

export interface Transaction {
  id: string;
  date: string;
  name: string;
  kind: TransactionKind;
  amount: number;
  account_id: string;
  to_account_id: string | null;
  category_id: string | null;
  person_id: string | null;
  recurring_rule_id: string | null;
  occurrence_date: string | null;
  source: TransactionSource;
  entity_id: string | null;
  status: TransactionStatus;
  notes: string | null;
  created_at: string;
  is_virtual: boolean;
  account_name?: string | null;
  to_account_name?: string | null;
  category_name?: string | null;
  category_color?: string | null;
  category_icon?: string | null;
  person_name?: string | null;
}

export interface MonthlySummary {
  month_key: string;
  range_start: string;
  range_end: string;
  totals: {
    income: number;
    booked_income: number;
    planned_income: number;
    expenses: number;
    booked_expenses: number;
    planned_expenses: number;
    fixed_expenses: number;
    variable_expenses: number;
    net: number;
    savings_rate: number;
    disposable_remaining: number;
  };
  accounts: (Account & {
    income: number;
    expenses: number;
    net: number;
    booked_expenses: number;
    planned_expenses: number;
  })[];
  categories: {
    category_id: string;
    name: string;
    color: string;
    icon: string;
    monthly_budget: number | null;
    spent: number;
    booked: number;
    planned: number;
    count: number;
    budget_percentage: number | null;
    remaining_budget: number | null;
  }[];
  persons: {
    person_id: string;
    name: string;
    avatar_url: string | null;
    income: number;
    expenses: number;
    net: number;
  }[];
  exceeded_budgets: {
    category: string;
    spent: number;
    budget: number;
    over_by: number;
  }[];
  upcoming: Transaction[];
  recent_transactions: Transaction[];
}

export interface YearlyAnalytics {
  months: {
    month_key: string;
    income: number;
    expenses: number;
    fixed_expenses: number;
    variable_expenses: number;
    net: number;
    savings_rate: number;
  }[];
  categories: {
    category_id: string;
    name: string;
    color: string;
    icon: string;
    total_spent: number;
    avg_monthly: number;
  }[];
  averages: {
    income: number;
    expenses: number;
    net: number;
  };
}

export interface HaEntity {
  entity_id: string;
  domain: string;
  friendly_name: string;
  state: string;
  numeric_value: number | null;
  unit_of_measurement: string | null;
  device_class: string | null;
  state_class: string | null;
}

export interface PublishedSensor {
  entity_id: string;
  state: string | number;
  friendly_name: string;
  unit: string | null;
}

export interface EntitySnapshot {
  id: string;
  recurring_rule_id: string;
  rule_name: string;
  entity_id: string;
  kind: TransactionKind;
  month_key: string;
  value: number;
  raw_state: string | null;
  updated_at: string;
}

export interface AppSettings {
  currency: string;
  month_start_day: number;
  publish_ha_sensors: boolean;
  sync_interval_seconds: number;
  track_balance: boolean;
  ha_connected: boolean;
  ha_persons_count: number;
  published_sensors: PublishedSensor[];
}
