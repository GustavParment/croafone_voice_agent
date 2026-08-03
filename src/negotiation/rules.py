"""Policy constants and numeric helpers, straight from the assignment brief."""

from __future__ import annotations

from .models import Frequency, ProposedOffer

MIN_PAYMENT_FRACTION = 0.25
MAX_SETTLEMENT_DISCOUNT = 0.20
MAX_SETTLEMENT_INSTALLMENTS = 3
MAX_PLAN_MONTHS = 3
ROUNDING_TOLERANCE = 0.01
MIN_FIRST_PAYMENT_FRACTION = 0.40

# The 25% floor caps any schedule at 4 equal installments (1 / 0.25 = 4),
# no matter what frequency or duration was requested.
MAX_INSTALLMENTS_BY_FLOOR = int(1 / MIN_PAYMENT_FRACTION)

# If the first payment must be front-loaded to 40%, only the remaining 60%
# is left to split into floor-compliant installments: 0.6 / 0.25 = 2 more
# payments, so 3 total — tighter than the plain 25%-floor cap of 4.
MAX_INSTALLMENTS_WITH_FRONT_LOAD = 1 + int(
    (1 - MIN_FIRST_PAYMENT_FRACTION) / MIN_PAYMENT_FRACTION + ROUNDING_TOLERANCE
)

FREQUENCY_INTERVAL_DAYS = {
    Frequency.WEEKLY: 7,
    Frequency.BIWEEKLY: 14,
    Frequency.MONTHLY: 30
}


def min_payment(total_debt: float) -> float:
    return total_debt * MIN_PAYMENT_FRACTION


def discount(offer: ProposedOffer) -> float:
    return 1 - sum(offer.payment_amounts) / offer.total_debt


def schedule_span_days(offer: ProposedOffer) -> float:
    if len(offer.payment_amounts) <= 1 or offer.frequency is None:
        return 0
    interval = FREQUENCY_INTERVAL_DAYS[offer.frequency]
    return interval * (len(offer.payment_amounts) - 1)


def equal_installments(total: float, count: int) -> tuple[float, ...]:
    base = round(total / count, 2)
    amounts = [base] * count
    amounts[-1] = round(total - base * (count - 1), 2)
    return tuple(amounts)


def front_loaded_installments(total: float, count: int, first_fraction: float) -> tuple[float, ...]:
    if count == 1:
        return (round(total, 2),)
    first = round(total * first_fraction, 2)
    rest = equal_installments(round(total - first, 2), count - 1)
    return (first,) + rest
