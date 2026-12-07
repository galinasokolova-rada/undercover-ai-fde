# UnderCover Stage 2 implementation report

## Status and scope

Stage 2 completed **Phase 1 of the research plan**. The contribution now loads a staged development bundle and constructs Ed's original Day 2 and Day 4 direct-call requests offline. Both builders matched independent notebook captures for all 25 development claims and one synthetic case. The four Stage 2 design corrections are documented. Phase 2 remains pending review. [Phase 1 acceptance checks](PLAN.md#phase-1--input-contracts-and-exact-baseline-builders)

The original application, notebooks, business data and Day 4 audit were preserved. Stage 2 used the existing Python 3.12 and uv environment and added no dependencies. It made no inference, Ollama or OpenRouter requests and incurred no API charges. The implementation accessed neither evaluator labels nor held-out data. The work was left uncommitted and unpushed.

## Architectural decisions

| Decision | Stage 2 result |
| --- | --- |
| Isolate organization as an experimental variable | Defined C1 as an independent arm derived from E1. C1 reorders or groups the exact same information. It preserves all field values, facts, clauses, evidence bodies, system instructions and output requirements. The future comparison checks these invariants and compares C1 directly with E1. |
| Resume from the original schedule | Specified an original manifest written before any calls and one synced terminal result per completed slot. Future resume verifies the original manifest and configuration, validates the ledger and runs only unfinished slots in their original order. Completed failures count as finished. A changed configuration starts a new run. A crash before local persistence may repeat the unfinished provider call. |
| State the input boundary precisely | Implemented a loader-level file and record allowlist. The process inherits the filesystem permissions of its account. An independently configured and verified restricted process or workspace is required for a blind campaign. |
| Keep the workflow reusable and the rules contract-specific | Distinguished shared data flow, provenance, provider and evaluation interfaces from UnderCover's benefit mappings, limits, add-ons and calculation order. Future fictional-policy tests report interpretation accuracy, calculation support and exact payout, and safe abstention separately. They count unnecessary abstention on supported cases and calculated results on unsupported cases. |

E1, C1, incremental persistence, resume, provider adapters and the fictional-policy experiments remain design work. The Phase 1 code consists of three functional modules and a package initializer. [Specification](SPEC.md) · [Architecture](ARCHITECTURE.md) · [Research plan](PLAN.md)

## Implementation and data flow

