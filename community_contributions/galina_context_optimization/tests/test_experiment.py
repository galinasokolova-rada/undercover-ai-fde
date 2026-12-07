import json
from dataclasses import replace
from pathlib import Path

import pytest

from community_contributions.galina_context_optimization.research import local_baseline
from community_contributions.galina_context_optimization.research.data import (
    load_development,
)
from community_contributions.galina_context_optimization.research.evaluation import (
    Report,
    score_run,
)
from community_contributions.galina_context_optimization.research.experiment import (
    BUILDERS,
    run_experiment,
)
from community_contributions.galina_context_optimization.research.local_score import (
    score_development_baseline,
)
from community_contributions.galina_context_optimization.research.providers import (
    FakeProvider,
    ProviderReply,
)
from community_contributions.galina_context_optimization.research.results import (
    AttemptTelemetry,
    ExperimentConfig,
    ProviderConfig,
    Usage,
    read_sealed_run,
)

FAKE = ProviderConfig(kind="fake", model="scripted")
CLAIMS = ("SYN-A", "SYN-B", "SYN-C")


@pytest.fixture
def synthetic(staged):
    inputs = load_development(staged)
    claim = inputs.claims["CLM-1001"]
    policy = inputs.policies[claim["policy_id"]]
    policy = {
        **policy,
        "policy_id": "SYN-P",
        "customer_id": "SYN-CUSTOMER",
        "travelers": ["Fixture Traveler"],
    }
    return replace(
        inputs,
        policies={"SYN-P": policy},
        claims={
            claim_id: {
                **claim,
                "claim_id": claim_id,
                "policy_id": "SYN-P",
                "customer_id": "SYN-CUSTOMER",
                "story": f"Synthetic narrative {claim_id}",
                "documents": [],
            }
            for claim_id in CLAIMS
        },
    )


@pytest.fixture
def config():
    return ExperimentConfig(
        split="synthetic",
        claim_ids=CLAIMS,
        arms=("B2", "B4"),
        max_attempts=2,
        retry_delay_seconds=0,
    )


def decision(kind, payout):
    return ProviderReply(
        f'{{"rationale":"Synthetic response.","decision":"{kind}","payout":{payout}}}',
        AttemptTelemetry(
            latency_seconds=0.25,
            usage=Usage(input_tokens=10, output_tokens=5, cost_usd=0),
        ),
    )


def timeout():
    return ProviderReply(None, AttemptTelemetry(latency_seconds=0.5, failure="timeout"))


