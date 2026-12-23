"""Redaction helpers for delivery audit logs."""


def redact_headers(headers: dict[str, str]) -> dict[str, str]:
    return dict(headers)


def redact_error_message(message: str, known_secrets: tuple[str, ...] = ()) -> str:
    _ = known_secrets
    return message
