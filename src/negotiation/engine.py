"""Public entry point: classify a proposal's tier, then evaluate it."""

from __future__ import annotations

from .models import AgreementTier, Decision, ProposedOffer
from .rules import ROUNDING_TOLERANCE, discount
from .tiers import (
    evaluate_downpayment_plus_one,
    evaluate_full_payment,
    evaluate_payment_plan,
    evaluate_settlement,
)

_EVALUATORS = {
    AgreementTier.FULL_PAYMENT: evaluate_full_payment,
    AgreementTier.DOWNPAYMENT_PLUS_ONE: evaluate_downpayment_plus_one,
    AgreementTier.SETTLEMENT: evaluate_settlement,
    AgreementTier.PAYMENT_PLAN: evaluate_payment_plan,
}


def _classify(offer: ProposedOffer) -> AgreementTier:
    # Any discount is only ever valid as a settlement, regardless of
    # installment count — evaluate_settlement caps the count itself.
    if discount(offer) > ROUNDING_TOLERANCE:
        return AgreementTier.SETTLEMENT
    count = len(offer.payment_amounts)
    if count == 1:
        return AgreementTier.FULL_PAYMENT
    if count == 2:
        return AgreementTier.DOWNPAYMENT_PLUS_ONE
    return AgreementTier.PAYMENT_PLAN


def evaluate_offer(offer: ProposedOffer) -> Decision:
    if not offer.payment_amounts:
        raise ValueError("An offer must include at least one payment amount.")
    if len(offer.payment_amounts) > 2 and offer.frequency is None:
        raise ValueError("A payment plan must specify a frequency.")

    return _EVALUATORS[_classify(offer)](offer)
