"""Core domain models for multi-tenant billing."""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass(frozen=True)
class Plan:
    plan_id: str
    name: str
    price_cents: int
    period_days: int = 30


@dataclass(frozen=True)
class Coupon:
    code: str
    percent_off: int = 0
    amount_off_cents: int = 0
    stackable: bool = True
    active: bool = True
    expires_at: Optional[datetime] = None


@dataclass
class LineItem:
    description: str
    amount_cents: int
    kind: str = "charge"


@dataclass
class Invoice:
    invoice_id: str
    tenant_id: str
    subscription_id: str
    line_items: list[LineItem] = field(default_factory=list)
    discount_cents: int = 0
    paid_cents: int = 0
    status: str = "open"

    @property
    def subtotal_cents(self) -> int:
        return sum(item.amount_cents for item in self.line_items)

    @property
    def total_cents(self) -> int:
        return max(0, self.subtotal_cents - self.discount_cents)

    @property
    def balance_due_cents(self) -> int:
        return max(0, self.total_cents - self.paid_cents)


@dataclass
class Subscription:
    subscription_id: str
    tenant_id: str
    plan_id: str
    active: bool = True
    coupon_codes: list[str] = field(default_factory=list)
