"""Mid-cycle subscription proration calculations."""
from decimal import Decimal, ROUND_HALF_UP

from billing.models import Plan


def calculate_proration_cents(
    old_plan: Plan,
    new_plan: Plan,
    remaining_days: int,
    period_days: int,
) -> int:
    """Compute net proration charge (positive) or credit (negative) in cents using exact Decimal math."""
    if period_days <= 0:
        raise ValueError("period_days must be positive")
    if remaining_days < 0 or remaining_days > period_days:
        raise ValueError("remaining_days must be between 0 and period_days")
    if old_plan.price_cents < 0 or new_plan.price_cents < 0:
        raise ValueError("plan price cannot be negative")
    if old_plan == new_plan or remaining_days == 0:
        return 0
    diff = Decimal(new_plan.price_cents - old_plan.price_cents)
    exact = (diff * Decimal(remaining_days)) / Decimal(period_days)
    rounded = int(exact.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return max(-old_plan.price_cents, rounded)
