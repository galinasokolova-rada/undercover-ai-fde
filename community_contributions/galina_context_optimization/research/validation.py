"""Classify structured outputs while retaining the model's original amounts."""

import json
from dataclasses import dataclass
from decimal import Decimal
from math import isfinite

from .contracts import ClaimDecision
from .results import Prediction, Status, Violation

_CENT_PLACES = 2


@dataclass(frozen=True, slots=True)
class OutputCheck:
    status: Status | None
    prediction: Prediction | None = None
    violations: tuple[Violation, ...] = ()


def _unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate response field")
    return fields


def _violations(prediction: Prediction) -> tuple[Violation, ...]:
    result: list[Violation] = []
    payout = prediction.payout
    if payout < 0:
        result.append("negative_payout")
    _, digits, exponent = payout.as_tuple()
    if (
        isinstance(exponent, int)
        and exponent < -_CENT_PLACES
        and any(digits[exponent + _CENT_PLACES :])
    ):
        result.append("subcent_payout")
    if prediction.decision == "approve" and payout <= 0:
        result.append("approval_requires_positive_payout")
    if prediction.decision != "approve" and payout != 0:
        result.append("nonapproval_requires_zero_payout")
    if not prediction.rationale.strip():
        result.append("blank_rationale")
    return tuple(result)


def validate_output(content: str | None, schema: type[ClaimDecision]) -> OutputCheck:
    """Check schema and basic payout invariants without repairing outputs."""
    if content is None:
        return OutputCheck("invalid_response")
    try:
        raw = json.loads(content, parse_float=Decimal, object_pairs_hook=_unique_fields)
        answer = schema.model_validate(raw, strict=True, extra="forbid")
    except ValueError:
        return OutputCheck("invalid_response")
    if not isfinite(answer.payout):
        return OutputCheck("invalid_response")
    prediction = Prediction(
        decision=answer.decision,
        payout=Decimal(raw["payout"]),
        rationale=answer.rationale,
    )
    violations = _violations(prediction)
    return OutputCheck(
        "business_violation" if violations else "valid", prediction, violations
    )
