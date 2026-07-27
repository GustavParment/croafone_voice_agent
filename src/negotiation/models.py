"""Data types shared across the negotiation engine."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class AgreementTier(str, Enum):
    FULL_PAYMENT = "full_payment"
    DOWNPAYMENT_PLUS_ONE = "downpayment_plus_one"
    SETTLEMENT = "settlement"
    PAYMENT_PLAN = "payment_plan"


class Frequency(str, Enum):
    WEEKLY = "weekly"
    BIWEEKLY = "biweekly"
    MONTHLY = "monthly"


@dataclass(frozen=True)
class ProposedOffer:
    total_debt: float
    payment_amounts: tuple[float, ...]
    frequency: Frequency | None = None


@dataclass(frozen=True)
class Decision:
    accepted: bool
    tier: AgreementTier
    offer: ProposedOffer
    reason: str
