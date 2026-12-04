# Report JSON payload

Copy `assets/report-template.html` verbatim. Substitute only the JSON inside `<script id="report-data" type="application/json">`. Do not alter the surrounding CSS or JS. Escape every `<` in that JSON as `\u003c` (and `>` as `\u003e` when it sits next to a tag-like sequence) so a value cannot close the script element. `JSON.parse` accepts those escapes. Do not paste raw `<` into the script body. The template is the executive scorecard and follows the section order of `ai-readiness-initial.html`: hero, headline card, KPI strip, four method boxes (CDGC inputs, user confirmations, weightings, scoring rule), factor heatmap, 13-measure ladder, explainability with Formula & inputs, hallucination scenarios, top 5 opportunities, projection, follow-on, metadata, Salesforce call to action.

The template renders:

1. **Headline number** — minimum of scored-factor maturity points (0/25/50/75/100 ladder), computed in the template. Never hand-write it into JSON. The hero badge is the number, `/ 100`, and the maturity name. The facts row **Why {N} / 100 · {maturity}** is a one-liner naming the floor factor and measure (e.g. `Lowest factor: Accessible (0/100) — Pipeline uptime at 0%.`). Other facts: use case, score type, weakest link, why it caps, estate, scope, and projected ceiling when present.
2. **Overall status** — from the weakest counted measure (including 0%). Unverified measures (`value: null`) are left out. Shown in report metadata, not inside the hero badge. Overall status is Unverified only when every measure is Unverified.
3. **Factor heatmap** — Discoverability, Quality, Grounded, Accessible, Governed, Provable/Trust, Observability. Accessible is pipeline uptime. Real-time / API / batch access is not a measure.
4. **13-measure ladder** — include Process coverage, Semantic grounding, Pipeline uptime, and Eval coverage. Do **not** include Golden-record match rate. Do not invent Real-time access rows.
5. **Explainability table** — percent in the value column; Formula & inputs shows the `explain` sentence, then **Formula:** and the `formula` one-liner.
6. **Hallucination scenarios, top 5 opportunities, projection, follow-ons, metadata, call to action.**

Report Observability is **catalog freshness-SLA** only, not pipeline uptime and not tracing/monitoring telemetry. Pipeline uptime is **Accessible**. The Weightings box says so. Do not copy Meridian demo narrative.

## Payload shape

