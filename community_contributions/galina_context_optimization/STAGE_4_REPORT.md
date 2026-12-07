# UnderCover Stage 4 controlled local baseline experiment

**Result.** On the primary 20-claim wording-only cohort, B2 matched **13/20** on decision and payout within $1 and B4 matched **11/20**. B4 used **59.0% fewer input tokens** and **16.1% less summed attempt time** on that cohort. The full run completed all **50 slots** with **zero retries or execution failures** and one B4 business-rule violation. [Full metrics](runs/stage4/full/metrics.json) · [Paired predictions](runs/stage4/full/paired.json)

## Scope and controls

This experiment compares the exact Ed Donner Day 2 and Day 4 direct-call prompts with the same installed local model. B2 supplies the full contract and document bodies. B4 supplies selected short wording and a document inventory. These baseline prompts vary several factors together, so a score difference measures the combined effect of their designs. [Stage 2 parity report](STAGE_2_REPORT.md) · [Stage 3 infrastructure report](STAGE_3_REPORT.md)

| Setting | Controlled run | Historical Day 4 notebook |
| --- | --- | --- |
| Model and endpoint | Installed `gemma4:e4b`, local Ollama `0.40.21` at `127.0.0.1:11434`, model digest `dc35e8d9c6061baa6f0fa870975ab6932e2542b579b13ea0f199fa4bb7300c9c`. | Same model tag. The saved results do not record a comparable model digest or server version. |
| Context and thinking | `num_ctx=8192`, `think=false`. The API advertised a 131,072-token model context, and `/api/ps` confirmed the live 8,192-token allocation. | `num_ctx=8192`, `think=false`. |
| Sampling and output | `temperature=0.0`, `num_predict=1024`. No explicit seed. Both arms use the same baseline `ClaimDecision` JSON schema. | No explicit temperature or `num_predict` override. The notebook uses the same JSON schema. |
| Context handling | `truncate=false` and `shift=false`. Require a normal `stop`, input/output counts, and reported input plus the full output budget below the context limit. | No explicit truncation or shift override. |
| Scheduling and failures | Sequential. B2 followed by B4 for each claim in queue order. Two total attempts per slot for transient failures, a one-second retry delay, and a 300-second timeout. | Single Day 4 arm run serially over the 20 wording-only claims. The optional local run has no explicit retry loop. |
| Timing | Adapter wall time from all recorded attempts. The smoke and full schedules have separate run manifests. | Sum of rounded claim latencies in the saved output. |

