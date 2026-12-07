"""Score sealed predictions against an explicitly supplied reference file."""

import argparse
from collections import Counter
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Literal, Self, TypedDict

from pydantic import ConfigDict, Field, model_validator

from .results import (
    LEDGER_FILE,
    MANIFEST_FILE,
    SEAL_FILE,
    Arm,
    AttemptRow,
    Decision,
    Manifest,
    Prediction,
    Record,
    Split,
    json_bytes,
    read_sealed_run,
    write_atomic,
)


class ReferenceAnswer(Record):
    model_config = ConfigDict(extra="ignore")

    claim_id: str
    decision: Decision
    payout: Annotated[Decimal, Field(ge=0, decimal_places=2)]
    difficulty: Literal["routine", "hard", "manual"] | None = None

    @model_validator(mode="after")
    def check_outcome(self) -> Self:
        if (self.payout > 0) != (self.decision == "approve"):
            raise ValueError("Reference decision and payout disagree")
        return self


class ReferenceSet(Record):
    split: Split
    answers: tuple[ReferenceAnswer, ...]


class Accuracy(TypedDict):
    correct: int
    rate: float


class UsageTotal(TypedDict):
    total: int | float | None
    observations: int


class Latency(TypedDict):
    total: float
    mean_per_attempt: float


class Metrics(TypedDict):
    scheduled: int
    decision_accuracy: Accuracy
    joint_within_one_dollar: Accuracy
    joint_exact_cents: Accuracy
    false_approvals: int
    false_declines: int
    valid_referrals: int
    correct_referrals: int
    invalid_responses: int
    execution_failures: int
    business_violations: int
    attempts: int
    latency_seconds: Latency
    usage: dict[str, UsageTotal]


class ReportSection(TypedDict):
    overall: Metrics
    by_arm: dict[Arm, Metrics]


class Report(ReportSection):
    run_id: str
    split: Split
    wording_only: ReportSection | None


def _read_references(path: Path, manifest: Manifest) -> dict[str, ReferenceAnswer]:
    references = ReferenceSet.model_validate_json(path.read_bytes())
    answers = {answer.claim_id: answer for answer in references.answers}
    if references.split != manifest.definition.config.split:
        raise ValueError("Reference split does not match the manifest")
    if len(answers) != len(references.answers):
        raise ValueError("Duplicate claim IDs in references")
    if set(answers) != set(manifest.definition.config.claim_ids):
        raise ValueError("Reference claim IDs do not match the scheduled claims")
    return answers


def _usage_totals(rows: list[AttemptRow]) -> dict[str, UsageTotal]:
    result: dict[str, UsageTotal] = {}
    for field in (
        "input_tokens",
        "output_tokens",
        "cached_input_tokens",
        "reasoning_tokens",
        "cost_usd",
    ):
        values = [getattr(row.telemetry.usage, field) for row in rows]
        known = [value for value in values if value is not None]
        result[field] = {
            "total": sum(known) if known else None,
            "observations": len(known),
        }
    return result


def _accuracy(correct: int, scheduled: int) -> Accuracy:
    return {"correct": correct, "rate": correct / scheduled}


def prediction_matches(
    prediction: Prediction | None, answer: ReferenceAnswer
) -> tuple[bool, bool, bool]:
    """Return the decision, course tolerance and exact-cent matches."""
    if prediction is None or prediction.decision != answer.decision:
        return False, False, False
    return (
        True,
        abs(float(prediction.payout) - float(answer.payout)) <= 1,
        prediction.payout == answer.payout,
    )


def _scores(
    pairs: list[tuple[Prediction, ReferenceAnswer]], scheduled: int
) -> tuple[Accuracy, Accuracy, Accuracy]:
    matches = [prediction_matches(prediction, answer) for prediction, answer in pairs]
    return (
        _accuracy(sum(match[0] for match in matches), scheduled),
        _accuracy(sum(match[1] for match in matches), scheduled),
        _accuracy(sum(match[2] for match in matches), scheduled),
    )


