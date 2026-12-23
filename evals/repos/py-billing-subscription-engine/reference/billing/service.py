"""High-level multi-tenant billing orchestration service."""
from datetime import datetime, timezone
from typing import Optional

from billing.coupons import apply_coupons
from billing.invoices import InvoiceStore, serialize_invoice
from billing.ledger import PaymentLedger
from billing.models import Coupon, Invoice, LineItem, Plan, Subscription
from billing.proration import calculate_proration_cents
from billing.webhooks import WebhookProcessor


class BillingService:
    def __init__(self) -> None:
        self.plans: dict[str, Plan] = {}
        self.coupons: dict[str, Coupon] = {}
        self.subscriptions: dict[str, Subscription] = {}
        self.invoices = InvoiceStore()
        self.ledger = PaymentLedger()
        self.webhooks = WebhookProcessor(self.invoices, self.ledger)
        self._seq = 0

    def register_plan(self, plan: Plan) -> None:
        self.plans[plan.plan_id] = plan

    def register_coupon(self, coupon: Coupon) -> None:
        self.coupons[coupon.code] = coupon

    def create_subscription(
        self,
        subscription_id: str,
        tenant_id: str,
        plan_id: str,
        coupon_codes: Optional[list[str]] = None,
    ) -> Subscription:
        if plan_id not in self.plans:
            raise KeyError(plan_id)
        sub = Subscription(
            subscription_id=subscription_id,
            tenant_id=tenant_id,
            plan_id=plan_id,
            coupon_codes=list(coupon_codes or []),
        )
        self.subscriptions[subscription_id] = sub
        return sub

    def generate_invoice(
        self,
        subscription_id: str,
        now: Optional[datetime] = None,
    ) -> Invoice:
        sub = self.subscriptions[subscription_id]
        plan = self.plans[sub.plan_id]
        coupons = [self.coupons[c] for c in sub.coupon_codes]
        self._seq += 1
        inv_id = f"inv_{self._seq:04d}"
        item = LineItem(description=f"Plan {plan.name}", amount_cents=plan.price_cents)
        discount = apply_coupons(plan.price_cents, coupons, now=now or datetime.now(timezone.utc))
        inv = Invoice(
            invoice_id=inv_id,
            tenant_id=sub.tenant_id,
            subscription_id=sub.subscription_id,
            line_items=[item],
            discount_cents=discount,
        )
        if inv.total_cents == 0:
            inv.status = "paid"
        return self.invoices.save(inv)

    def change_plan(
        self,
        actor_tenant_id: Optional[str],
        subscription_id: str,
        new_plan_id: str,
        remaining_days: int,
        period_days: Optional[int] = None,
    ) -> Invoice:
        sub = self.subscriptions[subscription_id]
        if not actor_tenant_id or sub.tenant_id != actor_tenant_id:
            raise PermissionError("forbidden")
        old_plan = self.plans[sub.plan_id]
        new_plan = self.plans[new_plan_id]
        days = period_days if period_days is not None else old_plan.period_days
        net = calculate_proration_cents(old_plan, new_plan, remaining_days, days)
        sub.plan_id = new_plan_id
        self._seq += 1
        inv = Invoice(
            invoice_id=f"inv_{self._seq:04d}",
            tenant_id=sub.tenant_id,
            subscription_id=sub.subscription_id,
            line_items=[LineItem(description=f"Proration {old_plan.name}->{new_plan.name}", amount_cents=net, kind="proration")],
            status="paid" if net <= 0 else "open",
        )
        return self.invoices.save(inv)

    def get_invoice(self, actor_tenant_id: Optional[str], invoice_id: str) -> dict:
        if not actor_tenant_id:
            raise PermissionError("authentication required")
        inv = self.invoices.get(invoice_id)
        if inv is None:
            raise KeyError(invoice_id)
        if inv.tenant_id != actor_tenant_id:
            raise PermissionError("forbidden")
        return serialize_invoice(inv)

    def export_tenant_invoices(self, actor_tenant_id: Optional[str], target_tenant_id: Optional[str] = None) -> list[dict]:
        if not actor_tenant_id:
            raise PermissionError("authentication required")
        if target_tenant_id is not None and target_tenant_id != actor_tenant_id:
            raise PermissionError("forbidden")
        items = self.invoices.list_for_tenant(actor_tenant_id)
        return [serialize_invoice(inv) for inv in items]