```json
{
 "meta": {
 "title": "AI-Ready Data Intelligence",
 "heroTitle": "<chosen use case> — Readiness Report",
 "kicker": "AI-Ready Data Intelligence",
 "useCase": "<A–E name: Support / Service Agent | RAG / Knowledge Assistant | Analytics / BI Copilot | Autonomous / Action Agent | Custom Use case>",
 "scope": "Published catalog sources with more than one published asset, plus the IDMC catalog.",
 "mode": "Connected (CDGC)",
 "assessmentId": "<optional ARD-YYYYMM-…>",
 "runBy": "<optional>",
 "estate": "<optional short estate line if not using data.estate>",
 "generatedAt": "<ISO 8601 timestamp, now>",
 "collectedAt": "<ISO 8601 timestamp of the evidence pull>",
 "logPath": "<absolute path of the paired details log>",
 "totalTime": "<human duration from details-log Total time, e.g. 12m 34s — active only, one use-case letter>"
 },
 "overall": {
 "status": "Not Ready | Partially Ready | Ready (Illustrative) | Unverified",
 "drivingMeasure": "<measure name>",
 "note": "<one sentence: why that measure set the ceiling>"
 },
 "estate": "<string with · separators, or string[], rendered as bullets: sources, objects, glossary, policies from THIS run>",
 "whyItCaps": "<plain-language why the driving measure caps this use case>",
 "badges": ["Weakest-link scoring", "7 factors · 13 measures", "<scope crumb>", "Use case: <chosen use case>"],
 "kpis": [
 { "label": "<short>", "value": "<display>", "foot": "<one line>" }
 ],
 "method": {
 "fromCdgc": "<string or string[]; rendered as bullets under Inputs read from CDGC>",
 "fromUser": "<optional; prefer inputs[]. Confirmations render from inputs as 'Label — value'. Omit letter codes and user-supplied notes.>",
 "scoring": "<optional string or string[]; name the chosen A–D use case and its hardest factors from use-case.md. Overall status is still the weakest measure; do not invent a weighted headline. For C, Accessible is pipeline uptime; do not invent a real-time / API / batch score.>",
 "weightings": "<from weightage.md: A–D that letter’s percents; E the accepted/modified tree. The HTML renders a Factor / Measure / Weight table from each measure weight.>",
 "boundary": "<optional; folded into weightings when omitted>"
 },
 "actions": [
 {
 "title": "<imperative, specific>",
 "measure": "<measure it lifts>",
 "factor": "<factor name>",
 "move": "<e.g. Move L1 (Absent) → L4 (Managed) · Current 0.0014% · Target ≥ 75>",
 "action": "<what to do>",
 "detail": "<fallback if action is omitted>",
 "why": "<why it caps this use case>",
 "capability": "<Informatica product/capability>",
 "lift": "<optional, e.g. +12 — only if you can defend it without a formula in JSON>",
 "ceilingNote": "<optional short ceiling side-effect>"
 }
 ],
 "scenarios": [
 {
 "measure": "<measure name>",
 "factor": "<factor name>",
 "valueLabel": "<Observed 0.0014% | Unverified | …>",
 "maturity": "<Absent | Ad hoc | Unverified | …>",
 "prompt": "<question an agent would be asked, grounded in THIS catalog>",
 "agent": "<confident wrong answer the gap would allow>",
 "reality": "<what the catalog evidence actually implies>",
 "why": "<why the metric matters>"
 }
 ],
 "projection": {
 "title": "Projected score movement after applying the top 5 moves",
 "afterHeader": "After top 5 applied",
 "targets": [
 { "measureId": "lineage-coverage", "target": 75, "basis": "action 1 target ≥ 75" }
 ],
 "undeducible": [
 { "metric": "<measure>", "current": "<current value>", "reason": "<why no movement can be deduced>" }
 ]
 },
 "followOn": ["<plain-language follow-on after the ranked moves>"],
 "inputs": [
 { "label": "AI use case", "value": "B · RAG / Knowledge Assistant", "note": "user-supplied" },
 { "label": "Freshness window", "value": "15 days", "note": "user-supplied (default 15)" }
 ],
 "measures": [
 {
 "id": "catalog-coverage",
 "name": "Catalog coverage",
 "value": 0,
 "valueLabel": "Observed|Customer-attested|Illustrative|Estimated|Post-remediation|Unverified",
 "confidence": "High|Medium|Low|Unverified",
 "numerator": 0, "denominator": 0, "unit": "catalog sources",
 "scope": "<what this counted>",
 "explain": "<one plain-English sentence; shown in the ladder and above the formula>",
 "formula": "<substituted ratio for Formula & inputs, e.g. In-scope sources / (in-scope + additional) × 100 = 8 / 11>",
 "evidenceSource": "CDGC Catalog Discovery — search_assets",
 "collectedAt": "<ISO timestamp>",
 "limitations": "<plain-language limitation>",
 "remediation": "<what would move this>"
 }
 ]
}
```

For a CDGC measure whose **completed query returned no rows** (`total_matches` 0, empty results, or a completed denominator of 0), set `"value": 0` with `"valueLabel": "Observed"` and put the empty-query reason in `limitations`. A 0% measure is included in factor means and the headline ladder (Absent). `scenarios` are required for 0% and any measure below 40%. A **failed** query (timeout, MCP missing, 401/403/502/503 after the retry ladder) is not this case: set `"value": null` and `"valueLabel": "Unverified"`. Pipeline uptime with a successful window and `C_up = 0` is **not** Observed 0% — use user-supplied `P` and `"valueLabel": "Customer-attested"`. Job Management absent or failed after the platform OAuth sign-in is Unverified.

## Fill rules

