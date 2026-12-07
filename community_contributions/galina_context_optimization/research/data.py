"""Load exactly the staged development business inputs."""

import json
from collections.abc import Callable
from decimal import Decimal
from math import isfinite
from pathlib import Path
from typing import cast

from pydantic import TypeAdapter

from .contracts import Claim, DevelopmentInputs, PlanCatalogue, Policy

_FILES = {
    "claims.json",
    "policies.json",
    "plans.json",
    "policy_wording.md",
    "policy_wording_short.md",
}
_DEVELOPMENT_CLAIM_COUNT = 25
_CLAIMS = TypeAdapter(list[Claim])
_POLICIES = TypeAdapter(list[Policy])
_PLANS = TypeAdapter(PlanCatalogue)


def _staged_files(directory: Path) -> dict[str, Path]:
    if directory.is_symlink() or directory.is_junction() or not directory.is_dir():
        raise ValueError("A staged input directory is required")
    root = directory.resolve()
    files = {path.name: path for path in root.iterdir()}
    if unexpected := files.keys() - _FILES:
        raise ValueError(f"Unexpected staged entries: {', '.join(sorted(unexpected))}")
    if missing := _FILES - files.keys():
        raise ValueError(
            f"Required staged files are missing: {', '.join(sorted(missing))}"
        )
    for path in files.values():
        if path.resolve().parent != root or path.is_symlink() or path.is_junction():
            raise ValueError(
                f"{path.name} is a link or resolves outside the staged input directory"
            )
        if not path.is_file():
            raise ValueError(f"{path.name} must be a regular file")
    return files


def _unique_json_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate JSON field")
    return fields


def _read_float(literal: str) -> float:
    value = float(literal)
    if not isfinite(value) or Decimal(literal) != Decimal(str(value)):
        raise ValueError(
            f"monetary amount cannot be preserved as a JSON number: {literal}"
        )
    return value


def _read_json[T](path: Path, contract: TypeAdapter[T]) -> T:
    try:
        value: object = json.loads(
            path.read_text(encoding="utf-8"),
            object_pairs_hook=_unique_json_fields,
            parse_float=_read_float,
        )
        contract.validate_python(value, strict=True)
    except (OSError, ValueError) as error:
        raise ValueError(f"{path.name}: {error}") from error
    # Validation must leave the notebook's original key order and number types intact.
    return cast(T, value)


def _read_wording(path: Path) -> str:
    wording = path.read_text(encoding="utf-8")
    if not wording.strip():
        raise ValueError(f"The wording is empty in {path.name}")
    return wording


def _by_id[T](records: list[T], key: Callable[[T], str], name: str) -> dict[str, T]:
    indexed = {key(record): record for record in records}
    if len(indexed) != len(records):
        raise ValueError(f"duplicate {name} id")
    return indexed


def _linked_policies(
    claims: dict[str, Claim], policies: dict[str, Policy], catalogue: PlanCatalogue
) -> dict[str, Policy]:
    plans = _by_id(catalogue["plans"], lambda plan: plan["plan"], "plan")
    add_ons = _by_id(catalogue["add_ons"], lambda add_on: add_on["add_on"], "add-on")
    linked: dict[str, Policy] = {}
    for claim_id, claim in claims.items():
        policy_id = claim["policy_id"]
        policy = policies.get(policy_id)
        if policy is None:
            raise ValueError(f"Claim {claim_id} references missing policy {policy_id}")
        if claim["customer_id"] != policy["customer_id"]:
            raise ValueError(
                f"Claim {claim_id} and policy {policy_id} have different customer ids"
            )
        if policy["plan"] not in plans:
            raise ValueError(
                f"Policy {policy_id} references unknown plan {policy['plan']}"
            )
        if unknown := set(policy["add_ons"]) - add_ons.keys():
            raise ValueError(
                f"Policy {policy_id} references unknown add-ons: "
                f"{', '.join(sorted(unknown))}"
            )
        linked[policy_id] = policy
    return linked


def load_development(directory: Path) -> DevelopmentInputs:
    """Load the 25 development claims and retain only their linked policies."""
    files = _staged_files(directory)
    claims = _by_id(
        _read_json(files["claims.json"], _CLAIMS),
        lambda claim: claim["claim_id"],
        "claim",
    )
    if len(claims) != _DEVELOPMENT_CLAIM_COUNT:
        raise ValueError("The staged input must contain all 25 development claims")
    policies = _by_id(
        _read_json(files["policies.json"], _POLICIES),
        lambda policy: policy["policy_id"],
        "policy",
    )
    plans = _read_json(files["plans.json"], _PLANS)
    return DevelopmentInputs(
        claims=claims,
        policies=_linked_policies(claims, policies, plans),
        plans=plans,
        policy_wording=_read_wording(files["policy_wording.md"]),
        short_wording=_read_wording(files["policy_wording_short.md"]),
    )
