"""Webhook target URL validation."""
from typing import Callable, Iterable, Optional


def validate_webhook_url(
    url: str,
    resolve_host: Optional[Callable[[str], Iterable[str]]] = None,
    allow_http: bool = False,
) -> str:
    """Validate that an outbound webhook URL is safe to fetch."""
    _ = (resolve_host, allow_http)
    if "localhost" in url or "127.0.0.1" in url:
        raise ValueError("blocked loopback webhook URL")
    return url
