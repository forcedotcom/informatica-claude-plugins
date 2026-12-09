# Details log

Write this file in the same step as the HTML scorecard. Same UTC stamp so the pair matches.

- HTML: `artifacts/ai-ready-data-intelligence-report-<UTC YYYYMMDD-HHMMSS>.html`
- Log: `artifacts/ai-ready-data-intelligence-details-<UTC YYYYMMDD-HHMMSS>.log`
- Copy the log’s absolute path into report JSON `meta.logPath`. The HTML Report metadata row is **Log Path**.

Plain UTF-8 text. Do not commit `artifacts/`. Do not paste the log into chat. The HTML explainability column shows only each measure’s substituted `formula` one-liner. Query traces, retries, and run metrics stay in this log.

The log is the audit trail the executive report withholds: inputs, topology, each measure’s symbols, the formula with numbers substituted, the percentage, the queries that produced the counts, and one combined run-metrics section.

## Do not record

- `IDS-SESSION-ID`, JWT, `Authorization` headers, cookies, or any other credential
- Raw MCP payloads, full asset pages, or hundreds of asset names (the session transcript keeps the complete bodies; the observability file shows failed ones — see observability.md)
- A headline /100, factor scores, or a readiness index (the HTML template computes those)
- Golden-record match rate

## Shape

Fill every section. Use `n/a` only when a value was not observed. Do not invent token counts or dollar cost — `scripts/observability.py` fills the `Token usage` line and adds `observabilityLog:` (observability.md).

