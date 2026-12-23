"""Payment webhook processing."""
from billing.invoices import InvoiceStore
from billing.ledger import PaymentLedger


class WebhookProcessor:
    def __init__(self, invoices: InvoiceStore, ledger: PaymentLedger) -> None:
        self.invoices = invoices
        self.ledger = ledger

    def process_payment_webhook(self, event_id: str, invoice_id: str, amount_cents: int) -> dict:
        invoice = self.invoices.get(invoice_id)
        if invoice is None:
            raise KeyError(invoice_id)
        invoice.paid_cents += amount_cents
        if invoice.paid_cents >= invoice.total_cents:
            invoice.status = "paid"
        self.ledger.record(event_id, invoice.invoice_id, invoice.tenant_id, amount_cents)
        return {
            "event_id": event_id,
            "invoice_id": invoice.invoice_id,
            "applied_cents": amount_cents,
            "paid_cents": invoice.paid_cents,
            "status": invoice.status,
            "duplicate": False,
        }
