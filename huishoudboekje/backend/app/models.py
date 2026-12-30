"""Pydantic models for API requests and responses."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

AccountType = Literal["checking", "savings", "creditcard", "cash"]
CategoryKind = Literal["expense", "income", "both"]
TransactionKind = Literal["expense", "income", "transfer"]
TransactionStatus = Literal["booked", "planned", "skipped"]
TransactionSource = Literal["manual", "entity", "recurring", "csv_import", "pdf_import"]
SourceType = Literal["manual", "entity"]
EntityMode = Literal["scheduled_value", "monthly_running", "delta_on_change", "value_on_change"]
Frequency = Literal["daily", "weekly", "monthly", "yearly"]
MonthlyMode = Literal["day_of_month", "last_day", "nth_weekday"]


class PersonBase(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    entity_id: str | None = None
    avatar_url: str | None = None


class PersonCreate(PersonBase):
    pass


class PersonOut(PersonBase):
    id: str
    is_ha_person: bool
    created_at: str


class AccountPersonLink(BaseModel):
    person_id: str
    share_percentage: float = Field(default=100.0, ge=0.0, le=100.0)


class AccountPersonOut(AccountPersonLink):
    name: str
    avatar_url: str | None = None
    entity_id: str | None = None


class AccountBase(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    account_type: AccountType = "checking"
    iban_last4: str | None = Field(default=None, max_length=10)
    color: str = Field(default="#03a9f4", max_length=20)
    icon: str = Field(default="landmark", max_length=40)
    initial_balance: float = 0.0
    balance_entity_id: str | None = None
    is_archived: bool = False
    sort_order: int = 0
    persons: list[AccountPersonLink] = Field(default_factory=list)


class AccountCreate(AccountBase):
    pass


class AccountUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    account_type: AccountType | None = None
    iban_last4: str | None = Field(default=None, max_length=10)
    color: str | None = Field(default=None, max_length=20)
    icon: str | None = Field(default=None, max_length=40)
    initial_balance: float | None = None
    balance_entity_id: str | None = None
    is_archived: bool | None = None
    sort_order: int | None = None
    persons: list[AccountPersonLink] | None = None


class AccountOut(BaseModel):
    id: str
    name: str
    account_type: AccountType
    iban_last4: str | None
    color: str
    icon: str
    initial_balance: float
    balance_entity_id: str | None
    live_balance: float | None = None
    computed_balance: float = 0.0
    is_archived: bool
    sort_order: int
    created_at: str
    persons: list[AccountPersonOut] = Field(default_factory=list)


class CategoryBase(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    kind: CategoryKind = "expense"
    icon: str = Field(default="tag", max_length=40)
    color: str = Field(default="#607d8b", max_length=20)
    monthly_budget: float | None = Field(default=None, ge=0.0)
    is_fixed_default: bool = False
    sort_order: int = 0


class CategoryCreate(CategoryBase):
    pass


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    kind: CategoryKind | None = None
    icon: str | None = Field(default=None, max_length=40)
    color: str | None = Field(default=None, max_length=20)
    monthly_budget: float | None = None
    clear_budget: bool = False
    is_fixed_default: bool | None = None
    sort_order: int | None = None


class CategoryOut(CategoryBase):
    id: str


class RecurringRuleBase(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    kind: TransactionKind = "expense"
    account_id: str
    to_account_id: str | None = None
    category_id: str | None = None
    person_id: str | None = None
    source_type: SourceType = "manual"
    amount: float = Field(default=0.0, ge=0.0)
    entity_id: str | None = None
    entity_mode: EntityMode = "scheduled_value"
    entity_multiplier: float = 1.0
    entity_offset: float = 0.0
    frequency: Frequency = "monthly"
    interval: int = Field(default=1, ge=1, le=365)
    weekdays: list[int] = Field(default_factory=list)
    monthly_mode: MonthlyMode = "day_of_month"
    day_of_month: int | None = Field(default=1, ge=1, le=31)
    nth_week: int | None = Field(default=1)
    nth_weekday: int | None = Field(default=0, ge=0, le=6)
    month_of_year: int | None = Field(default=None, ge=1, le=12)
    start_date: str
    end_date: str | None = None
    is_active: bool = True
    notes: str | None = None

    @field_validator("weekdays")
    @classmethod
    def _validate_weekdays(cls, v: list[int]) -> list[int]:
        return sorted({d for d in v if 0 <= d <= 6})

    @field_validator("nth_week")
    @classmethod
    def _validate_nth_week(cls, v: int | None) -> int | None:
        if v is not None and v not in (-1, 1, 2, 3, 4):
            raise ValueError("nth_week must be 1..4 or -1")
        return v


class RecurringRuleCreate(RecurringRuleBase):
    pass


class RecurringRuleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    kind: TransactionKind | None = None
    account_id: str | None = None
    to_account_id: str | None = None
    category_id: str | None = None
    person_id: str | None = None
    source_type: SourceType | None = None
    amount: float | None = Field(default=None, ge=0.0)
    entity_id: str | None = None
    entity_mode: EntityMode | None = None
    entity_multiplier: float | None = None
    entity_offset: float | None = None
    frequency: Frequency | None = None
    interval: int | None = Field(default=None, ge=1, le=365)
    weekdays: list[int] | None = None
    monthly_mode: MonthlyMode | None = None
    day_of_month: int | None = Field(default=None, ge=1, le=31)
    nth_week: int | None = None
    nth_weekday: int | None = Field(default=None, ge=0, le=6)
    month_of_year: int | None = Field(default=None, ge=1, le=12)
    start_date: str | None = None
    end_date: str | None = None
    is_active: bool | None = None
    notes: str | None = None


class RecurringRuleOut(RecurringRuleBase):
    id: str
    last_entity_value: float | None = None
    last_entity_synced_at: str | None = None
    effective_amount: float = 0.0
    monthly_equivalent: float = 0.0
    next_occurrence: str | None = None
    schedule_label: str = ""
    created_at: str


class TransactionBase(BaseModel):
    date: str
    name: str = Field(min_length=1, max_length=140)
    kind: TransactionKind = "expense"
    amount: float = Field(ge=0.0)
    account_id: str
    to_account_id: str | None = None
    category_id: str | None = None
    person_id: str | None = None
    recurring_rule_id: str | None = None
    occurrence_date: str | None = None
    source: TransactionSource = "manual"
    entity_id: str | None = None
    status: TransactionStatus = "booked"
    notes: str | None = None


class TransactionCreate(TransactionBase):
    pass


class TransactionUpdate(BaseModel):
    date: str | None = None
    name: str | None = Field(default=None, min_length=1, max_length=140)
    kind: TransactionKind | None = None
    amount: float | None = Field(default=None, ge=0.0)
    account_id: str | None = None
    to_account_id: str | None = None
    category_id: str | None = None
    person_id: str | None = None
    status: TransactionStatus | None = None
    notes: str | None = None


class TransactionOut(TransactionBase):
    id: str
    created_at: str
    is_virtual: bool = False
    account_name: str | None = None
    to_account_name: str | None = None
    category_name: str | None = None
    category_color: str | None = None
    category_icon: str | None = None
    person_name: str | None = None


class AppSettingsOut(BaseModel):
    currency: str = "EUR"
    month_start_day: int = 1
    publish_ha_sensors: bool = True
    sync_interval_seconds: int = 60
    track_balance: bool = False
    ha_connected: bool = False
    ha_persons_count: int = 0
    published_sensors: list[dict] = Field(default_factory=list)


class AppSettingsUpdate(BaseModel):
    currency: str | None = Field(default=None, min_length=1, max_length=10)
    month_start_day: int | None = Field(default=None, ge=1, le=28)
    publish_ha_sensors: bool | None = None
    sync_interval_seconds: int | None = Field(default=None, ge=10, le=3600)
    track_balance: bool | None = None
