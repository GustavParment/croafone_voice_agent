"""Per-tier evaluation: accept as-is, or return the nearest compliant counter-offer."""

from __future__ import annotations

from dataclasses import replace

from .models import AgreementTier, Decision, Frequency, ProposedOffer
from .rules import (
    FREQUENCY_INTERVAL_DAYS,
    MAX_INSTALLMENTS_BY_FLOOR,
    MAX_INSTALLMENTS_WITH_FRONT_LOAD,
    MAX_PLAN_MONTHS,
    MAX_SETTLEMENT_DISCOUNT,
    MAX_SETTLEMENT_INSTALLMENTS,
    MIN_FIRST_PAYMENT_FRACTION,
    ROUNDING_TOLERANCE,
    discount,
    equal_installments,
    front_loaded_installments,
    min_payment,
    schedule_span_days,
)


def evaluate_full_payment(offer: ProposedOffer) -> Decision:
    return Decision(True, AgreementTier.FULL_PAYMENT, offer, "Full payment accepted.")


def evaluate_downpayment_plus_one(offer: ProposedOffer) -> Decision:
    floor = min_payment(offer.total_debt)
    if all(amount >= floor - ROUNDING_TOLERANCE for amount in offer.payment_amounts):
        return Decision(
            True, AgreementTier.DOWNPAYMENT_PLUS_ONE, offer,
            "Downpayment + one payment accepted; no discount applied.",
        )

    downpayment, final = offer.payment_amounts
    downpayment = max(downpayment, floor)
    final = round(offer.total_debt - downpayment, 2)
    if final < floor - ROUNDING_TOLERANCE:
        downpayment = round(offer.total_debt - floor, 2)
        final = floor
    counter = replace(offer, payment_amounts=(round(downpayment, 2), round(final, 2)))
    return Decision(
        False, AgreementTier.DOWNPAYMENT_PLUS_ONE, counter,
        "Second payment fell below the 25% floor; countered with the largest compliant downpayment.",
    )


def evaluate_settlement(offer: ProposedOffer) -> Decision:
    floor = min_payment(offer.total_debt)
    count = len(offer.payment_amounts)
    offer_discount = discount(offer)
    min_settlement_total = offer.total_debt * (1 - MAX_SETTLEMENT_DISCOUNT)

    violations = []
    if sum(offer.payment_amounts) < min_settlement_total - ROUNDING_TOLERANCE:
        violations.append("discount exceeds 20%")
    if count > MAX_SETTLEMENT_INSTALLMENTS:
        violations.append("more than 3 installments")
    if any(a < floor - ROUNDING_TOLERANCE for a in offer.payment_amounts):
        violations.append("a payment is below the 25% floor")

    if not violations:
        return Decision(True, AgreementTier.SETTLEMENT, offer, "Settlement accepted.")

    capped_discount = min(offer_discount, MAX_SETTLEMENT_DISCOUNT)
    capped_count = min(count, MAX_SETTLEMENT_INSTALLMENTS)
    settled_total = round(offer.total_debt * (1 - capped_discount), 2)
    counter = replace(offer, payment_amounts=equal_installments(settled_total, capped_count))
    return Decision(
        False, AgreementTier.SETTLEMENT, counter,
        f"Requested settlement violated: {', '.join(violations)}. Countered with the maximum allowed settlement.",
    )


def evaluate_payment_plan(offer: ProposedOffer) -> Decision:
    floor = min_payment(offer.total_debt)
    count = len(offer.payment_amounts)
    span_days = schedule_span_days(offer)

    min_first_payment = offer.total_debt * MIN_FIRST_PAYMENT_FRACTION

    violations = []
    if span_days > MAX_PLAN_MONTHS * 30 + ROUNDING_TOLERANCE:
        violations.append(f"spans more than {MAX_PLAN_MONTHS} months")
    if count > MAX_INSTALLMENTS_BY_FLOOR:
        violations.append("more installments than the 25% floor allows")
    if any(a < floor - ROUNDING_TOLERANCE for a in offer.payment_amounts):
        violations.append("a payment is below the 25% floor")
    if offer.payment_amounts[0] < min_first_payment - ROUNDING_TOLERANCE:
        violations.append("first payment is below 40% of the balance")

    if not violations:
        return Decision(True, AgreementTier.PAYMENT_PLAN, offer, "Payment plan accepted.")

    frequency = offer.frequency or Frequency.MONTHLY
    interval = FREQUENCY_INTERVAL_DAYS[frequency]
    max_count_by_span = int(MAX_PLAN_MONTHS * 30 / interval) + 1
    capped_count = max(
        1, min(count, MAX_INSTALLMENTS_BY_FLOOR, MAX_INSTALLMENTS_WITH_FRONT_LOAD, max_count_by_span)
    )
    counter = replace(
        offer,
        payment_amounts=front_loaded_installments(offer.total_debt, capped_count, MIN_FIRST_PAYMENT_FRACTION),
        frequency=frequency,
    )
    return Decision(
        False, AgreementTier.PAYMENT_PLAN, counter,
        f"Requested plan violated: {', '.join(violations)}. "
        "Countered with the largest compliant schedule at the requested frequency.",
    )
