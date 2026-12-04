# Measure query logic

Run these after topology.md. Every measure's grain and call budget is in this file. Empty versus failed queries: follow SKILL.md Critical rules. User inputs `A`, `D`, `U`, `A_proc`, `EVAL`, and `W` are asked **one question per turn** after CDGC query-derived numbers are known — see inputs.md. Skip `A_proc` when `T_proc = 0`. After Monitor, if `C_up = 0`, ask `P`. **Do not ask for `A_class`.** Do not reuse catalog `A` as `A_proc`. Do not reuse freshness `D` as pipeline `W`. Do not reuse `W` as `P`. Pipeline uptime runs **after** `W` is known, via Job Management. Eval coverage (measure 13) is the user-supplied `EVAL` — no query.

## Scope every measure to `SCOPE_ORIGINS` and apply `EXCLUSIONS`

When optional scoping runs, use confirmed `SCOPE_ORIGINS` (≤ M=30) for every origin filter. Apply `EXCLUSIONS` only inside those sources. For NL queries, append exclusion phrasing consistently to numerator and denominator; for KEYWORD denominators, filter matching identities client-side and document the limitation. When scoping is skipped, preserve existing whole-estate behavior.

`get_asset_details` segment enum is US `neighborhood`. If the schema rejects UK `neighbourhood`, retry `neighborhood`; the payload may still return `neighbourhood`. `size` cannot exceed **100**.

**The class-type trap.** `filterSpec.classType` matches an asset's literal `classType` field, **not** its type hierarchy. `core.DataSet` and `core.DataElement` are abstract types that appear only inside an asset's `types[]` array; a real classified Oracle column has `classType: "…relational.Column"` with `core.DataElement` in `types[]`. Filtering on the abstract values therefore returns a denominator built only from reference-catalog assets and a numerator of **0**. `filterSpec.types` does not rescue this — the server ignores it and returns the entire Published catalog. Any measure that needs data-set / data-element grain must enumerate concrete class types (see measure 6). When a measure's numerator is 0 but its denominator is large, suspect this trap before reporting 0%.

**Transient vs disabled.** NL 403 = NL disabled — but it is intermittent, so retry once before concluding; it is not an empty catalog. NL 502 (`upstream service is unreachable`) and 503 (`no healthy upstream`) are transient outages — retry with backoff of roughly 8 s, 15 s, 30 s. A 503 can take NL *and* KEYWORD down together; a 502 has been NL-only. One cheap KEYWORD `size=1` call tells which. Never read 403/502/503 as a real 0. After the retry ladder is exhausted, that measure is **Unverified**, not 0%.

## 1. Catalog coverage

Catalog coverage, scoped to the confirmed shortlist when scoping runs. Coverage is use-case-scoped relevant-source coverage: `N` = confirmed scanned sources, `A` = relevant unscanned plus external sources folded into A. When scoping is skipped, preserve whole-estate semantics. Coverage = `N / (N + A) * 100`. List the `N` sources sorted by Published object count descending. Sources with exactly 1 Published object are omitted from `N` but still counted in `T_src`. If `N + A = 0`, coverage is **0%**.

## 2. Catalog Freshness-SLA compliance

Catalog freshness-SLA. Same `N` as coverage.

Scan timestamp — use **Last Scanned On** only:

1. `core.lastScannedOn` (date `YYYY-MM-DD`; treat as 00:00:00 UTC) from `get_asset_details` `segments=["summary","selfAttributes"]` on the primary Resource.
2. Else, for Informatica Data Management Cloud only (no Resource): most recent `modifiedOn` among Published `idmc~catalog` assets (`sortSpec` `core.modifiedon` desc, `size=1`).
3. Else: not scanned — do **not** count in `S`.

Do **not** use `core.lastFullScanOn`. Do not use Resource `modifiedOn` when `lastScannedOn` exists. `get_asset_details` is one identity per call — cannot batch.

A source is within SLA when last scan ≥ (now UTC − `D` days), boundary inclusive. `freshness_sla = S / N * 100`. If `N = 0`, freshness is **0%**.

`D` default is **15**. Offer 7, 15, 30, or custom. If the user replies with nothing / “default” / “ok” for `D` only, set `D = 15`.

## 3. Metadata completeness

Metadata completeness.