```text
AI-Ready Data Intelligence — details log
skill: ai-ready-data-intelligence <metadata.version from SKILL.md>
generatedAt: <ISO 8601 UTC>
collectedAt: <ISO 8601 UTC of the evidence pull>
html: <absolute path>/artifacts/ai-ready-data-intelligence-report-<stamp>.html
session: <agent session id if known, else n/a — scripts/observability.py finds the transcript itself>
observabilityLog: <absolute path>/artifacts/ai-ready-data-intelligence-observability-<stamp>.md (added by scripts/observability.py in step 7)
useCase: <A–E> · <name>
overallStatus: <Not Ready | Partially Ready | Ready (Illustrative) | Unverified>
drivingMeasure: <measure name> at <value>
note: <one sentence: why that measure set the ceiling>

## Inputs
AI use case: <letter> · <name> (<user-supplied | default A>)
customUseCase: <normalized one-line description for E, ≤ 200 characters, never credentials | n/a for A–D>
A: <integer> (user-supplied; additional catalog sources)
D: <days> (<user-supplied | default 15 | preset 7 | preset 30 | custom>)
U: <integer> (user-supplied; unstructured assets not yet in CDGC)
A_proc: <integer | skipped because T_proc = 0>
EVAL: <0–100> (user-supplied; eval coverage %)
W: <days> (<user-supplied | default 2>)
P: <0–100 | not asked> (user-supplied completion % when C_up = 0; skip when C_up > 0 or auth failed)
weights: <from weightage.md — one line per factor: factor = child measure % + … = 100; E is the accepted tree, each factor marked (AI default | user-supplied)>

## Topology
T_src: <count of Published catalog sources discovered>
N: <in-scope sources, Published object count > 1>
omittedFromN: <sources with exactly 1 Published object>
origins:
- <source name> | origin=<id> | published=<n> | inScope=<yes|no> | lastScannedOn=<YYYY-MM-DD | not scanned | idmc modifiedOn fallback>

## Measures
### 1. Catalog coverage
symbols: N=<n> A=<n>
formula: N / (N + A) * 100 = <substituted> = <percent>
value: <percent>
valueLabel: Observed
queries:
- <tool> <KEYWORD|NL> "<query>" total_matches=<n> retries=<n> note=<one line>
emptyOrFailed: <none | why this count is 0>
limitations: <plain language, or none>

### 2. Catalog freshness-SLA
symbols: S=<n> N=<n> D=<days>
formula: S / N * 100 = <substituted> = <percent>
...same fields...

### 3. Metadata completeness
symbols: E=<n> T_meta=<n>
formula: E / T_meta * 100 = <substituted> = <percent>
...

### 4. Policy coverage
symbols: R_pol=<n> T_pol=<n> (T_de=<n> T_ds=<n> T_class=<n>)
formula: R_pol / T_pol * 100 = <substituted> = <percent>
...

### 5. Unstructured index
symbols: C_unstr=<n> U=<n>
formula: C_unstr / (C_unstr + U) * 100 = <substituted> = <percent>
...

### 6. Classification measure
symbols: C_cls=<n> T_cls=<n> (T_de=<n> T_ds=<n>)
formula: C_cls / T_cls * 100 = <substituted> = <percent>
unfilteredNl: <total_matches of the unfiltered NL check, or n/a>
classListComplete: <yes | added <classType>>
...

### 7. Data-quality score
symbols: Q=<n> T_dq=<n> ruleInstances=<n> secondaries=<n>
formula: Q / T_dq * 100 = <substituted> = <percent>
...

### 8. Glossary coverage
symbols: G=<n> T_gloss=<n>
formula: G / T_gloss * 100 = <substituted> = <percent>
pages: <n>
...

### 9. Lineage coverage
symbols: L=<n> T_lineage=<n>
formula: L / T_lineage * 100 = <substituted> = <percent>
...

### 10. Process coverage
symbols: S_proc=<n> T_proc=<n> A_proc=<n>
formula: S_proc / (T_proc + A_proc) * 100 = <substituted> = <percent>
stepType: populated=<n> empty=<n> missing=<n> source=<aggregation | details fallback>
...

### 11. Semantic grounding
symbols: R_sem=<n> T_sem=<n> reusedT_cls=<yes|no>
formula: R_sem / T_sem * 100 = <substituted> = <percent>
nl: all technical object with Glossaries associated
...

### 12. Pipeline uptime
symbols: S_up=<n> C_up=<n> W=<days> P=<n | n/a> failed=<n> running=<n>
formula: S_up / C_up * 100 = <substituted> = <percent>
 or, when C_up = 0 and P was accepted: pipeline_uptime = P = <percent> (user-supplied)
window: <ISO start> .. <ISO end> UTC
...

### 13. Eval coverage
symbols: EVAL=<0–100>
formula: eval_coverage = EVAL = <percent> (user-supplied)
value: <percent>
valueLabel: Customer-attested
queries: none (user input)
emptyOrFailed: none
limitations: user-attested; not verified from CDGC

## Timing (one accepted use-case letter)
startedAt: <ISO 8601 UTC when this skill began this run>
endedAt: <ISO 8601 UTC when the HTML and this log were written>
useCase: <A–E> · <name>
Total time (active): <Xm Ys> = <seconds.mmm>s
Total time (calendar): <Xm Ys> = <seconds.mmm>s
Idle (user wait, excluded from active): <Xm Ys> = <seconds.mmm>s
Check: sum(steps.active) = Total time (active) ± 0.1s

0. Use case picker
 startedAt / endedAt: <ISO> / <ISO>
 active: <s> idle (wait for letter): <s>
 0a. Weightage (A–D apply column | E description + AI-proposed tree accept/modify): active <s> idle <s>
 0b. Optional source scoping: active <s> idle <s> | skipped
1. Topology
 startedAt / endedAt: <ISO> / <ISO>
 active: <s>
 1a. Enumerate sources: <s>
 1b. Published counts (batched): <s>
 1c. lastScannedOn: <s>
2. CDGC measures 1–11
 startedAt / endedAt: <ISO> / <ISO>
 active: <s> sum(2.1–2.11) = <s>
 2.1 Catalog coverage: <s> queries=<n>
 2.2 Catalog freshness-SLA: <s> queries=<n>
 2.3 Metadata completeness: <s> queries=<n>
 2.4 Policy coverage: <s> queries=<n>
 2.5 Unstructured index: <s> queries=<n>
 2.6 Classification measure: <s> queries=<n>
 2.7 Data-quality score: <s> queries=<n>
 2.8 Glossary coverage: <s> queries=<n>
 2.9 Lineage coverage: <s> queries=<n>
 2.10 Process coverage: <s> queries=<n>
 2.11 Semantic grounding: <s> queries=<n>
3. User inputs A, D, U, A_proc, EVAL, W, P
 startedAt / endedAt: <ISO> / <ISO>
 active: <s> idle: <s>
 3a. A: active <s> idle <s>
 3b. D: active <s> idle <s>
 3c. U: active <s> idle <s>
 3d. A_proc: active <s> idle <s> | skipped
 3e. EVAL: active <s> idle <s>
 3f. W: active <s> idle <s>
 3g. P: active <s> idle <s> | not asked
4. Pipeline uptime
 startedAt / endedAt: <ISO> / <ISO>
 active: <s>
 4a. OAuth sign-in: <s>
 4b. search_completed_jobs: <s> pages=<n>
5. Status, formulas, weightage apply
 active: <s>
6. Render HTML + write this log
 active: <s>
7. Observability file
 recorded by scripts/observability.py after this log is written; do not time it here

Copy Total time (active) into report JSON `meta.totalTime` as a human string (e.g. `12m 34s`). That is the one-letter run time shown as **Total Time** in HTML metadata.

## Run metrics
One section for the whole assessment. Do not emit thirteen separate run-metrics tables.
API latency (avg / p95 / total wait): <ms>
Backoff sleep (separate from API time): <ms or 0>
Tools used (distinct / invocations): <n> / <n> — <tool names>
TTFT: <s> (skill start to first successful tool response)
TTLT active: <s> (must equal Timing Total time (active); excludes idle wait for the use-case letter and for A, D, U, A_proc, EVAL, W, P)
TTLT calendar: <s> (must equal Timing Total time (calendar))
Token usage (in / out / cache read / cache write / total): n/a (scripts/observability.py replaces this line in step 7 — never fill it by hand)
Error rate: <errors>/<calls> = <percent> — <403 / 502 / 503 / auth / timeout counts>
Result volume: N=<n> T_src=<n> T_meta=<n> T_cls=<n> T_gloss=<n> T_lineage=<n> T_proc=<n> C_up=<n> P=<n | n/a> EVAL=<n>

## Zero-result measures
- <measure>: <why the query returned no result, or none>
```

