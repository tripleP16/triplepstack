"""Invoice store and serialization helpers."""
from typing import Optional

from billing.models import Invoice


class InvoiceStore:
    def __init__(self) -> None:
        self._invoices: dict[str, Invoice] = {}

    def save(self, invoice: Invoice) -> Invoice:
        self._invoices[invoice.invoice_id] = invoice
        return invoice

    def get(self, invoice_id: str) -> Optional[Invoice]:
        return self._invoices.get(invoice_id)

    def list_all(self) -> list[Invoice]:
        return list(self._invoices.values())

    def list_for_tenant(self, tenant_id: str) -> list[Invoice]:
        return [inv for inv in self._invoices.values() if inv.tenant_id == tenant_id]


def serialize_invoice(invoice: Invoice) -> dict:
    return {
        "invoice_id": invoice.invoice_id,
        "tenant_id": invoice.tenant_id,
        "subscription_id": invoice.subscription_id,
        "subtotal_cents": invoice.subtotal_cents,
        "discount_cents": invoice.discount_cents,
        "total_cents": invoice.total_cents,
        "paid_cents": invoice.paid_cents,
        "balance_due_cents": invoice.balance_due_cents,
        "status": invoice.status,
    }
