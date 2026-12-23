"""In-memory payment ledger and audit entries."""
from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass(frozen=True)
class LedgerEntry:
    event_id: str
    invoice_id: str
    tenant_id: str
    amount_cents: int
    recorded_at: datetime


class PaymentLedger:
    def __init__(self) -> None:
        self._entries: list[LedgerEntry] = []

    def record(self, event_id: str, invoice_id: str, tenant_id: str, amount_cents: int) -> LedgerEntry:
        entry = LedgerEntry(
            event_id=event_id,
            invoice_id=invoice_id,
            tenant_id=tenant_id,
            amount_cents=amount_cents,
            recorded_at=datetime.now(timezone.utc),
        )
        self._entries.append(entry)
        return entry

    def entries_for_invoice(self, invoice_id: str) -> list[LedgerEntry]:
        return [e for e in self._entries if e.invoice_id == invoice_id]

    def entries_for_tenant(self, tenant_id: str) -> list[LedgerEntry]:
        return [e for e in self._entries if e.tenant_id == tenant_id]
