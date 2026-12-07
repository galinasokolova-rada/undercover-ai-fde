"""Run the declared baseline or evidence restoration schedule on loopback Ollama."""

import argparse
from pathlib import Path
from time import perf_counter

import httpx

from .contracts import DevelopmentInputs
from .data import load_development
from .experiment import BUILDERS, inputs_sha256, prompt_sha256, run_experiment
from .providers import OllamaProvider
from .results import Arm, ExperimentConfig, ProviderConfig, read_sealed_run

ENDPOINT = "http://127.0.0.1:11434"
MODEL = "gemma4:e4b"
CONTEXT = 8192
OUTPUT_BUDGET = 1024
SMOKE_CLAIMS = ("CLM-1001", "CLM-1002", "CLM-1016")


def local_settings() -> ProviderConfig:
    """Verify the installed model and bind the local runtime to run identity."""
    with httpx.Client(base_url=ENDPOINT, timeout=5, trust_env=False) as client:
        version = client.get("/api/version").raise_for_status().json()["version"]
        models = client.get("/api/tags").raise_for_status().json()["models"]
    installed = next((model for model in models if model["name"] == MODEL), None)
    if installed is None:
        raise ValueError(f"{MODEL} is absent from the installed local models")
    if installed["details"]["context_length"] < CONTEXT:
        raise ValueError(
            "The installed model advertises a smaller context than required"
        )
    return ProviderConfig(
        kind="ollama",
        endpoint=ENDPOINT,
        model=MODEL,
        model_digest=installed["digest"],
        server_version=version,
        context_size=CONTEXT,
        max_output_tokens=OUTPUT_BUDGET,
        think=False,
        temperature=0.0,
        strict_context=True,
        timeout_seconds=300.0,
    )


def _schedule(
    claim_ids: tuple[str, ...], arms: tuple[Arm, ...] = ("B2", "B4")
) -> ExperimentConfig:
    return ExperimentConfig(
        split="development",
        claim_ids=claim_ids,
        arms=arms,
        max_attempts=2,
        retry_delay_seconds=1.0,
    )


def _verify_smoke(
    directory: Path,
    inputs: DevelopmentInputs,
    provider: OllamaProvider,
    arms: tuple[Arm, ...],
) -> None:
    _, rows = read_sealed_run(directory)
    run_experiment(
        directory, inputs, _schedule(SMOKE_CLAIMS, arms), provider, resume=True
    )
    failed = [row for row in rows if row.status is not None and row.prediction is None]
    if failed:
        raise ValueError(
            "The smoke run has a terminal failure or a structurally invalid response"
        )


def verify_baseline(
    directory: Path,
    inputs: DevelopmentInputs,
    settings: ProviderConfig,
    claim_ids: tuple[str, ...],
) -> None:
    """Verify a saved baseline for comparison without reopening its schedule."""
    manifest, _ = read_sealed_run(directory)
    baseline = manifest.definition
    if baseline.config != _schedule(claim_ids) or baseline.provider != settings:
        raise ValueError("The sealed Stage 4 schedule or provider settings differ")
    if baseline.inputs_sha256 != inputs_sha256(inputs):
        raise ValueError("The sealed Stage 4 input fingerprint differs")
    for slot in baseline.slots:
        request = BUILDERS[slot.arm](inputs, slot.claim_id)
        if slot.prompt_sha256 != prompt_sha256(request):
            raise ValueError(f"Stage 4 prompt differs for {slot.arm} {slot.claim_id}")
    print(
        f"Verified sealed Stage 4 run {manifest.run_id} "
        f"and {len(baseline.slots)} prompt hashes.",
        flush=True,
    )


def _preflight(inputs: DevelopmentInputs, settings: ProviderConfig, arm: Arm) -> None:
    sizes = {
        claim_id: sum(
            len(message["content"].encode("utf-8"))
            for message in BUILDERS[arm](inputs, claim_id).messages
        )
        for claim_id in inputs.claims
    }
    largest = max(sizes, key=lambda claim_id: sizes[claim_id])
    if arm == "B2" and largest not in SMOKE_CLAIMS:
        raise ValueError(
            "The predeclared smoke claims do not include the largest B2 prompt"
        )
    print(settings.model_dump_json(), flush=True)
    print(
        f"Smoke IDs {', '.join(SMOKE_CLAIMS)}. "
        f"Largest {arm} prompt {largest}, {sizes[largest]} UTF-8 bytes.",
        flush=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("preflight", "smoke", "full"))
    parser.add_argument("inputs", type=Path)
    parser.add_argument("run", type=Path, nargs="?")
    parser.add_argument("--smoke-run", type=Path)
    parser.add_argument(
        "--baseline-run",
        type=Path,
        help="Use E1 and verify the corresponding Stage 4 seal",
    )
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    inputs = load_development(args.inputs)
    settings = local_settings()
    arms: tuple[Arm, ...] = ("E1",) if args.baseline_run else ("B2", "B4")
    claim_ids = tuple(inputs.claims) if args.stage == "full" else SMOKE_CLAIMS
    _preflight(inputs, settings, arms[0])
    if args.baseline_run:
        verify_baseline(args.baseline_run, inputs, settings, claim_ids)
    if args.stage == "preflight":
        return
    if args.run is None or args.stage == "full" and args.smoke_run is None:
        parser.error(
            "Inference needs a run directory. The full run also needs --smoke-run."
        )
    provider = OllamaProvider(settings)
    try:
        if args.stage == "full":
            _verify_smoke(args.smoke_run, inputs, provider, arms)
        config = _schedule(claim_ids, arms)
        started = perf_counter()
        manifest = run_experiment(
            args.run, inputs, config, provider, resume=args.resume
        )
        print(
            f"Sealed {len(manifest.definition.slots)} slots in "
            f"{perf_counter() - started:.1f} seconds for {manifest.run_id}.",
            flush=True,
        )
    finally:
        provider.close()


if __name__ == "__main__":
    main()