def _aggregate(
    manifest: Manifest,
    rows: list[AttemptRow],
    answers: dict[str, ReferenceAnswer],
    scheduled: int,
) -> Metrics:
    terminal = [row for row in rows if row.status is not None]
    if len(terminal) != scheduled:
        raise ValueError("Terminal outcomes do not cover the scheduled denominator")
    pairs = [
        (row.prediction, answers[manifest.definition.slots[row.slot_index].claim_id])
        for row in terminal
        if row.prediction is not None
    ]
    referrals = [
        row
        for row in terminal
        if row.status == "valid"
        and row.prediction is not None
        and row.prediction.decision == "refer"
    ]
    counts = Counter(row.status for row in terminal)
    decision, joint, exact = _scores(pairs, scheduled)
    latency = sum(row.telemetry.latency_seconds for row in rows)
    return {
        "scheduled": scheduled,
        "decision_accuracy": decision,
        "joint_within_one_dollar": joint,
        "joint_exact_cents": exact,
        "false_approvals": sum(
            p.decision == "approve" and a.decision != "approve" for p, a in pairs
        ),
        "false_declines": sum(
            p.decision == "decline" and a.decision != "decline" for p, a in pairs
        ),
        "valid_referrals": len(referrals),
        "correct_referrals": sum(
            answers[manifest.definition.slots[row.slot_index].claim_id].decision
            == "refer"
            for row in referrals
        ),
        "invalid_responses": counts["invalid_response"],
        "execution_failures": counts["execution_failure"],
        "business_violations": counts["business_violation"],
        "attempts": len(rows),
        "latency_seconds": {"total": latency, "mean_per_attempt": latency / len(rows)},
        "usage": _usage_totals(rows),
    }


def _section(
    manifest: Manifest, rows: list[AttemptRow], answers: dict[str, ReferenceAnswer]
) -> ReportSection:
    slots = manifest.definition.slots
    selected = [row for row in rows if slots[row.slot_index].claim_id in answers]
    return {
        "overall": _aggregate(
            manifest, selected, answers, sum(slot.claim_id in answers for slot in slots)
        ),
        "by_arm": {
            arm: _aggregate(
                manifest,
                [row for row in selected if slots[row.slot_index].arm == arm],
                answers,
                sum(slot.claim_id in answers and slot.arm == arm for slot in slots),
            )
            for arm in manifest.definition.config.arms
        },
    }


def summarize_run(
    manifest: Manifest, attempts: list[AttemptRow], answers: dict[str, ReferenceAnswer]
) -> Report:
    """Summarize a verified run and its matched evaluator references."""
    wording = {
        key: answer
        for key, answer in answers.items()
        if answer.difficulty in {"routine", "hard"}
    }
    wording_only = (
        _section(manifest, attempts, wording)
        if wording and all(a.difficulty for a in answers.values())
        else None
    )
    return {
        **_section(manifest, attempts, answers),
        "run_id": manifest.run_id,
        "split": manifest.definition.config.split,
        "wording_only": wording_only,
    }


def score_run(run_directory: Path, reference_file: Path, output_file: Path) -> Report:
    """Verify the complete ledger, then read references and write separate metrics."""
    protected = {reference_file.resolve()}
    protected.update(
        (run_directory / name).resolve()
        for name in (MANIFEST_FILE, LEDGER_FILE, SEAL_FILE)
    )
    if output_file.resolve() in protected:
        raise ValueError(
            "Metrics output must be separate from predictions and references"
        )
    manifest, attempts = read_sealed_run(run_directory)
    answers = _read_references(reference_file, manifest)
    report = summarize_run(manifest, attempts, answers)
    write_atomic(output_file, json_bytes(report) + b"\n")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_directory", type=Path)
    parser.add_argument("reference_file", type=Path)
    parser.add_argument("output_file", type=Path)
    args = parser.parse_args()
    score_run(args.run_directory, args.reference_file, args.output_file)


if __name__ == "__main__":
    main()
