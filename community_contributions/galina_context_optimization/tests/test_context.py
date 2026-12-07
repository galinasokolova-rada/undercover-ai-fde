import hashlib
import json
from collections.abc import Callable
from copy import deepcopy
from pathlib import Path

import pytest
from openai.lib._pydantic import to_strict_json_schema

from community_contributions.galina_context_optimization.research.context import (
    build_b2,
    build_b4,
    build_e1,
)
from community_contributions.galina_context_optimization.research.contracts import (
    BaselineRequest,
    DevelopmentInputs,
)
from community_contributions.galina_context_optimization.research.data import (
    load_development,
)

REPO = Path(__file__).resolve().parents[3]
FIXTURE = Path(__file__).parent / "fixtures" / "notebook_baselines.json"
BUILDERS = {"B2": build_b2, "B4": build_b4}


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


@pytest.mark.parametrize("arm", BUILDERS)
def test_fixture_notebook_cell_provenance(arm: str) -> None:
    reference = json.loads(FIXTURE.read_text(encoding="utf-8"))["baselines"][arm]
    notebook = json.loads((REPO / reference["notebook"]).read_text(encoding="utf-8"))
    captured = reference["cells_sha256"]
    assert {
        cell["id"]: digest("".join(cell["source"]))
        for cell in notebook["cells"]
        if cell["id"] in captured
    } == captured


@pytest.mark.parametrize(("arm", "builder"), BUILDERS.items())
def test_exact_notebook_parity(
    staged: Path, arm: str, builder: Callable[[DevelopmentInputs, str], BaselineRequest]
) -> None:
    reference = json.loads(FIXTURE.read_text(encoding="utf-8"))["baselines"][arm]
    inputs = load_development(staged)
    sample = builder(inputs, "CLM-1001")
    assert sample.messages == reference["claim_1001_messages"]
    assert sample.response_format.model_json_schema() == reference["response_schema"]
    assert (
        to_strict_json_schema(sample.response_format)
        == reference["openai_strict_schema"]
    )
    assert list(sample.response_format.model_fields) == [
        "rationale",
        "decision",
        "payout",
    ]
    assert set(inputs.claims) == set(reference["message_sha256"])
    for claim_id, hashes in reference["message_sha256"].items():
        messages = builder(inputs, claim_id).messages
        assert [message["role"] for message in messages] == ["system", "user"]
        assert [digest(message["content"]) for message in messages] == hashes, claim_id


@pytest.mark.parametrize(("arm", "builder"), BUILDERS.items())
def test_preserves_notebook_order_escaping_and_numeric_rendering(
    staged: Path, arm: str, builder: Callable[[DevelopmentInputs, str], BaselineRequest]
) -> None:
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    path = staged / "claims.json"
    claims = json.loads(path.read_text(encoding="utf-8"))
    claims[0] = fixture["synthetic_claim"]
    path.write_text(json.dumps(claims), encoding="utf-8")
    inputs = load_development(staged)
    request = builder(inputs, "SYN-PARITY")
    assert request.messages == fixture["baselines"][arm]["synthetic_messages"]


def test_b4_reports_missing_required_heading(staged: Path) -> None:
    path = staged / "policy_wording_short.md"
    wording = path.read_text(encoding="utf-8")
    path.write_text(
        wording.replace("## Trip Delay\n", "## Renamed\n"), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="Trip Delay"):
        build_b4(load_development(staged), "CLM-1001")


def test_e1_changes_only_document_contents_for_every_claim(staged: Path) -> None:
    inputs = load_development(staged)
    original = deepcopy(inputs)
    for claim_id, claim in inputs.claims.items():
        _assert_evidence_only(inputs, claim_id)
        e1_claim = build_e1(inputs, claim_id).messages[1]["content"]
        assert (
            json.loads(e1_claim.split("\n\n# Claim\n\n", 1)[1])["documents"]
            == claim["documents"]
        )
    assert inputs == original


def test_e1_preserves_unicode_escaping_and_document_order(staged: Path) -> None:
    path = staged / "claims.json"
    claims = json.loads(path.read_text(encoding="utf-8"))
    claims[0] = json.loads(FIXTURE.read_text(encoding="utf-8"))["synthetic_claim"]
    path.write_text(json.dumps(claims), encoding="utf-8")
    inputs = load_development(staged)
    _assert_evidence_only(inputs, "SYN-PARITY")
    user = build_e1(inputs, "SYN-PARITY").messages[1]["content"]
    assert json.dumps(inputs.claims["SYN-PARITY"]["documents"]) in user


def _assert_evidence_only(inputs: DevelopmentInputs, claim_id: str) -> None:
    b4 = build_b4(inputs, claim_id)
    e1 = build_e1(inputs, claim_id)
    assert b4.messages[0] == e1.messages[0]
    assert b4.response_format is e1.response_format
    b4_user = b4.messages[1]
    e1_user = e1.messages[1]
    assert b4_user["role"] == e1_user["role"]
    prefix, separator, claim_json = e1_user["content"].partition("\n\n# Claim\n\n")
    projected = json.loads(claim_json)
    for document in projected["documents"]:
        document.pop("content")
    assert prefix + separator + json.dumps(projected) + "\n" == b4_user["content"]
