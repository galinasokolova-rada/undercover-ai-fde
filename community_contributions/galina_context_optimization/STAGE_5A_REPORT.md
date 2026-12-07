# UnderCover Stage 5A evidence restoration experiment

**Result.** On the 20 wording-only claims, E1 raised the B4 decision score from **15/20 to 17/20**, the joint score within $1 from **11/20 to 13/20**, and the exact-cent joint score from **10/20 to 13/20**. It matched B2's aggregate joint scores on different claims. The restored clinical notes helped E1 decline the dental claim correctly. E1 also found the pre-purchase kidney-stone visit and still approved $6,100 after miscalculating the 60-day window. [E1 metrics](runs/stage5a/full/metrics.json) · [Paired cases](runs/stage5a/full/paired.json)

## Intervention

E1 is the Day 4 prompt with one added field per document. It sends `name`, `type` and the complete original `content`, in document order. B4 sends the same inventory with `name` and `type` alone. Both arms share the Day 4 builder, system instructions, selected wording, policy and claim fields, default JSON serialization, and original `ClaimDecision` response schema. The builder creates new projected document objects, so loading E1 leaves the source records unchanged. B2 retains the original full Day 2 prompt. [Context builders](research/context.py) · [Baseline parity](STAGE_2_REPORT.md)

The E1 runner receives the same staged development inputs as Stage 4. Before generation it verifies the comparator manifest and ledger seal, compares the full provider configuration and input fingerprint, and regenerates every relevant B2 and B4 prompt hash. The current source fingerprint reflects the new E1 arm. The Stage 4 runs remain sealed in their own directories and serve as measured comparators. E1 was run subsequently, with a separate schedule and seal for smoke and full runs. [Run identity and resume checks](research/experiment.py) · [Comparator preflight](research/local_baseline.py)

| Control | Value |
| --- | --- |
| Local runtime | Ollama `0.40.21` at `127.0.0.1:11434`, installed `gemma4:e4b` |
| Model digest | `dc35e8d9c6061baa6f0fa870975ab6932e2542b579b13ea0f199fa4bb7300c9c` |
| Generation | `num_ctx=8192`, `num_predict=1024`, `temperature=0.0`, `think=false` and the original structured schema |
| Context and output checks | `truncate=false`, `shift=false`, required token telemetry and normal stop within the budget |
| Scheduling and retries | Sequential in the same claim order, one repetition, two total attempts for transient errors, one-second retry delay, 300-second timeout |
| Input fingerprint | `88a15eedbda9fd279c07230263730e333b702be86afa0683eeff21c9f08c3cd7` in the Stage 4 comparators and E1 inputs |

The independent scorer verifies both seals before reading the development reference file. It applies the same Stage 4 scoring functions and classifies the wording-only cohort after joining predictions to references. It checks comparison configuration again and writes the combined per-claim analysis in the E1 directory. Inference receives none of the reference answers or difficulty tags. No threshold, prompt, schema or prediction is adjusted for a particular claim. [Scoring formulas](research/evaluation.py) · [Independent comparator](research/local_score.py)

## Smoke test

