# High-Signal Rules

Per-measure definitions for the assessment. Session order, stale-dump retry, untrusted tool output, weakest-link status, credentials, empty-versus-failed queries, and the `P` exclusion are binding in SKILL.md Critical rules. Do not restate them here. Symbols are defined in [GLOSSARY.md](GLOSSARY.md). Use-case ids are UC-A–UC-E; the report stores letter A–E. Catalog input `A` is not UC-A.

**Contents:** [Inputs](#inputs) · [Measure definitions](#measure-definitions) · [Report and log output](#report-and-log-output)

## Inputs

- Ask for `A`, `D`, `U`, `A_proc`, `EVAL`, and `W` **one at a time**, in that order, using inputs.md. Never batch them. `A_proc` only when `T_proc > 0`, and the question must cite that live published-process count in plain language. `D` may default to 15. `W` may default to 2. Choice `0` on `A`, `U`, and `A_proc`; Other for any other non-negative integer. `D` choices include `30 days`; `W` choices include `30 days`. After Monitor, if `C_up = 0`, ask for a completion percentage from 0 to 100 as its own turn. Never ask for `A_class`. Catalog `A` is not process `A_proc`. Freshness `D` is not pipeline `W`. `W` is not `P`. Questions use the plain prompts in inputs.md. Symbols stay in the log, formulas, and JSON.
- Eval coverage is user-supplied `EVAL` (0–100), always `valueLabel: "Customer-attested"`, id `eval-coverage`, `formula` `user-supplied EVAL%`. Never infer it from catalog counts.

## Measure definitions

- Do **not** include Golden-record match rate in this assessment. Quality is data-quality score only. The report Scope line is exactly `Published catalog sources with more than one published asset, plus the IDMC catalog.` Do not add `Golden-record match rate is not scored` to Scope.
- Process coverage (measures.md section 10) is `S_proc / (T_proc + A_proc)` over Published `com.infa.ccgf.models.governance.Process` with Step Type not empty — **not** Task/Policy, **not** abstract `core.Process` as `classType`. One KEYWORD `size=1` with `aggregationSpec` on `com.infa.ccgf.models.governance.StepType`. Do not fan out `get_asset_details` unless that aggregation fails. A successful query with `T = 0` is **0%**. A failed query is Unverified.
- Semantic grounding (measures.md section 11) is `R_sem / T_sem` — NL `all technical object with Glossaries associated` over **all technical object** (same concrete 12-class list as classification). Do **not** use `all technical object related to business objects`. Spot-check `glossary`, not neighbourhood. A successful query with `T = 0` is **0%** (still report `T_sem`). NL 403 after retry is Unverified, not 0%.
- Pipeline uptime (measures.md section 12) is `S_up / C_up` over Job Management completed runs in window `W` (default 2 days) when `C_up > 0`. Use the connected job-run monitor (completed-job search). Success = Monitor `state`/`UIState` **1**. Failed still counts in `C_up`. Running jobs are not in `S_up` or `C_up`. If the calls succeed and `C_up = 0`, ask what percentage of those jobs they consider complete and use that user percentage `P` as the measure (not an observed 0% ratio). If the server is absent or the calls fail after the platform OAuth sign-in, the measure is Unverified and `P` is not asked. Report `explain` as `N of M completed CDI jobs succeeded in the W-day window (F Failed, R Running).` When user-supplied: `User-supplied P% — no completed CDI jobs in the W-day window.` — never "completed jobs" without **CDI**.
- Policy coverage is `R_pol / T_pol` (objects related to policy over Published Data Element + Data Set + Classification) — **not** a 100% PDP live-path check.
- Classification is `C_cls / T_cls` over the **concrete 12-class** data-set + data-element list (Column, ViewColumn, Calculation, ResultSetColumn, FlatField, `core.DataElement`, Table, View, ResultSet, ExternalTable, FlatFile, `core.DataSet`) — **not** a blended column/inventory average, and **never** abstract `core.DataSet` / `core.DataElement` as a `classType` filter, which forces `C_cls = 0`. Same list on both calls. Before reporting `C_cls = 0`, re-run the NL query unfiltered; a higher total means the class list is incomplete, not that the tenant has no classifications.
- Unstructured `C_unstr` is Published `UnstructuredFile` only — **not** all objects on object-store `resourceType`s.
- Freshness uses `lastScannedOn` only — **not** `lastFullScanOn`.
- Glossary `T` / `G` are **Published** BusinessTerm + Metric only — **not** Draft.
- Lineage is Published `core.DataSet` + `core.DataElement`; skip neighbourhood; do not send `aggregationSpec` on NL.
- Provable/Trust = Lineage coverage + Eval coverage, weighted 50% / 50% for A–D (E: AI-proposed from the use-case description, user may override; must sum to 100).
- Semantic grounding and pipeline uptime **are** scored. Pipeline uptime maps to **Accessible**. Real-time / API / batch access is not scored.
- `get_asset_details` segment enum is US `neighborhood`; retry if UK spelling is rejected.

## Report and log output

- Each measure carries one `formula` string: the substituted ratio shown in the HTML Formula & inputs column (same one-liner as the details log). Do not put query traces or run metrics in that column. No readiness-gate section.
- Never write the headline score, factor scores, or a readiness index into JSON. The template computes the hero number and maturity name. Overall status is in report metadata, not in the hero badge.
- Do not invent `meta.tenant`. Set it only when the user names a tenant; otherwise the Tenant row is omitted.
- Failure scenarios must use this catalog's sources and counts — never copy a demo tenant's story.
- `actions` is up to 5. `scenarios` are required for any measure at **0%** or below 40%.
- In the finishing chat reply, the report path and the details-log path are always **absolute filesystem paths** (for example `<project>/artifacts/ai-ready-data-intelligence-report-<timestamp>.html`). Never `artifacts/…` alone.
- Never write `IDS-SESSION-ID`, JWTs, or other credentials into the details log or the HTML. WHY: both files are shared and committed-adjacent; a leaked session is a credential leak.
- Token usage, estimated cost, time, errors and latency come only from `scripts/observability.py` (step 7), computed from the session transcript. Never hand-write token counts or dollar cost anywhere. The observability file and the details log are the only run logs.
