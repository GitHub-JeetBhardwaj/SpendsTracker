"""Domain data models for SmartSpend AI."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Category:
    id: int
    name: str
    icon: str
    color_hex: str
    is_default: bool = False
    created_at: str = ""
    updated_at: str = ""


@dataclass
class Expense:
    id: int
    transaction_uid: str
    title: str
    amount: float
    category_id: int
    category_name: str
    category_icon: str
    category_color: str
    expense_date: str
    expense_time: str
    payment_method: str
    description: str = ""
    source: str = "manual"
    external_ref: Optional[str] = None
    created_at: str = ""
    updated_at: str = ""


@dataclass
class Budget:
    id: int
    period_type: str  # daily | weekly | monthly | category_monthly
    category_id: Optional[int]
    category_name: Optional[str]
    amount: float
    is_active: bool = True
    created_at: str = ""
    updated_at: str = ""


@dataclass
class BudgetStatus:
    period_type: str
    period_key: str
    configured_budget: float
    spent_amount: float
    remaining_budget: float
    utilization_pct: float
    exceeded_amount: float
    status_level: str  # unconfigured | normal | info | warning | critical | exceeded
    category_id: Optional[int] = None
    category_name: Optional[str] = None
    is_zero_budget: bool = False


@dataclass
class NotificationRecord:
    id: int
    scope_type: str  # daily | weekly | monthly | category
    category_id: Optional[int]
    period_key: str
    threshold_pct: int
    spent_amount: float
    budget_amount: float
    title: str
    message: str
    delivered_via: str
    created_at: str


@dataclass
class IncomingTransaction:
    """Standardized payload for manual or future automatic (SMS/UPI) ingestion."""

    title: str
    amount: float
    expense_date: str
    expense_time: str
    category_id: Optional[int] = None
    category_name: Optional[str] = None
    payment_method: str = "UPI"
    description: str = ""
    source: str = "manual"
    external_ref: Optional[str] = None


@dataclass
class InsightItem:
    """Represents a single financial insight or recommendation."""

    title: str
    description: str
    severity: str = "info"  # info | warning | alert | positive
    metric_label: str = ""
    tags: list[str] = field(default_factory=list)