The installed Python SDK does not expose the top-level chat flags used to prevent truncation and context shifting. The Ollama adapter sends the same messages and response schema through the local native chat endpoint with those flags, reusing the Ollama response type. In the installed server's tagged source, the no-shift path tokenizes the full prompt before applying the output limit. The strict adapter records a budget failure if the server's reported counts cannot establish headroom for the entire requested output budget. A response finishing at a token limit is recorded as a truncation. [Ollama request fields](https://github.com/ollama/ollama/blob/v0.40.21/api/types.go) · [Ollama runner context handling](https://github.com/ollama/ollama/blob/v0.40.21/llm/llama_server.go#L2681) · [Local adapter](research/providers.py)

The inference process loads only the five staged business files. The scorer opens `data/evals/decisions.json` after verifying each run's seal. The scorer applies the difficulty tags after the join to produce the primary 20-claim wording-only cohort and the secondary full 25-claim cohort. The held-out files remained unopened.

## Smoke test

The three cases were fixed before generation using business inputs. `CLM-1001` is the first trip delay and `CLM-1002` the first baggage claim. `CLM-1016` has the longest B2 prompt by UTF-8 bytes across the queue at 14,185 bytes. That case tests the largest prompt observed in preflight by byte size. Its live B2 input count was 3,730 and the largest smoke output was 822 tokens. The largest observed input left 3,438 context tokens beyond the configured 1,024-token generation budget.

All six smoke responses validated, stopped normally, carried token telemetry and sealed on the first attempt. The separate scorer ran successfully. The smoke run took 43.6 seconds end to end, including an initial B2 attempt of 20.44 seconds. The full run uses a fresh 50-slot manifest because changing the schedule invalidates reuse under the existing resume checks.

| Arm | Decision | Joint within $1 | Joint exact cents | Input tokens | Output tokens | Sum of attempt time |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| B2 | 3/3 | 3/3 | 3/3 | 9,660 | 1,555 | 32.10 s |
| B4 | 2/3 | 2/3 | 2/3 | 3,544 | 1,369 | 11.37 s |

B2 won the `CLM-1016` pair and the other two claims tied on all three metrics. B2 declined the medical claim and B4 approved it for $6,100.00. The long discharge report documents an earlier diagnosis within the contract's pre-existing condition lookback. B4's document inventory omits that content. [Development claim](../../data/claims.json#L703) · [Day 4 audit](../../docs/PLAN_PROMPT_OPTIMIZATION.md#evidence-and-calculation-risks) · [Smoke metrics](runs/stage4/smoke/metrics.json) · [Smoke pairs](runs/stage4/smoke/paired.json)

## Full controlled results

Run `bee764e76ff1485d8c5a833802be71f3` sealed 50 slots spanning all 25 development claims. Every response returned `stop`, passed the original response schema, and reported input and output tokens. The manifest-to-seal interval was **187.69 seconds**. The highest B2 and B4 input counts were **3,730** and **1,420**. The largest outputs were **838** and **970** tokens. All input counts left space for the full 1,024-token generation budget, and no response reached that limit. The strict context checks passed across both arms. [Run manifest](runs/stage4/full/manifest.json) · [Sealed attempt ledger](runs/stage4/full/predictions.jsonl) · [Run seal](runs/stage4/full/seal.json)

### Decision and payout quality

| Cohort | Arm | Decision | Joint within $1 | Joint exact cents | Rule violations | False approvals | False declines | Valid referrals (reference match) | Invalid responses | Execution failures |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Wording only | B2 | 16/20 | 13/20 | 13/20 | 0 | 3 | 0 | 2 (1) | 0 | 0 |
| Wording only | B4 | 15/20 | 11/20 | 10/20 | 1 | 5 | 0 | 0 (0) | 0 | 0 |
| Full queue | B2 | 16/25 | 13/25 | 13/25 | 0 | 6 | 0 | 4 (1) | 0 | 0 |
| Full queue | B4 | 15/25 | 11/25 | 10/25 | 1 | 8 | 1 | 1 (0) | 0 | 0 |

Decision, joint, and exact-cent scores each use the scheduled denominator. The course joint score requires a matching decision and an absolute payout error of at most $1. The exact score compares the unrounded prediction with the handler's amount. False approvals and false declines count those predicted decisions whenever the handler selected a different decision. A valid referral must carry a zero-dollar payout. B4 also produced one referral with a nonzero payout, included in its raw decision score and business-rule count. No predictions were corrected. [Independent evaluation](research/evaluation.py) · [Full metrics](runs/stage4/full/metrics.json)

### Tokens and time

| Cohort | Arm | Input tokens total (per claim) | Output tokens total (per claim) | Attempt time total (per claim) | Retries |
| --- | --- | ---: | ---: | ---: | ---: |
| Wording only | B2 | 58,641 (2,932.1) | 8,710 (435.5) | 83.62 s (4.18 s) | 0 |
| Wording only | B4 | 24,051 (1,202.6) | 8,415 (420.8) | 70.15 s (3.51 s) | 0 |
| Full queue | B2 | 72,470 (2,898.8) | 10,645 (425.8) | 103.73 s (4.15 s) | 0 |
| Full queue | B4 | 29,885 (1,195.4) | 9,851 (394.0) | 83.62 s (3.34 s) | 0 |

Across all 25 claims, median and nearest-rank p95 attempt times were **4.05 s and 6.92 s** for B2 and **2.76 s and 6.10 s** for B4. On that cohort, B4 reduced reported input tokens by **58.8%**, output tokens by **7.5%**, and summed attempt time by **19.4%**. The ledger records server-reported prompt and completion counts. It has no separate cache, reasoning or billing measurements for this run. [Full metrics](runs/stage4/full/metrics.json) · [Attempt ledger](runs/stage4/full/predictions.jsonl)

### Paired results

For each metric, a win means one arm matched the handler and the other missed on the same claim. A tie means both matched or both missed. [Paired metrics](runs/stage4/full/paired.json)

| Cohort | Metric | B2 wins | B4 wins | Ties |
| --- | --- | ---: | ---: | ---: |
| Wording only | Decision | 1 | 0 | 19 |
| Wording only | Joint within $1 | 2 | 0 | 18 |
| Wording only | Joint exact cents | 3 | 0 | 17 |
| Full queue | Decision | 1 | 0 | 24 |
| Full queue | Joint within $1 | 2 | 0 | 23 |
| Full queue | Joint exact cents | 3 | 0 | 22 |

### Per-claim outcomes

The table gives both recorded predictions. The local paired artifact includes the original rationales, terminal statuses, per-claim token counts and accuracy comparisons. [Per-claim paired artifact](runs/stage4/full/paired.json)

| Claim | B2 prediction | B4 prediction |
| --- | --- | --- |
| CLM-1001 | Approve $420.00 | Approve $420.00 |
| CLM-1002 | Approve $580.00 | Approve $580.00 |
| CLM-1003 | Approve $3,750.00 | Approve $3,750.00 |
| CLM-1004 | Approve $186.00 | Approve $136.00 |
| CLM-1005 | Approve $243.00 | Approve $243.00 |
| CLM-1006 | Approve $425.00 | Approve $425.00 |
| CLM-1007 | Approve $50.00 | Approve $50.00 |
| CLM-1008 | Approve $2,240.00 | Approve $2,240.00 |
| CLM-1009 | Approve $930.00 | Approve $930.00 |
| CLM-1010 | Refer $0.00 | Approve $540.00 |
| CLM-1011 | Approve $1,210.00 | Approve $1,500.00 |
| CLM-1012 | Approve $620.00 | Approve $300.00 |
| CLM-1013 | Decline $0.00 | Decline $0.00 |
| CLM-1014 | Approve $555.00 | Approve $540.00 |
| CLM-1015 | Decline $0.00 | Decline $0.00 |
| CLM-1016 | Decline $0.00 | Approve $6,100.00 |
| CLM-1017 | Refer $0.00 | Refer −$1.00 |
| CLM-1018 | Approve $330.00 | Approve $330.00 |
| CLM-1019 | Approve $210.00 | Approve $210.00 |
| CLM-1020 | Refer $0.00 | Decline $0.00 |
| CLM-1021 | Approve $1,053.00 | Approve $1,053.00 |
| CLM-1022 | Refer $0.00 | Refer $0.00 |
| CLM-1023 | Approve $61.00 | Approve $61.00 |
| CLM-1024 | Approve $250.00 | Approve $250.00 |
| CLM-1025 | Approve $71.00 | Approve $71.00 |

## Error analysis

- **Missing clinical evidence changed the decision on `CLM-1016`.** B2 cited the May 14 urology visit and the June 20 purchase from the evidence and policy record. The visit was within the 60-day lookback and the policy had no waiver. B4 saw the names of the medical documents, assumed the condition was new and proposed $6,100.00. This was the only decision-accuracy win for either arm. `CLM-1010` also illustrates missing evidence. The clinical notes record impairment. B2 identified that point and referred, while B4 approved and applied a baggage per-item cap to the dental bridge. The handler declined. [Medical claim `CLM-1016`](../../data/claims.json#L703) · [Dental claim `CLM-1010`](../../data/claims.json#L401) · [Policy exclusions](../../data/policy_wording.md#L88)
- **The deductible changed the payout on `CLM-1004`.** B4 calculated the eligible $186.00 and then took off the $50 Premium deductible. The wording applies the deductible to baggage and personal effects and emergency medical. B2 applied the baggage-delay benefit and paid the handler's $186.00. [Deductible scope](../../data/policy_wording.md#L22) · [Baggage Delay section](../../data/policy_wording.md#L44)
- **The course tolerance accepted the `CLM-1017` payout violation.** Both arms identified the missing police report and referred. B4 returned −$1.00. It gained a course joint match because the absolute difference from zero was exactly $1, while the exact-cent and business-rule checks exposed the error. The ledger kept the amount and both rule flags. [Claim record](../../data/claims.json#L735) · [Attempt ledger](runs/stage4/full/predictions.jsonl)
- **Complete evidence still required correct interpretation and arithmetic.** On `CLM-1011`, both arms misgrouped claim lines, and B2's stated subtotal was $300 below the sum of its own listed values. On `CLM-1021`, both applied Electronics Plus to headphones and a game console even though the policy lists the eligible devices. Both approved `CLM-1023` and `CLM-1025`. The carrier certificates confirm timing and omit the cause. B2 treated the claimant's explanation as carrier confirmation even with the document body present. [Grouped items](../../data/claims.json#L438) · [Electronics Plus clause](../../data/policy_wording.md#L80) · [Carrier certificates](../../data/claims.json#L967)
- **The manual cohort changes the denominator.** Neither arm matched any of its five handler decisions. For example, `CLM-1019` was referred under the repeat-claim rule, and `CLM-1022` was approved using a meal allowance from the manual. Both exact baselines use the policy wording scope. [Source of the manual cohort](../../data/README.md#the-evaluation-set) · [Day 4 audit](../../docs/PLAN_PROMPT_OPTIMIZATION.md#evidence-and-calculation-risks)

The shorter request saved substantial prompt processing time. It also exposed less evidence and supplied shorter rules. Because B2 and B4 change both at once, the experiment cannot assign the total score difference to token length, policy wording, or document selection individually. The rationales explain particular failures, including the missing diagnosis and the misapplied deductible. Results come from one model build and one full repetition in fixed B2-then-B4 order. Startup and cache conditions can affect timing. This small, paired development sample does not establish a general accuracy ranking.

## Reproduce the run

From the repository root in PowerShell, use a fresh run directory for a new experiment. Use `--resume` with the original directory only for the same configuration and schedule. The full command validates the sealed smoke run and its manifest before starting. The separate scorer writes `metrics.json` and `paired.json` next to the sealed artifacts. Generated runs are ignored by Git.

```powershell
$stage = 'community_contributions/galina_context_optimization/runs/stage4-replay'
$inputs = Join-Path $stage 'inputs'
$smoke = Join-Path $stage 'smoke'
$full = Join-Path $stage 'full'
New-Item -ItemType Directory -Path $inputs
Copy-Item -LiteralPath 'data/claims.json','data/policies.json','data/plans.json','data/policy_wording.md','data/policy_wording_short.md' -Destination $inputs
uv run --offline --no-sync -m community_contributions.galina_context_optimization.research.local_baseline preflight $inputs
uv run --offline --no-sync -m community_contributions.galina_context_optimization.research.local_baseline smoke $inputs $smoke
uv run --offline --no-sync -m community_contributions.galina_context_optimization.research.local_score $smoke
uv run --offline --no-sync -m community_contributions.galina_context_optimization.research.local_baseline full $inputs $full --smoke-run $smoke
uv run --offline --no-sync -m community_contributions.galina_context_optimization.research.local_score $full
```

## Historical reference

The saved Day 4 `gemma4:e4b` run reported **14/20** on decision accuracy and **11/20** on the course's joint score, with **227 seconds** total. It used the Day 4 wording-only cohort and a short prompt. Its model digest, exact-cent score, paired predictions, and aggregate input and output tokens were unavailable in the saved results. The historical output is a reference point for the current B4 arm. [Day 4 saved measurements](../../docs/PLAN_PROMPT_OPTIMIZATION.md#baseline-results-worth-reusing) · [Day 4 notebook](../../labs/week1day4.ipynb)

## Implementation and verification

- Added the [local preflight and run entry point](research/local_baseline.py), the [paired development scorer](research/local_score.py), and the [local run ignore rule](.gitignore). Extended the [Ollama transport](research/providers.py), [run configuration](research/results.py) and [shared scoring formulas](research/evaluation.py). The B2 and B4 prompt and schema source files are unchanged.
- Updated the [provider tests](tests/test_providers.py) for the guarded request and live-token budget checks using mock transport, and the [experiment tests](tests/test_experiment.py) for paired scoring and reference access after sealing. **99 tests passed** with **89.04%** line coverage, including the original parity tests. The live smoke and full commands separately exercised the entry point, whose CLI was outside the measured pytest coverage. Scoped Ruff formatting, Ruff lint and pyright passed.
- The repository-wide check stopped at the three pre-existing Ruff formatting failures in [the `msr_sajid` agent](../msr_sajid/src/claims_compare/agent.py), [CLI](../msr_sajid/src/claims_compare/cli.py) and [tests](../msr_sajid/tests/test_compare.py). The remaining root checks did not run in that invocation.

Only the installed loopback Ollama model was used for inference. No model downloads, paid API calls, held-out access, changes to original course notebooks, commits or pushes occurred. Stage 4 ends at the controlled B2/B4 comparison.
