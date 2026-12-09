# Informatica for Claude Platform

Governed catalog discovery and data Q&A for Informatica IDMC, across the entire enterprise data estate, in Claude Code and Claude CoWork.

This plugin targets two Informatica IDMC capability areas — **CDGC** (Cloud Data Governance and Catalog) and **Claire** (Informatica's GenAI/AI engine). Today, CDGC is covered by two real, substantive skills (catalog discovery and AI-ready data intelligence).

Install via the `claude-plugins-official` marketplace.

**Privacy Policy:** [https://www.informatica.com/privacy-policy.html](https://www.informatica.com/privacy-policy.html)

## Quick Start

1. **Add the marketplace.**
   ```
   /plugin marketplace add claude-plugins-official
   ```
2. **Install the plugin.**
   ```
   /plugin install informatica-for-claude-platform@claude-plugins-official
   ```
3. **Restart Claude Code / reload plugins** to pick up the manifest, MCP server, and skills.

## Sample Prompts

The `catalog-and-data-discovery` skill activates automatically on data questions like:

- Where's the customer data with the highest quality?
- Can I rely on the RATING field in FCT_ORDERS?
- Is this data safe to use for a marketing campaign?
- Who owns the SALES_FACT table, and is it certified?
- What policy applies to this PII column?
- Is there a right-to-be-forgotten flag on this dataset before I run outreach?

## Verify, Update, and Uninstall the Plugin

- **Verify:** Confirm the plugin is loaded by checking that `catalog-and-data-discovery` and `ai-ready-data-intelligence` appear in Claude Code's Skills list and that `informatica-catalog-discovery`, `informatica-data-exploration`, and `informatica-job-monitoring` appear in the active MCP servers.
- **Update:** `/plugin marketplace update claude-plugins-official`, reinstall/upgrade the plugin, and then restart Claude Code / reload plugins.
- **Uninstall:** `/plugin uninstall informatica-for-claude-platform@claude-plugins-official` and then restart.

## What's Included

### 2 Skills (CDGC)

| Area | Skill | Description |
|------|-------|--------------|
| Discovery & trust | `catalog-and-data-discovery` | Intent-driven catalog discovery. Discovers assets, assembles tenant context (glossary, ownership, certification, ratings), assesses trust/reliability per field, checks sensitivity/PII, looks up applicable policy, gives safe-usage guidance, and checks compliance flags (RTBF/consent) with structured, severity-ranked gap reporting. Grounded exclusively in catalog metadata; zero-hallucination rules and a verdict-first response format. |
| Readiness scoring | `ai-ready-data-intelligence` | AI-ready data assessment. Scores CDGC catalog readiness measures plus pipeline uptime (from completed job runs) and writes an executive HTML scorecard, a details log, and an observability file. Overall status is the weakest counted measure. Catalog asset search is backed by `informatica-catalog-discovery`; job-run monitoring by `informatica-job-monitoring`. |

### What Else is in the Box

- **MCP servers:** Three entries in `.mcp.json` (`type: "http"`): `informatica-catalog-discovery` (CDGC), `informatica-data-exploration` (Claire), and `informatica-job-monitoring` (completed-job search for pipeline uptime).
- **Plugin manifest:** `.claude-plugin/plugin.json` declares `name`, `version` (`1.1.0`), `description`, and `author` only. There's no `userConfig` field, so there's no install-time prompt for a tenant/environment host.
