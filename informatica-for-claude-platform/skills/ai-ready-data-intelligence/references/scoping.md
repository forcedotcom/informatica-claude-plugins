# Scoping phase — shortlist in-scope catalog sources and exclusions

Runs **after** the use case is accepted (use-case.md) and **before** the topology
pass and measures 1–12 (topology.md, measures.md); Eval coverage (measure 13) is
user-supplied and not scoped. It produces two
values every later step reuses:

- **`SCOPE_ORIGINS`** — the user-confirmed set of in-scope catalog-source origins (≤ **M = 30**).
- **`EXCLUSIONS`** — optional asset-name wildcards to drop temp/transient assets, applied **only**
 to the shortlisted sources.

**The whole phase is optional and opt-in.** With no shortlisting and no exclusion config, the
assessment behaves exactly as before: `SCOPE_ORIGINS` = all primary sources, `EXCLUSIONS` = none.
Do not narrow scope or drop assets unless the user opts in.

Caps are fixed: **N = 20** (soft — the shortlist target) and **M = 30** (hard — never exceed;
higher counts stress the Elasticsearch nodes). These numbers are not user-tunable.

---

## Why this exists (customer feedback)

Customers with 200–500 catalog sources do not want their AI-readiness scored across the whole
estate. Two asks:

1. **Source shortlisting** — score only the sources the chosen AI use case actually needs
 (10–25 of them), confirmed by the user.
2. **Exclusion filters** — many estates are full of temp/transient assets (`temp_*`, `test_*`
 tables, throwaway schemas) the AI never touches and the customer never curates. Counting them
 only drags the score down. Let the customer optionally exclude them.

---

## Step 1 — Read the live source topology (authoritative)

Enumerate catalog sources per topology.md — the **paginated `core.Resource`
enumeration** (`mode=KEYWORD`, `query=*`, `filterSpec.classType=["core.Resource"]`, page until
`total_matches` is exhausted). Each enumerated `core.Resource` asset carries its own
`core.resourceType`, so this list is the **authoritative** per-source connector string for the
shortlist — read `resourceType` from the enumerated sources, not from a histogram.

A `core.resourceType` `aggregationSpec` histogram is a convenient **overview only, not
authoritative**:

```
search_assets(query="*", mode="KEYWORD", filterSpec.classType=["core.Resource"], size=0,
 aggregationSpec=[{name:"byResourceType", attributeNames:["core.resourceType"]}])
```

A catalog-wide `core.resourceType` aggregation **caps at ~10 buckets and silently truncates** on
tenants with more distinct types — it does **not** error or warn. Never treat one such call as the complete connector set: a longer
source list would be silently dropped and the shortlist would miss relevant sources. Use it only as
a quick tally to cross-check the enumeration; on any discrepancy, the paginated enumeration wins.
The map in connectors.md is only a ranking prior. Exclude the non-source origins
listed in connectors.md (`IICS`, `Reference Catalog Source`, `CDGC`, `MCC`) from
every shortlist.

If the total primary source count is small (≤ N), skip shortlisting — every source is in scope.
Only shortlist when the estate is larger than the soft cap.

## Step 2 — Rank and shortlist (soft cap N = 20)

Using connectors.md relevance for the chosen use case:

1. Match each live source's `core.resourceType` case-insensitively (substrings/synonyms) to a
 category, then to that use case's **primary / secondary / deprioritized** tier.
2. Rank: primary tier first, then secondary, then deprioritized. Within a tier, order by Published
 object count descending (the topology pass already has these counts).
3. Take the top **N = 20** as the proposed shortlist.
4. Any live `resourceType` that connectors.md does not recognize is listed
 **separately** as "unrecognized type — include?" and never auto-dropped.

For a **custom use case**, use the inferred categories from use-case.md as the
primary/secondary tiers, then rank the same way.

## Step 3 — Confirm with the user (prune / add, hard cap M = 30)

Show the proposed shortlist (source name · `resourceType` · Published object count · relevance
tier) plus the unrecognized-type list. Ask the user to:

- **remove** any shortlisted source their AI will not use, and/or
- **add** any source that was not shortlisted (including deprioritized or unrecognized ones).

N = 20 is a **soft** target — most users bring the count down. **M = 30 is a hard ceiling:** if the
user's final set would exceed 30 sources, refuse and explain that more than 30 sources stresses the
Elasticsearch nodes; ask them to remove sources until the set is ≤ 30. Do not proceed above M.

The confirmed set is **`SCOPE_ORIGINS`** (the origin UUIDs). Every origin-scoped measure in
measures.md reads this set instead of all primary origins.

## Step 4 — External sources not yet in CDGC → fold into `A`

Ask whether the user has sources the AI will use that are **not yet in CDGC** (never scanned /
onboarded) — including vector stores (Pinecone etc.), which CDGC does not scan as a
`resourceType`. These are **not** a new input: they are the existing **`A`** (additional catalog
sources needing a scan) from measures.md measure 1. Add their count to `A`. Do not
create a separate external-sources input and do not double-count a source already in
`SCOPE_ORIGINS`.

## Step 5 — Load optional exclusion config

Exclusions are optional. If the user supplies a config file (see
exclusion-config.template.json), read these fields:

- `excludeSourceNamePatterns` — wildcard/regex patterns; drop matching sources from
 `SCOPE_ORIGINS` before scoring.
- `excludeSchemaPatterns` — wildcard/regex patterns for schemas to drop.
- `excludeAssetNamePatterns` — wildcard/regex for asset names (`temp_*`, `test_*`, `*_bkp`, …).

Store the asset-name patterns as **`EXCLUSIONS`**. If no config is supplied, `EXCLUSIONS` is empty
and nothing is dropped — this is the default.

**`EXCLUSIONS` applies only to the shortlisted ≤ M sources** — never to the whole estate.

## Step 6 — Apply exclusions in NL queries (top-20/30 only)

For every NL-mode measure query in measures.md that is scoped to `SCOPE_ORIGINS`,
append the asset-name exclusions to the NL query text. The catalog-discovery NL mode supports
exclusion phrasing (its own examples include `show datasets not linked to business term`,
`show data elements not connected to data classification`). So, for example:

```
NL: "assets with classifications excluding objects named temp* or test*"
```

Keep the origin filter on `SCOPE_ORIGINS` in `filterSpec`. Apply the **same** exclusion phrasing to
both numerator and denominator queries of a measure so the ratio stays consistent. If a measure's
denominator uses KEYWORD `*` (not NL), and the NL exclusion cannot be expressed there, exclude the
matching identities client-side from that measure's counts and note it in `limitations`.

Because exclusions only ever apply inside `SCOPE_ORIGINS` (≤ 30 sources), any client-side filtering
stays within the same bounded set the caps already protect.

---

## What to record for the report

Pass to report-json.md:

- `meta.scope` — a crumb like `N of T sources assessed · use-case-relevant shortlist · K exclusion
 patterns applied` (or `all T sources · no shortlist` when the phase was skipped).
- The shortlist (source name · type · object count) and the `EXCLUSIONS` patterns for the method /
 inputs section, so the scoping is auditable — the customer must be able to see exactly which
 sources and patterns shaped the score.

Never let exclusions or shortlisting silently inflate a score without this crumb: a reader must be
able to tell the assessment was use-case-scoped, not whole-estate.