- `T_meta` = Published assets on catalog-source origins. One KEYWORD `query=*`, `filterSpec.origin=[all primary origin IDs including idmc~catalog]`, `assetLifecycle=["Published"]`, `size=1`. `T_meta` = `summary.total_matches`. If `originAgg` omits origins, one follow-up KEYWORD with leftover origin IDs only. Do not fan out one call per origin.
- `E` = unique technical identities with at least one of: **business name**, **business description**, **glossary association**, **data classification**, **certification**, **rating**. Do not count inherited Governance Administrator stakeholders. Do not count CDGC-origin glossary/business assets in `E` or `T_meta`.

Keep **separate** NL queries (same origin list, Published, `size=1`): `assets with business name`; `assets with business description`; `show columns related to business term`; `Assets with classifications`. Do **not** OR those strings into one prompt (HTTP 502). Per-origin classified NL undercounts — always batch origins. If classified `total_matches` is at most a few hundred, page `size=100` and add classified-only identities.

Certified: KEYWORD `certified=true`, same origin list. Rated: KEYWORD `averageRating={operator:gt,value:0}`, same origin list. Union identities. Practical union: start from business-name `total_matches`, add classified-only, certified-only, rated-only. Description and glossary are usually inside business name.

If batched NL returns 0 for **both** business name and classifications, `E = 0` and metadata completeness is **0%** (still report `T_meta`). If NL 403 persists after one retry, metadata completeness is Unverified (still report `T_meta` when that query completed). Do not substitute KEYWORD `*` for those NL queries.

## 4. Policy coverage

Policy coverage. This is **not** a PDP live-path check and is **not** always 100%.

Two `search_assets` calls:

1. KEYWORD `query=*`, `size=1`, Published, `classType=["core.DataElement","core.DataSet","core.DataElementClassification","core.DataEntityClassification","core.DocumentClassification"]`, classType aggregation. `T_pol` = `total_matches` (`T_de` + `T_ds` + `T_class`).
2. NL `query=all objects related to policy`, `size=1`, Published, **no** `classType` filter. `R_pol` = `total_matches`.

Do not put the five `T` classes on the `R` query (related hits may be governance `DataElement` / `DataSet`, not `core.*`). Do not use MCC `MetadataAccessControlPolicy` or governance `Policy` as `T`. Policy objects **do** count in `R` when NL returns them.

If NL returns 0, `R_pol = 0` and policy coverage is **0%** (still report `T_pol`). If NL 403 persists after one retry, policy coverage is Unverified (still report `T_pol` when that query completed). Sample a non-Policy hit with `get_asset_details` neighbourhood for a policy association when `R_pol` is small enough.

## 5. Unstructured index

Unstructured index.

`C_unstr` = Published objects whose `classType` is exactly `com.infa.odin.models.unstructuredv2.file.UnstructuredFile`. One KEYWORD `query=*`, `size=1`, Published, that `classType`. Do **not** count by `resourceType` (Amazon S3, SharePoint, …) — that over-counts flat-file metadata. Do not add FlatFile, Folder, Bucket, `core.DataSet`, or `core.Document`.

If `C_unstr = 0`, confirm with **one** extra KEYWORD listing naming variants (`unstructuredv2.file`, `unstructured.file`, `unstructuredv2.UnstructuredFile`, `file.unstructured`, `core.UnstructuredFile`) plus classType aggregation. Catalog-wide classType aggregation absence is **not** evidence of zero.

`U` is user input. `unstructured_index = C_unstr / (C_unstr + U) * 100`. If `C_unstr + U = 0`, report **0%**. If `C_unstr = 0` and `U > 0`, report **0%**.

## 6. Classification measure

Classification measure. **Not** a blended column/inventory average. **Not** using `A_class`.

`core.DataSet` and `core.DataElement` are **abstract** types that live in an asset's `types[]` array, and `filterSpec.classType` matches only the literal `classType` field. Filtering on them therefore excludes every classified asset and forces `C_cls = 0` against an inflated-looking `T_cls` — see the class-type trap note at the top of this file. Use the concrete 12-class list below for **both** calls; identical lists on numerator and denominator is what makes the ratio meaningful.

```
com.infa.odin.models.relational.Column
com.infa.odin.models.relational.ViewColumn
com.infa.odin.models.relational.Calculation
com.infa.odin.models.relational.ResultSetColumn
com.infa.odin.models.file.flat.FlatField
core.DataElement
com.infa.odin.models.relational.Table
com.infa.odin.models.relational.View
com.infa.odin.models.relational.ResultSet
com.infa.odin.models.relational.ExternalTable
com.infa.odin.models.file.flat.FlatFile
core.DataSet
```

