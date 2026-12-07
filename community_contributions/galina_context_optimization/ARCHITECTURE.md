# Architecture for the claims context research project

## The design

Build a single-pass research runner around small functions with explicit inputs. Resolve the contract and plan before framing the evidence. Ask the model for judgments that depend on language and context. Validate those judgments and calculate payable amounts from supported facts. Save each outcome so a separate evaluator can score it later. The same runner should work with a stub, Ollama or OpenRouter. The notebook teaches the workflow by calling these functions and viewing their artifacts.

This follows the pilot's separation of business data, model behavior and workflow operations. The isolated experiment reads a prepared copy of the input data and records simulated outcomes in its own directory. The pilot continues to own claim state and payment authorization. Use the root Python 3.12 environment and its existing SDKs. Keep experiment settings explicit and pass them to ordinary functions. [UnderCover stack](../../docs/TECH_STACK.md) · [Pilot design](../../docs/PLAN.md) · [Code standards](../../docs/CODE_STANDARDS.md)

```mermaid
flowchart LR
    A[Approved claim input bundle] --> B[Load and validate]
    B --> C[Resolve contract and plan]
    B --> D[Organize claim evidence]
    C --> D
    C --> E[Build context]
    D --> E
    E --> F[Provider adapter]
    F --> G[Validate model output]
    G --> H[Apply business rules]
    C --> H
    H --> I[Sealed prediction ledger]
    I --> J[Independent evaluator]
    K[Evaluator-only answers] --> J
    J --> L[Aggregate results]
```

The runner schedules the steps for every claim and records failures at the step that produced them. Legacy comparison arms preserve their original prompt and output contract. The hybrid arm applies the calculator after validation. The scorer sees the sealed predictions and its own references.

## Implementation through Phase 2

The staged loader and the unchanged B2/B4 builders feed a repeatable schedule in `experiment.py`. The runner builds an in-memory request for each claim and arm, fingerprints the inputs and prompts, and calls the selected adapter. `validation.py` checks the original decision shape and records simple payout and rationale violations. `results.py` persists attempts and seals the schedule. A separate invocation of `evaluation.py` verifies that seal, loads the explicitly supplied references and publishes aggregate metrics. Policy resolution beyond input joins, evidence organization, deterministic calculation and the notebook are later phases. [Stage 3 implementation report](STAGE_3_REPORT.md)

## Proposed directory

The tree shows the full design. Phase 2 adds `providers.py`, `validation.py`, `experiment.py`, `evaluation.py`, `results.py` and their offline tests.

```text
galina_context_optimization/
  README.md
  SPEC.md
  ARCHITECTURE.md
  PLAN.md
  STAGE_2_REPORT.md
  STAGE_3_REPORT.md
  context_research.ipynb
  research/
    __init__.py
    contracts.py
    data.py
    policy.py
    evidence.py
    context.py
    providers.py
    validation.py
    business.py
    experiment.py
    evaluation.py
    results.py
  tests/
    fixtures/
    test_*.py
  runs/                       # Local generated artifacts
```

One file per responsibility lets a reviewer reason about inputs and outputs in isolation. Keep related adapters and their small shared interface in `providers.py`. Keep both exact baseline builders and the research context builders in `context.py`. The module boundaries support focused tests without requiring a plugin system, service layer or workflow framework.

| Component | Responsibility and reason |
| --- | --- |
| `contracts.py` | Defines the few shared input and result types. Explicit fields make the allowed data and comparisons inspectable. Evaluator reference types live in `evaluation.py`. |
| `data.py` | Reads named business files from an approved bundle, validates records and joins, and retains the original serialized values for notebook parity. This catches broken inputs before rules or models interpret them. |
| `policy.py` | Resolves the purchase-date version, plan, applicable amounts and add-ons. Indexes canonical clauses and resolves dependencies for an optional context arm. The same resolved facts serve the prompt and the calculator. |
| `evidence.py` | Indexes the story and document bodies with stable references. Organizes them by source and required fact while preserving conflicts and gaps. Attribution is essential when a clause requires an issuer's confirmation. |
| `context.py` | Turns the approved inputs into messages and an output schema for the selected experiment arm. Keeping prompt composition here makes two arms comparable and supports baseline snapshots. |
| `providers.py` | Adapts the common request to Ollama or OpenRouter and normalizes results and telemetry. Provider settings and failures stay local to the transport interface. |
| `validation.py` | Checks the returned shape, decision and amount invariants. It retains the original numeric prediction and identifies basic business-rule violations. References and evidence consistency belong to later phases. |
| `business.py` | Computes supported time and payout rules with precise units and records an arithmetic breakdown. It protects comparisons from arithmetic variation and exposes which inputs drive the amount. |
| `experiment.py` | Runs the declared claim and arm schedule, enforces one retry budget and records a terminal outcome for each scheduled slot. This makes failures and runtime part of the comparison. |
| `evaluation.py` | Loads reference answers in a separate process, verifies the prediction ledger, scores matched cases and writes aggregate metrics. Reference answers enter the system at this step. |
| `results.py` | Defines run artifacts, verifies the manifest and ledger, and resumes unfinished work. The sealed prediction ledger lets the scorer verify and evaluate an existing run. |
| `context_research.ipynb` | Walks through a development case, compares visible context and evidence, exercises the runner with a stub and displays metrics. Students can change a declared experimental parameter while keeping the logic in testable modules. |

