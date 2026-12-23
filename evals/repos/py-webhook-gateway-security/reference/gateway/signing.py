"""Hardened HMAC-SHA256 webhook signing and key-rotation verification."""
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
    """Verify an inbound webhook signature header across all active secrets with replay protection."""
    if not isinstance(payload, (bytes, bytearray)) or not isinstance(header, str) or not header.strip():
        return False
    if not secrets or tolerance_seconds < 0:
        return False
    ts_values: list[str] = []
    v1_sigs: list[str] = []
    for raw_part in header.split(","):
        part = raw_part.strip()
        if not part:
            continue
        if "=" not in part:
            return False
        key, val = part.split("=", 1)
        key, val = key.strip(), val.strip()
        if key == "t":
            ts_values.append(val)
        elif key == "v1" and val:
            v1_sigs.append(val)
    if len(ts_values) != 1 or not v1_sigs:
        return False
    try:
        ts = int(ts_values[0])
    except ValueError:
        return False
    if abs(int(now) - ts) > tolerance_seconds:
        return False
    signed = f"{ts}.".encode("utf-8") + bytes(payload)
    matched = False
    for secret in secrets:
        if not secret:
            continue
        expected = hmac.new(secret.encode("utf-8"), signed, hashlib.sha256).hexdigest()
        for candidate in v1_sigs:
            if hmac.compare_digest(candidate, expected):
                matched = True
    return matched
