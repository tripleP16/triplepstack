"""Webhook delivery execution and audit logging."""
from typing import Callable, Iterable, Optional

from gateway.models import DeliveryRecord, WebhookEndpoint
from gateway.redaction import redact_error_message, redact_headers
from gateway.ssrf import validate_webhook_url


class DeliveryManager:
    def __init__(
        self,
        sender: Callable[[str, bytes, dict[str, str]], None],
        resolve_host: Optional[Callable[[str], Iterable[str]]] = None,
    ) -> None:
        self.sender = sender
        self.resolve_host = resolve_host
        self.records: list[DeliveryRecord] = []
        self._seq = 0

    def deliver(self, endpoint: WebhookEndpoint, payload: bytes, allow_http: bool = False) -> DeliveryRecord:
        validate_webhook_url(endpoint.url, resolve_host=self.resolve_host, allow_http=allow_http)
        self._seq += 1
        did = f"del_{self._seq:04d}"
        headers = dict(endpoint.headers)
        try:
            self.sender(endpoint.url, payload, headers)
            rec = DeliveryRecord(
                delivery_id=did,
                endpoint_id=endpoint.endpoint_id,
                url=endpoint.url,
                status="delivered",
                request_headers=redact_headers(headers),
            )
        except Exception as err:
            rec = DeliveryRecord(
                delivery_id=did,
                endpoint_id=endpoint.endpoint_id,
                url=endpoint.url,
                status="failed",
                request_headers=redact_headers(headers),
                error=redact_error_message(str(err), endpoint.signing_secrets),
            )
        self.records.append(rec)
        return rec
