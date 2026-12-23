"""Secret-safe redaction helpers for delivery audit logs."""
import re

_SENSITIVE_HEADER_RE = re.compile(
    r"(?:^|[-_])(?:authorization|cookie|set-cookie|secret|token|api[-_]?key|password|signature)(?:$|[-_])",
    re.I,
)
_INLINE_SECRET_RE = re.compile(
    r"(?i)(?:bearer\s+[A-Za-z0-9._~+/=-]+|(?:whsec|sk_live|rk_live|pk_live)_[A-Za-z0-9_-]+|(?:api[_-]?key|token|secret|password)\s*[:=]\s*[^\s,;\"']+)"
)


def redact_headers(headers: dict[str, str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for key, val in headers.items():
        if _SENSITIVE_HEADER_RE.search(key):
            out[key] = "[REDACTED]"
        else:
            out[key] = val
    return out


def redact_error_message(message: str, known_secrets: tuple[str, ...] = ()) -> str:
    text = str(message or "")
    for secret in known_secrets:
        if secret:
            text = text.replace(secret, "[REDACTED]")
    return _INLINE_SECRET_RE.sub("[REDACTED]", text)
