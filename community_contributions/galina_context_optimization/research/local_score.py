"""Score sealed development runs and compare their per-claim predictions."""

import argparse
from collections import defaultdict
from pathlib import Path
from typing import TypedDict

from pydantic import TypeAdapter

from .evaluation import ReferenceAnswer, prediction_matches, summarize_run
from .results import (
    Arm,
    AttemptRow,
    Decision,
    Failure,
    Manifest,
    Status,
    json_bytes,
    read_sealed_run,
    write_atomic,
)


class PairedPrediction(TypedDict):
    decision: Decision | None
    payout: str | None
    rationale: str | None
    status: Status | None
    failure: Failure | None
    input_tokens: int | None
    output_tokens: int | None
    attempt_latency_seconds: float
    attempts: int
    correct: tuple[bool, bool, bool]


class PairedCase(TypedDict):
    claim_id: str
    difficulty: str | None
    reference_decision: Decision
    reference_payout: str
    by_arm: dict[Arm, PairedPrediction]


class PairReport(TypedDict):
    overall: dict[str, dict[str, int]]
    wording_only: dict[str, dict[str, int]] | None


def pair_counts(
    cases: list[PairedCase], first: Arm = "B2", second: Arm = "B4"
) -> dict[str, dict[str, int]]:
    counts = {}
    for index, metric in enumerate(("decision", "within_one_dollar", "exact_cents")):
        first_wins = second_wins = ties = 0
        for case in cases:
            left = case["by_arm"][first]["correct"][index]
            right = case["by_arm"][second]["correct"][index]
            first_wins += left and not right
            second_wins += right and not left
            ties += left == right
        counts[metric] = {
            f"{first.lower()}_wins": first_wins,
            f"{second.lower()}_wins": second_wins,
            "ties": ties,
        }
    return counts


def _paired_cases(
    manifest: Manifest, rows: list[AttemptRow], answers: dict[str, ReferenceAnswer]
) -> list[PairedCase]:
    by_case: dict[str, dict[Arm, PairedPrediction]] = {
        claim_id: {} for claim_id in answers
    }
    latencies: defaultdict[int, float] = defaultdict(float)
    for row in rows:
        latencies[row.slot_index] += row.telemetry.latency_seconds
        if row.status is None:
            continue
        slot = manifest.definition.slots[row.slot_index]
        prediction = row.prediction
        by_case[slot.claim_id][slot.arm] = {
            "decision": prediction.decision if prediction else None,
            "payout": str(prediction.payout) if prediction else None,
            "rationale": prediction.rationale if prediction else None,
            "status": row.status,
            "failure": row.telemetry.failure,
            "input_tokens": row.telemetry.usage.input_tokens,
            "output_tokens": row.telemetry.usage.output_tokens,
            "attempt_latency_seconds": latencies[row.slot_index],
            "attempts": row.attempt,
            "correct": prediction_matches(prediction, answers[slot.claim_id]),
        }
    return [
        {
            "claim_id": claim_id,
            "difficulty": answers[claim_id].difficulty,
            "reference_decision": answers[claim_id].decision,
            "reference_payout": str(answers[claim_id].payout),
            "by_arm": by_case[claim_id],
        }
        for claim_id in manifest.definition.config.claim_ids
    ]


def _development_answers(claim_ids: tuple[str, ...]) -> dict[str, ReferenceAnswer]:
    path = Path(__file__).resolve().parents[3] / "data/evals/decisions.json"
    references = TypeAdapter(list[ReferenceAnswer]).validate_json(path.read_bytes())
    by_id = {answer.claim_id: answer for answer in references}
    if len(references) != len(by_id) or not set(claim_ids) <= by_id.keys():
        raise ValueError(
            "Course development references do not cover the sealed schedule uniquely"
        )
    return {claim_id: by_id[claim_id] for claim_id in claim_ids}


def _verify_comparison(manifest: Manifest, baseline: Manifest) -> None:
    actual = manifest.definition
    previous = baseline.definition
    if (
        previous.config.model_copy(update={"arms": ("E1",)}) != actual.config
        or previous.config.arms != ("B2", "B4")
        or previous.provider != actual.provider
        or previous.inputs_sha256 != actual.inputs_sha256
    ):
        raise ValueError("The sealed baseline and evidence run configurations differ")


def _pair_report(
    cases: list[PairedCase], *, wording_only: bool, first: Arm, second: Arm
) -> PairReport:
    wording = [case for case in cases if case["difficulty"] in {"routine", "hard"}]
    return {
        "overall": pair_counts(cases, first, second),
        "wording_only": pair_counts(wording, first, second) if wording_only else None,
    }


def score_development_baseline(
    run_directory: Path, *, baseline_directory: Path | None = None
) -> None:
    """Use course development references only after verifying the sealed ledgers."""
    manifest, rows = read_sealed_run(run_directory)
    config = manifest.definition.config
    arms = {"E1"} if baseline_directory else {"B2", "B4"}
    if (
        config.split != "development"
        or config.repetitions != 1
        or set(config.arms) != arms
    ):
        raise ValueError(
            "Expected a single-repetition development baseline or evidence run"
        )
    baseline = read_sealed_run(baseline_directory) if baseline_directory else None
    if baseline:
        _verify_comparison(manifest, baseline[0])
    answers = _development_answers(config.claim_ids)
    report = summarize_run(manifest, rows, answers)
    cases = _paired_cases(manifest, rows, answers)
    wording_only = report["wording_only"] is not None
    pairs: dict[str, object] = {"run_id": manifest.run_id, "cases": cases}
    if baseline:
        past_manifest, past_rows = baseline
        past_cases = _paired_cases(past_manifest, past_rows, answers)
        for case, past in zip(cases, past_cases, strict=True):
            case["by_arm"].update(past["by_arm"])
        pairs["baseline_metrics"] = summarize_run(past_manifest, past_rows, answers)
        pairs["vs_b4"] = _pair_report(
            cases, wording_only=wording_only, first="B4", second="E1"
        )
        pairs["vs_b2"] = _pair_report(
            cases, wording_only=wording_only, first="B2", second="E1"
        )
    else:
        pairs.update(
            _pair_report(cases, wording_only=wording_only, first="B2", second="B4")
        )
    write_atomic(run_directory / "metrics.json", json_bytes(report) + b"\n")
    write_atomic(run_directory / "paired.json", json_bytes(pairs) + b"\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--baseline-run", type=Path)
    args = parser.parse_args()
    score_development_baseline(args.run, baseline_directory=args.baseline_run)


if __name__ == "__main__":
    main()
