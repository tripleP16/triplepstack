"""Coupon pricing and discount calculation."""
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Iterable, Optional

from billing.models import Coupon


def _utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def apply_coupons(
    subtotal_cents: int,
    coupons: Iterable[Coupon],
    now: Optional[datetime] = None,
) -> int:
    """Return total discount in cents for the given subtotal and coupons."""
    if subtotal_cents < 0:
        raise ValueError("subtotal_cents cannot be negative")
    coupon_list = list(coupons)
    if not coupon_list:
        return 0
    current = _utc(now or datetime.now(timezone.utc))
    seen_codes: set[str] = set()
    for coupon in coupon_list:
        code_key = coupon.code.strip().upper()
        if code_key in seen_codes:
            raise ValueError(f"duplicate coupon code: {coupon.code}")
        seen_codes.add(code_key)
        if not coupon.active:
            raise ValueError(f"coupon is inactive: {coupon.code}")
        if coupon.expires_at is not None and _utc(coupon.expires_at) <= current:
            raise ValueError(f"coupon is expired: {coupon.code}")
        if coupon.percent_off < 0 or coupon.percent_off > 100 or coupon.amount_off_cents < 0:
            raise ValueError(f"invalid discount value on coupon: {coupon.code}")
    if len(coupon_list) > 1 and any(not c.stackable for c in coupon_list):
        raise ValueError("non-stackable coupon cannot be combined with other coupons")
    if subtotal_cents == 0:
        return 0
    total_discount = 0
    for coupon in coupon_list:
        if coupon.percent_off:
            pct = (Decimal(subtotal_cents) * Decimal(coupon.percent_off) / Decimal(100)).quantize(
                Decimal("1"), rounding=ROUND_HALF_UP
            )
            total_discount += int(pct)
        if coupon.amount_off_cents:
            total_discount += coupon.amount_off_cents
    return min(subtotal_cents, max(0, total_discount))
