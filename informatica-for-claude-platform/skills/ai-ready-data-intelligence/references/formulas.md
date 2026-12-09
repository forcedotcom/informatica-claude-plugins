# Internal formulas

Never put the headline number or factor scores in the report JSON. The HTML explainability table shows one substituted ratio line per measure (`measures[].formula`). The details log (details-log.md) repeats that line and adds the queries and run metrics. If asked to "show the math," point at the report’s Formula & inputs column and the details log. Each ratio is defined in measures.md. 

```
catalog_coverage = N / (N + A) * 100
freshness_sla = S / N * 100
metadata_completeness = E / T_meta * 100
policy_coverage = R_pol / T_pol * 100
unstructured_index = C_unstr / (C_unstr + U) * 100
classification_measure = C_cls / T_cls * 100
data_quality_score = Q / T_dq * 100
glossary_coverage = G / T_gloss * 100
lineage_coverage = L / T_lineage * 100
process_coverage = S_proc / (T_proc + A_proc) * 100
semantic_grounding = R_sem / T_sem * 100
pipeline_uptime = S_up / C_up * 100 when C_up > 0
pipeline_uptime = P when C_up = 0 and P was accepted
eval_coverage = EVAL (user-supplied %, 0–100)
```

Guard every division. A CDGC denominator of 0 **because a completed query returned no assets** makes that measure **0%** (`value: 0`, Observed). The same applies when a completed numerator query returns 0 matches. A query that **fails** (timeout, MCP missing, 401/403/502/503 after the retry ladder, unparseable error) does not become 0: that measure is Unverified (`value: null`). Pipeline uptime is separate: a successful window with `C_up = 0` uses `P`, not 0%; a failed or missing Job Management server is Unverified.

Empty completed queries are **0%**:

- Policy: NL `all objects related to policy` returns 0 → `R_pol = 0`, coverage **0%** (still report `T_pol` if it counted). NL 403 after one retry is Unverified, not 0%.
- Classification: NL `data sets and data elements related to classification` returns 0 **with the concrete 12-class filter AND unfiltered** → `C_cls = 0`, measure **0%** (still report `T_cls`). A 0 from the filtered call alone is not enough: if the unfiltered NL total is higher, the class list is incomplete — fix the list and recompute rather than reporting 0%. 403/502/503 after the retry ladder is Unverified.
- Lineage: NL lineage returns 0 for both classes after a completed call → `L = 0`, coverage **0%** (still report `T_lineage`). Do not treat a 502 as empty until backoff retries are exhausted; after that ladder, lineage is Unverified. 403 after one retry is Unverified.
- Metadata: batched NL returns 0 for **both** business name and classifications → `E = 0`, completeness **0%** (still report `T_meta`). NL 403 after retry is Unverified.
- Data quality: a completed RuleInstance query with zero hits → `T_dq = 0`, `Q = 0`, score **0%**. A failed RuleInstance query is Unverified.
- Unstructured: `C_unstr + U = 0` → **0%**. `C_unstr = 0` with `U > 0` is also **0%**.
- Catalog coverage: `N + A = 0` → **0%**.
- Freshness: `N = 0` → **0%**.
- Glossary: `T_gloss = 0` → **0%**.
- Process: a completed query with `T_proc = 0` (no Published Process) → `S_proc = 0`, coverage **0%**. If Step Type cannot be read because the aggregation failed, the measure is Unverified. If `T_proc + A_proc = 0`, also **0%**.
- Semantic grounding: NL `all technical object with Glossaries associated` returns 0 **with the concrete 12-class filter AND unfiltered (then class-filtered) AND alt NL**, or `T_sem = 0` from a completed query → measure **0%** (still report `T_sem`). A 0 from the filtered call alone is not enough if unfiltered NL has 12-class hits — keep those identities. NL 403 after retry is Unverified. Do not use `all technical object related to business objects`.
- Pipeline uptime: Job Management server missing, or unreachable after the platform OAuth sign-in → Unverified. Still report `W`. Do not ask for `P`. Do not treat Failed as not completed.
- Pipeline uptime: calls succeeded and `C_up = 0` (no completed CDI jobs in window `W`, including completed runs that all sit outside the window) → **stop** and ask what percentage of those jobs they consider complete (plain prompt in inputs.md). Use user percentage `P` as the measure. Do **not** report 0% as an observed `S_up / C_up` ratio. `P` does not enter weakest-link status or the headline minimum.

Eval coverage is user-supplied, not a CDGC ratio: `EVAL = 0` is **0%** (`Customer-attested`). There is no denominator to guard.

Do not use KEYWORD `*` as a substitute for an NL relationship query. Count the empty NL as 0.

Round to 2 decimal places unless the value is a whole number. If the result is below 0.10%, report 4 decimal places.
