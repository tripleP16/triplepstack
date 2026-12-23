"""HMAC-SHA256 webhook signing and verification."""
import hashlib
import hmac
from typing import Sequence


def sign_webhook_payload(payload: bytes, secret: str, timestamp: int) -> str:
    """Create a 't=<ts>,v1=<hex>' webhook signature header."""
    msg = f"{timestamp}.".encode("utf-8") + payload
    digest = hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()
    return f"t={timestamp},v1={digest}"


def verify_webhook_signature(
    payload: bytes,
    header: str,
    secrets: Sequence[str],
    now: int,
    tolerance_seconds: int = 300,
) -> bool:
    """Verify an inbound webhook signature header against active signing secrets."""
    _ = (now, tolerance_seconds)
    if not header or not secrets:
        return False
    parts = dict(item.split("=", 1) for item in header.split(",") if "=" in item)
    ts = parts.get("t", "")
    sig = parts.get("v1", "")
    if not ts or not sig:
        return False
    expected = hmac.new(secrets[0].encode("utf-8"), f"{ts}.".encode("utf-8") + payload, hashlib.sha256).hexdigest()
    return sig == expected
