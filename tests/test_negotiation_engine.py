import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pytest

from negotiation import (
    AgreementTier,
    Frequency,
    ProposedOffer,
    evaluate_offer,
)

DEBT = 1000.0


def offer(*amounts, frequency=None):
    return ProposedOffer(total_debt=DEBT, payment_amounts=tuple(amounts), frequency=frequency)


class TestFullPayment:
    def test_accepts_full_payment(self):
        decision = evaluate_offer(offer(1000))
        assert decision.accepted
        assert decision.tier == AgreementTier.FULL_PAYMENT
        assert decision.offer.payment_amounts == (1000,)


class TestDownpaymentPlusOne:
    def test_accepts_compliant_split(self):
        decision = evaluate_offer(offer(700, 300))
        assert decision.accepted
        assert decision.tier == AgreementTier.DOWNPAYMENT_PLUS_ONE

    def test_counters_when_second_payment_below_floor(self):
        decision = evaluate_offer(offer(900, 100))
        assert not decision.accepted
        assert decision.tier == AgreementTier.DOWNPAYMENT_PLUS_ONE
        assert decision.offer.payment_amounts == (750, 250)
        assert sum(decision.offer.payment_amounts) == DEBT

    def test_counter_never_drops_below_floor(self):
        decision = evaluate_offer(offer(999, 1))
        assert decision.offer.payment_amounts[1] >= DEBT * 0.25


class TestSettlement:
    def test_accepts_settlement_within_cap(self):
        decision = evaluate_offer(offer(900))
        assert decision.accepted
        assert decision.tier == AgreementTier.SETTLEMENT

    def test_caps_discount_at_20_percent(self):
        decision = evaluate_offer(offer(700))  # asking for 30% off
        assert not decision.accepted
        assert decision.tier == AgreementTier.SETTLEMENT
        assert decision.offer.payment_amounts == (800,)

    def test_accepts_settlement_right_at_the_cap(self):
        decision = evaluate_offer(offer(800))  # exactly 20% off
        assert decision.accepted

    def test_rejects_discount_just_over_the_cap(self):
        # 799 is only $1 past the $800 floor, but the 20% cap is a hard
        # rule from the brief — no tolerance widening allowed here.
        decision = evaluate_offer(offer(799))
        assert not decision.accepted
        assert decision.offer.payment_amounts == (800,)

    def test_rejects_discount_found_by_incremental_probing(self):
        # Regression: a $0.01-scale ROUNDING_TOLERANCE was previously being
        # added to a 0-1 discount fraction instead of a dollar amount,
        # which silently moved the real floor from $800 to $790.
        decision = evaluate_offer(offer(790))
        assert not decision.accepted
        assert decision.offer.payment_amounts == (800,)

    def test_caps_installments_at_three(self):
        decision = evaluate_offer(offer(220, 220, 220, 220, frequency=Frequency.MONTHLY))
        assert not decision.accepted
        assert len(decision.offer.payment_amounts) == 3

    def test_settlement_payments_never_below_floor(self):
        decision = evaluate_offer(offer(300, 300, 200, frequency=Frequency.MONTHLY))
        assert all(a >= DEBT * 0.25 for a in decision.offer.payment_amounts)


class TestPaymentPlan:
    def test_accepts_compliant_monthly_plan(self):
        decision = evaluate_offer(offer(400, 300, 300, frequency=Frequency.MONTHLY))
        assert decision.accepted
        assert decision.tier == AgreementTier.PAYMENT_PLAN

    def test_rejects_plan_spanning_more_than_three_months(self):
        # Weekly for 3 months would be ~12 payments — far below the 25% floor.
        decision = evaluate_offer(
            offer(*([100] * 10), frequency=Frequency.WEEKLY)
        )
        assert not decision.accepted
        assert len(decision.offer.payment_amounts) <= 4
        assert all(a >= DEBT * 0.25 - 0.01 for a in decision.offer.payment_amounts)

    def test_floor_caps_installments_at_four_even_within_three_months(self):
        decision = evaluate_offer(
            offer(200, 200, 200, 200, 200, frequency=Frequency.BIWEEKLY)
        )
        assert not decision.accepted
        assert len(decision.offer.payment_amounts) <= 4

    def test_counter_offer_still_sums_to_full_debt(self):
        decision = evaluate_offer(offer(*([50] * 20), frequency=Frequency.WEEKLY))
        assert sum(decision.offer.payment_amounts) == pytest.approx(DEBT, abs=0.05)


class TestInputValidation:
    def test_rejects_empty_offer(self):
        with pytest.raises(ValueError):
            evaluate_offer(offer())

    def test_requires_frequency_for_payment_plans(self):
        with pytest.raises(ValueError):
            evaluate_offer(ProposedOffer(total_debt=DEBT, payment_amounts=(400, 300, 300)))