The smoke schedule reused the three label-independent Stage 4 claim IDs `CLM-1001`, `CLM-1002` and `CLM-1016`. Preflight verified all six sealed Stage 4 smoke prompt hashes and found `CLM-1016` also had the longest E1 request by UTF-8 bytes at 8,302 bytes. The smoke and full schedules have independent manifests. [E1 smoke manifest](runs/stage5a/smoke/manifest.json) · [Stage 4 smoke results](STAGE_4_REPORT.md#smoke-test)

All three E1 responses stopped normally and passed schema and business-rule checks on the first attempt. They used 5,156 input and 1,734 output tokens and took 31.8 seconds to seal. The largest smoke input was 2,253 tokens and the largest output was 791. E1 matched the decision and exact payout on two of three claims, the same two as B4. B2 matched all three. This passed the execution gate. [E1 smoke metrics](runs/stage5a/smoke/metrics.json) · [Smoke comparison](runs/stage5a/smoke/paired.json)

On `CLM-1016`, B4 said no pre-existing condition was established. E1 cited the earlier visit and medication increase from the restored discharge summary, then incorrectly judged that May 14 was more than 60 days before the June 20 purchase. The interval was **37 days**. Both proposed $6,100.00 on the smoke test, where the handler declined. Restoring evidence changed what the model saw and used in its explanation. The date comparison still failed. [Claim record](../../data/claims.json#L703) · [Smoke rationales](runs/stage5a/smoke/paired.json)

## Full results

E1 run `5c5b1bd969e34b86b1ff72d485a7c07f` sealed all **25 claims** in **93.4 seconds**. Every response matched the JSON schema and stopped normally. There were **zero retries, invalid responses, execution failures or output truncations**. One manual-cohort response violated the payout rules. The largest observed input was 2,253 tokens, leaving 4,915 tokens after reserving the full 1,024-token generation budget in the 8,192-token context. The longest output was 882 tokens. The full preflight verified every B2 and B4 prompt hash in Stage 4 run `bee764e76ff1485d8c5a833802be71f3`. The Stage 4 smoke and full manifests, prediction ledgers and seals retained their SHA-256 hashes. Re-scoring the historical full ledger in the E1 evaluator reproduced the complete saved Stage 4 metrics. [E1 manifest](runs/stage5a/full/manifest.json) · [E1 ledger](runs/stage5a/full/predictions.jsonl) · [E1 seal](runs/stage5a/full/seal.json) · [Stage 4 metrics](runs/stage4/full/metrics.json)

### Decision and payout quality

| Cohort | Arm | Decision | Joint within $1 | Joint exact cents | Rule violations | False approvals (proposed USD) | False declines | Valid referrals (reference match) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Wording only | B2 | 16/20 | 13/20 | 13/20 | 0 | 3 ($752) | 0 | 2 (1) |
| Wording only | B4 | 15/20 | 11/20 | 10/20 | 1 | 5 ($7,072) | 0 | 0 (0) |
| Wording only | E1 | **17/20** | **13/20** | **13/20** | 0 | 3 ($6,232) | 0 | 1 (1) |
| Full queue | B2 | 16/25 | 13/25 | 13/25 | 0 | 6 ($1,542) | 0 | 4 (1) |
| Full queue | B4 | 15/25 | 11/25 | 10/25 | 1 | 8 ($7,862) | 1 | 1 (0) |
| Full queue | E1 | **17/25** | **13/25** | **13/25** | 1 | 6 ($7,022) | 1 | 1 (1) |

The scorer keeps every scheduled claim in the denominator. The course joint score requires a decision match and an absolute payout difference of at most $1. The exact-cent score compares the original payout to the handler's amount. A valid referral must carry $0. E1 also produced a raw referral of −$1 on `CLM-1022` in the manual cohort. The ledger kept the decision and amount and recorded both rule flags. [Scoring implementation](research/evaluation.py) · [Full comparison](runs/stage5a/full/paired.json)

E1's six full-queue false approvals proposed **$7,022** in total. The three wording-only errors were `CLM-1016` $6,100, `CLM-1023` $61 and `CLM-1025` $71. The three manual-cohort errors were `CLM-1018` $330, `CLM-1019` $210 and `CLM-1024` $250. E1 removed B4's proposed $540 dental approval and $300 baggage approval. Although E1 and B2 each had three wording-only false approvals, B2's proposed total was $752. The missed kidney-stone exclusion explains most of the gap. These are hypothetical proposed amounts. [Case-level predictions](runs/stage5a/full/paired.json)

### Tokens and time

| Cohort | Arm | Input tokens | Output tokens | Sum of attempt time | Retries |
| --- | --- | ---: | ---: | ---: | ---: |
| Wording only | B2 | 58,641 | 8,710 | 83.62 s | 0 |
| Wording only | B4 | 24,051 | 8,415 | 70.15 s | 0 |
| Wording only | E1 | 29,109 | 8,607 | 79.21 s | 0 |
| Full queue | B2 | 72,470 | 10,645 | 103.73 s | 0 |
| Full queue | B4 | 29,885 | 9,851 | 83.62 s | 0 |
| Full queue | E1 | 35,666 | 10,112 | 93.17 s | 0 |

On the primary cohort E1 used **21.0% more reported input tokens than B4** and about **half the B2 input tokens**. Median and nearest-rank p95 E1 attempt latencies across the 25 claims were **3.27 s** and **6.10 s**. E1 and the Stage 4 comparators were measured in different runs. Startup, cache and host conditions can affect the timing differences. Ollama supplied no separate cache, reasoning or billing measurements in these ledgers. [E1 metrics](runs/stage5a/full/metrics.json) · [Stage 4 metrics](runs/stage4/full/metrics.json)

### Paired results

A win means E1 matched the reference on the same claim where the comparator missed. A loss is the reverse. Ties include cases where both matched and cases where both missed. [Paired comparison](runs/stage5a/full/paired.json)

| Cohort | Comparator | Metric | E1 wins | E1 losses | Ties |
| --- | --- | --- | ---: | ---: | ---: |
| Wording only | B4 | Decision | 2 | 0 | 18 |
| Wording only | B4 | Joint within $1 | 2 | 0 | 18 |
| Wording only | B4 | Joint exact cents | 3 | 0 | 17 |
| Wording only | B2 | Decision | 2 | 1 | 17 |
| Wording only | B2 | Joint within $1 | 2 | 2 | 16 |
| Wording only | B2 | Joint exact cents | 2 | 2 | 16 |
| Full queue | B4 | Decision | 2 | 0 | 23 |
| Full queue | B4 | Joint within $1 | 2 | 0 | 23 |
| Full queue | B4 | Joint exact cents | 3 | 0 | 22 |
| Full queue | B2 | Decision | 2 | 1 | 22 |
| Full queue | B2 | Joint within $1 | 2 | 2 | 21 |
| Full queue | B2 | Joint exact cents | 2 | 2 | 21 |

### Claim-level changes

These are all cases where the decision or numeric payout differed among the arms. The other 16 cases had the same decision and numeric payout in all three arms. [All 25 predictions and rationales](runs/stage5a/full/paired.json)

| Claim | B2 | B4 | E1 | Observed change |
| --- | --- | --- | --- | --- |
| CLM-1004 | Approve $186 | Approve $136 | Approve $136 | E1 repeated B4's $50 deductible error. B2 was exact. |
| CLM-1010 | Refer $0 | Approve $540 | Decline $0 | E1 used the clinical impairment evidence and matched the handler. |
| CLM-1011 | Approve $1,210 | Approve $1,500 | Approve $1,210 | E1 reduced the overpayment relative to B4, with $60 error remaining. |
| CLM-1012 | Approve $620 | Approve $300 | Decline $0 | E1 applied the unattended-belongings exclusion. |
| CLM-1014 | Approve $555 | Approve $540 | Approve $540 | All arms underpaid. E1 had $15 more error than B2. |
| CLM-1016 | Decline $0 | Approve $6,100 | Approve $6,100 | E1 found the prior visit and misclassified it under the 60-day rule. |
| CLM-1017 | Refer $0 | Refer −$1 | Refer $0 | E1 gained an exact-cent match and avoided the B4 rule violation. |
| CLM-1020 | Refer $0 | Decline $0 | Decline $0 | E1 and B4 both produced a false decline. |
| CLM-1022 | Refer $0 | Refer $0 | Refer −$1 | All missed the decision. E1 added a payout rule violation. |

### What the medical and baggage examples establish

- **Missing medical evidence mattered on `CLM-1010`.** The claimant's story describes the dental injury and lack of memory. The clinic notes add heavy drinking and signs of impairment on arrival. B4 approved $540 without seeing those details. E1 cited them and applied the alcohol impairment exclusion. B2 had the notes and referred, so evidence availability alone did not guarantee the same decision across prompt designs. [Dental claim and clinical notes](../../data/claims.json#L401) · [Exclusion wording](../../data/policy_wording.md#L88)
- **Interpretation still failed on `CLM-1016`.** The full run repeated the smoke outcome and rationale. E1 extracted May 14 and June 20 correctly, then decided the dates were more than 60 days apart. B2 applied the exclusion correctly. Putting the fact in the prompt improved evidence use in the explanation without resolving the false approval. [Discharge summary](../../data/claims.json#L703)
- **Some restored documents reinforced facts already present.** The police report on `CLM-1012` repeats the claimant's account that the valise was left on the train while she stepped off. That fact was already present in B4's story. E1 applied the unattended exclusion in this run. The change does not establish that the clause depended on new information. [Baggage claim](../../data/claims.json#L520)
- **Available evidence still needs source checks and correct arithmetic.** E1 approved `CLM-1023` and `CLM-1025` even though the carrier certificates confirm the delay timing and omit the cause. On `CLM-1011`, it read the carrier's $350 settlement and still used an incorrect subtotal for its listed amounts. These errors persisted with document bodies present. The experiment made no changes to evidence interpretation or payout calculation. [Baggage calculation case](../../data/claims.json#L438) · [Carrier certificates](../../data/claims.json#L967)

The comparison isolates the intended prompt change and holds the recorded runtime configuration fixed. E1 remains a later, single-repetition run on the same development queue. Sampling behavior, cache state and host load can vary between runs. The measured accuracy and payout differences describe these paired cases and this model build. No held-out generalization or causal timing effect was measured.

## Implementation and verification

- Changed [context builders](research/context.py), [arm definitions](research/results.py) and [runner registration and hashes](research/experiment.py) to support E1. Extended the [local entry point](research/local_baseline.py) to verify rather than resume Stage 4 comparators, and the [scorer](research/local_score.py) to join sealed E1 outcomes to the existing B2/B4 predictions. The provider adapter, core evaluation formulas, schema and budget rules stayed as in Stage 4.
- The [context tests](tests/test_context.py) verify every original document body on all 25 development claims and check Unicode and escaping with a synthetic case. Removing E1's `content` fields reconstructs the exact B4 message. They check that the source inputs remain unchanged. The original B2 and B4 notebook parity tests passed. The [experiment tests](tests/test_experiment.py) verify the input and prompt fingerprints and check that inference never opens evaluator references, even when comparing a sealed baseline with E1.
- **103 tests passed** with **90.93%** line coverage. Scoped Ruff format and lint passed on 17 Python files, and pyright reported zero errors, warnings or informational diagnostics. The repository-wide check still stopped at the three pre-existing Ruff formatting failures in [the `msr_sajid` agent](../msr_sajid/src/claims_compare/agent.py), [CLI](../msr_sajid/src/claims_compare/cli.py) and [tests](../msr_sajid/tests/test_compare.py).

## Reproduce the experiment

From the repository root in PowerShell, use the Stage 4 staging directory and sealed comparators. Use a fresh output directory for a new run. Add `--resume` to the corresponding smoke or full command only to resume its original manifest. The same Ollama server version, installed model digest, request settings, code and inputs must still match. No labels are passed to `local_baseline`.

```powershell
$stage4 = 'community_contributions/galina_context_optimization/runs/stage4'
$stage5 = 'community_contributions/galina_context_optimization/runs/stage5a-replay'
$inputs = Join-Path $stage4 'inputs'
$priorSmoke = Join-Path $stage4 'smoke'
$priorFull = Join-Path $stage4 'full'
$smoke = Join-Path $stage5 'smoke'
$full = Join-Path $stage5 'full'
uv run --offline --no-sync -m community_contributions.galina_context_optimization.research.local_baseline preflight $inputs --baseline-run $priorSmoke
uv run --offline --no-sync -m community_contributions.galina_context_optimization.research.local_baseline smoke $inputs $smoke --baseline-run $priorSmoke
uv run --offline --no-sync -m community_contributions.galina_context_optimization.research.local_score $smoke --baseline-run $priorSmoke
uv run --offline --no-sync -m community_contributions.galina_context_optimization.research.local_baseline full $inputs $full --smoke-run $smoke --baseline-run $priorFull
uv run --offline --no-sync -m community_contributions.galina_context_optimization.research.local_score $full --baseline-run $priorFull
```

Run the contribution checks offline.

```powershell
$contribution = 'community_contributions/galina_context_optimization'
$files = @(Get-ChildItem -LiteralPath "$contribution/research","$contribution/tests" -Recurse -Filter *.py -File | ForEach-Object { $_.FullName })
uv run --offline --no-sync ruff format --check @files
uv run --offline --no-sync ruff check @files
uv run --offline --no-sync pytest -q -o 'addopts=--import-mode=importlib' "$contribution/tests" --cov=community_contributions.galina_context_optimization.research --cov-report=term-missing --cov-fail-under=80
& .\node_modules\.bin\pyright.cmd @files
```

Stage 5A ends at E1. Only the installed local Ollama model ran inference. No new models were downloaded, no paid API or held-out files were accessed, and the original application, notebooks and Stage 4 artifacts were preserved. No commits or pushes occurred. C1 and subsequent optimization await engineering review.
