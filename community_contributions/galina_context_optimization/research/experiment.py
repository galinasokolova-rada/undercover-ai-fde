"""Run the declared baseline schedule without any evaluator inputs."""

from collections.abc import Callable
from dataclasses import asdict
from importlib.metadata import version
from pathlib import Path
from platform import python_version
from time import sleep

from .context import build_b2, build_b4, build_e1
from .contracts import BaselineRequest, DevelopmentInputs
from .providers import Provider, ProviderReply
from .results import (
    RETRYABLE_FAILURES,
    SEAL_FILE,
    Arm,
    AttemptRow,
    ExperimentConfig,
    Manifest,
    RunDefinition,
    ScheduledSlot,
    append_attempt,
    json_bytes,
    open_run,
    seal_run,
    sha256,
)
from .validation import OutputCheck, validate_output

BUILDERS: dict[Arm, Callable[[DevelopmentInputs, str], BaselineRequest]] = {
    "B2": build_b2,
    "B4": build_b4,
    "E1": build_e1,
}


def _code_sha256() -> str:
    names = (
        "contracts",
        "context",
        "data",
        "experiment",
        "providers",
        "results",
        "validation",
    )
    sources = {
        name: sha256(Path(__file__).with_name(f"{name}.py").read_bytes())
        for name in names
    }
    packages = {
        name: version(name)
        for name in ("pydantic", "openai", "ollama", "httpx", "httpx2")
    }
    return sha256(
        json_bytes(
            {"python": python_version(), "sources": sources, "packages": packages}
        )
    )


def prompt_sha256(request: BaselineRequest) -> str:
    return sha256(
        json_bytes(
            {
                "messages": request.messages,
                "response_schema": request.response_format.model_json_schema(),
            },
            sort_keys=False,
        )
    )


def inputs_sha256(inputs: DevelopmentInputs) -> str:
    return sha256(json_bytes(asdict(inputs), sort_keys=False))


def _check_attempt(
    reply: ProviderReply, request: BaselineRequest, *, can_retry: bool
) -> OutputCheck:
    failure = reply.telemetry.failure
    if failure is None:
        return validate_output(reply.content, request.response_format)
    if failure in RETRYABLE_FAILURES and can_retry:
        return OutputCheck(None)
    return OutputCheck("execution_failure")


def run_experiment(
    directory: Path,
    inputs: DevelopmentInputs,
    config: ExperimentConfig,
    provider: Provider,
    *,
    resume: bool = False,
) -> Manifest:
    """Persist every finished attempt and continue only the unfinished schedule."""
    requests = {
        (claim_id, arm): BUILDERS[arm](inputs, claim_id)
        for claim_id in config.claim_ids
        for arm in config.arms
    }
    fingerprints = {key: prompt_sha256(request) for key, request in requests.items()}
    definition = RunDefinition(
        config=config,
        provider=provider.config,
        inputs_sha256=inputs_sha256(inputs),
        code_sha256=_code_sha256(),
        slots=tuple(
            ScheduledSlot(
                repetition=repetition,
                claim_id=claim_id,
                arm=arm,
                prompt_sha256=fingerprints[claim_id, arm],
            )
            for repetition, claim_id, arm in config.schedule()
        ),
    )
    manifest, first_slot, first_attempt = open_run(directory, definition, resume=resume)
    if (directory / SEAL_FILE).is_file():
        return manifest
    for slot_index, slot in enumerate(definition.slots[first_slot:], start=first_slot):
        request = requests[slot.claim_id, slot.arm]
        for attempt in range(first_attempt, config.max_attempts + 1):
            reply = provider.complete(request)
            result = _check_attempt(
                reply, request, can_retry=attempt < config.max_attempts
            )
            append_attempt(
                directory,
                AttemptRow(
                    run_id=manifest.run_id,
                    slot_index=slot_index,
                    attempt=attempt,
                    telemetry=reply.telemetry,
                    status=result.status,
                    prediction=result.prediction,
                    violations=result.violations,
                ),
            )
            if result.status is not None:
                break
            if config.retry_delay_seconds:
                sleep(config.retry_delay_seconds)
        first_attempt = 1
    seal_run(directory, manifest)
    return manifest
