# Glossary

Terms and symbols used across SKILL.md and the reference files. Use each exactly as written.

## User inputs (asked one at a time, in this order)

| Symbol | Meaning | Default |
|--------|---------|---------|
| Use case (UC-A–UC-E) | AI use case: UC-A Support / Service Agent, UC-B RAG / Knowledge Assistant, UC-C Analytics / BI Copilot, UC-D Autonomous / Action Agent, UC-E Custom. The report stores the letter A–E. **Not** catalog input `A`. | UC-A, only if the picker was shown and skipped |
| `A` | Additional catalog sources still needing a scan | none |
| `D` | Freshness SLA window, days | 15 |
| `U` | Unstructured assets known but not yet in CDGC | none |
| `A_proc` | Business processes not yet documented in CDGC (asked only when `T_proc > 0`) | none |
| `EVAL` | Percentage of the AI use case covered by evaluations, 0–100 (Customer-attested) | none |
| `W` | Pipeline uptime window for CDI jobs, days | 2 |
| `P` | Completion percentage the user gives when `C_up = 0`, 0–100 | none |

## Computed symbols

| Symbol | Meaning |
|--------|---------|
| `T_src`, `N` | Primary catalog-source count and origin count from topology |
| `SCOPE_ORIGINS` | Confirmed shortlist of origins in scope (soft cap 20, hard cap 30) |
| `T_proc`, `S_proc` | Published Process total / Processes with a Step Type |
| `T_cls`, `C_cls` | Classification denominator (concrete 12-class list) / classified count |
| `T_sem`, `R_sem` | Semantic-grounding denominator / objects with glossaries associated |
| `T_pol`, `R_pol` | Policy denominator / objects related to a policy |
| `C_unstr` | Published `UnstructuredFile` count |
| `C_up`, `S_up` | Completed CDI jobs in window `W` / successful ones (Monitor state 1) |

## Concepts

| Term | Meaning |
|------|---------|
| Measure | One of the 13 scored readiness ratios (12 CDGC / Job Management + user-supplied Eval coverage) |
| Weakest link | The lowest counted measure; it sets overall status. Scores are never averaged. |
| Customer-attested | `valueLabel` for values the user supplied (`EVAL`, `P`) rather than observed. `P` is excluded from weakest-link status. `EVAL` is counted. When either value drives the story, say customer-attested. |
| Observed | `valueLabel` for values computed from a completed query; an empty result is Observed 0%. A failed query is Unverified, not Observed 0% |
| Class-type trap | Using abstract `core.DataSet` / `core.DataElement` as a `classType` filter, which forces the count to 0 |
| Details log | `artifacts/ai-ready-data-intelligence-details-<stamp>.log` — inputs, substituted formulas, queries, timing |
| Observability file | `artifacts/ai-ready-data-intelligence-observability-<stamp>.md`, written only by `scripts/observability.py` |
| CDI | Cloud Data Integration; pipeline uptime counts CDI jobs only |