## Data contracts

| Contract | Minimum fields and invariants |
| --- | --- |
| Input bundle | Phase 1 holds the checked development claims, referenced policy records, plan catalogue, canonical wording and short wording. A claim carries its ID, policy ID, requested benefit, dates, story, items and document text. Check unique IDs, required joins, item amounts and parseable dates. Retain the original JSON values and order for B2 and B4. The runner will fingerprint the bundle when it creates a manifest. |
| Resolved policy | Policy ID, contract version, purchase date, trip dates and cost, travelers, plan, purchased add-ons, clause IDs and applicable thresholds and limits. Match numeric facts against canonical wording for the version. An unknown version or plan is an input failure. An uncertain benefit can request full wording for review. |
| Evidence index | Stable source ID, source kind, original text and span offsets into a documented, unchanged text representation. Claimant statements, carrier reports and other sources stay distinct. Evidence requirements track supported, contradictory, missing or uncertain facts. A source kind or a filename alone establishes neither authenticity nor support for a required fact. |
| Model request | Phase 1 returns ordered messages and the original Pydantic response format. The later runner supplies model and provider settings. Every research arm can identify its exact context and references. |
| Provider reply | Reply body and attempt telemetry. Telemetry records resolved model and provider where available, elapsed seconds, finish status, normalized failure and HTTP status where available, and optional token usage and cost. Unavailable measurements remain null. The requested configuration is recorded in the manifest. |
| Validated judgment | Decision, proposed payout, concise rationale and, for evidence-linked arms, rule references and evidence references for the decisive facts. Include eligibility and proposed grouping or recovery facts needed by the calculator, plus missing or conflicting inputs. Validate cited spans and clauses against what the arm was shown. |
| Research outcome | Terminal status and failure reason if applicable, decision and payout cents when finalized, evidence gaps, reason and clause references, sign-off flag and any calculation breakdown. Keep the model-proposed payout visible beside the computed amount. A valid referral is a decision with an amount of zero. A failed or unsupported calculation has no finalized amount. |
| Evaluation reference | Split and claim ID with handler decision, payout, scoring tags and, when independently authored, required facts and evidence for the review rubric. This contract exists on the evaluator side. |

## Policy and evidence handling

The interfaces for ingesting records, carrying evidence references, building prompts, calling providers, saving outcomes and scoring are reusable. Phase 1 record shapes and baseline builders are UnderCover-specific. Benefit mappings, operative clauses, plan values, add-on scope and payout order belong to the contract profile. Calculation support is explicit per profile. An unfamiliar contract can still be interpreted with its supplied wording, and unsupported arithmetic produces a visible abstention. Score interpretation against independent references, exact amounts on supported cases, and abstention on unsupported cases. Count accidental rejection of supported calculations separately.

