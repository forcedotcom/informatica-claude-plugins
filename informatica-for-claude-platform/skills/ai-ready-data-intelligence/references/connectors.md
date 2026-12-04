# Connector / resourceType map for use-case source shortlisting

Used by scoping.md to rank catalog sources for the chosen use case. This map is a
**ranking prior, not a gate.** The authoritative list of connector strings is whatever the target
tenant's scanners actually wrote — always read it live and let the user confirm.

## `core.resourceType` is free-text, not an enum

`core.resourceType` is a **derived `core.String`** in the CDGC core model (`derived: true`,
`aggregatable: true`, no `LIST_OF_VALUES`). It is assigned per connector at scan/registration time,
so there is **no fixed enum** to hardcode and casing varies across connectors and product surfaces
(tool schema shows `MySql` / `Postgres`; scanner JSON shows `PostgreSQL`; marketing docs show
`MySQL`). Only a handful of strings are live-confirmed (see below).

**Rules:**
1. **Read the live values first** (authoritative for this tenant) — see scoping.md
 Step 1. The authoritative per-source `resourceType` comes from the **paginated `core.Resource`
 enumeration** (each enumerated source carries its own `core.resourceType`). A `resourceType`
 `aggregationSpec` histogram is an **overview only** and **caps at ~10 buckets, silently
 truncating** (no error/warning) on tenants with more distinct types — never rely on one such call
 as the complete set. Use it only to cross-check the enumeration; the enumeration wins on any
 discrepancy.
 ```
 # overview / cross-check only — NOT the authoritative connector set (truncates at ~10)
 search_assets(query="*", mode="KEYWORD", filterSpec.classType=["core.Resource"], size=0,
 aggregationSpec=[{name:"byResourceType", attributeNames:["core.resourceType"]}])
 ```
2. **Match case-insensitively on substrings/synonyms**, never on exact casing. Synonym groups below.
3. **Any live `resourceType` this map does not recognize is surfaced to the user** for manual
 include/exclude — never silently dropped.
4. `filterSpec.resourceType` (KEYWORD mode) selects sources by these strings once the live casing
 is known. Feed it the tenant's actual bucket keys, not this doc's guesses.

Confidence tiers for the strings below:

1. **Live-confirmed examples:** `Oracle`, `Snowflake`, `Amazon S3`, `IICS`,
 `Reference Catalog Source`.
2. **Object and file stores used by the unstructured-index measure:** `Amazon S3`, `Google Cloud Storage`,
 `Oracle Cloud Object Storage`, `File System`, `SFTP File System`,
 `Hadoop Distributed File System (HDFS)`, `Microsoft OneDrive`, `Microsoft SharePoint Online`.
 Casing may still vary by tenant, so match case-insensitively.
3. **Documentary:** everything else below (Confluence capability matrix / scanner JSON) with
 unverified casing.

> `AmazonS3` (no space) is a **different**, CSMS-internal field (`DataSource.getType()`), not
> `core.resourceType` (`Amazon S3`, with a space). Match the catalog field only; do not conflate.

## Never shortlist these (non-source origins)

Exclude from every shortlist regardless of use case:

- `IICS` — integration/orchestration origin, not a data source (live-confirmed).
- `Reference Catalog Source` — a mirror/reference copy of schema scanned elsewhere; counting it
 double-counts the estate (live-confirmed).
- `CDGC`, `MCC` origins — governance / orchestration, not catalog sources (project convention).

## Category map (synonym → category → data kind)

Match live `resourceType` strings case-insensitively against these substring groups.

| Category | Match substrings / synonyms (case-insensitive) | Data kind |
|---|---|---|
| Relational DB | `oracle`, `sqlserver` / `sql server`, `mysql`, `postgres` / `postgresql`, `db2`, `teradata`, `netezza`, `greenplum`, `sap hana`, `hana` | Structured tables |
| Cloud data warehouse / lakehouse | `snowflake`, `redshift`, `bigquery`, `synapse`, `databricks`, `fabric` / `onelake`, `athena` | Structured tables |
| Object / file storage | `s3` (as `amazon s3`), `adls` / `data lake storage`, `gcs` / `google cloud storage`, `blob`, `file system` | Files / semi-structured |
| Unstructured / content store | `sharepoint`, `onedrive`, `google drive`, `confluence`, `file system` | Unstructured documents |
| BI / analytics | `tableau`, `power bi`, `looker`, `qlik`, `cognos`, `analysis services` | Reports / OLAP |
| SaaS application | `salesforce`, `workday`, `servicenow`, `successfactors`, `netsuite` | App objects |
| Streaming / messaging | `kafka`, `kinesis` | Streaming events |

**No vector-store connector type exists in CDGC's catalog scanners today.** Do not attempt to
shortlist a "vector DB" / "Pinecone" `resourceType` — it is not scanned. Vector stores are handled
as **external, not-in-CDGC** sources that fold into the `A` input (see scoping.md).

## Use-case relevance ranking

For the chosen use case, prefer sources whose matched category is **primary**, then **secondary**;
**deprioritized** categories are shortlisted only if the primary/secondary set underfills N.

| Use case | Primary categories | Secondary | Deprioritized |
|---|---|---|---|
| **A — Support / Service Agent** | Relational DB, SaaS application | Cloud DW, Unstructured/content | BI, Streaming |
| **B — RAG / Knowledge Assistant** | Object/file storage, Unstructured/content | Relational DB, Cloud DW | BI, SaaS, Streaming |
| **C — Analytics / BI Copilot** | Cloud DW, BI/analytics | Relational DB | Object storage, SaaS, Streaming |
| **D — Autonomous / Action Agent** | SaaS application, Relational DB | Cloud DW | Unstructured, BI, Streaming |

**Custom use case (E):** do not ask for a use-case description. Propose the shortlist from the live estate and let the user confirm or prune it — see use-case.md and scoping.md.

Ranking only orders the shortlist; it never excludes a source the user chooses to keep, and it
never overrides the N=20 soft cap / M=30 hard cap in scoping.md.
