# Specification for the claims context research project

## The claims task

UnderCover handlers decide whether a claim is covered, determine the amount due and explain the decision in two or three sentences with the applicable policy section. The research project runs this task on fictional claims in isolation. It produces a decision of `approve`, `decline` or `refer`, an amount in USD and an explanation. An approval pays a positive amount. A decline or referral pays zero. A referral identifies the material evidence or judgment needed. A payout above $1,000 remains an approval and receives a simulated sign-off flag. The research runner records predictions only, with no writes to the claims system or payment actions. [UnderCover business requirements](../../docs/SPEC.md)

Use the contract wording applicable to the policy and the supplied claim evidence. Keep the primary UnderCover experiment within the pilot's wording-only scope. The all-queue report still includes the cases where the handler used a manual or history rule. Report that cohort separately and identify the scope difference. Distinguish a claim that needs referral from a run that failed because of transport, invalid output or missing configuration. [UnderCover seed data and evaluation design](../../data/README.md)

## Research question

Can a model with weaker baseline performance make more accurate and consistent decisions when it receives precise plan facts, traceable evidence and a clear view of what is missing? How much does that narrow the gap to a stronger baseline model? How much additional improvement comes from deterministic calculation on the same extracted facts?

Judge improvements in this order. First, measure evidence support and unsupported approvals. Second, measure decision accuracy, payout accuracy and consistency across repeated runs. Third, measure time, token use and billed cost. Additional context is acceptable when it measurably improves quality. The experiment may also find that some interpretations still require a stronger model or handler judgment.

| Hypothesis | Comparison that can test it |
| --- | --- |
| Complete evidence reduces unsupported or missed decisions. | Run Day 4 with and without full document bodies, using the same model, rules and output shape. |
| Organization alone can improve decisions. | Compare C1 with E1. Reorder and group exactly the same fields, clauses and document bodies. Preserve the instructions, output requirements and every fact. |
| Case-specific facts and organized sources help a model apply the correct rules. | Add resolved plan facts, organize the same source text, then add a checklist of facts required by the wording in separate steps. |
| Deterministic calculations improve payout accuracy once the input facts are sound. | Compare the model-proposed payout and a calculated payout using the same response and verified inputs. Report calculation coverage and failures. |
| Better context reduces reliance on model capability. | Run the same baseline and improved context with a weaker and a stronger reference under comparable settings. Compare the paired lift and the change in the gap between the models. |
| The approach generalizes to a new contract. | Freeze the candidate and test independent fictional policies. Measure interpretation of the supplied wording, exact calculation on supported profiles, and safe abstention on unsupported profiles as distinct outcomes. |

## Baseline evidence to preserve

Ed's Day 2 direct baseline uses full wording, full documents and indented JSON. Day 4 uses selected short wording and a document inventory. In the saved Day 4 run, DeepSeek V4.1 Flash at low reasoning effort scored 17/20 on decision and 16/20 on decision plus payout within $1. The 2,694 to 1,055 input-token comparison came from one development claim and changed several inputs at once. The historical accuracy runs also differ in models and cohorts. They establish reference points for the new protocol. [Week 1 Day 4 audit and saved results](../../docs/PLAN_PROMPT_OPTIMIZATION.md#baseline-results-worth-reusing)

Carry the audit's failure cases into testing. Carrier certificates can confirm timing while leaving out the required cause. A long medical report can hold the decisive prior diagnosis. Return-trip extensions and pre-trip cancellation can override broad date checks. Receipts can establish that multiple claim lines form one capped set or that one line covers several items. An electronics category on the claim form can include devices outside the contract's definition. Credits, recoveries and deductibles must each be applied in the correct order. Use these as development diagnostics and derive general requirements from the wording. [Audit evidence and calculation risks](../../docs/PLAN_PROMPT_OPTIMIZATION.md#evidence-and-calculation-risks)

## What counts as improvement

- Publish matched claim counts for decision accuracy, exact-cent joint accuracy and the course's historical joint score with a tolerance of $1. Keep execution failures and no-decisions in the scheduled denominator.
- Track unsupported approvals and their proposed amounts, missed approvals, reasons for referrals, valid citations, material evidence recall and changes in decision or amount across repetitions. Validate that a citation exists and separately assess whether it actually supports the conclusion.
- Advance a context candidate against the predeclared Day 2 full-evidence comparator if it introduces zero new unsupported approvals in reviewed development and synthetic cases, preserves decision and exact-cent joint accuracy, and improves at least one quality measure. Compare against Day 4 to quantify the cost and benefit of restoring evidence. Report consistency and safety even if the accuracy gain is inconclusive.
- Claim reduced dependence on model capability only if the weaker model improves on the quality measures and its gap to the stronger model narrows without a corresponding deterioration of the stronger arm. Claim-level gains and uncertainty accompany the gap. If the experiment has one model or provider differences confound the comparison, report the observed improvement for that system.

## Research boundaries

All development arms process the same 25 development claims. The independent scorer applies the routine and hard tags to form the historical 20-claim wording cohort after prediction. Handler answers, reasons, tags and prior scores for individual claims stay out of preprocessing, prompts and orchestration. Use the existing audit as design evidence and avoid per-claim rule exceptions derived from handler outcomes. Keep held-out claims and answers sealed until one separately authorized final evaluation of frozen arms. [Split and labels](../../data/README.md#the-evaluation-set)

The Phase 1 allowlist controls which files the loader reads. Actual file or process isolation requires separately configured and verified operating-system access controls. Calculation order, eligible benefits and thresholds come from the applicable contract. The reusable workflow carries those rules and their provenance through the experiment.

The contribution uses the root Python and uv environment. Phase 2 provides interchangeable fake, Ollama and OpenRouter adapters, a resumable B2/B4 runner, and an independent offline scorer. The educational notebook is planned for a later phase. DeepSeek V4.1 Flash is the historical cloud reference for a future controlled replay. [UnderCover stack](../../docs/TECH_STACK.md) · [Code standards](../../docs/CODE_STANDARDS.md)