1. Join the claim to its policy and read the plan and purchased add-ons. Check the version and read its applicable limits. Keep the clause source beside every resolved fact. The canonical wording governs coverage. Report a catalogue disagreement as a configuration issue. [Policy wording and plan table](../../data/policy_wording.md#1-your-plan) · [Plan definitions](../../data/plans.json)
2. Keep the complete wording and document bodies as the reference for quality-first comparisons. Build a readable context with stable source names and an evidence checklist. A checklist asks, for example, which source confirms the carrier delay's cause. It never fills the slot from a filename or treats a claimant's account as carrier confirmation. Preserve opposing statements, ambiguous times and negative findings. Add optional dependency selection only after the full-evidence version is measurable. Include shared exclusions, filing and payment rules, relevant definitions and exceptions. Use full wording when the benefit or its dependencies are uncertain. [Audit evidence findings](../../docs/PLAN_PROMPT_OPTIMIZATION.md#evidence-and-calculation-risks)
3. Use simple, deterministic code for exact amounts and unambiguous date checks. Convert USD to integer cents at the business boundary, with an explicit input precision policy. Keep dates and times together with the event each refers to. The model still decides what a document says, what an item represents, and which expenses are eligible. The calculator requires supported item groupings, quantities and credits. For UnderCover, apply the eligible-item caps, third-party offsets, deductible and benefit cap in the prescribed order, including the trip-cost rule where applicable. Every step contributes to the calculation breakdown. A zero result requires explicit review under the pilot's positive-approval contract. [Payment rules](../../data/policy_wording.md#10-how-we-work-out-your-payment) · [Pilot decision validation](../../backend/models.py#L127)
4. Route genuine policy or evidence ambiguity to referral. A provider refusal, malformed reply, unknown calculation profile or configuration error remains a research execution outcome. The hybrid arm never substitutes the model's number when a deterministic result cannot be justified. Comparing the proposed and calculated amounts in shadow mode first exposes where the model's interpretation or the calculator needs work.

C1 is a planned presentation-only comparison against E1. Reorder or group the existing fields and source bodies without changing their values or text. Keep the system instructions, wording, output format and requested facts identical. A round-trip check of the underlying records and an exact check of the wording, sources and schema will verify the arm.

## Provider seam

Expose one operation, `complete(request)`, for one attempted completion. `Ollama` uses the requested local endpoint, model, context settings and schema in the chat request. `OpenRouter` uses the existing OpenAI-compatible client, passes the configured model and schema, and requires support for requested parameters. Pin the provider and disable routing fallback for controlled cloud comparisons where supported. Versioned model settings live in the run manifest, including the DeepSeek reference when selected. The schemas and business policy remain independent of provider. Keep model validity checks in `validation.py` so both adapters and the stub face the same rules. [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs) · [OpenRouter structured outputs](https://openrouter.ai/docs/guides/features/structured-outputs) · [OpenRouter provider routing](https://openrouter.ai/docs/guides/routing/provider-selection)

The runner retries timeouts, connection failures, rate limits and provider unavailability within one configurable attempt cap. It records each returned attempt before deciding whether to continue. Refusals, truncation, malformed output and other permanent failures end the slot. The OpenAI client has `max_retries=0`, both adapters turn off redirects, and OpenRouter requests turn off provider fallback. The fake provider replays a script without a client. Tests verify the SDK requests through mock transports. Live experimentation requires separate authorization.

## Execution and evaluation boundary

1. Phase 1 uses a five-file application allowlist in a staged input directory. It validates file locations and record shapes, rejects unexpected entries and keeps the policy rows linked to the development claims. These controls describe the loader's behavior. The Python process still inherits the permissions of its account. Actual isolation for a future blind campaign requires a separately configured restricted workspace or account, with an access test that verifies answer files and the host data tree are inaccessible from the inference process.
2. Before the first call, the runner writes the original manifest with the split, bundle hash, code and SDK fingerprint, prompt hashes, provider settings, retry policy and ordered slot descriptions. Each returned attempt is synced to the ledger. A slot ends with one terminal attempt, including terminal failures. On resume, the runner recomputes and compares the complete definition and verifies the stored rows. It rejects duplicates, invalid complete records and configuration changes, and discards an unterminated tail only after verifying the complete prefix. It skips terminal slots and resumes an unfinished slot with its remaining budget. A crash between a provider call and its synced record can repeat that attempt. Each run directory is assigned one writer by the caller.
3. Launch the evaluator separately with read access to the manifest, ledger and explicitly authorized answer file, using an offline process without provider credentials. It verifies artifact integrity and the exact claim and slot sets before the join, then publishes `metrics.json` for the notebook. Use split and claim ID as join keys. Label-derived tags select scoring cohorts after every arm has run. The scoring process writes aggregate results separately from prediction files. Tests use synthetic references to exercise the boundary.
4. For a future authorized blind campaign, an evaluator stages the held-out claim records and their linked policy rows only after freezing the manifest and comparisons. Raw held-out inputs and per-claim outputs stay in the evaluator-controlled workspace. Match the sealed ledger against the separate answer file and release aggregate scores and failure categories. Continue optimization on development or a newly defined test set.

`manifest.json` and `predictions.jsonl` are bound by `seal.json` after every scheduled slot has a terminal record. The scorer writes a separate metrics JSON file. It counts every scheduled slot in the denominator and applies the reference difficulty tags after the join. Baseline scores use the uncorrected structured prediction, while business-rule violations have a separate count. Prompts, credentials and references are excluded from prediction files. Predictions retain model-written rationales and should be handled as claim data. Future blind evaluation releases aggregate results only.