The first six are data elements (`types[]` contains `core.DataElement`), the last six data sets (`types[]` contains `core.DataSet`). Exclude `PrimaryKey`, `ForeignKey`, `Tag`, `Schema`, `Parameter`, `Statement`, `ProcedureDefinition`, `Folder`, `Bucket`, `core.Resource` — neither grain.

Two `search_assets` calls:

1. KEYWORD `query=*`, `size=1`, Published, `classType=` the 12-class list, classType aggregation. `T_cls` = `total_matches`. Sum the element classes for `T_de` and the set classes for `T_ds`.
2. NL `query=data sets and data elements related to classification`, `size=1`, Published, `classType=` the **same** 12-class list, **no** `aggregationSpec` (NL never returns aggregations). `C_cls` = `total_matches`.

The aggregation caps at ~10 buckets, so with 12 classes the buckets will **not** sum to `total_matches`. That is the cap, not leakage — attribute the remainder to the small classes that fell outside the top 10 (typically `ResultSet` and `ExternalTable`).

`filterSpec.types` is **ignored** by the server — it returns the whole Published catalog. Never use it to select by grain.

**Before accepting `C_cls = 0`**, re-run the same NL query with **no** `classType` filter. If that total is higher than `C_cls`, the class list is missing a concrete class present on this tenant (a new scanner type, e.g. `unstructuredv2.file.*`) — identify it by paging `size=100` and grouping on `classType`, add it to both calls, and recompute. Only report **0%** when the unfiltered total is also 0. Add a new class only after confirming `core.DataElement` or `core.DataSet` appears in a hit's `types[]`.

Do not query MCC classification catalogs, "classifications related to any objects", or additional-classifications-to-add. A classification's `neighbourhood` returns only glossary associations — it never lists the assets it classifies, so `C_cls` cannot be built by enumerating classifications.

Sample `get_asset_details` `segments=["summary","dataClassification"]` on a handful of hits. Unlike lineage, this check **works**: a classified asset returns entries with `core.name` and `core.curationStatus` (e.g. `ACCEPTED`). If several samples come back with an empty `dataClassification`, treat `C_cls` as untrustworthy and say so in limitations.

If NL returns 0 with the full class list and the unfiltered check also returns 0, `C_cls = 0` and classification measure is **0%** (still report `T_cls`). If NL 403 persists after retry, or 502/503 persists after the backoff ladder, classification is Unverified (still report `T_cls` when that query completed). Do not substitute KEYWORD `*`.

## 7. Data-quality score

Data-quality score. Grain: unique **technical objects** (columns), not RuleInstance records.

- `T_dq` = unique primary parents (segment above the RI identity in `location` / `path`) plus secondary `toIdentity` where `associationKind` is `com.infa.ccgf.models.governance.secondaryObject`. (This denominator is `T_dq`, not the freshness window `D`.)
- `Q` = unique identities in `T_dq` with at least one Completeness, Validity, or Accuracy rule.

**Call reduction:** do **not** `get_asset_details` every RuleInstance. Parse primaries from search hits. Infer dimension from search `name` + `description` first. Details (`selfAttributes`) only if still unlabeled. Neighbourhood: probe up to **30** RIs; if zero secondaries, skip the rest and report secondaries = 0; if any secondary, fetch neighbourhood for remaining RIs.

Dimension inference: Completeness = null/not-null/missing/empty; Validity = format/domain/allowed-values; Accuracy = correct vs reference (including ISO country-name mapping). Unlabeled rules stay in `T_dq` but do not lift `Q` unless another attached rule qualifies. Do not treat Consistency as Completeness/Validity/Accuracy.

If a completed query returns zero RuleInstances, `T_dq = 0`, `Q = 0`, and the score is **0%**. If the RuleInstance query fails after retry, the score is Unverified.

Do **not** run Golden-record match rate. It is not in this assessment.

## 8. Glossary coverage

Glossary coverage.

**Published only** — do not include Draft. One KEYWORD paged query: `query=*`, `size=100`, `classType=["com.infa.ccgf.models.governance.BusinessTerm","com.infa.ccgf.models.governance.Metric"]`, `assetLifecycle=["Published"]`, `sortSpec` `core.name` asc. First page `total_matches` is `T_gloss`. Paginate `from=100, 200, …` until unique identities equal `T`. After the first page, remaining pages in parallel.

