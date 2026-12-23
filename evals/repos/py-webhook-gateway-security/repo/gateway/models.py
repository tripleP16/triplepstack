"""Webhook endpoint and delivery audit models."""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class WebhookEndpoint:
    endpoint_id: str
    url: str
    signing_secrets: tuple[str, ...]
    headers: dict[str, str] = field(default_factory=dict)


@dataclass
class DeliveryRecord:
    delivery_id: str
    endpoint_id: str
    url: str
    status: str
    request_headers: dict[str, str]
    error: str = ""
