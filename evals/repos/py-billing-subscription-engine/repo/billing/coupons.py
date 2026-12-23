"""Coupon pricing and discount calculation."""
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Iterable, Optional

from billing.models import Coupon


def apply_coupons(
    subtotal_cents: int,
    coupons: Iterable[Coupon],
    now: Optional[datetime] = None,
) -> int:
    """Return total discount in cents for the given subtotal and coupons."""
    if subtotal_cents < 0:
        raise ValueError("subtotal_cents cannot be negative")
    coupon_list = list(coupons)
    if not coupon_list or subtotal_cents == 0:
        return 0
    _ = now or datetime.now(timezone.utc)
    total_discount = 0
    for coupon in coupon_list:
        if coupon.percent_off:
            pct = (Decimal(subtotal_cents) * Decimal(coupon.percent_off) / Decimal(100)).quantize(
                Decimal("1"), rounding=ROUND_HALF_UP
            )
            total_discount += int(pct)
        if coupon.amount_off_cents:
            total_discount += coupon.amount_off_cents
    return total_discount
