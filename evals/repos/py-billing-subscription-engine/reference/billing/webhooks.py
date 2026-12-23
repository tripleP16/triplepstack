"""Payment webhook processing with thread-safe idempotency and overpayment protection."""
import threading

from billing.invoices import InvoiceStore
from billing.ledger import PaymentLedger


class WebhookProcessor:
    def __init__(self, invoices: InvoiceStore, ledger: PaymentLedger) -> None:
        self.invoices = invoices
        self.ledger = ledger
        self._lock = threading.Lock()
        self._processed: dict[str, dict] = {}

    def process_payment_webhook(self, event_id: str, invoice_id: str, amount_cents: int) -> dict:
        if not event_id or not str(event_id).strip():
            raise ValueError("event_id is required")
        if amount_cents <= 0:
            raise ValueError("amount_cents must be positive")
        with self._lock:
            if event_id in self._processed:
                prior = dict(self._processed[event_id])
                prior["duplicate"] = True
                return prior
            invoice = self.invoices.get(invoice_id)
            if invoice is None:
                raise KeyError(invoice_id)
            if invoice.paid_cents + amount_cents > invoice.total_cents:
                raise ValueError("payment exceeds remaining invoice balance")
            invoice.paid_cents += amount_cents
            if invoice.paid_cents == invoice.total_cents:
                invoice.status = "paid"
            elif invoice.paid_cents > 0:
                invoice.status = "partially_paid"
            self.ledger.record(event_id, invoice.invoice_id, invoice.tenant_id, amount_cents)
            receipt = {
                "event_id": event_id,
                "invoice_id": invoice.invoice_id,
                "applied_cents": amount_cents,
                "paid_cents": invoice.paid_cents,
                "status": invoice.status,
                "duplicate": False,
            }
            self._processed[event_id] = dict(receipt)
            return receipt