1. **Stage the business inputs.** Place `claims.json`, `policies.json`, `plans.json`, `policy_wording.md` and `policy_wording_short.md` in a dedicated directory. `load_development(directory)` validates the directory and all five entries before reading any file. Missing or extra entries, non-regular files, links and paths resolving outside the staged root are rejected. The loader opens only this fixed set of filenames. [Staging instructions](README.md#reproduce-the-baseline-requests-offline) · [Loader](research/data.py)
2. **Decode and validate.** Read UTF-8 data and use strict Pydantic validation against typed claim, item, document, policy, trip, plan, add-on and catalogue shapes. Required fields must be present and unexpected keys are rejected, including when nested. JSON with duplicate object keys fails during decoding. Identifiers must be nonblank. Dates must be real calendar dates in `YYYY-MM-DD` form. Monetary inputs must be numeric, finite, nonnegative and representable in whole cents. The JSON float reader also rejects decimal values that would silently change when converted to a Python float. Plan waiting periods are nonnegative integers. Both wording files must contain nonblank text. [Input contracts](research/contracts.py) · [JSON and wording loading](research/data.py)
3. **Join the queue.** Index claims and policies by ID, and check unique keys for claims, policies, plans and add-ons. Require the 25-claim development queue. For each claim, require a linked policy, a matching customer ID, a known plan and recognized add-ons. The approved source contains 50 policy rows. The returned bundle contains exactly the 25 linked rows alongside the 25 claims, catalogue and two wording texts. Queue selection uses the business records alone. Difficulty and handler answers play no role. [Policy joins and bundle](research/data.py) · [Seed data inventory](../../data/README.md)
4. **Preserve what the notebooks serialize.** Validation checks the decoded objects, then the loader returns those original objects. This keeps JSON key insertion order, integer versus float representation, stories and complete document bodies. The wording files are read with the same text-mode newline handling as the notebooks. The builders do no filesystem I/O. [Loader](research/data.py) · [Baseline builders](research/context.py)
5. **Build the request.** `build_b2(inputs, claim_id)` or `build_b4(inputs, claim_id)` fetches the validated claim and its policy from memory. Each returns a `BaselineRequest` containing an ordered system message and user message, plus the original Pydantic `ClaimDecision` response format. The schema preserves declaration order and descriptions for `rationale`, `decision` and `payout`. `decision` allows `approve`, `decline` or `refer`, and the payout field is a float as in the notebook. The Phase 1 request carries no credentials or provider settings. [Request and response contracts](research/contracts.py) · [Context module](research/context.py)

## What B2 and B4 send

- **B2** places the exact Day 2 task instructions and full policy wording in the system message. The user message contains all fields from the policy and claim records, including metadata, full story, items and document bodies. It uses `json.dumps(..., indent=2)` with the notebook defaults. The task points to section 10 for calculating the payout. [Day 2 notebook](../../labs/week1day2.ipynb) · [B2 builder](research/context.py)
- **B4** splits the short wording at `##` headings. It keeps the introduction and selects `Limits`, the section mapped from `claim_type`, `Add-ons` if the policy lists any, then `Never covered`, `Payment` and `Claims` in that order. The limits table still covers all plans. The policy projection drops `policy_id`, `customer_id`, `sold_through` and `status`. The claim projection drops `policy_id`, `customer_id` and `status`, keeps `claim_id`, and reduces each document to `name` and `type` without changing the loaded record. Both projections use Python's default unindented `json.dumps` output, including its spaces and escaping. The task points to the `Payment` section. [Day 4 notebook](../../labs/week1day4.ipynb) · [B4 builder](research/context.py)

### Representative development claim `CLM-1001`

This Premium Trip Delay claim has no add-ons and four documents. The requests generated by Phase 1 match the following independently captured messages. Character counts include instructions, labels, whitespace and line breaks. [Full message snapshots](tests/fixtures/notebook_baselines.json)

| Part | B2 | B4 |
| --- | --- | --- |
| System | Full wording with all 12 numbered sections. The task refers to section 10. **8,226 characters.** | `Limits`, `Trip Delay`, `Never covered`, `Payment`, `Claims`. The task refers to `Payment`. **2,571 characters.** |
| User | Full policy and claim JSON with two-space indentation. Sends the four document bodies, including the carrier's account of the crew cancellation and the rebooked departure. **2,515 characters.** | Filtered unindented policy and claim JSON. The story and claimed items remain. All four document names and types remain, and the document bodies are omitted. **1,406 characters.** |
| Response format | `rationale`, `decision`, `payout` | Same schema and field order |

The Day 4 audit separately records 2,694 versus 1,055 provider-reported input tokens for one historical DeepSeek V4.1 Flash comparison. That comparison changed multiple prompt factors and used a Day 4 helper for the longer prompt. The counts above describe the exact Phase 1 text. Stage 2 measured no new token use, latency, cost or model accuracy. [Historical audit](../../docs/PLAN_PROMPT_OPTIMIZATION.md)

## Independent baseline parity verification

The reference fixture was captured before implementing the builders. The capture executed only the reviewed prompt and schema cells with approved local claim records, policy records and wording. It used the notebooks' own message builders and Pydantic schemas. It skipped cell outputs, dataset selection, evaluation and every provider call.

| Baseline | Source cells recorded by ID |
| --- | --- |
| B2 from `labs/week1day2.ipynb` | `90b63687` and `f52c8bb4` |
| B4 from `labs/week1day4.ipynb` | `09b1a74d`, `6959cde1`, `15820851` and `c531266c` |

The fixture records SHA-256 digests of the source cells and the UTF-8 text of each message for every development claim. Automated tests verify **50 development requests and 100 message digests** across the two baselines. They check message order and roles and compare the full `CLM-1001` messages directly. A synthetic case exercises reordered JSON fields, Unicode, escaped quotation marks and backslashes, embedded line breaks, and integer versus float rendering. The tests also compare the Pydantic schema, the OpenAI SDK's offline strict-schema conversion, and the response field order. The results establish request parity on the approved inputs. [Reference fixture](tests/fixtures/notebook_baselines.json) · [Parity tests](tests/test_context.py)

## Files created or modified

| Change | Files and purpose |
| --- | --- |
| Updated research documentation | [README.md](README.md) records usage and status, [SPEC.md](SPEC.md) records scope and research criteria, [ARCHITECTURE.md](ARCHITECTURE.md) records the data boundary, contract-specific rules and future resume design, and [PLAN.md](PLAN.md) records C1 and the completed Phase 1 checks. |
| Added the implementation | [research/__init__.py](research/__init__.py) marks the package, [research/contracts.py](research/contracts.py) defines typed inputs and requests, [research/data.py](research/data.py) implements the staged loader and joins, and [research/context.py](research/context.py) implements B2 and B4. |
| Added offline verification | [tests/conftest.py](tests/conftest.py) stages the five development files, [tests/test_data.py](tests/test_data.py) covers loading and rejection cases, [tests/test_context.py](tests/test_context.py) verifies notebook parity, and [tests/fixtures/notebook_baselines.json](tests/fixtures/notebook_baselines.json) holds independent reference captures. |
| Saved this report | `STAGE_2_REPORT.md` records the Phase 1 handoff. |

## Automated checks

Tests were written before the research modules. The first collection run failed on the missing package, as expected. The final scoped run passed **39 tests** on Windows with Python **3.12.12**. Tests use staged data and synthetic mutations. They verify the full queue and linked policies, valid and invalid dates, duplicate identifiers and JSON keys, malformed or missing data, monetary validation, required document fields, unexpected fields and files, and path escape rejection before reading. An instrumented read check confirms the loader opens only the five approved files. Both builders work in a staged directory with no evaluation directory. [Loader tests](tests/test_data.py) · [Parity tests](tests/test_context.py)

| Check | Result |
| --- | --- |
| Contribution pytest | **39 passed** in 4.56 seconds. |
| Contribution line coverage | **217 of 217 statements covered, 100.00%** against an 80% threshold. `contracts.py` had 109 statements, `data.py` had 80 and `context.py` had 28. |
| Contribution Ruff formatting | All seven Python files already formatted on the final check. |
| Contribution Ruff lint | All checks passed. |
| Contribution pyright | Zero errors, warnings or informational diagnostics. |
| Repository-wide `npm.cmd run check` | Stopped at three pre-existing Ruff formatting failures in `community_contributions/msr_sajid`. The later root lint, type, unit and end-to-end checks did not run in that invocation. |

The unrelated failures are in [claims_compare/agent.py](../msr_sajid/src/claims_compare/agent.py), [claims_compare/cli.py](../msr_sajid/src/claims_compare/cli.py) and [test_compare.py](../msr_sajid/tests/test_compare.py). The contribution checks passed independently. The final contribution commands can be repeated from the repository root in PowerShell.

```powershell
$contribution = 'community_contributions/galina_context_optimization'
$files = @(Get-ChildItem -LiteralPath $contribution -Recurse -Filter *.py -File | ForEach-Object { $_.FullName })
uv run --offline --no-sync ruff format --check @files
uv run --offline --no-sync ruff check @files
uv run --offline --no-sync pytest -q -o 'addopts=--import-mode=importlib' "$contribution/tests" --cov=community_contributions.galina_context_optimization.research --cov-report=term-missing --cov-fail-under=80
& .\node_modules\.bin\pyright.cmd @files
```

## Known issues and limitations

- **Staging and provenance.** The count, file allowlist and validated joins check the shape of the supplied development bundle. Provenance depends on staging the approved source files. A structurally valid substitute data set can pass shape validation. The simulated path-escape test verifies the loader's check, and actual process isolation remains unverified.
- **Input shape and coverage scope.** The loader targets UnderCover's current development records and benefit vocabulary. Date validation checks calendar format, while coverage timing and exceptions depend on contract interpretation. The phase does not verify plan numerics against the wording, choose a contract version, or apply payout and sign-off rules.
- **Legacy prompt limitations.** Exact B4 parity retains the short wording and omits document bodies, including facts that can determine a decision. Its section selection is the original heading-based lookup. A missing required heading raises an error and does not trigger a rewrite or fallback. B2 retains all wording and all record fields. The original response schema constrains structure, while citation support and decision–payout consistency remain future validation work.
- **Research status.** Phase 1 verifies input integrity and request parity. It produces no evaluated claim decisions or optimization results. E1 and C1, provider integration, running and resuming experiments, independent scoring and held-out evaluation await later authorization.
- **Repository check.** The three unrelated formatting failures prevent reporting a green full repository check. The scoped checks and measured line coverage apply to this contribution.

**Handoff** · All three Phase 1 acceptance items are checked. Phase 2 awaits review. [Implementation status](README.md#status) · [Plan and acceptance checks](PLAN.md)
