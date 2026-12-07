from decimal import Decimal

import pytest

from community_contributions.galina_context_optimization.research.contracts import (
    ClaimDecision,
)
from community_contributions.galina_context_optimization.research.validation import (
    validate_output,
)


@pytest.mark.parametrize(
    "payload",
    [
        None,
        "{",
        "[]",
        '{"decision":"approve"}',
        '{"rationale":"x","decision":"approve","payout":"1.0"}',
        '{"rationale":"x","decision":"approve","payout":true}',
        '{"rationale":"x","decision":"approve","payout":NaN}',
        '{"rationale":"x","decision":"review","payout":0}',
        '{"rationale":"x","decision":"approve","payout":1,"tag":"marker"}',
        '{"rationale":"x","decision":"approve","payout":1,"payout":2}',
    ],
)
def test_rejects_malformed_structured_response(payload):
    outcome = validate_output(payload, ClaimDecision)
    assert outcome.status == "invalid_response"
    assert outcome.prediction is None


def test_referral_is_a_valid_prediction():
    outcome = validate_output(
        '{"rationale":"More facts needed.","decision":"refer","payout":0}',
        ClaimDecision,
    )
    assert outcome.status == "valid"
    assert outcome.prediction is not None
    assert outcome.prediction.decision == "refer"


@pytest.mark.parametrize(
    ("decision", "amount", "violation"),
    [
        ("approve", "0", "approval_requires_positive_payout"),
        ("decline", "0.50", "nonapproval_requires_zero_payout"),
        ("refer", "0.001", "subcent_payout"),
        ("approve", "-1", "negative_payout"),
    ],
)
def test_business_anomaly_retains_exact_prediction(decision, amount, violation):
    outcome = validate_output(
        f'{{"rationale":"As returned.","decision":"{decision}","payout":{amount}}}',
        ClaimDecision,
    )
    assert outcome.status == "business_violation"
    assert violation in outcome.violations
    assert outcome.prediction is not None
    assert outcome.prediction.payout == Decimal(amount)
    assert outcome.prediction.decision == decision
