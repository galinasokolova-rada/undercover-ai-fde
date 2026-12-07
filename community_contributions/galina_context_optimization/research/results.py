"""Experiment records and durable, verifiable run files."""

import hashlib
import json
import os
from collections.abc import Iterator
from decimal import Decimal
from itertools import product
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Annotated, Literal, Self
from urllib.parse import urlsplit
from uuid import uuid4

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    NonNegativeFloat,
    NonNegativeInt,
    PositiveFloat,
    PositiveInt,
    model_validator,
)

Arm = Literal["B2", "B4", "E1"]
Split = Literal["development", "synthetic"]
Decision = Literal["approve", "decline", "refer"]
Failure = Literal[
    "timeout",
    "connection",
    "rate_limit",
    "unavailable",
    "provider_error",
    "refusal",
    "truncated",
    "invalid_response",
    "context_budget",
]
Status = Literal["valid", "business_violation", "invalid_response", "execution_failure"]
Violation = Literal[
    "negative_payout",
    "subcent_payout",
    "approval_requires_positive_payout",
    "nonapproval_requires_zero_payout",
    "blank_rationale",
]
RETRYABLE_FAILURES = frozenset({"timeout", "connection", "rate_limit", "unavailable"})
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]

MANIFEST_FILE = "manifest.json"
LEDGER_FILE = "predictions.jsonl"
SEAL_FILE = "seal.json"


class Record(BaseModel):
    model_config = ConfigDict(
        extra="forbid", strict=True, frozen=True, allow_inf_nan=False
    )


class ProviderConfig(Record):
    kind: Literal["fake", "ollama", "openrouter"]
    model: str = Field(min_length=1)
    endpoint: str | None = None
    timeout_seconds: PositiveFloat = 120.0
    temperature: NonNegativeFloat | None = None
    max_output_tokens: PositiveInt | None = None
    provider_endpoint: str | None = None
    reasoning_effort: (
        Literal["none", "minimal", "low", "medium", "high", "xhigh", "max"] | None
    ) = None
    context_size: PositiveInt | None = None
    think: bool | Literal["low", "medium", "high"] | None = None
    strict_context: bool = False
    model_digest: Digest | None = None
    server_version: str | None = None

    @model_validator(mode="after")
    def check_settings(self) -> Self:
        if self.endpoint is not None:
            address = urlsplit(self.endpoint)
            if address.scheme not in {"http", "https"} or not address.hostname:
                raise ValueError("An endpoint must be an HTTP(S) URL")
            if address.username is not None or address.query or address.fragment:
                raise ValueError(
                    "Endpoint credentials, queries and fragments are unsupported"
                )
        if self.kind != "openrouter" and (
            self.provider_endpoint or self.reasoning_effort
        ):
            raise ValueError("Provider routing and reasoning effort require OpenRouter")
        if self.kind != "ollama" and (
            self.context_size is not None
            or self.think is not None
            or self.strict_context
        ):
            raise ValueError("Context size and think settings require Ollama")
        if self.strict_context and (
            self.context_size is None
            or self.max_output_tokens is None
            or self.max_output_tokens >= self.context_size
        ):
            raise ValueError(
                "Strict context requires explicit context and output budgets"
            )
        return self


class ExperimentConfig(Record):
    split: Split
    claim_ids: tuple[str, ...] = Field(min_length=1)
    arms: tuple[Arm, ...] = Field(min_length=1)
    repetitions: PositiveInt = 1
    max_attempts: PositiveInt = 3
    retry_delay_seconds: NonNegativeFloat = 0.25

    @model_validator(mode="after")
    def check_unique_schedule(self) -> Self:
        if len(set(self.claim_ids)) != len(self.claim_ids) or len(
            set(self.arms)
        ) != len(self.arms):
            raise ValueError("Schedule claim IDs and arms must be unique")
        return self

    def schedule(self) -> Iterator[tuple[int, str, Arm]]:
        return product(range(1, self.repetitions + 1), self.claim_ids, self.arms)


class ScheduledSlot(Record):
    repetition: PositiveInt
    claim_id: str
    arm: Arm
    prompt_sha256: Digest


class RunDefinition(Record):
    config: ExperimentConfig
    provider: ProviderConfig
    inputs_sha256: Digest
    code_sha256: Digest
    slots: tuple[ScheduledSlot, ...]

    @model_validator(mode="after")
    def check_schedule(self) -> Self:
        actual = [(slot.repetition, slot.claim_id, slot.arm) for slot in self.slots]
        if actual != list(self.config.schedule()):
            raise ValueError("Manifest slots do not match the declared schedule")
        return self


class Manifest(Record):
    version: Literal[1] = 1
    run_id: str
    definition: RunDefinition


class Usage(Record):
    input_tokens: NonNegativeInt | None = None
    output_tokens: NonNegativeInt | None = None
    cached_input_tokens: NonNegativeInt | None = None
    reasoning_tokens: NonNegativeInt | None = None
    cost_usd: NonNegativeFloat | None = None


class AttemptTelemetry(Record):
    latency_seconds: NonNegativeFloat
    usage: Usage = Field(default_factory=Usage)
    failure: Failure | None = None
    status_code: int | None = None
    model: str | None = None
    provider: str | None = None
    finish_reason: str | None = None


class Prediction(Record):
    decision: Decision
    payout: Decimal
    rationale: str


