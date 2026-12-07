# UnderCover Stage 3 implementation report

## Status

**Phase 2 is complete and ready for review.** The contribution can run B2 and B4 with a fake provider, recover an interrupted schedule, and score a sealed prediction ledger in a separate process. The Ollama and OpenRouter adapters passed offline tests through their SDKs' mocked HTTP transports. The run did not access held-out data or real reference answers, call a live provider, or incur API charges. The original application, course notebooks, Phase 1 builders and parity fixture were preserved. No dependencies, commits or pushes were added. [Phase 2 acceptance checks](PLAN.md#phase-2--provider-interface-runner-ledger-and-scorer) · [Phase 1 parity report](STAGE_2_REPORT.md)

## Files and responsibilities

| Change | Files and responsibility |
| --- | --- |
| Provider integration | [research/providers.py](research/providers.py) defines the one-attempt interface, scripted fake, Ollama and OpenRouter adapters, and normalized replies. |
| Output checks | [research/validation.py](research/validation.py) checks strict JSON against the original `ClaimDecision` shape and flags basic payout and rationale violations. It keeps the original prediction for scoring. |
| Orchestration | [research/experiment.py](research/experiment.py) builds the B2/B4 requests, declares the schedule, fingerprints inputs and code, and manages the attempt budget. |
| Persistence | [research/results.py](research/results.py) defines the run records, prepares and verifies manifests, syncs individual attempts, recovers incomplete runs, and seals complete ledgers. |
| Independent scoring | [research/evaluation.py](research/evaluation.py) implements the separate command that verifies the ledger and reference set, scores them and writes aggregate JSON. |
| Offline tests | [tests/test_providers.py](tests/test_providers.py) exercises the installed SDKs with mock transports. [tests/test_validation.py](tests/test_validation.py) checks schema and business failures. [tests/test_experiment.py](tests/test_experiment.py) covers the schedule, interruption and resume, corruption, label boundaries and hand-calculated metrics. |
| Documentation | [README.md](README.md), [SPEC.md](SPEC.md), [ARCHITECTURE.md](ARCHITECTURE.md) and [PLAN.md](PLAN.md) were updated. This report documents the implementation and handoff. |

## Complete data flow

