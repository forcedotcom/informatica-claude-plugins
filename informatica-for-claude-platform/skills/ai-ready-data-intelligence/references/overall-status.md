# Overall status from the weakest measure

Overall **status** is set by the **weakest measure**, never an average:

- **Not Ready** when at least one measure is **0%** or sits far below the rest — name that measure and its number as the reason.
- **Partially Ready** when every measure is counted and the weakest is materially short of target but not floor-level.
- **Ready (Illustrative)** only when no single measure sets a floor, and always carrying the Illustrative caveat.
- Empty versus failed queries, and which values count, follow SKILL.md Critical rules. Do not restate that rule here.
- Customer-attested pipeline completion `P` is stored on pipeline uptime and **excluded** from the weakest-link comparison. A `P` of 100 must not lift status. A `P` of 0 must not by itself set Not Ready. `EVAL` stays in the comparison. When the driving measure is customer-attested, `overall.note` and the chat reply say so.
- A missing or failed job-run monitor makes pipeline uptime Unverified, not 0%. An empty completed-job window (`C_up = 0`) is not Observed 0% — record user-supplied `P` and leave it out of status.

A **0%** measure (`value: 0`) is counted and can set status to **Not Ready**.

Say which measure drove the call, and its number, in plain language.

The HTML **headline number** is different: the template maps each counted measure onto the 5-level ladder (Absent 0 / Ad hoc 25 / Defined 50 / Managed 75 / Optimized 100), averages those points inside a factor, then takes the **minimum scored factor**. Do not put that number in JSON, and do not let a comfortable-looking headline soften a **Not Ready** status.

The hero card shows the score / 100 and the maturity name, then a facts row **Why {N} / 100 · {maturity}** with a one-liner: `Lowest factor: {factor} ({score}/100) — {measure} at {percent}.` Do not hand-write that sentence into JSON. Other facts: use case, score type (`Weakest-link (min of 7 factors)`), weakest link (`{factor} ({score}/100) — {measure} at {percent}`), why it caps this use case, estate, scope, and projected ceiling when present. Overall status is in **Report metadata**, not inside the hero badge. Keep `overall.drivingMeasure` and `overall.note` filled so the weakest-link line and the metadata driving measure name the actual measure.

## Factor map (rendered in the report)

| Measure | Factor in the report |
|---|---|
| Catalog coverage | Discoverability |
| Unstructured index | Discoverability |
| Metadata completeness | Discoverability |
| Data-quality score | Quality |
| Glossary coverage | Grounded |
| Semantic grounding | Grounded |
| Pipeline uptime | Accessible |
| Classification measure | Governed |
| Policy coverage | Governed |
| Process coverage | Governed |
| Lineage coverage | Provable/Trust |
| Eval coverage | Provable/Trust |
| Catalog Freshness-SLA compliance | Observability |

**Accessible** in the report is pipeline uptime (`S_up / C_up` in window `W` when `C_up > 0`; user-supplied `P` when `C_up = 0`). Real-time / API / batch access is not a connected-mode measure — do not invent a score for it.

**Observability in the report** means catalog freshness-SLA (`lastScannedOn` vs window `D`) only. It is not tracing or monitoring telemetry, and it is not pipeline uptime. Tracing/monitoring remain outside this evidence set: say so once in chat; never invent a telemetry score.

**Provable/Trust in the report** is lineage coverage (`L / T_lineage`) and Eval coverage (user-supplied `EVAL`), weighted 50% / 50% by default.

Process coverage, semantic grounding, and pipeline uptime are connected-mode measures 10–12. Eval coverage is user-supplied measure 13. Golden-record match rate is not scored. Real-time access is still not scored.

## Use-case letters A–D

The chosen letter (**A** Support / Service Agent, **B** RAG / Knowledge Assistant, **C** Analytics / BI Copilot, **D** Autonomous / Action Agent) does **not** change this status rule or the headline math. It only changes narrative emphasis (hardest factors, scenarios, action ranking). For **C**, Accessible is scored from pipeline uptime; still do not invent a real-time / API / batch score. Measure `weight` for A–D comes from that letter’s column in weightage.md; each factor is the weighted mean of its measure ladder points.

## Use-case letter E

**E** (Custom Use case) uses the same status rule (weakest measure) and the same headline rule (minimum of the seven factor scores). The only math change is inside a factor: when every measure in that factor has an accepted `weight`, the factor score is the weighted mean of those ladder points. Discoverability, Grounded, Governed, and Provable/Trust weights each sum to 100. Quality, Accessible, and Observability stay at weight 100. Omit `weight` and the template keeps the A–D unweighted mean.
