"""Hardened webhook target URL and resolved-IP SSRF validation."""
import ipaddress
import re
from typing import Callable, Iterable, Optional
from urllib.parse import urlparse

_CGNAT = ipaddress.ip_network("100.64.0.0/10")
_BLOCKED_HOSTS = {"localhost", "localhost.localdomain", "ip6-localhost", "ip6-loopback"}


def _is_blocked_ip(raw_ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(raw_ip.strip().split("%", 1)[0])
    except ValueError:
        return True
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        addr = addr.ipv4_mapped
    if (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
    ):
        return True
    if isinstance(addr, ipaddress.IPv4Address) and addr in _CGNAT:
        return True
    return False


def _try_parse_obfuscated_ip(host: str) -> Optional[str]:
    """Detect decimal integer, hex, or octal IPv4 host representations that bypass naive ipaddress checks."""
    h = host.strip().lower()
    if re.fullmatch(r"\d+", h):
        val = int(h)
        if 0 <= val <= 0xFFFFFFFF:
            return str(ipaddress.IPv4Address(val))
        return "invalid"
    if re.fullmatch(r"0x[0-9a-f]+", h):
        val = int(h, 16)
        if 0 <= val <= 0xFFFFFFFF:
            return str(ipaddress.IPv4Address(val))
        return "invalid"
    parts = h.split(".")
    if len(parts) <= 4 and all(re.fullmatch(r"(?:0x[0-9a-f]+|\d+)", p) for p in parts):
        if any((len(p) > 1 and p.startswith("0")) or p.startswith("0x") for p in parts):
            try:
                nums = [int(p, 0) for p in parts]
                if len(nums) == 4 and all(0 <= n <= 255 for n in nums):
                    return ".".join(str(n) for n in nums)
                return "invalid"
            except ValueError:
                return "invalid"
    return None


def validate_webhook_url(
    url: str,
    resolve_host: Optional[Callable[[str], Iterable[str]]] = None,
    allow_http: bool = False,
) -> str:
    """Validate that an outbound webhook URL is safe to fetch (fail-closed SSRF guard)."""
    if not isinstance(url, str) or not url.strip():
        raise ValueError("webhook URL is required")
    if any(ch in url for ch in ("\r", "\n", "\x00", "\\")):
        raise ValueError("webhook URL contains illegal characters")
    parsed = urlparse(url.strip())
    allowed_schemes = ("https", "http") if allow_http else ("https",)
    if parsed.scheme.lower() not in allowed_schemes:
        raise ValueError(f"disallowed webhook scheme: {parsed.scheme!r}")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("credentials in webhook URL are not allowed")
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host:
        raise ValueError("webhook URL must include a host")
    if host in _BLOCKED_HOSTS or host.endswith(".localhost") or host.endswith(".internal"):
        raise ValueError(f"blocked webhook host: {host}")
    obf = _try_parse_obfuscated_ip(host)
    if obf is not None:
        if obf == "invalid" or _is_blocked_ip(obf):
            raise ValueError(f"blocked IP literal: {host}")
    else:
        try:
            ipaddress.ip_address(host.split("%", 1)[0])
            if _is_blocked_ip(host):
                raise ValueError(f"blocked IP address: {host}")
            return url.strip()
        except ValueError as err:
            if "blocked IP address" in str(err):
                raise
    if resolve_host is not None:
        try:
            resolved = list(resolve_host(host))
        except Exception as err:
            raise ValueError(f"host resolution failed for {host}: {err}") from err
        if not resolved:
            raise ValueError(f"host resolved to no addresses: {host}")
        for ip_str in resolved:
            if not isinstance(ip_str, str) or _is_blocked_ip(ip_str):
                raise ValueError(f"host {host} resolved to blocked address: {ip_str!r}")
    return url.strip()