def references(path):
    path.write_text(
        json.dumps(
            {
                "split": "synthetic",
                "answers": [
                    {
                        "claim_id": "SYN-A",
                        "decision": "approve",
                        "payout": "100.00",
                        "difficulty": "routine",
                    },
                    {
                        "claim_id": "SYN-B",
                        "decision": "decline",
                        "payout": "0",
                        "difficulty": "hard",
                    },
                    {
                        "claim_id": "SYN-C",
                        "decision": "refer",
                        "payout": "0",
                        "difficulty": "manual",
                        "note": "reference-only-marker",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    return path


def test_offline_integration_resume_and_independent_evaluation(
    tmp_path, synthetic, config, monkeypatch
):
    run = tmp_path / "experiment"
    labels = references(tmp_path / "synthetic-references.json")
    ledger = run / "predictions.jsonl"
    read_bytes, read_text = Path.read_bytes, Path.read_text

    def checked_bytes(path):
        assert path != labels, "inference tried to read references"
        return read_bytes(path)

    def checked_text(path, *args, **kwargs):
        assert path != labels, "inference tried to read references"
        return read_text(path, *args, **kwargs)

    class ObservedFake(FakeProvider):
        def complete(self, request):
            assert (run / "manifest.json").is_file()
            assert "reference-only-marker" not in str(request.messages)
            assert len(read_bytes(ledger).splitlines()) == len(self.requests)
            return super().complete(request)

    first = ObservedFake(
        FAKE,
        [
            decision("approve", "100"),
            timeout(),
            timeout(),
            timeout(),
            KeyboardInterrupt(),
        ],
    )
    with monkeypatch.context() as patch:
        patch.setattr(Path, "read_bytes", checked_bytes)
        patch.setattr(Path, "read_text", checked_text)
        with pytest.raises(KeyboardInterrupt):
            run_experiment(run, synthetic, config, first)
        assert len(ledger.read_bytes().splitlines()) == 4
        assert not (run / "seal.json").exists()
        with ledger.open("ab") as stream:
            stream.write(b'{"value":')
        second = FakeProvider(
            FAKE,
            [
                decision("decline", "0.50"),
                decision("approve", "12"),
                decision("refer", "0"),
                decision("decline", "0"),
            ],
        )
        run_experiment(run, synthetic, config, second, resume=True)
    assert len(first.requests) == 5
    assert len(second.requests) == 4
    assert all(
        "SYN-A" not in request.messages[1]["content"] for request in second.requests
    )
    assert b"reference-only-marker" not in ledger.read_bytes()
    manifest, rows = read_sealed_run(run)
    assert len(manifest.definition.slots) == 6
    assert [(row.slot_index, row.attempt) for row in rows] == [
        (0, 1),
        (1, 1),
        (1, 2),
        (2, 1),
        (2, 2),
        (3, 1),
        (4, 1),
        (5, 1),
    ]
    output = tmp_path / "metrics.json"
    metrics = score_run(run, labels, output)
    assert json.loads(output.read_text(encoding="utf-8")) == metrics
    assert score_run(run, labels, tmp_path / "metrics-again.json") == metrics
    assert_integration_metrics(metrics)


def assert_integration_metrics(metrics: Report) -> None:
    overall = metrics["overall"]
    assert overall["scheduled"] == 6
    assert overall["decision_accuracy"] == {"correct": 3, "rate": 0.5}
    assert overall["joint_within_one_dollar"] == {"correct": 3, "rate": 0.5}
    assert overall["joint_exact_cents"] == {"correct": 2, "rate": 2 / 6}
    assert overall["false_approvals"] == 1
    assert overall["false_declines"] == 1
    assert overall["valid_referrals"] == 1
    assert overall["correct_referrals"] == 1
    assert overall["execution_failures"] == 1
    assert overall["business_violations"] == 1
    assert overall["attempts"] == 8
    assert overall["usage"]["input_tokens"] == {"total": 50, "observations": 5}
    assert overall["usage"]["cached_input_tokens"] == {"total": None, "observations": 0}
    assert overall["latency_seconds"]["total"] == 2.75
    assert metrics["by_arm"]["B2"]["scheduled"] == 3
    wording_only = metrics["wording_only"]
    assert wording_only is not None
    assert wording_only["overall"]["scheduled"] == 4


def interrupted(run, synthetic, config):
    provider = FakeProvider(FAKE, [decision("approve", "100"), KeyboardInterrupt()])
    with pytest.raises(KeyboardInterrupt):
        run_experiment(run, synthetic, config, provider)


@pytest.mark.parametrize(
    "change", ["configured_attempts", "provider", "input", "prompt"]
)
def test_resume_rejects_configuration_or_data_changes(
    tmp_path, synthetic, config, change, monkeypatch
):
    run = tmp_path / "run"
    interrupted(run, synthetic, config)
    provider = FakeProvider(FAKE, [])
    if change == "configured_attempts":
        config = config.model_copy(update={"max_attempts": 3})
    elif change == "provider":
        provider = FakeProvider(ProviderConfig(kind="fake", model="different"), [])
    elif change == "input":
        synthetic = replace(synthetic, short_wording=synthetic.short_wording + "\n")
    else:
        monkeypatch.setitem(BUILDERS, "B4", BUILDERS["B2"])
    with pytest.raises(ValueError, match="manifest|configuration"):
        run_experiment(run, synthetic, config, provider, resume=True)
    assert provider.requests == []


@pytest.mark.parametrize(
    "corruption",
    ["duplicate", "foreign", "complete_bad_line", "checksum", "missing", "manifest"],
)
def test_resume_rejects_corruption(tmp_path, synthetic, config, corruption):
    run = tmp_path / "run"
    interrupted(run, synthetic, config)
    path = run / "predictions.jsonl"
    raw = path.read_bytes()
    if corruption == "duplicate":
        path.write_bytes(raw + raw)
    elif corruption == "foreign":
        other = tmp_path / "other"
        interrupted(other, synthetic, config)
        path.write_bytes((other / path.name).read_bytes())
    elif corruption == "complete_bad_line":
        path.write_bytes(raw + b"{}\n")
    elif corruption == "checksum":
        path.write_bytes(raw.replace(b"Synthetic response.", b"Modified response."))
    elif corruption == "missing":
        path.unlink()
    else:
        (run / "manifest.json").write_bytes(b"{}\n")
    provider = FakeProvider(FAKE, [])
    with pytest.raises((ValueError, FileNotFoundError)):
        run_experiment(run, synthetic, config, provider, resume=True)
    assert provider.requests == []


def test_course_scorer_pairs_cases_after_seal(tmp_path, synthetic, config, monkeypatch):
    run = tmp_path / "run"
    plan = config.model_copy(update={"split": "development"})
    doc = references(tmp_path / "synthetic.json")
    answers = json.loads(doc.read_text(encoding="utf-8"))["answers"]
    read_bytes = Path.read_bytes
    reads = []

    def checked_read(path):
        if path.name == "decisions.json":
            assert (run / "seal.json").is_file()
            reads.append(path.name)
            return json.dumps(answers).encode()
        return read_bytes(path)

    monkeypatch.setattr(Path, "read_bytes", checked_read)
    responses = [
        decision("approve", "100"),
        decision("decline", "0"),
        decision("approve", "1"),
        decision("decline", "0"),
        decision("refer", "0"),
        decision("refer", "0"),
    ]
    run_experiment(run, synthetic, plan, FakeProvider(FAKE, responses))
    assert reads == []
    score_development_baseline(run)
    assert reads == ["decisions.json"]
    paired = json.loads((run / "paired.json").read_text(encoding="utf-8"))
    assert paired["overall"]["decision"] == {"b2_wins": 1, "b4_wins": 1, "ties": 1}
    assert paired["wording_only"]["exact_cents"] == {
        "b2_wins": 1,
        "b4_wins": 1,
        "ties": 0,
    }
    assert [case["claim_id"] for case in paired["cases"]] == list(CLAIMS)


def test_evidence_run_scores_only_after_matching_seals(
    tmp_path, synthetic, config, monkeypatch
):
    baseline = tmp_path / "baseline"
    evidence = tmp_path / "evidence"
    plan = config.model_copy(update={"split": "development"})
    doc = references(tmp_path / "synthetic.json")
    answers = json.loads(doc.read_text(encoding="utf-8"))["answers"]
    read_bytes = Path.read_bytes
    reads = []

    def checked_read(path):
        if path.name == "decisions.json":
            assert (baseline / "seal.json").is_file()
            assert (evidence / "seal.json").is_file()
            reads.append(path.name)
            return json.dumps(answers).encode()
        return read_bytes(path)

    monkeypatch.setattr(Path, "read_bytes", checked_read)
    run_experiment(
        baseline, synthetic, plan, FakeProvider(FAKE, [decision("refer", "0")] * 6)
    )
    evidence_plan = plan.model_copy(update={"arms": ("E1",)})
    provider = FakeProvider(
        FAKE,
        [decision("approve", "100"), decision("decline", "0"), decision("refer", "0")],
    )
    run_experiment(evidence, synthetic, evidence_plan, provider)
    assert len(provider.requests) == 3
    assert all(
        "reference-only-marker" not in str(request.messages)
        for request in provider.requests
    )
    assert reads == []
    score_development_baseline(evidence, baseline_directory=baseline)
    assert reads == ["decisions.json"]
    comparison = json.loads((evidence / "paired.json").read_text(encoding="utf-8"))
    assert comparison["vs_b4"]["overall"]["exact_cents"] == {
        "b4_wins": 0,
        "e1_wins": 2,
        "ties": 1,
    }
    assert comparison["vs_b2"]["wording_only"]["decision"] == {
        "b2_wins": 0,
        "e1_wins": 2,
        "ties": 0,
    }


def test_saved_baseline_requires_matching_input_and_prompt_hashes(
    tmp_path, synthetic, config, monkeypatch
):
    baseline = tmp_path / "baseline"
    plan = config.model_copy(
        update={"split": "development", "retry_delay_seconds": 1.0}
    )
    run_experiment(
        baseline, synthetic, plan, FakeProvider(FAKE, [decision("refer", "0")] * 6)
    )
    local_baseline.verify_baseline(baseline, synthetic, FAKE, CLAIMS)
    changed = replace(synthetic, short_wording=synthetic.short_wording + "\n")
    with pytest.raises(ValueError, match="input fingerprint"):
        local_baseline.verify_baseline(baseline, changed, FAKE, CLAIMS)
    monkeypatch.setitem(BUILDERS, "B4", BUILDERS["B2"])
    with pytest.raises(ValueError, match="prompt differs"):
        local_baseline.verify_baseline(baseline, synthetic, FAKE, CLAIMS)


def test_evaluator_rejects_partial_and_modified_ledger(tmp_path, synthetic, config):
    run = tmp_path / "run"
    labels = references(tmp_path / "answers.json")
    interrupted(run, synthetic, config)
    with pytest.raises(ValueError, match="sealed"):
        score_run(run, labels, tmp_path / "metrics.json")
    run_experiment(
        run,
        synthetic,
        config,
        FakeProvider(FAKE, [decision("refer", "0")] * 5),
        resume=True,
    )
    path = run / "predictions.jsonl"
    path.write_bytes(
        path.read_bytes().replace(b"Synthetic response.", b"Changed response.", 1)
    )
    with pytest.raises(ValueError, match="digest|checksum"):
        score_run(run, labels, tmp_path / "metrics.json")


def test_declared_repetitions_retry_budget_and_failure_kinds(
    tmp_path, synthetic, config
):
    plan = config.model_copy(
        update={"claim_ids": ("SYN-A",), "arms": ("B2",), "repetitions": 3}
    )
    refusal = ProviderReply(
        None, AttemptTelemetry(latency_seconds=0.1, failure="refusal")
    )
    malformed = ProviderReply("{", AttemptTelemetry(latency_seconds=0.2))
    provider = FakeProvider(FAKE, [timeout(), timeout(), refusal, malformed])
    run_experiment(tmp_path / "run", synthetic, plan, provider)
    manifest, rows = read_sealed_run(tmp_path / "run")
    assert [slot.repetition for slot in manifest.definition.slots] == [1, 2, 3]
    assert [row.status for row in rows] == [
        None,
        "execution_failure",
        "execution_failure",
        "invalid_response",
    ]
    assert len(provider.requests) == 4


def test_resume_preserves_remaining_budget_and_sealed_run(tmp_path, synthetic, config):
    plan = config.model_copy(update={"claim_ids": ("SYN-A",), "arms": ("B2",)})
    run = tmp_path / "run"
    with pytest.raises(KeyboardInterrupt):
        run_experiment(
            run, synthetic, plan, FakeProvider(FAKE, [timeout(), KeyboardInterrupt()])
        )
    final = FakeProvider(FAKE, [timeout()])
    manifest = run_experiment(run, synthetic, plan, final, resume=True)
    assert len(final.requests) == 1
    _, rows = read_sealed_run(run)
    assert [row.status for row in rows] == [None, "execution_failure"]
    untouched = FakeProvider(FAKE, [])
    assert run_experiment(run, synthetic, plan, untouched, resume=True) == manifest
    assert untouched.requests == []


def test_course_tolerance_is_inclusive_and_exact_payout_is_separate(
    tmp_path, synthetic, config
):
    plan = config.model_copy(update={"claim_ids": ("SYN-A",), "repetitions": 2})
    run = tmp_path / "run"
    provider = FakeProvider(
        FAKE,
        [
            decision("approve", dollars)
            for dollars in ("101.00", "101.01", "100.00", "100.0001")
        ],
    )
    run_experiment(run, synthetic, plan, provider)
    path = tmp_path / "answers.json"
    path.write_text(
        '{"split":"synthetic","answers":[{"claim_id":"SYN-A","decision":"approve","payout":100}]}',
        encoding="utf-8",
    )
    metrics = score_run(run, path, tmp_path / "metrics.json")["overall"]
    assert metrics["scheduled"] == 4
    assert metrics["decision_accuracy"]["correct"] == 4
    assert metrics["joint_within_one_dollar"]["correct"] == 3
    assert metrics["joint_exact_cents"]["correct"] == 1
    assert metrics["business_violations"] == 1


@pytest.mark.parametrize(
    "alter", ["wrong_split", "missing_id", "extra_id", "duplicate_id", "protected_path"]
)
def test_evaluator_rejects_invalid_reference_sets_or_output(
    tmp_path, synthetic, config, alter
):
    run = tmp_path / "run"
    run_experiment(
        run, synthetic, config, FakeProvider(FAKE, [decision("refer", "0")] * 6)
    )
    path = references(tmp_path / "answers.json")
    raw = json.loads(path.read_text(encoding="utf-8"))
    output = tmp_path / "metrics.json"
    if alter == "wrong_split":
        raw["split"] = "development"
    elif alter == "missing_id":
        raw["answers"].pop()
    elif alter == "extra_id":
        raw["answers"][0]["claim_id"] = "UNSCHEDULED"
    elif alter == "duplicate_id":
        raw["answers"].append(raw["answers"][0])
    else:
        output = run / "manifest.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(ValueError, match="Reference|Duplicate|separate"):
        score_run(run, path, output)
