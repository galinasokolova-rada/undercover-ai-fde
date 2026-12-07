# Plan for the claims context research project

This plan follows the [research specification](SPEC.md) and [architecture](ARCHITECTURE.md). Stage 2 completed Phase 1. Stage 3 completed Phase 2 offline. Later phases and any real inference require separate authorization.

## Controlled comparisons

First establish exact Day 2 and Day 4 builder parity. Keep the saved notebook runs as historical rows, with their cohort, model, scoring tolerance and missing telemetry. A controlled replay uses the same model and claim set for both baselines. DeepSeek V4.1 Flash at low reasoning effort is the primary historical cloud reference. Use the existing audit to trace baselines and potential secondary comparisons. [Audit baselines and ablations](../../docs/PLAN_PROMPT_OPTIMIZATION.md#controlled-ablation-design)

| Arm and parent | One planned change | What to check |
| --- | --- | --- |
| B2 and B4 | Replay Ed's exact respective builders and output schema. Normalize run controls across both arms and record the differences from the original clients. | Establish a full-evidence and a compact historical anchor under the same conditions. |
| E1 from B4 | Restore full document bodies with the rest of B4 fixed. | Measure the effect of removing or restoring decisive evidence. If needed, drop bodies from B2 in a separate diagnostic to see whether wording changes that effect. |
| C1 from E1 | Reorder or group exactly the same information. Preserve all facts, clauses, body text, instructions and output requirements. | Isolate the effect of organization by comparing C1 directly with E1. |
| Q1 from B2 | Add a verified plan and applicable limit summary while retaining the full wording and complete records. | Measure whether explicit facts improve threshold and cap selection. |
| Q2 from Q1 | Organize the same full story and documents under stable, attributable source IDs. | Measure whether provenance and framing help distinguish what the claimant asserts from what a report confirms. |
| Q3 from Q2 | Add a clause-linked checklist of required facts with no guessed values. | Measure evidence recall, unsupported approvals and specificity of referrals. |
| H1 from the best full-evidence arm | Ask for evidence-linked decision inputs and the model's own payout. Compute a second payout in shadow mode. | Isolate the effect of the structured request and validation. Compare the two amounts and diagnostic coverage on the same extracted facts. |
| H2 from H1 | Use the deterministic amount as the scored amount for validated inputs from the same predictions. | Measure the effect of the calculator, including the cases it cannot calculate. No second inference call is needed for this comparison. |

If the full-evidence design meets the quality criteria, secondary arms can test canonical dependency selection, field or whitespace changes, and evidence excerpts with a full-context fallback. Change one factor per parent. Keep plan facts fixed when testing rule selection and keep the evidence body fixed when testing serialization. Treat context truncation, failures and fallbacks as outcomes. [Audit context arms](../../docs/PLAN_PROMPT_OPTIMIZATION.md#controlled-ablation-design)

Predeclare claim IDs, order blocks, repetitions, arm definitions, sampling, output budget, timeout, retry cap and cache regime. Use the same supported settings within each model and three shuffled repetitions where practical. Run every scheduled development claim and apply cohort tags in the independent scorer. Count failed predictions in the denominator. Report paired wins, losses and ties. Use the claim as the unit for uncertainty estimates. Compare consistency over decision and cents across repetitions. Show latency, token and cost measures after quality and include allowed retries and fallbacks. [Baseline scorer and controls](../../docs/PLAN_PROMPT_OPTIMIZATION.md#controlled-ablation-design)

For the model-dependence test, use a small factorial comparison with two models and two conditions, B2 and the same frozen quality candidate. Preselect a weaker baseline model and a stronger reference using existing results or development-only baseline measurements, with comparable infrastructure where feasible. Evaluate lift within each model and the weaker-to-stronger gap in both conditions. Keep the context protocols identical across models. Where hardware or providers differ, report the comparison as a difference between the tested systems. Preserve the observed quality and consistency of both arms so a narrowing gap caused by a weaker reference result is visible.

## Phase 1 — Input contracts and exact baseline builders

Create the contract types, approved data loader and B2/B4 message builders. This establishes the experiment's inputs and a trustworthy starting point before adding transformations. Preserve the original value shapes for notebook parity and the validated record view for research arms.

- [x] Development and synthetic cases match independent source notebook captures for B2 and B4 messages and schema. The fixture covers all 25 development claims for both builders. B2 retains document bodies and B4 uses the original document inventory and short sections. The saved token and accuracy results remain historical observations.
- [x] The development input bundle covers all 25 development claims and contains exactly the 25 linked policy rows. Tests cover invalid dates, duplicates, malformed amounts and a missing policy join.
- [x] An instrumented staged-directory test records every file read. Both builders work without the evaluation directory present, and the loader rejects extra entries, unexpected record fields and path escapes at the application boundary.

## Phase 2 — Provider interface, runner, ledger and scorer

Build the single-attempt adapters, shared output checks, experiment runner and artifact boundaries. Connect the independent evaluator using synthetic expected outcomes. This makes the complete workflow reviewable with offline tests before measuring model behavior.

- [x] Mock transports verify the Ollama and OpenRouter messages and output schemas. Tests cover successful replies, unsupported settings, absent usage, timeouts, refusals, truncation, malformed payloads and capped attempts. The scripted run needs no credentials or network access.
- [x] A three-case synthetic B2/B4 run writes its manifest before the first call and syncs each returned attempt. Tests verify the original configuration on resume, continue only unfinished slots and keep completed failures. They cover a torn tail, duplicate and foreign rows, corrupted data and incompatible fingerprints. The scorer requires a sealed complete ledger.
- [x] The offline integration test verifies the application boundary with a reference-only marker and checked file reads. The separate scorer reproduces the hand-calculated decision, exact-cent joint and course-tolerance counts. Actual filesystem isolation remains a separate requirement before a blind campaign.

## Phase 3 — Plan resolution and traceable evidence

Build the plan resolver, evidence index and quality-first context arms. Keep full documents so errors can be traced to an interpretation or to context construction. Demonstrate the pipeline in the contribution notebook with the stub provider and synthetic or safe development input previews.

- [ ] The resolver checks all 30 plan limit values against both wording tables and verifies applicable deductible scope and add-on limits against canonical wording. Tests cover an unknown contract, a mismatched numeric value and an uncovered add-on dependency.
- [x] E1 restores exactly the original document bodies and preserves all other B4 prompt elements. The sealed smoke and full runs were scored against the verified Stage 4 baselines. [Stage 5A report](STAGE_5A_REPORT.md)
- [ ] Fixtures verify that Q1 adds only sourced plan facts, Q2 preserves the full source text and stable references, and Q3 adds the checklist without claiming a fact has been verified. Tests include a long medical note, a carrier certificate with missing cause, and conflicting statements. Missing or conflicting facts stay visible.
- [ ] C1 round-trips to the same fields and values as E1. The source bodies, instructions, wording and output schema match exactly. The C1 versus E1 comparison varies only organization.
- [ ] The notebook can build and inspect the same requests as the runner, execute a stub experiment and display its artifact-based summary. Notebook cells contain learning notes, configuration and module calls. The modules own adjudication, context construction and scoring logic.

## Phase 4 — Evidence-linked output and deterministic payout

Add the evidence-linked output contract and a calculator for supported UnderCover rules. Use the model's proposed amount in H1 and calculate in shadow mode. In H2 score the calculated result from those same extracted facts. This distinguishes extraction failures from calculation errors.

- [ ] Validation tests catch invalid decision and amount pairs, non-cent inputs, invented or out-of-range references, and conflicting support. An unvalidated approval and an execution failure remain distinguishable from a valid referral.
- [ ] Hand-calculated fixtures verify item grouping, several units on one line, benefit and item caps, excluded electronics, prior payments and credits, one deductible, payment order, zero payable and amounts on either side of $1,000. Time tests cover an inclusive threshold, filing date, overnight delays and offsets when present. Cancellation dates and return extensions retain the correct exceptions.
- [ ] H1 and H2 produce the same interpretation and extraction IDs, and the same provenance is available in both records. A fixture with good extraction and bad model arithmetic shows the intended improvement. A fixture with uncertain facts produces a visible unresolved calculation. No simulated outcome can call a payment API.

## Phase 5 — Development analysis and fictional-policy robustness

Exercise the approved development comparisons and the model-dependence test. Add separately authored synthetic policies to measure whether the system follows supplied wording and identifies unsupported rules. Keep the synthetic inputs and scored references apart, just as for the main study.

- [ ] A fictional policy changes when compensation starts, such as a waiting period that excludes early expenses instead of simply qualifying the claim. Another reverses or changes the application of a deductible and percentage recovery. A third has a narrowly worded add-on exception to a general rule. Each has a paired case with one decisive fact changed, plus a missing or contradictory evidence case.
- [ ] The independent synthetic scorer reports correct interpretation against reference clauses and facts, exact cents and coverage on supported calculation profiles, and safe abstention on unsupported profiles. Include both unsafe calculated results for unsupported rules and unnecessary abstentions on supported rules in the report.
- [ ] For any authorized live development run, the paired report includes both baseline builders, the selected improvements, per-cohort failure counts, safety and accuracy, repeated consistency and model-gap estimates. Apply the decision criteria in the specification and document inconclusive results. Mocked runs verify report mechanics. Measured model claims require actual authorized experiments.

## Phase 6 — Freeze and prepare one blind evaluation

Select one candidate on development evidence. Package it with both baselines and the frozen scoring protocol. A separate authorized evaluation can later measure generalization without opening the test cases to the design loop.

- [ ] Record the selected arms, code and prompt hashes, policy versions, model settings, outcome definitions, scoring rules and aggregate disclosure format. With no candidate meeting the predeclared quality criteria, close with the development findings.
- [ ] A dry run with unrelated synthetic inputs proves that the blind manifest accepts only its authorized bundle, joins outcomes to the correct split, and returns aggregate metrics only. Raw synthetic blind claims and references stay outside the development notebook's workspace.
- [ ] **Future evaluation, after separate authorization** · An independent evaluator stages the held-out input bundle, runs the frozen arms once as a campaign, seals predictions, joins to held-out references offline and releases aggregate results only. The frozen manifest and original comparison unit remain intact. Later tuning would require a fresh final test set.

## How implementation would be checked

Use the course's test-first workflow. Each phase adds small unit tests for pure functions and one focused integration check at its boundary. Provider tests use fake SDK responses and record outbound request shape. Data and evaluation tests use temporary directories and synthetic references. Schema assertions, fixed development snapshots, numeric fixtures and failure cases serve as regression checks. Tests never invoke a live model. Label comparisons happen in the scorer, outside inference tests. [Repository process](../../docs/PROCESS.md)

Run the contribution tests explicitly because the root pytest defaults target the product. The proposed check from the repository root uses the existing environment and an 80% contribution coverage threshold.

```powershell
uv run --offline --no-sync pytest -o 'addopts=--import-mode=importlib' community_contributions/galina_context_optimization/tests --cov=community_contributions.galina_context_optimization.research --cov-report=term-missing --cov-fail-under=80
```

Run Ruff formatting and lint checks and pyright on the contribution, alongside the repository's existing checks. Review the notebook's stub walkthrough after that phase is implemented. Phase 1 results are recorded in the [contribution status](README.md#status). Later checkboxes remain open pending implementation and verification.