## Fill rules

- Order measures 1–13 exactly as measures.md.
- Leave `Token usage` as `n/a`. Step 7 replaces that line from the session transcript. `in` is uncached input tokens, `cache read` is `cache_read_input_tokens`, `cache write` is `cache_creation_input_tokens`, and `total` also includes output and estimated compaction tokens. Do not fill cache read or cache write by hand.
- `formula` lines use the ratios in formulas.md with this run’s numbers already substituted. Round the same way as the report (2 decimal places, or 4 when below 0.10%). When a CDGC denominator is 0, write the formula line as `denominator 0 → 0%` and do not divide. When pipeline `C_up = 0` and `P` was accepted, write `pipeline_uptime = P = <percent> (user-supplied)` — not `denominator 0 → 0%`. Eval coverage is always `eval_coverage = EVAL = <percent> (user-supplied)`.
- `queries` is one line per MCP call that affected a count, including retries. Name the tool, KEYWORD or NL, the query string, `total_matches` when the tool returns it, and retry count. Summarize filters (`Published`, class list, origin batch) in `note` — do not paste `filterSpec` JSON.
- Group paging (`search_completed_jobs` offsets, glossary pages) as one line: `pages=<n> last total_matches=<n>`.
- `emptyOrFailed` is `none` when the call returned a real count, including a real zero. When the retry ladder ended in 401, 403, 502, 503, a timeout, or a missing MCP server, say that here and set the measure `value` to null with `valueLabel: Unverified`. Do not record that failure as 0%.
- Start a wall clock when this skill begins. Time every step and substep above. Active = work (tool calls, compute, write). Idle = waiting for the user. `sum(step.active)` must equal Total time (active). Do not invent times. One accepted use-case letter only.
- Copy that active total into `meta.totalTime` on the HTML (`12m 34s`). Do not put the step table in the HTML.
- Run metrics cover the assessment from topology through pipeline uptime. Idle time waiting for the user is only in `TTLT calendar` and Timing idle.
- If Job Management is absent or never authenticated, measure 12 is Unverified (`value` null) and `emptyOrFailed` says auth failed after retry. Do not record a `P` in that case.
- If Monitor authenticated and `C_up = 0`, `emptyOrFailed` is none (empty window is a real count). Record `P` and `valueLabel: Customer-attested`.
