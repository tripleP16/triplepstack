"""High-level webhook gateway service."""
from typing import Callable, Iterable, Optional

from gateway.delivery import DeliveryManager
from gateway.models import DeliveryRecord, WebhookEndpoint
from gateway.signing import sign_webhook_payload, verify_webhook_signature
from gateway.ssrf import validate_webhook_url


class WebhookGateway:
    def __init__(
        self,
        sender: Callable[[str, bytes, dict[str, str]], None],
        resolve_host: Optional[Callable[[str], Iterable[str]]] = None,
    ) -> None:
        self.resolve_host = resolve_host
        self.endpoints: dict[str, WebhookEndpoint] = {}
        self.delivery = DeliveryManager(sender, resolve_host=resolve_host)

    def register_endpoint(
        self,
        endpoint_id: str,
        url: str,
        signing_secrets: tuple[str, ...],
        headers: Optional[dict[str, str]] = None,
        allow_http: bool = False,
    ) -> WebhookEndpoint:
        validate_webhook_url(url, resolve_host=self.resolve_host, allow_http=allow_http)
        ep = WebhookEndpoint(
            endpoint_id=endpoint_id,
            url=url,
            signing_secrets=tuple(signing_secrets),
            headers=dict(headers or {}),
        )
        self.endpoints[endpoint_id] = ep
        return ep

    def dispatch(self, endpoint_id: str, payload: bytes, timestamp: int, allow_http: bool = False) -> DeliveryRecord:
        ep = self.endpoints[endpoint_id]
        sig = sign_webhook_payload(payload, ep.signing_secrets[0], timestamp)
        enriched = WebhookEndpoint(
            endpoint_id=ep.endpoint_id,
            url=ep.url,
            signing_secrets=ep.signing_secrets,
            headers={**ep.headers, "X-Webhook-Signature": sig},
        )
        return self.delivery.deliver(enriched, payload, allow_http=allow_http)

    def verify_inbound(
        self,
        endpoint_id: str,
        payload: bytes,
        header: str,
        now: int,
        tolerance_seconds: int = 300,
    ) -> bool:
        ep = self.endpoints[endpoint_id]
        return verify_webhook_signature(payload, header, ep.signing_secrets, now=now, tolerance_seconds=tolerance_seconds)