`G` from the **same hits**: HTML-stripped description non-empty, or `certified === true`, or non-empty `stakeholders`. Do not issue NL description/stakeholder queries, certified-only filters, or per-term `get_asset_details`. Do not count inherited Governance Administrator lists on technical assets.

If `T_gloss = 0`, glossary coverage is **0%**.

## 9. Lineage coverage

Lineage coverage. Use the two-call association query in this section.

- `T_lineage` = Published `core.DataSet` + `core.DataElement`. One KEYWORD `query=*`, `size=1`, both classTypes, classType aggregation. Do not add Table, View, Column, Calculation, Statement, Parameter, or AIModel.
- `L` = two NL calls, one class each. Both use this query exactly: `all objects with association in (core.DataSetDataFlow, core.DataSetLineage, core.DataElementLineage, core.DirectionalDataFlow, core.DataSetDataProcess, core.DataElementCalculation)`. Call 1: `classType=["core.DataSet"]` → `L_ds`. Call 2: `classType=["core.DataElement"]` → `L_de`. `size=1`, Published, **no** `aggregationSpec`. `L` = `L_ds` + `L_de`. Do not send both classes in one NL call (that call fails). Do not use `show assets that participate in lineage`.

Do **not** neighbourhood-check `L` (neighbourhood does not expose lineage). Do **not** use an unfiltered NL lineage search (~30,000 cap). Do not use KEYWORD `"lineage"` as `L`.

**502** = transient; retry with the same backoff as **Transient vs disabled** above: roughly 8 s, 15 s, 30 s. Do not treat 502 as empty. After those retries are exhausted, lineage is **Unverified** (still report `T_lineage` when that query completed). **403** = NL disabled; retry once, then lineage is **Unverified** (still report `T_lineage`). If both class calls complete and return 0, `L = 0` and lineage is **0%**.

## 10. Process coverage

Process coverage. Grain: Published Process objects, not Task, Policy, or other governance classes. **Not** using catalog `A`. **Not** using NL.

Use `T_proc`, `S_proc`, and `A_proc` here — freshness already uses `S`, catalog coverage already uses `A`, and data-quality uses `T_dq`.

- `T_proc` = Published objects whose **literal** `classType` is `com.infa.ccgf.models.governance.Process`. Do **not** use abstract `core.Process` as a `classType` filter unless a `size=1` probe shows that is the actual `classType`.
- `S_proc` = those with **Step Type** present and not empty (`com.infa.ccgf.models.governance.StepType` after trim). Treat missing, `null`, `""`, whitespace-only, `&nbsp;`, and `[]` as empty. Observed non-empty values: `Common`, `Starting`, `Ending`.
- `A_proc` = number of business processes not yet documented in CDGC (user input). No default. Ask only when `T_proc > 0`.

Search summary does **not** include Step Type. Do not treat a missing Step Type on the search hit as empty.

**Call budget — default one KEYWORD `search_assets`:**

- `mode=KEYWORD`, `query=*`, `size=1`
- `filterSpec.assetLifecycle=["Published"]`
- `filterSpec.classType=["com.infa.ccgf.models.governance.Process"]`
- `aggregationSpec=[{ "name": "by_stepType", "attributeNames": ["com.infa.ccgf.models.governance.StepType"] }]`

Do **not**: page every Process when buckets are usable; `get_asset_details` per process when buckets sum to `T_proc` (or give a clear populated vs empty vs missing split); extra `size=1` T counts; NL for Step Type; `sortSpec` on the count query; guessed aggregation names `Step Type`, `stepType`, or `core.stepType` (those return HTTP 500); more than one `aggregationSpec` item.

Read:

- `T_proc` = `summary.total_matches`
- populated = sum of `by_stepType` bucket `count` whose `key` is non-empty after trim
- empty = sum of buckets whose `key` is empty / whitespace / `&nbsp;`
- missing = `T_proc` − sum of **all** `by_stepType` bucket counts (0 if buckets cover `T_proc`)
- `S_proc` = populated

If bucket counts sum to less than `T_proc` and there is no empty-key bucket, treat the remainder as **missing** (not as `S_proc`). Step Type has a small enum; buckets should be complete.