- `formula` is required on every measure: one substituted ratio, same rounding as formulas.md, same line as the details log. Example: `Published technical objects with glossaries associated / published technical objects × 100 = 25 / 504`. When a CDGC denominator is 0, write `denominator 0 → 0%`. When pipeline `C_up = 0` and `P` was accepted, write `user-supplied P%` (for example `user-supplied 100%`). For Eval coverage, write `user-supplied EVAL%` (for example `user-supplied 60%`). Do not put MCP queries in `formula`.
- Never write a headline score, factor score, or readiness index into the JSON. The template computes those from `measures`.
- `weight` on every measure comes from weightage.md. **A–D:** that letter’s column. **E:** the AI-proposed tree as accepted or overridden by the user (0 through 100, at most two decimal places). Discoverability, Grounded, Governed, and Provable/Trust (Lineage coverage + Eval coverage; 50 / 50 for A–D) each sum to 100. Quality, Accessible, and Observability are 100. Put the same percents in `method.weightings`. The template builds the Weightings applied table from each measure `weight` for A–E. The template uses weights only when every measure in that factor has a numeric `weight`; otherwise it keeps the unweighted mean.
- Every measure must carry a value label from `Observed`, `Customer-attested`, `Illustrative`, `Estimated`, `Post-remediation`, or `Unverified` — never a bare number with no label.
- Policy, classification, and lineage are `Observed` when this session's NL (or KEYWORD) calls completed — including when they returned 0 matches. Never carry over from a prior run. A completed call that returns 0 is **0%** (`value: 0`, `Observed`). If the call stays 403/502/503 after the retry ladder, that measure is Unverified (`value: null`), not 0%.
- Process coverage is `Observed` when this session's KEYWORD Process + Step Type count completed — including `T_proc = 0`. Use id `process-coverage`, name `Process coverage`, factor Governed. Numerator `S_proc`, denominator `T_proc + A_proc`, unit `published processes`. `explain` is a count story (`48 of 54 published processes have Step Type; 0 business processes not yet documented in CDGC`).
- Semantic grounding is `Observed` when this session's 12-class KEYWORD + NL glossary-associated count completed — including `R_sem = 0`. Use id `semantic-grounding`, name `Semantic grounding`, factor Grounded. Numerator `R_sem`, denominator `T_sem`, unit `published technical objects`. `explain` is a count story (`25 of 504 published technical objects have glossaries associated`). Reuse `T_cls` as `T_sem` when already counted.
- Pipeline uptime is `Observed` when this session's Job Management completed-job count for window `W` completed **and** `C_up > 0`. Use id `pipeline-uptime`, name `Pipeline uptime`, factor Accessible. Numerator `S_up`, denominator `C_up`, unit `completed CDI job runs`. `explain` is a count story that says **CDI jobs**, not generic "jobs": `7 of 9 completed CDI jobs succeeded in the 2-day window (2 Failed, 0 Running).` If `C_up = 0` and the user supplied `P`, set `value` to `P`, `"valueLabel": "Customer-attested"`, `formula` to `user-supplied P%`, and `explain` to `User-supplied P% — no completed CDI jobs in the W-day window.` Numerator and denominator stay `0`. If Job Management is absent or never authenticated after the platform OAuth sign-in, set `value` to `null`, `valueLabel` to `Unverified`, and put the failure in `limitations` — do not ask for `P`. Do not treat `C_up = 0` as Observed 0% from `S_up / C_up`.
- Eval coverage is always `Customer-attested` (user-supplied `EVAL`). Use id `eval-coverage`, name `Eval coverage`, factor Provable/Trust. `value` = `EVAL`, numerator and denominator `0`, unit `user-supplied %`, `formula` `user-supplied EVAL%`, `evidenceSource` `User attestation`. `explain`: `User-supplied EVAL% of the use case is covered by evaluations.` `limitations` must say the value is user-attested, not verified from CDGC. `EVAL = 0` is `value: 0` and still counted.
- Do **not** emit a `golden-record-match-rate` row. Quality is data-quality score only.
- Order `measures` exactly as measures 1–13 run them. The template re-sorts the heatmap by factor.
- `explain` is a one-sentence count story for the measure ladder (`14 of 22 in-scope sources last scanned inside the 15-day window`). The Formula & inputs column shows `explain` on the first line and `formula` on a second line labelled **Formula:**. Write both in plain English.
- `kpis` is four tiles from **this** run (typical: sources registered / in-scope N, sources within SLA, one governance or classification gap, one unstructured or glossary fact). Do not reuse another report’s numbers. The template adds a fifth **Eval coverage** tile from the `eval-coverage` measure — do **not** put an Eval coverage tile in `kpis`.
- `actions` is up to **5** by impact, each naming the measure (and factor) it lifts. Prefer gaps on the chosen use case’s hardest factors (see use-case.md), then by lowest measure value. Prefer the `action` / `why` / `capability` fields so the rec cards match the executive layout. An action that lifts **Eval coverage** uses `capability` exactly `AI evaluation practice (eval test sets, golden answers, automated eval runs)` — do not name an Informatica product for it.
- `meta.useCase` is the chosen **A–E** name; `meta.heroTitle` is `{Name} — Readiness Report`; `meta.kicker` is `AI-Ready Data Intelligence`. For **E**, the name is `Custom Use case`. Set `meta.tenant` only when the user names a tenant. Do not write a use-case name that was not accepted.
- `meta.scope` is exactly `Published catalog sources with more than one published asset, plus the IDMC catalog.` Do not append `Golden-record match rate is not scored.` Golden-record stays out of the thirteen measures; say that in the weightings box, not on the Scope line.
- `scenarios` are required for every measure whose value is **0%** or below 40%. Frame them for the chosen A–D use case (see scenario framing in use-case.md) grounded in **this catalog’s** source names, scan dates, and counts. Never copy Meridian / CX-4471 / Support-desk demo copy. For **C**, pipeline-uptime failures belong under Accessible; do not invent extra real-time / API / batch failure stories as scored evidence.
- `inputs` carries one entry per user-supplied answer (`AI use case`, catalog `A`, `D`, `U`, `A_proc`, `EVAL`, `W`, and `P` when asked) — quote the value with its unit and mark it `user-supplied` (or `default`) in `note`. `label` is the plain confirmation name from inputs.md (`Additional catalog sources`, `Freshness window`, `Unstructured assets`, `Processes not yet documented`, `Eval coverage`, `Pipeline uptime window`, `Pipeline completion`). Do not put `A`, `D`, `U`, `A_proc`, `EVAL`, `W`, or `P` in `label` or `value`. The Confirmations box renders these once as `Label — value` (use-case letter and `user-supplied` notes are omitted). For `AI use case`, value is `{letter} · {Name}` (e.g. `B · RAG / Knowledge Assistant`). For `D`, note if default 15 or which preset/custom was used. For `W`, note if default 2. For `EVAL`, value is `{n}%` and note `user-supplied`. For `P`, value is `{n}%` and note `user-supplied (no completed CDI jobs in W)`. Omit `P` when `C_up > 0` or when Job Management auth failed. If `T_proc = 0`, omit `A_proc` or note it was skipped. For **E** only, add one input per weighted factor (`Discoverability`, `Grounded`, `Governed`, `Provable/Trust`) whose value lists each child measure and its accepted percent, and note `AI default` (proposal kept) or `user-supplied` (any value changed). For **E**, also add `Custom use case` with the normalized one-line description (at most 200 characters, per use-case.md) as value and note `user-supplied` or `user-supplied (truncated to 200 characters)`. Do not add those inputs for **A–D**. Do **not** ask for or store `A_class`. Catalog `A` and process `A_proc` are separate inputs; use-case letter **A** is not catalog `A`. Freshness `D` and pipeline `W` are separate windows. `W` is not `P`. Weight percent is not catalog input `A`, freshness `D`, or pipeline `P`. Do not also paste the same facts into `method.fromUser`.
- Optional `factorTargets` maps factor id → target points (defaults: 85, Observability 90, Provable/Trust 86).
- Write the finished file under the workspace `artifacts/` directory as `ai-ready-data-intelligence-report-<UTC timestamp, YYYYMMDD-HHMMSS>.html`. In the same step write the paired details log `ai-ready-data-intelligence-details-<same stamp>.log` (details-log.md). Set `meta.logPath` to that log’s **absolute** filesystem path so Report metadata shows **Log Path**. `artifacts/` is untracked — do not commit it. In chat, cite both files by **absolute path**, never a relative `artifacts/` path.

## Projection (required on every run)

- `projection` is **required**. Never omit it. The template always renders the "Projected score movement" table.
- Do **not** hand-write projected scores, `rows`, or `headline`. Supply only `targets`: one `{measureId, target, basis}` per measure lifted by an entry in `actions`, where `target` is the numeric % named in that action's `move` text. The template computes the headline, factor scores, and per-measure maturity movement with the same ladder and weights as the scorecard.
- Anything that cannot be deduced goes in `undeducible` with a plain-language `reason` (an action with no numeric target, an unverified measure, a factor with no verified measure). The template also adds its own "Not deducible" notes when a target is missing, non-numeric, not above the current value, or the measure is unverified.
- "After" values are planning targets, not measured results. The table says so; do not claim otherwise elsewhere in the report.
