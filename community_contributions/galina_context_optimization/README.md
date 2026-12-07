# UnderCover — Engineering Intelligence Beyond the Model

This claims research project asks how far reliable facts, complete evidence and deterministic calculations can improve a limited model's decisions.

- [SPEC.md](SPEC.md) defines the claims task, research question and success measures.
- [ARCHITECTURE.md](ARCHITECTURE.md) shows the proposed modules, interfaces and data flow.
- [PLAN.md](PLAN.md) gives the build sequence, controlled comparisons and acceptance checks.

The design follows the [UnderCover specification](../../docs/SPEC.md) and [development process](../../docs/PROCESS.md). It builds on the [Week 1 Day 4 audit](../../docs/PLAN_PROMPT_OPTIMIZATION.md), which remains the source for saved results and case findings.

## Status

Stage 5A completed the controlled E1 evidence restoration run on the installed local Ollama model. The Stage 4 B2/B4 runs remain sealed and serve as the comparators. C1 awaits engineering review. [Stage 2 baseline report](STAGE_2_REPORT.md) · [Stage 3 infrastructure report](STAGE_3_REPORT.md) · [Stage 4 baselines](STAGE_4_REPORT.md) · [Stage 5A results and reproduction](STAGE_5A_REPORT.md)

## Reproduce the baseline requests offline

From the repository root in PowerShell, copy the five approved business files into a dedicated directory. The loader expects exactly these entries.

```powershell
$stage = Join-Path ([System.IO.Path]::GetTempPath()) ('undercover-dev-' + [guid]::NewGuid())
New-Item -ItemType Directory -Path $stage
Copy-Item -LiteralPath 'data/claims.json','data/policies.json','data/plans.json','data/policy_wording.md','data/policy_wording_short.md' -Destination $stage
@'
from pathlib import Path
from sys import argv

from community_contributions.galina_context_optimization.research.context import build_b2, build_b4
from community_contributions.galina_context_optimization.research.data import load_development

inputs = load_development(Path(argv[1]))
for builder in (build_b2, build_b4):
    request = builder(inputs, "CLM-1001")
    print(builder.__name__, request.messages)
'@ | uv run --offline --no-sync python - $stage
```

The loader checks file names, paths, shapes, keys, dates and amounts. It preserves the decoded JSON field order, number types and document bodies. B2 puts the entire wording in the system message and serializes the whole policy and claim with two-space indentation. B4 selects sections by claim type, projects policy and claim fields, and supplies document names and types. It uses Python's default unindented JSON serialization. Both return the notebook's `ClaimDecision` response format. The allowlist applies within this loader. File provenance and process isolation depend on how the directory was staged and which permissions the process actually has.

## Verification

The [reference fixture](tests/fixtures/notebook_baselines.json) was captured by executing only Ed's reviewed prompt-building and schema-definition cells with approved local inputs. It records source cell hashes, full messages for `CLM-1001` and a synthetic case, prompt digests for every development claim, and both Pydantic and OpenAI strict schema snapshots. Tests compare against these independent captures and confirm the staged loader works with no evaluation directory.

The Stage 3 contribution suite passed 95 tests, including all 39 Phase 1 tests, with 96.21% line coverage. Ruff and pyright passed. The root check stopped at three existing Ruff formatting failures in `community_contributions/msr_sajid/`. The [Stage 3 report](STAGE_3_REPORT.md) shows the interrupted run, resumed slots and independently reproduced score.