Auth failure is not `T_proc = 0`. Re-run the platform OAuth sign-in for that server. Do not ask for a pasted JWT. If auth still fails, process coverage is Unverified. NL 403 is irrelevant; this measure does not need NL.

If a completed query returns no Published Process (`T_proc = 0`), process coverage is **0%**. Do not ask for `A_proc`. If the Process query fails, process coverage is Unverified.

If `by_stepType` is present and the split is well-defined, **do not** fan out details. Spot-check at most **two** `get_asset_details` (`segments=["summary","selfAttributes"]`) only when buckets are empty, capped, or contradict `T_proc`. Raise `size` to `2` on the same query if two identities are needed — still one search.

If the Step Type aggregation is missing, 500s, or unusable: retry **once** with the same filters, `size=1`, **no** `aggregationSpec` (still get `T_proc`). Then page identities `size=100` until unique identities equal `T_proc`, remaining pages in parallel, unique on `identity`. Then `get_asset_details` in groups of **at most 10**. On `selfAttributes`, read `com.infa.ccgf.models.governance.StepType` (also accept a key ending in `StepType` or matching `/step\s*type/i`). `S_proc` = unique identities whose resolved Step Type is not empty.

If the Step Type aggregation fails and samples also fail to expose Step Type, process coverage is Unverified (still report `T_proc` when that query completed). Do not list every process name when `T_proc` is large.

If the user lists process names instead of a count, `A_proc` = number of unique names **not** already in the published Process set. Names already in `T_proc` are not additional.

`process_coverage = S_proc / (T_proc + A_proc) * 100`. If `T_proc + A_proc = 0`, report **0%**. If `T_proc = 0` and `A_proc` was skipped, treat `A_proc = 0`. Do not paste per-measure run-metrics into the assessment chat or HTML; one combined run-metrics section goes in the details log.

## 11. Semantic grounding

Semantic grounding. Grain: Published technical Dataset + Data Element identities, not glossary BusinessTerm / Domain / Policy / Process / Classification assets themselves. **Not** the old NL `all technical object related to business objects`.

Use `T_sem` and `R_sem` here — catalog coverage already uses other `T` names; policy uses `R_pol`.

- `T_sem` = unique Published identities whose literal `classType` is in the **same 12-class list as classification** (measure 6). Reuse `T_cls` when that KEYWORD already ran — do **not** issue a second `query=*` count.
- `R_sem` = unique Published identities from `T_sem` that NL returns as having glossaries associated.

If `T_cls` was not counted yet, one KEYWORD:

- `mode=KEYWORD`, `query=*`, `size=1`
- `filterSpec.assetLifecycle=["Published"]`
- `filterSpec.classType=` the 12-class list
- `aggregationSpec=[{ "name": "by_classType", "attributeNames": ["core.classType"] }]`

`T_sem` = `summary.total_matches`. Split data-element vs data-set from aggregation. Bucket cap at ~10 is the cap, not leakage.

Then one NL (no `aggregationSpec`):

- `mode=NL`
- `query=all technical object with Glossaries associated`
- `size=1`
- `filterSpec.assetLifecycle=["Published"]`
- `filterSpec.classType=` the **same** 12-class list

`R_sem` = `summary.total_matches`.

Do **not**: page every technical object for the coverage; KEYWORD `"glossary"` as a substitute; OR several NL strings into one prompt; `get_asset_details` per object; put governance class types on the `R` query.

Auth failure is not `T_sem = 0`; it makes semantic grounding Unverified. If a completed query returns no technical objects (`T_sem = 0`), semantic grounding is **0%**.

**Before accepting `R_sem = 0`:**

1. Retry the **same** NL once if 403 or 502/503 (403 = NL disabled, intermittent; 502/503 ≈ 8 s, 15 s, 30 s).
2. If still 0 with the 12-class filter, re-run the **same** NL with **no** `classType` filter. Keep only hits whose `classType` is in the 12-class list (page `size=100` if the unfiltered total is large). That filtered unique count is `R_sem`.
3. If still 0, one more NL (do not OR): `data sets and data elements with Glossaries associated`, same Published + 12-class filter. If that is also 0, `R_sem = 0` is real.

If NL 403 persists after retry, semantic grounding is Unverified (still report `T_sem` when that query completed). Do not substitute KEYWORD `*`.

Spot-check at most **two** `get_asset_details` `segments=["summary","glossary"]`. If samples have an empty glossary list, say so in `limitations`; do not zero `R_sem` from two samples alone.