class AttemptRow(Record):
    run_id: str
    slot_index: NonNegativeInt
    attempt: PositiveInt
    telemetry: AttemptTelemetry
    status: Status | None = None
    prediction: Prediction | None = None
    violations: tuple[Violation, ...] = ()

    @model_validator(mode="after")
    def check_outcome(self) -> Self:
        if (self.prediction is not None) != (
            self.status in {"valid", "business_violation"}
        ):
            raise ValueError("Prediction does not match the attempt status")
        if bool(self.violations) != (self.status == "business_violation"):
            raise ValueError("Business violations do not match the attempt status")
        if (self.telemetry.failure is not None) != (
            self.status in {None, "execution_failure"}
        ):
            raise ValueError("Provider failure does not match the attempt status")
        return self


class _Checked[T: Record](Record):
    value: T
    sha256: Digest


class _Seal(Record):
    manifest_sha256: Digest
    ledger_sha256: Digest


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def json_bytes(value: object, *, sort_keys: bool = True) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=sort_keys,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def _digest(value: Record) -> str:
    return sha256(json_bytes(value.model_dump(mode="json")))


def _load_checked[T: Record](raw: bytes, kind: type[_Checked[T]], name: str) -> T:
    try:
        checked = kind.model_validate_json(raw)
    except ValueError as error:
        raise ValueError(f"Invalid {name}") from error
    if checked.sha256 != _digest(checked.value):
        raise ValueError(f"Invalid {name} checksum")
    return checked.value


def write_atomic(path: Path, content: bytes) -> None:
    """Publish a complete file after syncing it in the same directory."""
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(content)
        stream.flush()
        os.fsync(stream.fileno())
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def _read_manifest(directory: Path) -> Manifest:
    return _load_checked(
        (directory / MANIFEST_FILE).read_bytes(), _Checked[Manifest], "manifest"
    )


def _cursor(manifest: Manifest, rows: list[AttemptRow]) -> tuple[int, int]:
    slot_index, attempt = 0, 1
    maximum = manifest.definition.config.max_attempts
    for row in rows:
        expected = (manifest.run_id, slot_index, attempt)
        if (row.run_id, row.slot_index, row.attempt) != expected or slot_index >= len(
            manifest.definition.slots
        ):
            raise ValueError("Duplicate, foreign or out-of-sequence ledger record")
        if row.status is None:
            if row.telemetry.failure not in RETRYABLE_FAILURES or attempt >= maximum:
                raise ValueError("Invalid pending attempt in the ledger")
            attempt += 1
        else:
            slot_index, attempt = slot_index + 1, 1
    return slot_index, attempt


def _read_rows(raw: bytes) -> list[AttemptRow]:
    return [
        _load_checked(line, _Checked[AttemptRow], f"ledger record {index}")
        for index, line in enumerate(raw.splitlines(), start=1)
    ]


def open_run(
    directory: Path, definition: RunDefinition, *, resume: bool
) -> tuple[Manifest, int, int]:
    """Open a new schedule or determine the first unfinished attempt."""
    if not resume:
        directory.mkdir(parents=True)
        manifest = Manifest(run_id=uuid4().hex, definition=definition)
        write_atomic(directory / LEDGER_FILE, b"")
        checked = _Checked[Manifest](value=manifest, sha256=_digest(manifest))
        write_atomic(
            directory / MANIFEST_FILE, checked.model_dump_json().encode("utf-8")
        )
        return manifest, 0, 1

    manifest = _read_manifest(directory)
    if definition != manifest.definition:
        raise ValueError(
            "Run configuration or fingerprint differs from the original manifest"
        )
    if (directory / SEAL_FILE).exists():
        read_sealed_run(directory)
        return manifest, len(definition.slots), 1
    path = directory / LEDGER_FILE
    raw = path.read_bytes()
    complete = raw[: raw.rfind(b"\n") + 1]
    slot_index, attempt = _cursor(manifest, _read_rows(complete))
    if complete != raw:
        with path.open("r+b") as stream:
            stream.truncate(len(complete))
            stream.flush()
            os.fsync(stream.fileno())
    return manifest, slot_index, attempt


def append_attempt(directory: Path, row: AttemptRow) -> None:
    checked = _Checked[AttemptRow](value=row, sha256=_digest(row))
    with (directory / LEDGER_FILE).open("ab") as stream:
        stream.write(checked.model_dump_json().encode("utf-8") + b"\n")
        stream.flush()
        os.fsync(stream.fileno())


def _complete_rows(manifest: Manifest, raw: bytes) -> list[AttemptRow]:
    if not raw.endswith(b"\n"):
        raise ValueError("Prediction ledger is incomplete")
    rows = _read_rows(raw)
    if _cursor(manifest, rows) != (len(manifest.definition.slots), 1):
        raise ValueError("Prediction ledger does not cover every scheduled slot")
    return rows


def seal_run(directory: Path, manifest: Manifest) -> None:
    raw = (directory / LEDGER_FILE).read_bytes()
    _complete_rows(manifest, raw)
    seal = _Seal(manifest_sha256=_digest(manifest), ledger_sha256=sha256(raw))
    write_atomic(directory / SEAL_FILE, seal.model_dump_json().encode("utf-8"))


def read_sealed_run(directory: Path) -> tuple[Manifest, list[AttemptRow]]:
    seal_path = directory / SEAL_FILE
    if not seal_path.is_file():
        raise ValueError("Run is not sealed")
    manifest = _read_manifest(directory)
    seal = _Seal.model_validate_json(seal_path.read_bytes())
    raw = (directory / LEDGER_FILE).read_bytes()
    if seal.manifest_sha256 != _digest(manifest) or seal.ledger_sha256 != sha256(raw):
        raise ValueError("Sealed run digest mismatch")
    return manifest, _complete_rows(manifest, raw)
