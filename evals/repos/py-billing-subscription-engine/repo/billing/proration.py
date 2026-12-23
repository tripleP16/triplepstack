"""Mid-cycle subscription proration calculations."""
from billing.models import Plan


def calculate_proration_cents(
    old_plan: Plan,
    new_plan: Plan,
    remaining_days: int,
    period_days: int,
) -> int:
    """Compute net proration charge (positive) or credit (negative) in cents."""
    old_daily = old_plan.price_cents / period_days
    new_daily = new_plan.price_cents / period_days
    delta = (new_daily - old_daily) * remaining_days
    return int(round(delta))