`semantic_grounding = R_sem / T_sem * 100`. If `T_sem = 0`, report **0%**.

## 12. Pipeline uptime

Pipeline uptime. Grain: Informatica Job Management job **runs**, not CDGC catalog objects. Use the connected job-run monitor (completed-job search). **Not** using freshness `D`. Factor in the report: **Accessible**.

Use `S_up`, `C_up`, `W`, and `P` here — freshness already uses `S`, process uses `S_proc`.

- `W` = SLA window in days. **Default SLA is 2 days.** Ask it alone, after `A`, `D`, `U`, `A_proc`, and `EVAL`, using inputs.md. If omitted, not a number, or not positive, `W = 2`. Window is `[now − W days, now]` UTC. Do **not** query Monitor until `W` is set.
- `C_up` = unique job runs that **finished** in the window (have an end time). Success and Failed both count as completed. Running / queued jobs are not in `C_up`.
- `S_up` = unique runs from `C_up` whose Monitor `state` / `UIState` is **1** (Success). Failed (`state` **3**) is not Success. Taskflow runs with status `Success` count in `S_up`.

Unique on `(objectId, runId)` for mapping/task jobs, and on taskflow `runId` for taskflows. Count the top-level `activityLogEntry` only — do not double-count nested `entries`.

`search_completed_jobs` has **no date filter**. Page all completed rows, then keep runs whose `startTimeUtc` (fallback `startTime`) is in the window.

**Call budget after `W` is known:**

1. `list_running_jobs` (`details=true`) — Running count only; not in `S_up` or `C_up`. Keep jobs whose start is in `[start, end]`.
2. `search_completed_jobs` paged (`rowLimit=200`, `offset=0, 200, …`) until a page is empty. Keep top-level entries whose start is in the window and that have `endTimeUtc` or `endTime`. `C_up` += those runs; `S_up` += those with `state` or `UIState` = 1.
3. `get_taskflow_status` with `startTime` / `endTime` for the window, `rowLimit=50`, page `offset` if needed. `subtaskDetails=Yes` only if needed to read start/end/status; do not count subtasks as extra jobs. If the body is `{ "status": "No status available" }`, taskflow `S_up`/`C_up` += 0. Otherwise add each finished-in-window run to `C_up`, and each of those with status Success to `S_up`.

Do **not** call `get_job_status` per run when the completed log already has `state`. Do not invent token or dollar cost.

If Monitor calls succeed and return 0 completed CDI jobs in the window and no finished taskflow runs: `C_up = 0`. That includes an empty completed listing and completed runs that all sit outside `[start, end]`. **Stop**, ask what percentage of those jobs they consider complete (the prompt in inputs.md), and use user percentage `P` as the measure. Do not divide. Do not report 0% as an observed ratio. Keep `S_up = 0` and `C_up = 0`. Label the score user-supplied (`Customer-attested` in JSON).

If the job-run monitor is not connected, or auth fails after the platform OAuth sign-in, that is **not** `C_up = 0`. Do not ask for a pasted JWT. After retry, pipeline uptime is **Unverified** (`value: null`; put the failure in `limitations`; do not ask for `P`).

When `C_up > 0`: `pipeline_uptime = S_up / C_up * 100`. When `C_up = 0` and `P` was accepted: `pipeline_uptime = P`. Report Success vs Failed vs Running in `explain` / `limitations`, not as extra measures. In the report, `explain` must say **completed CDI jobs**, e.g. `7 of 9 completed CDI jobs succeeded in the 2-day window (2 Failed, 0 Running).` When user-supplied: `User-supplied P% — no completed CDI jobs in the W-day window.` Do not write "completed jobs" without CDI.

## 13. Eval coverage

User-supplied. Grain: share of the accepted AI use case covered by evaluations (eval test sets, golden answers, automated eval runs). Factor in the report: **Provable/Trust**, alongside lineage coverage (default weight 50% / 50% — see weightage.md). **No** CDGC or Job Management query.

- `EVAL` = percentage 0–100 from the Eval coverage question in inputs.md. Asked for every use-case letter (A–E), after `A_proc` and before `W`. No default.
- `eval_coverage = EVAL`. `EVAL = 0` is **0%** and counts toward overall status like any other 0% measure.

Do not infer `EVAL` from lineage, data-quality RuleInstances, or any catalog count. Do not reuse `P` as `EVAL`.