1. **Load approved inputs.** The existing Phase 1 loader reads the five allowed business files. The runner receives the resulting `DevelopmentInputs` and an `ExperimentConfig` that declares claim IDs, the B2/B4 arms, repetitions and attempt settings. The schedule runs repetitions first, then claims and arms in the order supplied. Supported split names are `development` and `synthetic`.
2. **Freeze the request and schedule.** Run the original builders for each claim and arm. Fingerprint the ordered messages and response schema, the decoded input bundle including policy wording, and the inference source files, Python version and SDK versions. Save those fingerprints, the ordered slots and provider settings in `manifest.json` before the first provider call. The manifest contains hashes and settings. It carries no prompt bodies, reference answers or API keys.
3. **Make and check one attempt.** Pass the baseline request to the selected adapter. An expected provider error returns a failure category and available telemetry. A usable response goes through the JSON and schema checks. A parsed prediction is saved with its original decision, rationale and unrounded numeric payout. The ledger encodes that payout as a decimal string. Raw provider error bodies and malformed response text are excluded from the ledger.
4. **Persist and finish.** Append and sync each returned attempt in `predictions.jsonl`, including a failed attempt that is eligible for retry. A status of `null` indicates that the slot has another attempt available. Every slot finishes with one terminal status. When every slot has a terminal record, verify the ledger and write `seal.json`.
5. **Score independently.** The evaluator takes the run directory, an explicit reference file and a separate output path. It verifies the manifest, ledger digests and complete scheduled denominator before reading references. It checks the reference split and exact set of claim IDs, then writes aggregate scores. Difficulty tags are applied here and never enter inference. The optional wording-only report uses routine and hard labels when all references carry difficulty tags. [Architecture and access boundary](ARCHITECTURE.md#execution-and-evaluation-boundary)

## Provider contract and failure handling

The common interface exposes `config` and `complete(request: BaselineRequest) -> ProviderReply`. `ProviderReply` holds nullable model content and `AttemptTelemetry`. Telemetry measures elapsed adapter time and carries resolved model and provider, finish reason, normalized failure, HTTP status on HTTP failures, and optional input, output, cached input and reasoning tokens and USD cost. Missing values remain `null`. The credential is a separate constructor argument on the OpenRouter adapter.

| Adapter | Request behavior |
| --- | --- |
| Fake | Replays scripted content, failures or interruptions. Captures requests for assertions and creates no SDK client. |
| Ollama | Uses the existing Ollama client and passes the original Pydantic JSON schema in `format`. The endpoint, model, timeout, context size, thinking setting, output budget and temperature are configurable. The adapter reports token counts when present and leaves unreported billing fields empty. |
| OpenRouter | Uses the existing OpenAI-compatible client and the SDK's strict JSON schema conversion. The endpoint, model, timeout, provider pin, reasoning effort, output budget and temperature are configurable. Requests require parameter support and disable provider fallback. Use an explicit upstream provider pin for a controlled replay. |

The adapters make one non-streaming SDK call per attempt. OpenRouter sets `max_retries=0`. Both clients disable redirects. The runner owns one per-slot attempt cap and a configurable delay between transient retries. Timeouts, connection failures, rate limits and HTTP 5xx failures can retry within that cap. Refusal, truncation, permanent provider errors and unusable provider envelopes end the slot as execution failures. An unusable model response after successful transport ends the slot as an invalid response. A usable response can still be a business-rule violation, such as a sub-cent amount, a negative amount, a zero-dollar approval, a nonzero decline or referral, or a blank rationale. A valid zero-dollar `refer` remains a claim decision. Neither class of invalid model output gets a repair or retry. This is the Phase 2 execution policy for both baselines. The notebook message builders and response definitions are unchanged. [Adapters](research/providers.py) · [Output checks](research/validation.py)

## Persistence and recovery demonstration

The integration test scheduled three synthetic claims through two arms, for six slots. It verified that the manifest existed before the first call and checked ledger growth on every call. It interrupted the scripted provider at slot 2, attempt 2, after four attempt records were synced. At that point slot 0 had a valid result, slot 1 had a terminal timeout, and slot 2 had already used its first attempt. The test added an unterminated JSON fragment to simulate a torn write.

Resume verified the original configuration and checksummed prefix, discarded the fragment, skipped both terminal slots and continued slot 2 directly at attempt 2. It preserved the completed timeout and did not give slot 2 a new budget. The resumed fake made four calls for the four remaining slots. A separate test restarted a sealed run and made zero provider calls. Other tests rejected changed configuration, inputs or prompt identity, duplicate and foreign records, missing ledgers, malformed complete rows, and checksum changes.

| Slot, in manifest order | Synced attempts | Terminal result |
| --- | --- | --- |
| 0 · `SYN-A` · B2 | 1 | Approve $100.00 |
| 1 · `SYN-A` · B4 | 1, 2 | Execution failure after two timeouts |
| 2 · `SYN-B` · B2 | 1 before interruption, 2 after resume | Decline $0.50, flagged as a business-rule violation |
| 3 · `SYN-B` · B4 | 1 after resume | Approve $12.00 |
| 4 · `SYN-C` · B2 | 1 after resume | Valid referral |
| 5 · `SYN-C` · B4 | 1 after resume | Decline $0.00 |

The sealed ledger contained eight recorded attempts. The scripted interruption represents an attempt that returned no durable record. A real provider call can therefore repeat if the process stops after the provider receives it and before the result is synced locally. An already synced terminal slot is skipped on resume. Each run directory is assigned one writer by the caller. [Runner and recovery tests](tests/test_experiment.py)

## Evaluation formulas and observed results

Let `N` be the number of scheduled slots for the requested report scope. Every slot stays in `N`, including execution failures and structurally invalid responses. A prediction with valid structure and a business-rule violation is compared in its original form for baseline fidelity and is also counted in `business_violations`.

| Metric | Formula or rule | Offline demonstration |
| --- | --- | --- |
| Decision accuracy | Count parsed predictions with the expected decision and divide by `N`. | **3/6** |
| Joint accuracy, course tolerance | Count decision matches with `abs(float(predicted payout) - float(reference payout)) <= 1` and divide by `N`. This reproduces the notebook's float comparison. | **3/6** |
| Exact-cent joint accuracy | Count decision matches whose unrounded numerical payout equals the expected cent-valued amount and divide by `N`. | **2/6** |
| False approvals and false declines | Count predicted approvals with any other expected decision, and predicted declines with any other expected decision. | **1** false approval and **1** false decline |
| Referrals and other outcomes | Count valid `refer` outcomes, valid referrals that match the reference, business-rule violations, structurally invalid outputs and terminal execution failures. | **1** valid and reference-matched referral, **1** business-rule violation, **0** invalid responses, **1** execution failure |
| Activity and usage | Count recorded attempts. Sum their measured adapter latencies and divide by attempts for the mean. Sum reported values per usage field and include observation counts. A field with no measurements has a null total. | **8** recorded attempts, **2.75** scripted seconds, **0.34375** seconds per recorded attempt, **50** input and **25** output tokens from **5** observations each. |

The `$0.50` decline illustrates the distinction between historical and exact scoring. Its decision is correct and its amount is within $1 of the reference. It fails exact payout equality and violates the basic payout contract. The tests also check exactly $1, just above $1 and a sub-cent prediction. A standalone evaluation command reran the synthetic scorer in a separate process and produced byte-identical metrics. These are fixture results with scripted telemetry. [Scorer](research/evaluation.py) · [Metric fixtures](tests/test_experiment.py)

## Actual checks and coverage

The test-first run initially stopped at imports for the Phase 2 modules, as expected. The final contribution suite ran on Windows with Python 3.12.12. It passed **95 tests**, including all **39 Phase 1 tests**. B2 and B4 retained exact message and schema parity across all 25 development claims and the synthetic parity case. The test run also checked SDK request construction, missing and partial telemetry, timeouts, refusals, malformed responses, retry limits, sealed-ledger verification, recovery, evaluation formulas and reference-marker isolation at the application boundary.

| Check | Result |
| --- | --- |
| Contribution pytest | **95 passed** in 7.48 seconds. |
| Contribution line coverage | **96.21%**, with 737 of 766 statements covered against the 80% threshold. |
| Phase 2 modules | `evaluation.py` 102/111, `experiment.py` 45/46, `providers.py` 121/130, `results.py` 208/217, `validation.py` 44/45. |
| Ruff format and lint | All **15** scoped Python files formatted. Lint passed. |
| pyright | Zero errors, warnings or informational diagnostics. |
| Separate evaluator | Byte-identical metrics from the same sealed synthetic ledger and references. |
| Repository-wide `npm.cmd run check` | Stopped at the same three pre-existing Ruff formatting failures in `community_contributions/msr_sajid/`. The later root checks did not run in that invocation. |

The unrelated failures are in [claims_compare/agent.py](../msr_sajid/src/claims_compare/agent.py), [claims_compare/cli.py](../msr_sajid/src/claims_compare/cli.py) and [test_compare.py](../msr_sajid/tests/test_compare.py). The contribution checks passed independently.

## Reproduce the offline demonstration

Run the integration test from the repository root in PowerShell. It creates a new temporary directory for the staged synthetic cases, reference fixture and artifacts. The separate scorer takes the sealed run and the synthetic reference file as distinct arguments.

```powershell
$contribution = 'community_contributions/galina_context_optimization'
$demoRoot = Join-Path ([System.IO.Path]::GetTempPath()) ('undercover-stage3-' + [guid]::NewGuid().ToString('N'))
uv run --offline --no-sync pytest -q -o 'addopts=--import-mode=importlib' "$contribution/tests/test_experiment.py" -k 'offline_integration_resume_and_independent_evaluation' --basetemp $demoRoot
$demo = Get-ChildItem -LiteralPath $demoRoot -Directory | Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName 'experiment/seal.json') } | Select-Object -First 1
$run = Join-Path $demo.FullName 'experiment'
$answers = Join-Path $demo.FullName 'synthetic-references.json'
$output = Join-Path $demo.FullName 'cli-metrics.json'
uv run --offline --no-sync -m community_contributions.galina_context_optimization.research.evaluation $run $answers $output
Get-Content -Raw -LiteralPath $output
```

Repeat the contribution checks from the same directory.

```powershell
$contribution = 'community_contributions/galina_context_optimization'
$files = @(Get-ChildItem -LiteralPath $contribution -Recurse -Filter *.py -File | ForEach-Object { $_.FullName })
uv run --offline --no-sync ruff format --check @files
uv run --offline --no-sync ruff check @files
uv run --offline --no-sync pytest -q -o 'addopts=--import-mode=importlib' "$contribution/tests" --cov=community_contributions.galina_context_optimization.research --cov-report=term-missing --cov-fail-under=80
& .\node_modules\.bin\pyright.cmd @files
```

## Known issues and limits

- **Provider verification is offline.** The request envelopes, SDK retry settings and failure mappings are tested through mock HTTP transports. Model availability, provider capability, actual latency, reasoning behavior and billing remain unmeasured.
- **Integrity and permissions are distinct.** Checksums detect damaged or inconsistent artifacts, and the evaluator rejects mismatched references. They are unsigned. The application boundaries were tested with a synthetic reference-only marker. An actual restricted inference process remains a separate requirement before blind evaluation.
- **Resume is single-writer.** The caller must avoid concurrent writers in the same run directory. The tested recovery covers process interruption and an unterminated final row. Provider-side exactly-once execution and power-loss recovery were outside the verification. Totals include synced attempts, so an unrecorded in-flight call can be absent from telemetry.
- **Phase 2 reports baseline behavior.** It checks structure and simple business invariants and retains raw decisions and payouts for scoring. Stored model rationales can contain claim details. Evidence-grounding checks, context optimization arms, a payout engine and the educational notebook remain in future phases.

**Handoff** · All Phase 2 acceptance items are checked. The project is ready for review before any provider run or context optimization. [Plan and acceptance checks](PLAN.md) · [Contribution status](README.md#status)
