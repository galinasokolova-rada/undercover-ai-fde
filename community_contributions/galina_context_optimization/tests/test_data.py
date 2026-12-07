import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from community_contributions.galina_context_optimization.research.data import (
    load_development,
)

INPUT_FILES = {
    "claims.json",
    "policies.json",
    "plans.json",
    "policy_wording.md",
    "policy_wording_short.md",
}


def edit_json(path: Path, edit: Callable[[Any], None]) -> None:
    value = json.loads(path.read_text(encoding="utf-8"))
    edit(value)
    path.write_text(json.dumps(value), encoding="utf-8")


def test_loads_complete_development_bundle_in_source_order(staged: Path) -> None:
    claims = json.loads((staged / "claims.json").read_text(encoding="utf-8"))
    bundle = load_development(staged)
    assert len(bundle.claims) == 25
    assert list(bundle.claims.values()) == claims
    assert bundle.claims["CLM-1001"]["documents"] == claims[0]["documents"]
    assert set(bundle.policies) == {claim["policy_id"] for claim in claims}
    assert len(bundle.policies) == 25
    assert bundle.plans["deductible_applies_to"] == ["baggage", "emergency_medical"]
    assert bundle.policy_wording.startswith("# UnderCover Travel Insurance")
    assert bundle.short_wording.startswith("# UnderCover Travel Insurance")


def test_reads_only_the_named_business_files_without_eval_directory(
    staged: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    read_text = Path.read_text
    reads = []

    def checked_read(path: Path, *args, **kwargs) -> str:
        assert path.parent == staged
        assert path.name in INPUT_FILES
        reads.append(path.name)
        return read_text(path, *args, **kwargs)

    assert {path.name for path in staged.iterdir()} == INPUT_FILES
    monkeypatch.setattr(Path, "read_text", checked_read)
    load_development(staged)
    assert sorted(reads) == sorted(INPUT_FILES)


@pytest.mark.parametrize("name", ["claims.json", "policies.json"])
def test_rejects_duplicate_record_ids(staged: Path, name: str) -> None:
    edit_json(staged / name, lambda records: records.append(records[0]))
    with pytest.raises(ValueError, match="duplicate.*id"):
        load_development(staged)


def test_rejects_incomplete_development_queue(staged: Path) -> None:
    edit_json(staged / "claims.json", lambda records: records.pop())
    with pytest.raises(ValueError, match="25 development claims"):
        load_development(staged)


def test_rejects_missing_policy_join(staged: Path) -> None:
    edit_json(staged / "policies.json", lambda records: records.pop(0))
    with pytest.raises(ValueError, match="CLM-1001.*POL-2001"):
        load_development(staged)


def test_rejects_duplicate_plan_ids(staged: Path) -> None:
    edit_json(
        staged / "plans.json",
        lambda catalogue: catalogue["plans"].append(catalogue["plans"][0]),
    )
    with pytest.raises(ValueError, match="duplicate plan id"):
        load_development(staged)


def test_rejects_blank_id(staged: Path) -> None:
    edit_json(staged / "claims.json", lambda records: records[0].update(claim_id=" "))
    with pytest.raises(ValueError, match="claim_id"):
        load_development(staged)


@pytest.mark.parametrize(
    ("key", "value", "error"),
    [
        ("customer_id", "ANOTHER", "customer"),
        ("plan", "unknown", "plan"),
        ("add_ons", ["unknown"], "add-on"),
        ("purchased_on", "2026-02-29", "purchased_on"),
    ],
)
def test_rejects_invalid_linked_policy(
    staged: Path, key: str, value: str | list[str], error: str
) -> None:
    edit_json(staged / "policies.json", lambda records: records[0].update({key: value}))
    with pytest.raises(ValueError, match=error):
        load_development(staged)


@pytest.mark.parametrize("value", ["2026-02-30", "20260618", "2026-W25-4", 20260618])
def test_rejects_invalid_incident_date(staged: Path, value: str | int) -> None:
    edit_json(
        staged / "claims.json", lambda records: records[0].update(incident_date=value)
    )
    with pytest.raises(ValueError, match="incident_date"):
        load_development(staged)


@pytest.mark.parametrize(
    "value", [True, "245.0", -1, 0.001, float("nan"), float("inf")]
)
def test_rejects_invalid_money(staged: Path, value: object) -> None:
    def update_item(claims) -> None:
        claims[0]["items"][0]["amount"] = value

    edit_json(staged / "claims.json", update_item)
    with pytest.raises(ValueError, match="amount"):
        load_development(staged)


def test_rejects_sub_cent_precision_hidden_by_float_rounding(staged: Path) -> None:
    path = staged / "claims.json"
    contents = path.read_text(encoding="utf-8").replace(
        "245.0", "245.000000000000001", 1
    )
    path.write_text(contents, encoding="utf-8")
    with pytest.raises(ValueError, match="amount"):
        load_development(staged)


def test_requires_complete_document_fields(staged: Path) -> None:
    edit_json(
        staged / "claims.json",
        lambda records: records[0]["documents"][0].pop("content"),
    )
    with pytest.raises(ValueError, match="content"):
        load_development(staged)


def test_rejects_unexpected_record_fields(staged: Path) -> None:
    edit_json(
        staged / "claims.json", lambda records: records[0].update(difficulty="marker")
    )
    with pytest.raises(ValueError, match="difficulty"):
        load_development(staged)


def test_rejects_malformed_json(staged: Path) -> None:
    (staged / "claims.json").write_text("[", encoding="utf-8")
    with pytest.raises(ValueError, match="claims.json"):
        load_development(staged)


def test_rejects_duplicate_json_fields(staged: Path) -> None:
    path = staged / "claims.json"
    contents = path.read_text(encoding="utf-8").replace(
        '"claim_id":', '"claim_id": "X", "claim_id":', 1
    )
    path.write_text(contents, encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate JSON field"):
        load_development(staged)


def test_rejects_missing_and_empty_files(staged: Path) -> None:
    path = staged / "policy_wording_short.md"
    path.write_text(" \n", encoding="utf-8")
    with pytest.raises(ValueError, match=r"empty.*policy_wording_short\.md"):
        load_development(staged)
    path.unlink()
    with pytest.raises(ValueError, match=r"missing.*policy_wording_short\.md"):
        load_development(staged)


def test_rejects_unexpected_file(staged: Path) -> None:
    (staged / "unexpected.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match=r"unexpected\.json"):
        load_development(staged)


def test_rejects_a_directory_in_place_of_a_file(staged: Path) -> None:
    path = staged / "claims.json"
    path.unlink()
    path.mkdir()
    with pytest.raises(ValueError, match="regular file"):
        load_development(staged)


def test_requires_a_staging_directory(staged: Path) -> None:
    with pytest.raises(ValueError, match="staged input directory"):
        load_development(staged / "missing")


def test_rejects_path_escape_before_reading(
    staged: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    resolve = Path.resolve

    def escaped(path: Path, *args, **kwargs) -> Path:
        if path == staged / "claims.json":
            return staged.parent / "outside.json"
        return resolve(path, *args, **kwargs)

    def reject_read(*_args, **_kwargs) -> str:
        pytest.fail("Paths must be validated before any file is read")

    monkeypatch.setattr(Path, "resolve", escaped)
    monkeypatch.setattr(Path, "read_text", reject_read)
    with pytest.raises(ValueError, match="outside"):
        load_development(staged)
