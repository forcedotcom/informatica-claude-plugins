# Measure weightage (A–E)

This file is the **only** source of within-factor measure weights. Read it after the use-case letter is accepted. Put `weight` on every measure in the report JSON. Fill `method.weightings` from the same numbers. **Weightings applied** renders those `weight` values as a Factor / Measure / Weight table for A, B, C, D, and E.

Children of one factor must total **100%**. Quality, Accessible, and Observability stay **100%** and are not edited. Provable/Trust has two measures — Lineage coverage and Eval coverage (user-supplied %, report id `eval-coverage`) — at **50% / 50%** for A–D. For E the split is AI-proposed from the use-case description and the user can override it. The headline is still the lowest of the seven factor scores. Overall status is still the weakest measure.

Observability’s measure in this table is **Catalog freshness-SLA** (report id `catalog-freshness-sla`).

## A–D — apply the column for the accepted letter

Do **not** ask the user to confirm these. Copy the column into each measure’s `weight` and into `method.weightings`.

| Factor | Measure | A Support / Service Agent | B RAG / Knowledge Assistant | C Analytics / BI Copilot | D Autonomous / Action Agent |
|---|---|---:|---:|---:|---:|
| Discoverability | Catalog coverage | 45% | 35% | 45% | 35% |
| Discoverability | Unstructured index | 35% | 45% | 20% | 30% |
| Discoverability | Metadata completeness | 20% | 20% | 35% | 35% |
| Quality | Data-quality score | 100% | 100% | 100% | 100% |
| Grounded | Semantic grounding | 55% | 60% | 55% | 55% |
| Grounded | Glossary coverage | 45% | 40% | 45% | 45% |
| Accessible | Pipeline uptime | 100% | 100% | 100% | 100% |
| Governed | Policy coverage | 25% | 30% | 30% | 30% |
| Governed | Classification | 25% | 25% | 25% | 25% |
| Governed | Process coverage | 50% | 45% | 45% | 45% |
| Provable/Trust | Lineage coverage | 50% | 50% | 50% | 50% |
| Provable/Trust | Eval coverage | 50% | 50% | 50% | 50% |
| Observability | Catalog freshness-SLA | 100% | 100% | 100% | 100% |

`method.weightings` for A–D (example for **A**; swap the percents for B/C/D):

```text
Discoverability: Catalog coverage 45%, Unstructured index 35%, Metadata completeness 20%
Grounded: Semantic grounding 55%, Glossary coverage 45%
Governed: Policy coverage 25%, Classification 25%, Process coverage 50%
Provable/Trust: Lineage coverage 50%, Eval coverage 50%
Quality, Accessible, and Observability are each a single measure at 100%
```

## E — Custom Use case

Do not query CDGC until weights are accepted.

1. Ask for the one-line use-case description (use-case.md → Custom use case).
2. **AI default.** From that description, propose a child weight for every measure in Discoverability, Grounded, Governed, and Provable/Trust. Each factor must total 100, at most two decimal places. Give a one-line reason per factor that ties the split to the description (for example, an eval-heavy use case leans Provable/Trust toward Eval coverage). If the description gives no signal for a factor, use that factor’s equal split below. Quality, Accessible, and Observability stay fixed at 100%.
3. Show the proposed tree, labelled `AI default`, and ask accept or modify.
4. **User override.** Any value the user submits replaces the AI default for that measure. Factors the user leaves unchanged keep the AI default.

Equal split (used per factor only when the description gives no signal):

```text
Discoverability — must total 100%
 Catalog coverage 34%
 Unstructured index 33%
 Metadata completeness 33%
Grounded — must total 100%
 Semantic grounding 50%
 Glossary coverage 50%
Governed — must total 100%
 Policy coverage 33%
 Classification 34%
 Process coverage 33%
Quality — fixed
 Data-quality score 100%
Accessible — fixed
 Pipeline uptime 100%
Provable/Trust — must total 100%
 Lineage coverage 50%
 Eval coverage 50%
Observability — fixed
 Catalog freshness-SLA 100%
```

On modify, paste the proposed tree as plain text. The user copies it, changes the numbers, and sends it back. Do not open a canvas or form. Quality, Accessible, and Observability stay 100%.

Validate every submitted child. Re-ask only failed factors.

- Every child must have a value. `0` and `0.09` are valid.
- Strip one trailing `%`. Finite number, at most two decimal places.
- Not less than 0. Not greater than 100.
- Children of one factor must sum to 100 (allow 0.01 for rounding).

After accept or modify, store `weight` on every measure from **that accepted tree**, not from an A–D column. Put the same percents in `method.weightings` and, in `inputs`, one row per weighted factor (`Discoverability`, `Grounded`, `Governed`, `Provable/Trust`) listing each child and its percent. Note `AI default` when the user kept the proposal for that factor, or `user-supplied` when they changed any value in it.

## Report JSON

- Every measure: `"weight": <number 0–100>` matching this file (A–D column or accepted E tree).
- `method.weightings`: the same percents as bullets (or a `·`/sentence string the template splits).
- Do not invent a weighted headline. Factor score = weighted mix of that factor’s ladder points. Headline = min of the seven factor scores.
