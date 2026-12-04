#!/usr/bin/env python3
"""Write one Markdown observability file per skill run: health, functional, non-functional, cost and errors.

    python3 -I scripts/observability.py --details <absolute details-log path> [--out <path>]

Writes artifacts/ai-ready-data-intelligence-observability-<stamp>.md (one file per run; a rerun overwrites it), fills the
details-log `Token usage` line (uncached input, output, cache read, cache write, and total) and adds an `observabilityLog:` line. It is the only run log besides the details log.
Every number comes from one place:

- time, idle, tokens and cost: `attribute()` below, over the session transcript and its subagent transcripts;
- calls, latency, errors and bodies: the session transcript (large results from their saved tool-results files);
- inputs: user-question tool answers in the transcript; measures and status: the report HTML `#report-data` JSON;
- history: the `<!-- metrics: ... -->` line of earlier observability files in the same folder (median of past runs).

Attribution: a call's input, cache-read and output tokens belong to the action it emitted (its tool calls); its
cache-write tokens are the tool results and text added since the previous call, so they belong to the previous call's
action. Compactions are not billed as messages in the transcript; their cost is estimated from the compact_boundary
preTokens and the summary length. Prices are per million tokens from pricing.json. Override with
PERF_PRICING='{"model": {...}}'. Set OBS_TRANSCRIPT_ROOT to the host's transcript directory; there is no built-in path.

Thresholds (env overrides):
  OBS_SLOW_CALL_S=10      a tool call slower than this is listed in full under Problems
  OBS_STEP_MEDIAN_X=2     a step / the run is flagged when it is more than X times the median of past runs
  OBS_MAX_COST=6          run cost budget in USD
  OBS_BIG_RESULT_TOK=20000  a tool result larger than this (chars / 4) is flagged
  OBS_BODY_LINES=40       error / slow-call body lines kept
Credentials are redacted: JWTs with or without a signature, IDS-SESSION-ID, USER_SESSION, bearer tokens, Authorization, cookies, password, api_key, client_secret, access_token, refresh_token, and private-key blocks.
"""
import argparse
import collections
import datetime
import glob
import json
import os
import re
import shlex
import statistics
import sys
import tempfile


# ---------------------------------------------------------------- transcript and attribution

# Illustrative defaults live in pricing.json (not a live price list). PERF_PRICING overrides them.
PRICING = {}
DEFAULT_MODEL = os.environ.get("OBS_DEFAULT_MODEL") or ""
ENV_ERRORS = []


def _load_default_pricing():
    """Load optional host pricing. Missing or invalid file is recorded; the run still continues."""
    global DEFAULT_MODEL
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pricing.json")
    try:
        doc = json.loads(open(path, encoding="utf-8").read())
    except (OSError, ValueError) as exc:
        ENV_ERRORS.append(f"pricing.json: {exc}")
        return
    if not isinstance(doc, dict):
        ENV_ERRORS.append("pricing.json must be an object")
        return
    models = doc.get("models") or {}
    if not isinstance(models, dict):
        ENV_ERRORS.append("pricing.json models must be an object")
        return
    for key, spec in models.items():
        if isinstance(key, str) and isinstance(spec, dict):
            PRICING[key] = spec
    if not DEFAULT_MODEL:
        DEFAULT_MODEL = str(doc.get("defaultModel") or "") or (next(iter(PRICING)) if PRICING else "")


def _env_number(name, default, kind=float, positive=True):
    """Read a threshold at import. A bad value is recorded and the default is kept."""
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = kind(raw)
    except ValueError:
        ENV_ERRORS.append(f"{name} is not a {kind.__name__}")
        return default
    if positive and value <= 0:
        ENV_ERRORS.append(f"{name} must be greater than 0")
        return default
    return value


def _load_pricing():
    raw = os.environ.get("PERF_PRICING", "{}")
    try:
        extra = json.loads(raw)
    except ValueError:
        ENV_ERRORS.append("PERF_PRICING is not JSON")
        return
    if not isinstance(extra, dict):
        ENV_ERRORS.append("PERF_PRICING must be a JSON object")
        return
    for key, spec in extra.items():
        if not isinstance(key, str) or not isinstance(spec, dict):
            ENV_ERRORS.append("PERF_PRICING entries must be model-name objects")
            continue
        if not all(isinstance(spec.get(k), (int, float)) for k in ("inp", "cw5", "cw1h", "cr", "out")):
            ENV_ERRORS.append(f"PERF_PRICING[{key}] needs numeric inp, cw5, cw1h, cr, out")
            continue
        PRICING[key] = spec


_load_default_pricing()
_load_pricing()

# user- is a client prefix; plugin_<name>_ is a plugin install prefix. Match either before the server name.
# The Informatica plugin registers informatica-catalog-discovery and informatica-job-management.
# cdgc-catalog-discovery and job-management are the earlier server ids.
_PREFIX = r"(?:plugin_.+?_)?(?:user-)?"
CDGC = re.compile(rf"^mcp__{_PREFIX}(?:informatica-catalog-discovery|cdgc-catalog-discovery)__")
JM = re.compile(rf"^mcp__{_PREFIX}(?:informatica-job-management|job-management)__")
# An MCP body that reports an HTTP failure in a status field ("status": 502, "statusCode": "422", status_code 503).
# Counts such as total_matches are never matched; non-MCP output (Read, Bash) relies on is_error only.
HTTP_ERROR = re.compile(r'\\?"(status|statusCode|status_code|httpStatus|http_status)\\?"\s*:\s*\\?"?[45]\d\d\b', re.I)
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")

# Step names as written in the details-log Timing tree.
STEP_LINE = re.compile(r"^(\d+[a-z]?)\.\s+(.+?)\s*$")
WINDOW_LINE = re.compile(r"startedAt / endedAt:\s*(\S+)\s*/\s*(\S+)")


def ts(s):
    return datetime.datetime.fromisoformat(s.replace("Z", "+00:00"))


def iso(d):
    return d.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


UNKNOWN_MODELS = set()


def price(model):
    """List price for a model id. A key matches anywhere in the id, so a prefixed or dated id resolves; the longest key wins.
    An unlisted model is priced as DEFAULT_MODEL and recorded in UNKNOWN_MODELS for the health check."""
    for key in sorted(PRICING, key=len, reverse=True):
        if model and key in model:
            return PRICING[key]
    UNKNOWN_MODELS.add(model or "(none)")
    if DEFAULT_MODEL in PRICING:
        return PRICING[DEFAULT_MODEL]
    if PRICING:
        return next(iter(PRICING.values()))
    return dict(inp=0.0, cw5=0.0, cw1h=0.0, cr=0.0, out=0.0)


# ---------------------------------------------------------------- details log


def read_details(path):
    text = open(path, encoding="utf-8").read()
    out = {"steps": []}
    m = re.search(r"session:?\s*([0-9a-f-]{36})", text)
    out["session"] = m.group(1) if m else None
    timing = text.split("## Timing", 1)[-1].split("## Run metrics", 1)[0]
    m = re.search(r"^startedAt:\s*(\S+)", timing, re.M)
    out["start"] = m.group(1) if m else None
    m = re.search(r"^endedAt:\s*(\S+)", timing, re.M)
    out["end"] = m.group(1) if m else None
    current = None
    for line in timing.splitlines():
        m = STEP_LINE.match(line)
        if m:
            current = f"{m.group(1)}. {m.group(2)}"
            continue
        wm = WINDOW_LINE.search(line)
        if wm and current:
            out["steps"].append((current, ts(wm.group(1)), ts(wm.group(2))))
            current = None
    m = re.search(r"^skill:\s*(.+)$", text, re.M)
    out["skill"] = m.group(1).strip() if m else "ai-ready-data-intelligence"
    return out


SESSION_ID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
UUID_JSONL = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\.jsonl$")
_DETAILS_PATH = None


def _under(path, root):
    try:
        path = os.path.realpath(path)
        root = os.path.realpath(root)
    except OSError:
        return False
    try:
        return os.path.commonpath([path, root]) == root
    except ValueError:
        return False


def allowed_read_roots(details_path=None):
    """Only the session tool-results directory, or OBS_TOOL_RESULTS_DIR when set."""
    roots = []
    explicit = os.environ.get("OBS_TOOL_RESULTS_DIR")
    if explicit:
        roots.append(explicit)
    session = None
    if details_path and os.path.isfile(details_path):
        try:
            text = open(details_path, encoding="utf-8").read()
        except OSError:
            text = ""
        m = re.search(r"session:?\s*([0-9a-f-]{36})", text)
        session = m.group(1) if m else None
    transcript = find_transcript(session) if session else None
    if transcript:
        roots.append(os.path.join(os.path.dirname(transcript), "tool-results"))
    return [r for r in roots if r]


def safe_saved_txt(path, details_path=None):
    """A tool-result file may be read only as a regular .txt under an allowed root."""
    if not path or not str(path).endswith(".txt") or os.path.islink(path):
        return None
    if not os.path.isfile(path):
        return None
    real = os.path.realpath(path)
    if not any(_under(real, root) for root in allowed_read_roots(details_path)):
        return None
    return real


def transcript_root():
    """Session transcripts are optional. Set OBS_TRANSCRIPT_ROOT to the directory of per-project transcripts.
    There is no built-in host path. Returns None when unset."""
    override = os.environ.get("OBS_TRANSCRIPT_ROOT")
    if override:
        return os.path.realpath(os.path.expanduser(override))
    return None


def _project_folder_names():
    """Encoded project-folder names for the current working directory and OBS_PROJECT_DIR."""
    names = set()
    paths = [os.getcwd()]
    if os.environ.get("OBS_PROJECT_DIR"):
        paths.append(os.environ["OBS_PROJECT_DIR"])
    for raw in paths:
        enc = os.path.realpath(raw).replace(os.sep, "-").lstrip("-")
        names.add(enc)
        names.add("-" + enc)
    return names


def iter_transcripts(current_project_only=False):
    """UUID .jsonl files exactly one directory under the transcript root. No recursion, no symlinks.

    current_project_only limits the no-session fallback to this project (or OBS_TRANSCRIPT_DIR).
    """
    root = transcript_root()
    if not root or not os.path.isdir(root):
        return
    explicit = os.environ.get("OBS_TRANSCRIPT_DIR")
    allowed = _project_folder_names() if current_project_only else None
    try:
        projects = os.listdir(root)
    except OSError:
        return
    for project in projects:
        folder = os.path.join(root, project)
        if current_project_only:
            if explicit and os.path.realpath(folder) == os.path.realpath(explicit):
                pass
            elif project not in allowed:
                continue
        if os.path.islink(folder) or not os.path.isdir(folder) or not _under(folder, root):
            continue
        try:
            names = os.listdir(folder)
        except OSError:
            continue
        for name in names:
            if not UUID_JSONL.match(name):
                continue
            path = os.path.join(folder, name)
            if os.path.islink(path) or not os.path.isfile(path) or not _under(path, root):
                continue
            yield path


def find_transcript(session):
    if not session or not SESSION_ID.match(session):
        return None
    name = session + ".jsonl"
    for path in iter_transcripts():
        if os.path.basename(path) == name:
            return path
    return None


# ---------------------------------------------------------------- transcript


def load(path):
    rows = []
    for line in open(path, encoding="utf-8"):
        try:
            rows.append(json.loads(line))
        except ValueError:
            pass
    return rows


def is_prompt(r):
    """A real user prompt: a string, or a content list with text / image blocks (not tool results, meta or compact summaries)."""
    if r.get("type") != "user" or r.get("isCompactSummary") or r.get("isMeta") or not r.get("timestamp"):
        return False
    c = (r.get("message") or {}).get("content")
    if isinstance(c, str):
        return not c.startswith("<")  # <command-name>, <local-command-stdout>, ... are harness rows
    return isinstance(c, list) and any(b.get("type") in ("text", "image") for b in c) and not any(b.get("type") == "tool_result" for b in c)


def _norm_tool(name):
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


def is_user_question(name):
    """A tool that waits for the user. Extra names: comma-separated OBS_ASK_TOOLS."""
    extra = {n.strip() for n in os.environ.get("OBS_ASK_TOOLS", "").split(",") if n.strip()}
    if name in extra:
        return True
    n = _norm_tool(name)
    return "askuser" in n or "askquestion" in n


def is_schema_lookup(name):
    """A tool that loads tool schemas. Extra names: comma-separated OBS_SCHEMA_TOOLS."""
    extra = {n.strip() for n in os.environ.get("OBS_SCHEMA_TOOLS", "").split(",") if n.strip()}
    if name in extra:
        return True
    n = _norm_tool(name)
    return "toolsearch" in n or n.endswith("listtools") or "dynamictools" in n


def is_skill_mcp(name):
    """Catalog-discovery or job-management tool, under either server id."""
    return bool(name and (CDGC.search(name) or JM.search(name)))


def short_tool(name):
    return CDGC.sub("cdgc.", JM.sub("jm.", name))


def classify(name, inp, step, asset_labels):
    """Substep label for one tool call."""
    inp = inp or {}
    blob = json.dumps(inp, ensure_ascii=False)
    low = blob.lower()
    if is_user_question(name):
        q = low
        for pat, label in [
            (r"what would you like to do", "task picker"),
            (r"evaluation|eval coverage", "3e. ask EVAL"),  # before "use case": the EVAL prompt names the use case
            (r"proposed shortlist", "0b. source scoping"),  # before "use case": the shortlist prompt names the use case
            (r"describe your", "0a. weightage"),  # E one-line description; before "use case"
            (r"use case", "0. use-case picker"),
            (r"weight", "0a. weightage"),
            (r"shortlist|scope", "0b. source scoping"),
            (r"need a scan|still need", "3a. ask A"),
            (r"freshly scanned|\bsla\b|days should a source", "3b. ask D"),
            (r"unstructured", "3c. ask U"),
            (r"business process", "3d. ask A_proc"),
            (r"pipeline uptime|recent days", "3f. ask W"),
            (r"percentage|consider complete", "3g. ask P"),
        ]:
            if re.search(pat, q):
                return label
        return "ask user"
    if is_schema_lookup(name):
        return "load MCP tool schemas"
    if name in ("Read", "Bash", "Write", "Edit"):
        cmd = inp.get("command", "") + inp.get("file_path", "")
        if re.search(r"\bsleep\s+\d", cmd):
            return "retry backoff (sleep)"
        if re.search(r"observability\.py|perf-cost\.py|skill-metric\.py", cmd):  # older runs used the last two
            return "7. observability file"
        if re.search(r"report-template|report-[0-9]{8}|details-[0-9]{8}|build\.py|report-json", cmd):
            return "6. render HTML + details log"
        if ".run-notes" in cmd:
            return "run-notes checkpoint"
        refs = re.findall(r"(SKILL\.md|references/[\w.-]+|\b(?:measures|connectors|inputs|scoping|topology|use-case|weightage|formulas|overall-status|details-log|observability|report-json)\.md)", cmd)
        if refs:
            return "read instructions: " + ", ".join(sorted({os.path.basename(r) for r in refs}))
        if "tool-results" in cmd or "/tmp/" in cmd:
            return "parse saved tool results (local)"
        if re.search(r"\bdate\b", cmd) and len(cmd) < 120:
            return "clock / timing"
        return f"{name.lower()} (other)"
    if JM.search(name):
        return "4. pipeline uptime"
    if CDGC.search(name):
        q = str(inp.get("query", "")).lower()
        classes = " ".join((inp.get("filterSpec") or {}).get("classType", []) or []).lower()
        segs = " ".join(inp.get("segments", []) or []).lower()
        if name.endswith("get_asset_details"):
            if "neighbo" in segs:
                return "2.7 data-quality (secondaries probe)"
            if "glossary" in segs:
                return "2.11 semantic grounding (spot check)"
            label = asset_labels.get(inp.get("assetIdentity"))
            if label and label.startswith("1."):
                return "2.2 catalog freshness-SLA"
            if not label and "selfattributes" in segs and not any(v.startswith("2.") for v in asset_labels.values()):
                return "2.2 catalog freshness-SLA"  # source lastScannedOn, before any measure search
            return label or "get_asset_details (unattributed)"
        if "core.resource" in classes:
            return "1. topology: enumerate sources"
        for pat, label in [
            (r"business name|description|certified|rated", "2.3 metadata completeness"),
            (r"polic", "2.4 policy coverage"),
            (r"glossar", "2.11 semantic grounding"),
            (r"classif", "2.6 classification"),
            (r"lineage", "2.9 lineage coverage"),
        ]:
            if re.search(pat, q):
                return label
        for pat, label in [
            (r"unstructured", "2.5 unstructured index"),
            (r"ruleinstance", "2.7 data-quality score"),
            (r"businessterm|metric", "2.8 glossary coverage"),
            (r"governance\.process|steptype", "2.10 process coverage"),
            (r"classification", "2.4 policy coverage"),
            (r"column|table|flatfile", "2.6 classification"),
            (r"core\.dataset|core\.dataelement", "2.9 lineage coverage"),
        ]:
            if re.search(pat, classes + " " + low):
                return label
        if (inp.get("filterSpec") or {}).get("origin"):
            if step and step.startswith("1"):
                return "1. topology: published counts"
            return "2.1/2.3 origin-scoped counts (N, T_meta)"
        return "cdgc (unattributed)"
    if name == "Agent":
        return "subagent"
    return short_tool(name)


def shares(pairs):
    total = sum(w for _, w in pairs)
    out = collections.defaultdict(float)
    for label, w in pairs:
        out[label] += w / total
    return list(out.items())


def analyze(rows, start, end, steps, sub_rows=()):
    calls = collections.OrderedDict()
    tool_use = {}  # id -> dict(name, input, ts, msg)
    tool_result = {}  # id -> (ts, chars, is_error)
    compactions = []
    asset_labels = {}
    in_window = False

    def step_at(t):
        for name, a, b in steps:
            if a <= t <= b:
                return name
        return None

    all_rows = [(r, False) for r in rows] + [(r, True) for r in sub_rows]
    for r, is_sub in all_rows:
        t = r.get("timestamp")
        if not t:
            continue
        t = ts(t)
        if r.get("type") == "system" and r.get("subtype") == "compact_boundary":
            in_window = start <= t <= end  # a summary belongs to the boundary just before it
            if in_window:
                meta = r.get("compactMetadata") or {}
                compactions.append(dict(ts=t, pre=meta.get("preTokens", 0), post=meta.get("postTokens", 0), ms=meta.get("durationMs", 0)))
        if r.get("type") == "user":
            content = r["message"].get("content")
            if isinstance(content, str) and r.get("isCompactSummary") and compactions and in_window:
                compactions[-1]["summary_tokens"] = len(content) // 4
            if isinstance(content, list):
                for c in content:
                    if c.get("type") == "tool_result":
                        body = json.dumps(c.get("content"), ensure_ascii=False)
                        tool_result[c["tool_use_id"]] = (t, len(body), bool(c.get("is_error")), body)
        if r.get("type") != "assistant" or not (start <= t <= end):
            continue
        m = r["message"]
        key = ("sub:" if is_sub else "") + m.get("id", str(t))
        call = calls.get(key)
        if call is None:
            call = calls[key] = dict(ts=t, model=m.get("model") or DEFAULT_MODEL, usage=m.get("usage") or {}, tools=[], text=0, sub=is_sub)
        call["usage"] = m.get("usage") or call["usage"]
        for c in m.get("content", []):
            if c.get("type") == "tool_use":
                call["tools"].append(c["id"])
                tool_use[c["id"]] = dict(name=c["name"], input=c.get("input"), ts=t, call=key)
            elif c.get("type") == "text":
                call["text"] += len(c.get("text", ""))

    # Label tool calls in order so get_asset_details can inherit the label of the search that surfaced its id.
    seen_inputs = collections.Counter()
    for tid, tu in sorted(tool_use.items(), key=lambda kv: kv[1]["ts"]):
        if tu["call"] not in calls:
            continue
        step = step_at(tu["ts"])
        tu["step"] = step
        tu["label"] = classify(tu["name"], tu["input"], step, asset_labels)
        sig = tu["name"] + json.dumps(tu["input"], sort_keys=True)
        tu["retry"] = seen_inputs[sig] > 0
        seen_inputs[sig] += 1
        res = tool_result.get(tid)
        tu["latency"] = (res[0] - tu["ts"]).total_seconds() if res else None
        tu["result_chars"] = res[1] if res else 0
        tu["error"] = bool(res and (res[2] or (tu["name"].startswith("mcp__") and HTTP_ERROR.search(res[3][:600]))))
        if res and tu["name"].endswith("search_assets"):
            for uid in UUID.findall(res[3]):
                asset_labels.setdefault(uid, tu["label"])

    # Per-call cost; cache writes are charged to the previous call's action.
    keys = list(calls)
    prev_label = "skill start (prompt + SKILL.md)"
    prev_alloc = [(prev_label, 1.0)]
    for i, k in enumerate(keys):
        c = calls[k]
        u = c["usage"]
        p = price(c["model"])
        cc = u.get("cache_creation") or {}
        cw1h = cc.get("ephemeral_1h_input_tokens", 0)
        cw = u.get("cache_creation_input_tokens", 0)
        cw5 = cw - cw1h
        c.update(
            inp=u.get("input_tokens", 0), cw=cw, cr=u.get("cache_read_input_tokens", 0), out=u.get("output_tokens", 0),
            thinking=(u.get("output_tokens_details") or {}).get("thinking_tokens", 0),
        )
        c["context"] = c["inp"] + c["cw"] + c["cr"]
        c["cost_turn"] = (c["inp"] * p["inp"] + c["cr"] * p["cr"] + c["out"] * p["out"]) / 1e6
        c["cost_cw"] = (cw5 * p["cw5"] + cw1h * p["cw1h"]) / 1e6
        tools = [tool_use[t] for t in c["tools"] if t in tool_use]
        c["label"] = tools[0]["label"] if tools else ("final chat reply" if i == len(keys) - 1 else "reasoning / text only")
        if any(t.get("retry") for t in tools):
            c["label"] += " (retry)"
        # A batched call fans out to several substeps: split its own cost evenly per tool call, and the
        # cache write it causes on the next call by each tool's result size.
        c["alloc"] = shares([(t["label"], 1) for t in tools]) or [(c["label"], 1.0)]
        c["result_alloc"] = shares([(t["label"], max(t["result_chars"], 1)) for t in tools]) or [(c["label"], 1.0)]
        c["step"] = step_at(c["ts"]) or (tools[0]["step"] if tools else None) or (
            "after endedAt (log, reply)" if steps and c["ts"] > steps[-1][2] else "outside step windows")
        c["cw_label"] = prev_label
        c["cw_alloc"] = prev_alloc
        c["tool_names"] = [short_tool(t["name"]) for t in tools]
        after_compact = any(0 <= (c["ts"] - x["ts"]).total_seconds() < 120 and not x.get("rebuilt") for x in compactions)
        if after_compact:
            for x in compactions:
                if 0 <= (c["ts"] - x["ts"]).total_seconds() < 120:
                    x["rebuilt"] = True
            c["cw_label"] = "compaction: re-cache summary"
            c["cw_alloc"] = [(c["cw_label"], 1.0)]
        prev_label = c["label"]
        prev_alloc = c["result_alloc"]
        if i:
            c["model_latency"] = None
            prev_tools = calls[keys[i - 1]]["tools"]
            last_result = max((tool_result[t][0] for t in prev_tools if t in tool_result), default=None)
            if last_result:
                c["model_latency"] = (c["ts"] - last_result).total_seconds()
    for x in compactions:
        p = price(DEFAULT_MODEL)
        x["cost"] = (x["pre"] * p["cr"] + x.get("summary_tokens", 0) * p["out"]) / 1e6
    return calls, tool_use, compactions


def stamp_of(path):
    return re.search(r'(\d{8}-\d{6})', path).group(1)


class Skip(Exception):
    pass


def resolve_response(resp):
    """Large tool results are kept as '... saved to <file>'; read that file only when it is an allowed .txt."""
    m = re.search(r'saved to:?\s*(\S+?\.txt)', resp or "")
    path = safe_saved_txt(m.group(1), _DETAILS_PATH) if m else None
    if not path:
        return resp
    body = open(path, encoding='utf-8').read()
    try:
        j = json.loads(body)
        if isinstance(j, list) and j and all(isinstance(b, dict) and b.get('type') == 'text' for b in j):
            body = ''.join(b.get('text', '') for b in j)
    except ValueError:
        pass
    return body


def _json(resp):
    try:
        j = json.loads(resp)
    except ValueError:
        return None
    if isinstance(j, list) and j and all(isinstance(b, dict) and b.get('type') == 'text' for b in j):
        return _json(''.join(b.get('text', '') for b in j))
    return j


def count_objects(tool, resp, status):
    """Objects a query fetched: matched (server total) and returned (in this page), plus aggregation buckets."""
    out = {'matched': None, 'returned': None, 'text': ''}
    j = _json(resp) if resp else None
    if status != 'ok' or j is None:
        reason = re.sub(r'\s+', ' ', resp or 'no response recorded').strip()[:120]
        out.update(matched=0, returned=0, text=f'0 objects (failed: {reason})' if status != 'ok' else f'unparsed response: {reason}')
        if status == 'ok':
            out.update(matched=None, returned=None)
        return out
    if tool == 'search_assets' and isinstance(j, dict):
        summ = j.get('summary') or {}
        res = j.get('results') or []
        out['matched'] = summ.get('total_matches', len(res)); out['returned'] = len(res)
        parts = [f'matched {out["matched"]:,}', f'returned {len(res):,}']
        rng = summ.get('current_range')
        if rng: parts.append(f'range {rng.get("start")}..{rng.get("end")}')
        for agg in j.get('aggregations') or []:
            b = agg.get('buckets') or []
            top3 = ', '.join(f'{x.get("key")}={x.get("count", 0):,}' for x in b[:3])
            parts.append(f'agg {agg.get("field")}: {len(b)} buckets, sum {sum(x.get("count", 0) for x in b):,}' + (f' ({top3}{", …" if len(b) > 3 else ""})' if b else ''))
        out['text'] = ' · '.join(parts)
    elif tool == 'get_asset_details' and isinstance(j, dict):
        r = j.get('result') if isinstance(j.get('result'), dict) else j
        out.update(matched=1, returned=1, text=f'1 object ({r.get("classType", "?")} "{r.get("name", "?")}")')
    elif isinstance(j, list):
        out.update(matched=len(j), returned=len(j), text=f'{len(j):,} objects')
    elif isinstance(j, dict):
        lst = next((v for v in j.values() if isinstance(v, list)), None)
        if lst is not None:
            total = j.get('total') or j.get('totalCount') or (j.get('summary') or {}).get('total_matches') or len(lst)
            out.update(matched=total, returned=len(lst), text=f'matched {total:,} · returned {len(lst):,}')
        else:
            extra = f' (status: {j["status"]})' if 'status' in j else ''
            out.update(matched=0, returned=0, text=f'0 objects{extra}')
    return out


def req_summary(tool, args):
    """One-line digest of the query arguments."""
    if tool != 'search_assets':
        return json.dumps(args, ensure_ascii=False)[:300]
    p = []
    if 'mode' in args: p.append(f'mode={args["mode"]}')
    if 'query' in args:
        v = str(args['query']); p.append(f'query={(v[:90] + "…") if len(v) > 90 else v!r}')
    for k, v in (args.get('filterSpec') or {}).items():
        if isinstance(v, list):
            shown = ', '.join(str(x) for x in v[:3]) + (', …' if len(v) > 3 else '')
            p.append(f'{k}[{len(v)}]=({shown})' if len(v) > 1 else f'{k}={shown}')
        else:
            p.append(f'{k}={json.dumps(v, ensure_ascii=False)[:60]}')
    for k, v in args.items():
        if k not in ('mode', 'query', 'filterSpec'):
            p.append(f'{k}={json.dumps(v, ensure_ascii=False)[:80]}')
    return ' · '.join(p) or json.dumps(args, ensure_ascii=False)[:300]


SECRET = re.compile(
    r"(?:"
    r"eyJ[\w-]{8,}(?:\.[\w-]{8,}){1,2}"
    r"|(?i:ids-session-id|user[_-]session)[\"'\s:=]+[^\s\"',}]+"
    r"|(?i:bearer)\s+[\w.+/=-]{8,}"
    r"|(?i:api[_-]?key)[\"'\s:=]+[^\s\"',}]+"
    r"|(?i:authorization|cookie|set-cookie)[\"'\s:=]+[^\s\"',}]+(?:\s+[A-Za-z0-9+/=]{8,})?"
    r"|(?i:password|client_secret|access_token|refresh_token)[\"'\s:=]+[^\s\"',}]+"
    r"|(?i:[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,})"
    r"|(?i:basic)\s+[A-Za-z0-9+/=]{8,}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"
    r")"
)


def _write_ts(transcript, name):
    """When the details log `name` was written: the first transcript row (tool call or tool result) that names it.

    Streams the file once and parses only lines that contain the name."""
    with open(transcript, encoding='utf-8', errors='replace') as fh:
        for line in fh:
            if name not in line:
                continue
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get('type') in ('assistant', 'user') and r.get('timestamp') and not r.get('isCompactSummary'):
                c = (r.get('message') or {}).get('content')
                if isinstance(c, list) and name in json.dumps(c, ensure_ascii=False):
                    return ts(r['timestamp'])
    return None

def read_meta(details):
    """read_details, tolerant of older details-log formats; recovers session / start / end from transcripts."""
    try:
        meta = read_details(details)
    except ValueError:  # older Timing format (time-only step windows)
        text = open(details, encoding='utf-8').read()
        m = re.search(r'session ([0-9a-f-]{36})', text)
        meta = {'steps': [], 'session': m.group(1) if m else None, 'start': None, 'end': None}
        t = text.split('## Timing', 1)[-1]
        m = re.search(r'^startedAt:\s*(\d{4}-\S+)', t, re.M); meta['start'] = m.group(1) if m else None
        m = re.search(r'^endedAt:\s*(\d{4}-\S+)', t, re.M); meta['end'] = m.group(1) if m else None
        m = re.search(r'^skill:\s*(.+)$', text, re.M); meta['skill'] = m.group(1).strip() if m else 'ai-ready-data-intelligence'
    meta['inferred'] = []
    name = os.path.basename(details)
    stamp = datetime.datetime.strptime(stamp_of(details), '%Y%m%d-%H%M%S').replace(tzinfo=datetime.timezone.utc)
    transcript = find_transcript(meta['session']) if meta.get('session') else None
    if not transcript:
        # The model usually does not know its session id, so find the transcript that wrote the log. Only transcripts
        # touched since an hour before the stamp can have; each is streamed once. The writer names the log first;
        # a later session that only reads it names it later, so the earliest mention wins.
        best = None
        since = stamp.timestamp() - 3600
        for f in iter_transcripts(current_project_only=True):
            try:
                if os.path.getmtime(f) < since:
                    continue
            except OSError:
                continue
            w = _write_ts(f, name)
            if w and abs((w - stamp).total_seconds()) < 3600 and (best is None or w < best[0]):
                best = (w, f)
        if not best:
            raise Skip('no session transcript for this project names the details log within an hour of the run stamp (set session: to a transcript id, or the host has no transcript)')
        transcript = best[1]; meta['session'] = os.path.basename(transcript)[:-6]
        meta['inferred'].append('session (transcript that wrote the details log)')
    meta['transcript'] = transcript
    if not meta.get('start') or not meta.get('end'):
        rows = load(transcript)
        w = _write_ts(transcript, name) or stamp
        if not meta.get('end'):
            meta['end'] = w.strftime('%Y-%m-%dT%H:%M:%SZ'); meta['inferred'].append('endedAt (details-log write)')
        if not meta.get('start'):
            prompts = [ts(r['timestamp']) for r in rows if r.get('type') == 'user' and isinstance((r.get('message') or {}).get('content'), str)
                       and not r.get('isCompactSummary') and r.get('timestamp') and ts(r['timestamp']) < w]
            mcp = sorted(ts(r['timestamp']) for r in rows if r.get('type') == 'assistant' and r.get('timestamp') and ts(r['timestamp']) < w and any(
                c.get('type') == 'tool_use' and is_skill_mcp(c.get('name', '')) for c in (r.get('message') or {}).get('content') or []))
            # run start = latest real user prompt that was followed by catalog queries before the details log was written
            cand = [p for p in prompts if any(p < t for t in mcp)]
            meta['start'] = (cand[-1] if cand else (prompts[-1] if prompts else w)).strftime('%Y-%m-%dT%H:%M:%SZ')
            meta['inferred'].append('startedAt (latest user prompt followed by catalog queries before the details-log write)')
    return meta


def attribute(details):
    """The one time / idle / token / cost attribution for a run."""
    meta = read_meta(details)
    transcript = meta['transcript']
    rows = load(transcript)
    sub_rows = []
    sub_dir = os.path.join(transcript[:-6], "subagents")
    if os.path.isdir(sub_dir) and not os.path.islink(sub_dir) and _under(sub_dir, os.path.dirname(transcript)):
        for name in os.listdir(sub_dir):
            if not name.endswith(".jsonl"):
                continue
            path = os.path.join(sub_dir, name)
            if os.path.islink(path) or not os.path.isfile(path) or not _under(path, sub_dir):
                continue
            sub_rows += load(path)
    if not meta.get('start'):
        raise Skip('no Timing startedAt in the details log')
    start = ts(meta['start']); ended = ts(meta['end']) if meta.get('end') else start

    # Run end = last assistant message before the next real user prompt after endedAt (the final chat reply).
    next_prompt = None
    for r in rows:
        if is_prompt(r) and ts(r['timestamp']) > ended:
            next_prompt = ts(r['timestamp']); break
    next_prompt = next_prompt or datetime.datetime.now(datetime.timezone.utc)
    if not meta['steps']:
        meta['steps'] = [('run (no step windows in details log)', start, ended)]
    finish = max((ts(r['timestamp']) for r in rows if r.get('type') == 'assistant' and r.get('timestamp') and ts(r['timestamp']) < next_prompt), default=ended)

    steps = list(meta['steps']) + ([('7. observability file + final chat reply', ended, finish)] if finish > ended else [])
    calls, tool_use, compactions = analyze(rows, start, next_prompt, steps, sub_rows)
    # classify() labels any read of report-json.md / a prior report as rendering; outside step 6 it was a style reference read.
    RENDER = '6. render HTML + details log'; REF = 'read report-json.md / prior report (reference)'
    def fix(label, st): return REF if label == RENDER and not (st or '').startswith(('6', '7')) else label
    for tu in tool_use.values(): tu['label'] = fix(tu.get('label'), tu.get('step'))
    # Step windows are written by the model and can be off by a call; a numbered substep label ("3a. ask A", "0b. ...")
    # names its own step, so it wins over the window.
    by_num = {n.split('.')[0]: n for n, _, _ in steps}
    for tu in tool_use.values():
        m = re.match(r'^(\d+)([a-z]?)\.', tu.get('label') or '')
        if m:
            tu['step'] = by_num.get(m.group(1) + m.group(2)) or by_num.get(m.group(1)) or tu.get('step')
    for c in calls.values():
        c['alloc'] = [(fix(l, tool_use[c['tools'][0]].get('step') if c['tools'] and c['tools'][0] in tool_use else None), w) for l, w in c['alloc']]

    # Tool results (timestamps) and user-question idle.
    results = {}
    for r in rows + sub_rows:
        c = (r.get('message') or {}).get('content')
        if r.get('type') == 'user' and isinstance(c, list):
            for b in c:
                if b.get('type') == 'tool_result':
                    results[b['tool_use_id']] = ts(r['timestamp'])

    def step_of(t):
        for n, s, e in steps:
            if s <= t <= e: return n
        return steps[-1][0] if t > steps[-1][2] else steps[0][0]

    # ---- time attribution: model time (gap before a call) + tool time (call -> last result)
    sec = collections.defaultdict(float)     # (step, substep) -> active seconds
    idle = collections.defaultdict(float)    # (step, substep) -> user-wait seconds
    tok = collections.defaultdict(float)     # (step, substep) -> tokens
    cost = collections.defaultdict(float)
    tools_of = collections.defaultdict(list) # (step, substep) -> tool_use ids
    keys = list(calls); prev_end = start
    for i, k in enumerate(keys):
        c = calls[k]; tids = [t for t in c['tools'] if t in tool_use]
        if c['sub']:  # subagent calls run inside the parent's Agent tool time: count their tokens and queries, not their time
            st = step_of(c['ts'])
            tok[(st, 'subagent')] += c['inp'] + c['cr'] + c['out'] + c['cw']; cost[(st, 'subagent')] += c['cost_turn'] + c['cost_cw']
            for t in tids:
                tools_of[(tool_use[t].get('step') or st, tool_use[t]['label'])].append(t)
            continue
        gap = (c['ts'] - prev_end).total_seconds()
        for x in compactions:  # compaction wall time inside the gap
            if prev_end <= x['ts'] <= c['ts']:
                d = min(x['ms'] / 1000.0, gap); gap -= d; sec[(step_of(x['ts']), 'context compaction')] += d
        alloc = c['alloc']
        for label, w in alloc:
            st = step_of(c['ts']) if not tids else (tool_use[tids[0]].get('step') or step_of(c['ts']))
            sec[(st, label)] += max(gap, 0) * w
            tok[(st, label)] += (c['inp'] + c['cr'] + c['out']) * w
            cost[(st, label)] += c['cost_turn'] * w
        for label, w in c['cw_alloc']:
            st = step_of(c['ts'])
            tok[(st, label)] += c['cw'] * w; cost[(st, label)] += c['cost_cw'] * w
        end_i = c['ts']
        if tids:
            # Streaming the message up to its last tool_use block is model time; tool time starts there.
            t0 = max(c['ts'], max(tool_use[t]['ts'] for t in tids))
            gen = (t0 - c['ts']).total_seconds()
            for label, w in alloc:
                st = tool_use[tids[0]].get('step') or step_of(c['ts'])
                sec[(st, label)] += gen * w
            lat = {t: max(((results.get(t) or t0) - t0).total_seconds(), 0) for t in tids}
            wall = max(lat.values()); tot = sum(lat.values()) or 1
            for t in tids:
                tu = tool_use[t]; key = (tu.get('step') or step_of(tu['ts']), tu['label'])
                tools_of[key].append(t)
                share = wall * lat[t] / tot
                (idle if is_user_question(tu['name']) else sec)[key] += share
            end_i = max([c['ts']] + [results[t] for t in tids if t in results])
        prev_end = end_i
    # tail: last call to finish
    if finish > prev_end:
        sec[(steps[-1][0], 'final chat reply')] += (finish - prev_end).total_seconds()
    for x in compactions:
        key = (step_of(x['ts']), 'context compaction'); tok[key] += x['pre'] + x.get('summary_tokens', 0); cost[key] += x['cost']

    cal = (finish - start).total_seconds()
    idle_total = sum(idle.values())
    net = cal - idle_total
    tok_total = sum(tok.values()); cost_total = sum(cost.values())
    active_sum = sum(sec.values())
    return dict(meta=meta, rows=rows, sub_rows=sub_rows, start=start, ended=ended, finish=finish, steps=steps, calls=calls, tool_use=tool_use,
                compactions=compactions, results=results, step_of=step_of, sec=sec, idle=idle, tok=tok, cost=cost, tools_of=tools_of,
                cal=cal, idle_total=idle_total, net=net, tok_total=tok_total, cost_total=cost_total, active_sum=active_sum)



TH = dict(
    slow_call_s=_env_number("OBS_SLOW_CALL_S", 10),
    step_median_x=_env_number("OBS_STEP_MEDIAN_X", 2),
    max_cost=_env_number("OBS_MAX_COST", 6),
    big_result_tok=_env_number("OBS_BIG_RESULT_TOK", 20000, int),
    body_lines=_env_number("OBS_BODY_LINES", 40, int),
    large_result_tok=_env_number("OBS_LARGE_RESULT_TOK", 2000, int),
    heavy_out_tok=_env_number("OBS_HEAVY_OUT_TOK", 5000, int),
    lean_prefix_tok=_env_number("OBS_LEAN_PREFIX_TOK", 20000, int),
)

SECRETS = [SECRET]

# Measure id -> classify() substep label prefixes that produced its evidence.
MEASURE_LABELS = {
    "catalog-coverage": ("1. topology", "2.1"),
    "catalog-freshness-sla": ("2.2",),
    "metadata-completeness": ("2.3", "2.1/2.3"),
    "policy-coverage": ("2.4",),
    "unstructured-index": ("2.5",),
    "classification-measure": ("2.6",),
    "data-quality-score": ("2.7",),
    "glossary-coverage": ("2.8",),
    "lineage-coverage": ("2.9",),
    "process-coverage": ("2.10",),
    "semantic-grounding": ("2.11",),
    "pipeline-uptime": ("12.",),
    "eval-coverage": ("3e.",),
}
LADDER = [(80, "Optimized"), (60, "Managed"), (40, "Defined"), (20, "Ad hoc"), (0, "Absent")]


# ---------------------------------------------------------------- helpers


def redact(s):
    return SECRETS[0].sub("[REDACTED]", str(s))


def cell(s, n=None):
    s = re.sub(r"\s+", " ", redact(s)).strip().replace("|", "\\|")
    return s if n is None or len(s) <= n else s[: n - 1] + "…"


def hms(s):
    s = int(round(s or 0))
    return f"{s // 3600}h {s % 3600 // 60}m {s % 60}s" if s >= 3600 else f"{s // 60}m {s % 60}s"


def clock(d):
    return d.astimezone(datetime.timezone.utc).strftime("%H:%M:%S")


def usd(x):
    return f"${x:,.4f}"


def pctl(v, q):
    v = sorted(x for x in v if x is not None)
    return v[min(len(v) - 1, int(round(q * (len(v) - 1))))] if v else None


def ladder(v):
    return next(name for floor, name in LADDER if (v or 0) >= floor)


def text_of(content):
    """Tool-result content (string or list of blocks) as plain text."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in content)
    return json.dumps(content, ensure_ascii=False)


def compact_json(v, ind=0):
    """Indented JSON with lists of scalars kept on one line."""
    pad = "  " * ind
    if isinstance(v, dict) and v:
        items = [f'{pad}  {json.dumps(k, ensure_ascii=False)}: {compact_json(x, ind + 1).lstrip()}' for k, x in v.items()]
        return pad + "{\n" + ",\n".join(items) + "\n" + pad + "}"
    if isinstance(v, list) and v and any(isinstance(x, (dict, list)) for x in v):
        return pad + "[\n" + ",\n".join(compact_json(x, ind + 1) for x in v) + "\n" + pad + "]"
    return pad + json.dumps(v, ensure_ascii=False)


def body(s, lines=None):
    """Pretty-print JSON bodies, trim to N lines of at most 300 chars."""
    s = redact(s or "").strip()
    try:
        s = compact_json(json.loads(s))
    except ValueError:
        pass
    out = [ln if len(ln) <= 300 else ln[:299] + "…" for ln in s.splitlines()]
    n = lines or TH["body_lines"]
    return "\n".join(out[:n] + ([f"… [{len(out) - n} more lines; full body in the session transcript by toolUseId]"] if len(out) > n else []))


def cause_of(err):
    e = err.lower()
    for pat, why in [
        (r"status code '-1'", "Backend search failed transiently (HTTP 422, upstream status -1); usually an NL-search timeout. Retrying the same request normally succeeds."),
        (r"parameters aren't valid|received invalid value", "The MCP tool schema rejected an argument before the request was sent (client-side validation)."),
        (r"not allowed\. must be one of", "The backend rejected a parameter value that is not in its allowed list (HTTP 422)."),
        (r"\b401\b|unauthori[sz]ed|expired", "Authentication failed or the session token expired; reconnect the MCP server."),
        (r"\b403\b|forbidden", "Permission denied for this org / user (HTTP 403)."),
        (r"\b429\b|rate limit|too many", "Rate limited (HTTP 429); back off and retry."),
        (r"\b50[0234]\b|bad gateway|unavailable", "Server-side error (HTTP 5xx); retry after a short backoff."),
        (r"timed? ?out|etimedout|econnreset|socket hang", "Network timeout or reset between the MCP client and the server."),
        (r"\b404\b|not found", "The asset or endpoint was not found (HTTP 404)."),
    ]:
        if re.search(pat, e):
            return why
    return "Unclassified failure; read the error body below."


def diff_inputs(a, b):
    """Short description of how request b differs from request a."""
    a, b = a or {}, b or {}
    out = []
    for k in sorted(set(a) | set(b)):
        x, y = a.get(k), b.get(k)
        if x == y:
            continue
        if isinstance(x, str) and isinstance(y, str):  # show where the strings diverge
            i = next((n for n, (p, q) in enumerate(zip(x, y)) if p != q), min(len(x), len(y)))
            x, y = ("…" if i > 20 else "") + x[max(0, i - 20):i + 50], ("…" if i > 20 else "") + y[max(0, i - 20):i + 50]
            out.append(f"`{k}`: {cell(json.dumps(x, ensure_ascii=False))} → {cell(json.dumps(y, ensure_ascii=False))}")
        else:
            out.append(f"`{k}`: {cell(json.dumps(x, ensure_ascii=False), 80)} → {cell(json.dumps(y, ensure_ascii=False), 80)}")
    return "; ".join(out) or "identical request"


def report_json(html):
    if not html or not os.path.exists(html):
        return None
    m = re.search(r'<script[^>]*id="report-data"[^>]*>(.*?)</script>', open(html, encoding="utf-8").read(), re.S)
    try:
        return json.loads(m.group(1)) if m else None
    except ValueError:
        return None


def details_field(text, key):
    m = re.search(rf"^{re.escape(key)}:\s*(.+)$", text, re.M)
    return m.group(1).strip() if m else None


def details_measures(text):
    """Details-log `### n. Name` blocks -> {lower name: block text}."""
    sec = text.split("## Measures", 1)[-1].split("\n## ", 1)[0]
    out = {}
    for blk in re.split(r"^### ", sec, flags=re.M)[1:]:
        name = re.sub(r"^\d+\.\s*", "", blk.splitlines()[0]).strip().lower()
        out[name] = blk
    return out


def history(stamp, folder):
    """Earlier runs from the metrics line of past observability files: [{stamp, net, tokens, cost, steps{num: active}}]."""
    runs = []
    for f in sorted(glob.glob(os.path.join(folder, "ai-ready-data-intelligence-observability-*.md"))):
        m = re.search(r"(\d{8}-\d{6})", os.path.basename(f))
        if not m or m.group(1) >= stamp:
            continue
        line = re.search(r"^<!-- metrics: (\{.*\}) -->$", open(f, encoding="utf-8").read(), re.M)
        try:
            runs.append(dict(json.loads(line.group(1)), stamp=m.group(1)))
        except (AttributeError, ValueError):
            continue
    return runs


# ---------------------------------------------------------------- token reduction


def token_savings(A):
    """Lifetime cost of what entered the main context, and quantified ways to cut it.

    Everything added to the context is cache-written once, then cache-read by every later main call until the next
    compaction. A call's cache write is split over what the previous main call added (its tool results by size, and
    its own output). Returns (items, opportunities, reconciliation)."""
    calls, tool_use, comp = A["calls"], A["tool_use"], A["compactions"]
    mc = sorted((c for c in calls.values() if not c["sub"]), key=lambda c: c["ts"])
    if not mc:
        return [], [], None
    cuts = sorted(x["ts"] for x in comp)
    seg = [sum(1 for x in cuts if x <= c["ts"]) for c in mc]
    later = [sum(1 for j in range(i + 1, len(mc)) if seg[j] == seg[i]) for i in range(len(mc))]
    items = {}

    def add(key, **kw):
        items[key] = dict(kw, ptok=kw["tokens"] * (kw["reads"] + 1))

    c0, p0 = mc[0], price(mc[0]["model"])
    add("prefix", kind="start", label="context at run start (system prompt, tool lists, earlier conversation)", tid=None, ts=c0["ts"],
        tokens=c0["context"], reads=later[0],
        cost=c0["cost_cw"] + (c0["inp"] * p0["inp"] + c0["cr"] * p0["cr"] + c0["context"] * p0["cr"] * later[0]) / 1e6)
    miss = []  # (call, cache write, expected tokens added, gap s, previous call)
    for i in range(1, len(mc)):
        c, prev, p = mc[i], mc[i - 1], price(mc[i]["model"])
        if not c["cw"]:
            continue
        unit = c["cost_cw"] / c["cw"] + p["cr"] * later[i] / 1e6
        if c["cw_label"].startswith("compaction") or seg[i] != seg[i - 1]:
            add(("rebuild", i), kind="rebuild", label="re-cache after compaction (most of the start context + summary + re-attached files)", tid=None, ts=c["ts"],
                tokens=c["cw"], reads=later[i], cost=c["cw"] * unit)
            continue
        parts = [(("tool", t), tool_use[t]["result_chars"] / 4) for t in prev["tools"] if t in tool_use] + [(("out", i - 1), prev["out"])]
        est = sum(v for _, v in parts)
        gap = (c["ts"] - prev["ts"]).total_seconds()
        if c["cw"] > 2 * 1.7 * est + 5000:  # cache writes run ~1.5–1.7× the chars/4 estimate
            miss.append((c, c["cw"], 1.7 * est, gap, prev))
        for key, v in parts:
            share = c["cw"] * (v / est if est else (1.0 if key[0] == "out" else 0))
            if not share:
                continue
            if key[0] == "tool":
                t = tool_use[key[1]]
                add(key, kind="tool", label=t["label"], tid=key[1], ts=t["ts"], tokens=share, reads=later[i], cost=share * unit, t=t)
            else:
                add(key, kind="out", label=f"model output · {prev['label']}", tid=None, ts=prev["ts"], tokens=share, reads=later[i], cost=share * unit, c=prev, i=i - 1)

    opps = []

    def opp(name, evidence, stake, saving, assumption, fix, stake_tok=0):
        if stake > 0.0005:
            opps.append(dict(name=name, evidence=evidence, stake=stake, saving=min(saving, stake), assumption=assumption, fix=fix,
                             tok=round(stake_tok * min(saving, stake) / stake) if stake else 0))

    def top(its, n=3):
        return "; ".join(f"{cell(x['label'], 45)} {x['tokens']:,.0f} tok ×{x['reads'] + 1} reads {usd(x['cost'])}" + (f" `{x['tid']}`" if x.get("tid") else "")
                         for x in sorted(its, key=lambda x: -x["cost"])[:n])

    # 1. fixed start context: system prompt + tool / agent / skill lists of every enabled plugin and MCP server
    first = next((r for r in A["rows"] if r.get("type") == "assistant" and (r.get("message") or {}).get("usage")), None)
    u = (first or {}).get("message", {}).get("usage", {})
    sys0 = min(u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0) + u.get("cache_read_input_tokens", 0) or c0["context"], c0["context"])
    n_main = len(mc)
    per_tok = (p0["cr"] * n_main + p0["cw5"] * (1 + len(comp))) / 1e6  # written again after each compaction
    lean = TH["lean_prefix_tok"]
    opp("Fixed start context (system prompt, plugin / MCP tool and agent lists)",
        f"the session's first API call already carried {sys0:,} tokens before any work; all {n_main} main calls re-read it"
        + (f" and it was written again after each of {len(comp)} compaction(s)" if comp else "") + " "
        f"({usd(10000 * per_tok)} per 10k tokens of prefix in this run)",
        sys0 * per_tok, max(sys0 - lean, 0) * per_tok, f"a lean session starts near {lean:,} tokens (OBS_LEAN_PREFIX_TOK)",
        "Disable plugins and MCP servers this run does not use. This skill needs catalog asset search and a completed-job monitor.",
        sys0 * (n_main + 1 + len(comp)))
    carried = c0["context"] - sys0
    if carried > 5000:
        cost = carried * p0["cr"] * (later[0] + 1) / 1e6
        opp("Earlier conversation carried into the run",
            f"the run started with {c0['context']:,} tokens in context, {carried:,} of them from earlier turns of this session; re-read by {later[0] + 1} calls and pushes compaction sooner",
            cost, cost, "all of it is avoidable", "Start the skill in a fresh session.", carried * (later[0] + 1))

    # the same file read twice (re-reads after a compaction are a cost of the compaction)
    seen, dup, dup_after = {}, [], []
    for i, c in enumerate(mc):
        for t in c["tools"]:
            tu = tool_use.get(t)
            if not tu or tu["name"] != "Read" or tu["error"]:
                continue
            k = json.dumps({x: (tu["input"] or {}).get(x) for x in ("file_path", "offset", "limit")}, sort_keys=True)
            if k in seen and ("tool", t) in items:
                (dup if seen[k] == seg[i] else dup_after).append(items[("tool", t)])
            seen[k] = seg[i]
    # 2. compaction: summary call + re-caching the start context and summary + re-reading dropped files
    if comp:
        reb = [x for x in items.values() if x["kind"] == "rebuild"]
        premium = sum(x["tokens"] * (p0["cw5"] - p0["cr"]) for x in reb) / 1e6
        cc = sum(x["cost"] for x in comp)
        peak = max(c["context"] for c in mc)
        opp("Context compaction",
            f"{len(comp)} compaction(s) (peak context {peak:,} tok); summarising cost {usd(cc)}, re-caching {sum(x['tokens'] for x in reb):,.0f} tok afterwards"
            + (f"; {len(dup_after)} file(s) re-read because the compaction dropped them: {top(dup_after)}" if dup_after else ""),
            cc + sum(x["cost"] for x in reb + dup_after), cc + premium + sum(x["cost"] for x in dup_after),
            "without compaction the summary call, the cache-write premium on the rebuild and the re-reads go away",
            "Keep peak context below the limit: apply the result-size fixes below, start fresh, and run long catalog sweeps in a subagent that returns only the counts.",
            sum(x["pre"] + x.get("summary_tokens", 0) for x in comp) + sum(x["ptok"] for x in reb + dup_after))

    # 3. large results: reference / file reads vs catalog and other tool results
    big = [x for x in items.values() if x["kind"] == "tool" and x["t"]["result_chars"] / 4 > TH["large_result_tok"] and not x["t"]["error"]]
    keep = 500  # tokens a targeted read or summary would still add
    for name, sel, fix in [
        ("Large file / reference reads", lambda x: x["t"]["name"] == "Read",
         "Read only the section a step needs: `rg -n '^## ' <file>` for the headings, then `Read` with `offset` / `limit`; "
         "or move per-step detail into smaller reference files."),
        ("Large catalog / tool results", lambda x: x["t"]["name"] != "Read",
         "Ask for counts, not pages (`size=1` and read the total, or aggregations); when a page is needed, let a script parse the saved result "
         "(`jq` / `python3` on the saved file) and print only the numbers; for Bash, print a summary (`| tail`, `wc -l`, `jq`)."),
    ]:
        its = [x for x in big if sel(x)]
        if its:
            stake = sum(x["cost"] for x in its)
            sav = sum(x["cost"] * (1 - keep / (x["t"]["result_chars"] / 4)) for x in its)
            opp(name, f"{len(its)} result(s) over {TH['large_result_tok']:,} tok, {sum(x['tokens'] for x in its):,.0f} tok cached; top: {top(its)}",
                stake, sav, f"each would add ~{keep} tok instead (OBS_LARGE_RESULT_TOK)", fix, sum(x["ptok"] for x in its))

    if dup:
        stake = sum(x["cost"] for x in dup)
        opp("Same file read again",
            f"{len(dup)} repeat read(s) while the first copy was still in context; top: {top(dup)}",
            stake, sum(x["cost"] for x in dup), "fully avoidable",
            "Read each reference once per run and keep the needed values in the working notes; do not re-read SKILL.md or references after they are loaded.",
            sum(x["ptok"] for x in dup))

    # 5. heavy output turns
    heavy = [(i, c) for i, c in enumerate(mc) if c["out"] > TH["heavy_out_tok"]]
    if heavy:
        rows_, stake = [], 0.0
        for i, c in heavy:
            life = items.get(("out", i), {}).get("cost", 0)
            cst = c["out"] * price(c["model"])["out"] / 1e6 + life
            stake += cst
            writes = [tool_use[t] for t in c["tools"] if t in tool_use and tool_use[t]["name"] in ("Write", "Edit")]
            what = ", ".join(f"{tu['name']} {os.path.basename(str((tu['input'] or {}).get('file_path', '')))} ({len(json.dumps(tu['input'] or {})):,} chars)" for tu in writes)
            rows_.append(f"{clock(c['ts'])} {c['out']:,} out tok {usd(cst)} · {what or cell(c['label'], 50)}")
        scripted = any(re.search(r"\.(py|html|js|sh)\b", r) for r in rows_)
        opp("Heavy output turns (model writing long files or text)",
            f"{len(heavy)} turn(s) over {TH['heavy_out_tok']:,} output tok: " + "; ".join(rows_[:3]),
            stake, 0.8 * stake, "a fixed script / template leaves ~20% of the output (the data itself)",
            ("Ship the code in the skill (for example `scripts/render.py` that copies the template and substitutes the `#report-data` JSON) and run it; "
             "the model then writes only the data. " if scripted else "")
            + "Keep the details log and the chat reply to the fields the format asks for.",
            sum(c["out"] for _, c in heavy) + sum(items.get(("out", i), {}).get("ptok", 0) for i, _ in heavy))

    # 6. failed calls: the turn that made them + their error bodies carried in context
    fails = [(c, t) for c in mc for t in c["tools"] if t in tool_use and tool_use[t]["error"]]
    if fails:
        stake = sum(c["cost_turn"] / max(len(c["tools"]), 1) + items.get(("tool", t), {}).get("cost", 0) for c, t in fails)
        causes = collections.Counter(cause_of(tool_use[t].get("body", "")).split(";")[0].split(" (")[0] for _, t in fails)
        opp("Failed tool calls",
            f"{len(fails)} failed call(s): " + "; ".join(f"{cell(tool_use[t]['label'], 40)} `{t}`" for _, t in fails[:3])
            + " · causes: " + "; ".join(f"{k} ×{v}" for k, v in causes.most_common()),
            stake, stake, "all of it is avoidable when the request is valid first time",
            "Fix the request per the causes in section 2 (schema-valid parameter names and values); for transient backend failures retry once, in the same batch as the next calls.",
            sum(c["context"] / max(len(c["tools"]), 1) + items.get(("tool", t), {}).get("ptok", 0) for c, t in fails))

    # 7. cache misses: a cache write far above what was added, not after a compaction
    if miss:
        sav, ev = 0.0, []
        for c, cw, est, gap, prev in miss:
            p = price(c["model"])
            s = (cw - est) * (c["cost_cw"] / cw - p["cr"]) / 1e6
            sav += s
            why = f"{gap:.0f}s since the previous call (cache TTL 5 min)" if gap > 300 else (
                "previous turn loaded tool schemas (a schema lookup changes the prompt prefix)" if any(is_schema_lookup(n) for n in prev.get("tool_names", [])) else "prompt prefix changed")
            ev.append(f"{clock(c['ts'])} wrote {cw:,} tok vs ~{est:,.0f} added ({why})")
        opp("Cache misses (context written again instead of read)", f"{len(miss)} call(s): " + "; ".join(ev[:3]), sav, sav,
            "the excess cache write would have been a cache read",
            "Avoid pauses over 5 minutes mid-run (answer the input questions promptly, or batch all questions into one prompt); "
            "load deferred tool schemas once at the start instead of between steps.",
            sum(cw - est for _, cw, est, _, _ in miss))

    # 8. serial single catalog calls that could have been one parallel batch
    serial = []
    for i in range(1, len(mc)):
        a, b = mc[i - 1], mc[i]
        ta, tb = [tool_use[t] for t in a["tools"] if t in tool_use], [tool_use[t] for t in b["tools"] if t in tool_use]
        if len(ta) == len(tb) == 1 and ta[0]["name"].startswith("mcp__") and tb[0]["name"].startswith("mcp__") and ta[0]["label"] == tb[0]["label"] and not ta[0]["error"]:
            serial.append(b)
    if serial:
        stake = sum(c["cr"] * price(c["model"])["cr"] / 1e6 for c in serial)
        labels = collections.Counter(c["label"] for c in serial)
        opp("Serial catalog calls in the same substep",
            f"{len(serial)} call(s) each re-read the whole context for one query: " + ", ".join(f"{cell(k, 40)} ×{v}" for k, v in labels.most_common(3)),
            stake, stake, "one parallel batch re-reads the context once",
            "Send independent catalog calls of a substep in one message (parallel tool calls); only chain calls whose input needs the previous result.",
            sum(c["cr"] for c in serial))

    # 9. thinking
    think = sum(c["thinking"] for c in mc)
    out = sum(c["out"] for c in mc)
    if out and think > 0.3 * out:
        stake = think * p0["out"] / 1e6
        opp("Extended thinking", f"{think:,} of {out:,} output tok ({100.0 * think / out:.0f}%) were thinking", stake, 0.3 * stake,
            "a lower effort setting trims ~30% of thinking", "Lower the thinking effort for routine catalog steps; keep it for scoring and synthesis.", think)

    opps.sort(key=lambda o: -o["saving"])
    explained = sum(x["cost"] for x in items.values())
    actual = sum(c["cost_cw"] + (c["cr"] * price(c["model"])["cr"] + c["inp"] * price(c["model"])["inp"]) / 1e6 for c in mc)
    return sorted(items.values(), key=lambda x: -x["cost"]), opps, (explained, actual)


# ---------------------------------------------------------------- build


def build(details):
    text = open(details, encoding="utf-8").read()
    stamp = stamp_of(details)
    A = attribute(details)
    meta, calls, tool_use, compactions, steps = A["meta"], A["calls"], A["tool_use"], A["compactions"], A["steps"]
    start, finish = A["start"], A["finish"]

    # Tool results with bodies (main + subagent transcripts).
    res = {}
    for r in A["rows"] + A["sub_rows"]:
        c = (r.get("message") or {}).get("content")
        if r.get("type") == "user" and isinstance(c, list):
            for b in c:
                if b.get("type") == "tool_result":
                    res[b["tool_use_id"]] = (ts(r["timestamp"]), text_of(b.get("content")), bool(b.get("is_error")))

    tus = sorted(((tid, t) for tid, t in tool_use.items() if t["call"] in calls), key=lambda kv: kv[1]["ts"])
    for tid, t in tus:
        t["id"] = tid
        t["short"] = short_tool(t["name"])
        t["mcp"] = t["name"].startswith("mcp__")
        t["sub"] = calls[t["call"]]["sub"]
        t["body"] = resolve_response(res.get(tid, (None, "", False))[1])
        tool = t["name"].split("__")[-1]
        t["objects"] = count_objects(tool, t["body"], "ok" if not t["error"] else "error") if t["mcp"] else None
        t["result_tok"] = t["result_chars"] // 4

    html = details_field(text, "html")
    rj = report_json(html) or {}
    dm = details_measures(text)
    past = history(stamp, os.path.dirname(details))

    # ---- problems: errors (with outcome), slow calls, big results
    problems = []
    for i, (tid, t) in enumerate(tus):
        if not t["error"]:
            continue
        later = [u for _, u in tus[i + 1:] if u["name"] == t["name"] and u["label"] == t["label"]]
        ok = next((u for u in later if not u["error"]), None)
        fails_between = sum(1 for u in later if u["error"] and (ok is None or u["ts"] < ok["ts"]))
        if ok:
            how = "identical retry" if ok["input"] == t["input"] else f"changed request ({diff_inputs(t['input'], ok['input'])})"
            outcome = f"✅ Recovered at {clock(ok['ts'])} (+{(ok['ts'] - t['ts']).total_seconds():.0f}s) by {how}" + (f" after {fails_between} more failure(s)" if fails_between else "") + f"; toolUseId `{ok['id']}`."
            recovered = True
        else:
            name = next((n for mid, pre in MEASURE_LABELS.items() for n in [mid.replace("-", " ")] if t["label"].startswith(pre)), None)
            blk = next((b for n, b in dm.items() if name and (n.startswith(name.split()[0]) or name.startswith(n.split()[0]))), "")
            ef = re.search(r"^emptyOrFailed:\s*(.+)$", blk, re.M)
            nxt = " A later call with the same label also failed." if later else ""
            outcome = "❌ Not recovered." + nxt + (f" Details log says: {ef.group(1).strip()}" if ef else " The value that depends on it fell back or counted 0 — see the details log `Zero-result measures`.")
            recovered = False
        problems.append(dict(kind="error", t=t, cause=cause_of(t["body"]), outcome=outcome, recovered=recovered))
    for tid, t in tus:
        if not is_user_question(t["name"]) and not t["error"] and (t["latency"] or 0) > TH["slow_call_s"]:
            batch = len(calls[t["call"]]["tools"])
            why = []
            if t["result_tok"] > 5000:
                why.append(f"large result ({t['result_tok']:,} tok)")
            if (t["input"] or {}).get("mode") == "NL":
                why.append("NL (natural-language) search is server-side LLM work, typically 5–25s")
            if batch > 1:
                why.append(f"sent in a batch of {batch} parallel calls; wall time includes queueing behind them")
            if t["name"] == "Agent":
                why.append("subagent run (its own calls are listed with ↳)")
            if not t["mcp"] and t["name"] != "Agent":
                why.append("local tool runtime (command / file work on this machine)")
            problems.append(dict(kind="slow", t=t, cause="; ".join(why) or "server latency (no client-side cause found)", outcome="ℹ️ Completed; no retry needed.", recovered=True))
    big = [t for _, t in tus if t["result_tok"] > TH["big_result_tok"]]

    # ---- totals
    cs = list(calls.values())
    tot = collections.Counter()
    for c in cs:
        for k in ("inp", "cw", "cr", "out", "thinking"):
            tot[k] += c[k]
    cost_compact = sum(x["cost"] for x in compactions)
    cost_total = A["cost_total"]
    step_tot = collections.OrderedDict((n, collections.Counter()) for n, _, _ in steps)
    for d, field in ((A["sec"], "active"), (A["idle"], "idle"), (A["tok"], "tok"), (A["cost"], "cost")):
        for (st, _), v in d.items():
            step_tot.setdefault(st, collections.Counter())[field] += v
    mcp = [t for _, t in tus if t["mcp"]]
    errs = [p for p in problems if p["kind"] == "error"]
    slow = [p for p in problems if p["kind"] == "slow"]

    # details-log Timing (written by the model during the run) vs this calculation
    d_idle = re.search(r"^Idle \(user wait.*= ([\d.]+)s", text, re.M)
    d_active = re.search(r"^Total time \(active\):.*= ([\d.]+)s", text, re.M)

    # ---- health checks: (status, check, detail)
    H = []
    H.append(("✅" if html and os.path.exists(html) else "❌", "Report rendered", f"[HTML]({html})" if html else "no `html:` line in the details log"))
    unrec = [p for p in errs if not p["recovered"]]
    H.append(("✅" if not errs else ("⚠️" if not unrec else "❌"), "Tool errors",
              f"{len(errs)} failed of {len(tus)} tool calls; {len(errs) - len(unrec)} recovered, {len(unrec)} not recovered" if errs else f"0 of {len(tus)} tool calls failed"))
    H.append(("✅" if not slow else "⚠️", f"Slow calls (> {TH['slow_call_s']:g}s)", f"{len(slow)} of {len(mcp)} MCP calls; p95 {pctl([t['latency'] for t in mcp], .95) or 0:.1f}s, max {max((t['latency'] or 0 for t in mcp), default=0):.1f}s"))
    H.append(("✅" if cost_total <= TH["max_cost"] else "❌", f"Cost (budget {usd(TH['max_cost'])})", f"{usd(cost_total)} for {A['tok_total']:,.0f} tokens"))
    if UNKNOWN_MODELS:
        H.append(("⚠️", "Model pricing", f"no list price for {', '.join(sorted(UNKNOWN_MODELS))}; priced as {DEFAULT_MODEL} — add it to PRICING or PERF_PRICING"))
    H.append(("✅" if not big else "⚠️", f"Large results (> {TH['big_result_tok']:,} tok)", f"{len(big)}: " + ", ".join(sorted({t['label'] for t in big}))[:160] if big else "none"))
    H.append(("✅" if not compactions else "⚠️", "Context compactions", f"{len(compactions)} (~{sum(x['ms'] for x in compactions) / 1000:.0f}s, {usd(cost_compact)})" if compactions else "none"))
    reg = []
    if len(past) >= 3:
        for label, cur, vals in [("net time", A["net"], [r["net"] for r in past]), ("tokens", A["tok_total"], [r["tokens"] for r in past]), ("cost", cost_total, [r["cost"] for r in past])]:
            med = statistics.median(vals)
            if med and cur > TH["step_median_x"] * med:
                reg.append(f"run {label} {cur / med:.1f}× median")
        for n, _, _ in steps:
            num = n.split(".")[0]
            vals = [r["steps"][num] for r in past if num in r["steps"]]
            if len(vals) >= 3:
                med = statistics.median(vals)
                cur = step_tot[n]["active"]
                if med > 5 and cur > TH["step_median_x"] * med:
                    reg.append(f"step {num} {cur:.0f}s vs median {med:.0f}s ({cur / med:.1f}×)")
        H.append(("✅" if not reg else "⚠️", f"Regression vs {len(past)} past runs (> {TH['step_median_x']:g}× median)", "; ".join(reg) or "no step or run total above the threshold"))
    else:
        H.append(("ℹ️", "Regression vs past runs", f"only {len(past)} earlier observability file(s) with metrics; need 3"))
    check = A["net"] - A["active_sum"]
    H.append(("✅" if abs(check) < 1 else "❌", "Time accounting", f"sum of substeps {A['active_sum']:.1f}s = net {A['net']:.1f}s (diff {check:+.1f}s)"))
    if d_idle and d_active:
        dd = float(d_idle.group(1)) - A["idle_total"]
        H.append(("✅" if abs(dd) < 5 else "⚠️", "Details-log Timing agrees", f"details log idle {float(d_idle.group(1)):.1f}s vs {A['idle_total']:.1f}s here (diff {dd:+.1f}s); the details log is written by the model, this file is computed"))
    lowconf = [m for m in rj.get("measures", []) if str(m.get("confidence", "")).lower() == "low"]
    H.append(("✅" if not lowconf else "⚠️", "Evidence confidence", f"{len(lowconf)} low-confidence measure(s): " + ", ".join(m["name"] for m in lowconf) if lowconf else "no low-confidence measure"))

    worst = "❌" if any(h[0] == "❌" for h in H) else ("⚠️" if any(h[0] == "⚠️" for h in H) else "✅")
    verdict = {"✅": "Healthy run", "⚠️": "Completed with warnings", "❌": "Completed with failures — see Problems"}[worst]

    # ---------------------------------------------------------------- render
    L = []
    w = L.append
    ov = rj.get("overall") or {}
    w(f"# Observability — AI-Ready Data Intelligence run {stamp}")
    w("")
    w(f"> {worst} **{verdict}** · readiness **{ov.get('status') or details_field(text, 'overallStatus') or '?'}** "
      f"(weakest: {ov.get('drivingMeasure') or details_field(text, 'drivingMeasure') or '?'}) · "
      f"{hms(A['cal'])} wall, {hms(A['net'])} active, {hms(A['idle_total'])} waiting for you · {A['tok_total']:,.0f} tokens · {usd(cost_total)} · "
      f"{len(tus)} tool calls ({len(mcp)} catalog/job), {len(errs)} failed ({sum(p['t']['mcp'] for p in errs)} catalog/job), {len(unrec)} not recovered")
    w("")
    w("| | |")
    w("|---|---|")
    for k, v in [
        ("Skill", meta.get("skill")),
        ("Use case", details_field(text, "useCase") or (rj.get("meta") or {}).get("useCase")),
        ("Session", f"`{meta['session']}`"),
        ("Window", f"{iso(start)} → {iso(finish)} (start of skill → final chat reply)"),
        ("Report", f"[{os.path.basename(html)}]({html})" if html else "n/a"),
        ("Details log", f"[{os.path.basename(details)}]({details})"),
        ("Generated", iso(datetime.datetime.now(datetime.timezone.utc))),
    ]:
        w(f"| **{k}** | {cell(v) if k not in ('Report', 'Details log', 'Session') else v} |")
    w("")
    w("**Contents:** [1. Health](#1-health-at-a-glance) · [2. Problems](#2-problems-errors-retries-slow-calls) · [3. Inputs](#3-functional-inputs-you-gave) · "
      "[4. Measures](#4-functional-measures-and-score) · [5. Calls](#5-every-tool-call) · [6. Time](#6-non-functional-time-and-latency) · "
      "[7. Cost](#7-cost-and-tokens) · [8. Reduce tokens](#8-how-to-reduce-tokens) · [9. Hints](#9-hints) · [10. Method](#10-method-and-sources)")
    w("")

    w("## 1. Health at a glance")
    w("")
    w("| | Check | Result |")
    w("|---|---|---|")
    for s, k, v in H:
        w(f"| {s} | {k} | {v} |")
    w("")

    w("## 2. Problems: errors, retries, slow calls")
    w("")
    if not problems:
        w("No failed or slow tool call in this run.")
        w("")
    for n, p in enumerate(sorted(problems, key=lambda p: (p["kind"] != "error", p["t"]["ts"])), 1):
        t = p["t"]
        icon = "✖ Error" if p["kind"] == "error" else "🐢 Slow"
        w(f"### 2.{n} {icon} — {t['short']} · {t['step'] or 'outside steps'} › {t['label']}")
        w("")
        w("| | |")
        w("|---|---|")
        w(f"| **When** | {iso(t['ts'])} · latency {t['latency'] or 0:.2f}s{' · retry of an earlier identical call' if t['retry'] else ''} |")
        w(f"| **toolUseId** | `{t['id']}` (search the session transcript for it) |")
        w(f"| **Cause** | {cell(p['cause'])} |")
        w(f"| **Outcome** | {cell(p['outcome'])} |")
        if t["objects"]:
            w(f"| **Fetched** | {cell(t['objects']['text'], 200)} |")
        if p["kind"] == "slow":  # one-line request; the body is in the transcript
            w(f"| **Request** | {cell(req_summary(t['name'].split('__')[-1], t['input'] or {}) if t['mcp'] else json.dumps(t['input'], ensure_ascii=False), 300)} |")
            w("")
            continue
        w("")
        w("Request:")
        w("```json")
        w(body(json.dumps(t["input"], ensure_ascii=False), 60))
        w("```")
        w("Response:")
        w("```")
        w(body(t["body"]) or "(empty)")
        w("```")
        w("")

    w("## 3. Functional: inputs you gave")
    w("")
    asks = [t for _, t in tus if is_user_question(t["name"])]
    w("| # | Asked | Step | Question | Answer | Wait |")
    w("|---|---|---|---|---|---|")
    for i, t in enumerate(asks, 1):
        qs = [q.get("question", "") for q in (t["input"] or {}).get("questions", [])]
        pairs = re.findall(r'"((?:[^"\\]|\\.)*)"="((?:[^"\\]|\\.)*)"', t["body"])
        ans = "; ".join(a for _, a in pairs) or cell(t["body"], 120)
        w(f"| {i} | {clock(t['ts'])} | {cell(t['label'])} | {cell(' / '.join(qs), 140)} | **{cell(ans, 120)}** | {t['latency'] or 0:.1f}s |")
    if not asks:
        w("| – | – | – | no question asked in this run | – | – |")
    w("")
    if rj.get("inputs"):
        w("Values used in scoring (report JSON):")
        w("")
        w("| Input | Value | Source |")
        w("|---|---|---|")
        for x in rj["inputs"]:
            w(f"| {cell(x.get('label'))} | {cell(x.get('value'))} | {cell(x.get('note'))} |")
        w("")

    w("## 4. Functional: measures and score")
    w("")
    ms = rj.get("measures") or []
    if ms:
        w("Factor scores and the headline (weakest factor) are computed by the report template from these levels; see the HTML.")
        w("")
        w("| Measure | Factor · weight | Value | Level | Numerator / denominator | Calls (failed) | Confidence | Formula |")
        w("|---|---|---|---|---|---|---|---|")
        for m in ms:
            pre = MEASURE_LABELS.get(m.get("id"), ())
            mine = [t for _, t in tus if pre and t["label"].startswith(pre) and not is_user_question(t["name"])]
            nd = f"{m.get('numerator', '–'):,} / {m.get('denominator', '–'):,}" if isinstance(m.get("numerator"), (int, float)) and isinstance(m.get("denominator"), (int, float)) else f"{m.get('numerator', '–')} / {m.get('denominator', '–')}"
            v = m.get("value")
            vs = f"{v:.4g}%" if isinstance(v, (int, float)) else str(v)
            w(f"| {cell(m.get('name'))} | {cell(m.get('factor'))} · {m.get('weight')} | {vs} | {ladder(v if isinstance(v, (int, float)) else 0)} | {nd} {cell(m.get('unit', ''))} | "
              f"{len(mine)} ({sum(t['error'] for t in mine)}) | {cell(m.get('confidence', ''))} | {cell(m.get('formula', ''), 140)} |")
        w("")
        lim = [m for m in ms if m.get("limitations")]
        if lim:
            w("<details><summary>Limitations per measure</summary>")
            w("")
            for m in lim:
                w(f"- **{cell(m['name'])}** — {cell(m['limitations'])}")
            w("")
            w("</details>")
            w("")
    else:
        w("Report JSON not found; measures are in the details log `## Measures`.")
        w("")
    zr = text.split("## Zero-result measures", 1)
    if len(zr) > 1:
        w("Zero-result / fallback notes (details log): " + cell(zr[1].strip().split("\n## ", 1)[0], 600))
        w("")

    w("## 5. Every tool call")
    w("")
    w("Catalog / job calls, one line each (↳ = inside a subagent). ✖ failed · ↻ retry · 🐢 slow · ◆ large result. "
      "Full request and response: session transcript by toolUseId.")
    w("")
    w("| # | Time | Step › substep | Tool | Request | Fetched | Latency | Result tok | Status |")
    w("|---|---|---|---|---|---|---|---|---|")
    for i, t in enumerate(mcp, 1):
        flags = ("✖" if t["error"] else "") + ("↻" if t["retry"] else "") + ("🐢" if (t["latency"] or 0) > TH["slow_call_s"] else "") + ("◆" if t["result_tok"] > TH["big_result_tok"] else "")
        tool = t["name"].split("__")[-1]
        w(f"| {i} | {clock(t['ts'])} | {'↳ ' if t['sub'] else ''}{cell((t['step'] or '').split(' ')[0])} › {cell(t['label'], 40)} | {t['short'].split('.')[-1]} | "
          f"{cell(req_summary(tool, t['input'] or {}), 110)} | {cell(t['objects']['text'] if t['objects'] else '', 70)} | {t['latency'] or 0:.2f}s | {t['result_tok']:,} | "
          f"{flags or 'ok'} |")
    w("")
    other = collections.defaultdict(lambda: [0, 0.0, 0, 0])
    for _, t in tus:
        if not t["mcp"]:
            o = other[(t["short"], t["label"])]
            o[0] += 1; o[1] += t["latency"] or 0; o[2] += t["error"]; o[3] += t["result_tok"]
    if other:
        w("<details><summary>Local tool calls (Read / Bash / Write / questions / schema loads), grouped</summary>")
        w("")
        w("| Tool | Substep | Calls | Total time | Failed | Result tok |")
        w("|---|---|---|---|---|---|")
        for (name, label), (n, s, e, rt) in sorted(other.items(), key=lambda kv: -kv[1][1]):
            w(f"| {cell(name)} | {cell(label, 60)} | {n} | {s:.1f}s | {e} | {rt:,} |")
        w("")
        w("</details>")
        w("")

    w("## 6. Non-functional: time and latency")
    w("")
    w(f"Wall {hms(A['cal'])} = active {hms(A['net'])} + waiting for you {hms(A['idle_total'])}. Active time = model thinking before each call + tool execution.")
    w("")
    w("| Step | Window | Active | Idle | Tokens | Cost | vs past median |")
    w("|---|---|---|---|---|---|---|")
    for n, s, e in steps:
        st = step_tot.get(n, collections.Counter())
        num = n.split(".")[0]
        vals = [r["steps"][num] for r in past if num in r["steps"]]
        med = statistics.median(vals) if len(vals) >= 3 else None
        vs = (f"{st['active'] / med:.1f}× ({med:.0f}s)" + (" ⚠️" if st["active"] > TH["step_median_x"] * med and med > 5 else "")) if med else "–"
        w(f"| {cell(n, 60)} | {clock(s)}–{clock(e)} | {st['active']:.1f}s | {st['idle']:.1f}s | {st['tok']:,.0f} | {usd(st['cost'])} | {vs} |")
    w(f"| **Total** | | **{A['active_sum']:.1f}s** | **{A['idle_total']:.1f}s** | **{A['tok_total']:,.0f}** | **{usd(cost_total)}** | |")
    w("")
    w("Top 10 substeps by active time:")
    w("")
    w("| Step › substep | Active | Tokens | Cost |")
    w("|---|---|---|---|")
    for k in sorted(A["sec"], key=lambda k: -A["sec"][k])[:10]:
        w(f"| {cell(k[0].split(' ')[0])} › {cell(k[1], 60)} | {A['sec'][k]:.1f}s | {A['tok'].get(k, 0):,.0f} | {usd(A['cost'].get(k, 0))} |")
    w("")
    w("Latency per tool:")
    w("")
    w("| Tool | Calls | Failed | Avg | p50 | p95 | Max | Total |")
    w("|---|---|---|---|---|---|---|---|")
    by_tool = collections.defaultdict(list)
    for _, t in tus:
        by_tool[t["short"]].append(t)
    for name, ts_ in sorted(by_tool.items(), key=lambda kv: -sum(t["latency"] or 0 for t in kv[1])):
        v = [t["latency"] or 0 for t in ts_]
        w(f"| {cell(name)}{' (your answer time)' if is_user_question(name) else ''} | {len(v)} | {sum(t['error'] for t in ts_)} | {sum(v) / len(v):.2f}s | {pctl(v, .5):.2f}s | {pctl(v, .95):.2f}s | {max(v):.2f}s | {sum(v):.1f}s |")
    ml = [c for c in cs if c.get("model_latency") is not None and not c["sub"]]
    if ml:
        v = [c["model_latency"] for c in ml]
        w(f"| model (result → next call) | {len(v)} | – | {sum(v) / len(v):.2f}s | {pctl(v, .5):.2f}s | {pctl(v, .95):.2f}s | {max(v):.2f}s | {sum(v):.1f}s |")
    w("")
    if ml:
        w("Slowest model turns (thinking / writing before the next action):")
        w("")
        w("| Time | Took | Output tok | Next action |")
        w("|---|---|---|---|")
        for c in sorted(ml, key=lambda c: -c["model_latency"])[:5]:
            w(f"| {clock(c['ts'])} | {c['model_latency']:.1f}s | {c['out']:,} | {cell(c['label'], 70)} |")
        w("")
    if compactions:
        w("Context compactions: " + "; ".join(f"{clock(x['ts'])} {x['pre']:,} → {x['post']:,} tok, {x['ms'] / 1000:.0f}s, {usd(x['cost'])}" for x in compactions))
        w("")

    w("## 7. Cost and tokens")
    w("")
    p = price(cs[0]["model"] if cs else DEFAULT_MODEL)
    split = [
        ("cache read", sum(c["cr"] * price(c["model"])["cr"] for c in cs) / 1e6, tot["cr"]),
        ("cache write", sum(c["cost_cw"] for c in cs), tot["cw"]),
        ("output", sum(c["out"] * price(c["model"])["out"] for c in cs) / 1e6, tot["out"]),
        ("input (uncached)", sum(c["inp"] * price(c["model"])["inp"] for c in cs) / 1e6, tot["inp"]),
        ("compaction (estimated)", cost_compact, sum(x["pre"] + x.get("summary_tokens", 0) for x in compactions)),
    ]
    all_in = tot["inp"] + tot["cw"] + tot["cr"]
    w(f"**{usd(cost_total)}** for **{A['tok_total']:,.0f} tokens** over {len(cs)} API calls ({sum(c['sub'] for c in cs)} in subagents) · "
      f"models {', '.join(sorted({c['model'] for c in cs}))} · list price $/MTok in {p['inp']:g} / cache write {p['cw5']:g} / read {p['cr']:g} / out {p['out']:g} "
      f"(override with PERF_PRICING) · cache hit {100.0 * tot['cr'] / all_in if all_in else 0:.1f}% · context start {cs[0]['context'] if cs else 0:,}, peak {max((c['context'] for c in cs), default=0):,} tok")
    w("")
    w("| Component | Tokens | Cost | % |")
    w("|---|---|---|---|")
    for k, v, n in split:
        w(f"| {k} | {n:,} | {usd(v)} | {100.0 * v / cost_total if cost_total else 0:.1f}% |")
    w("")
    w("Top 10 substeps by cost:")
    w("")
    w("| Step › substep | Tokens | Cost | % |")
    w("|---|---|---|---|")
    for k in sorted(A["cost"], key=lambda k: -A["cost"][k])[:10]:
        w(f"| {cell(k[0].split(' ')[0])} › {cell(k[1], 60)} | {A['tok'][k]:,.0f} | {usd(A['cost'][k])} | {100.0 * A['cost'][k] / cost_total if cost_total else 0:.1f}% |")
    w("")
    w("Top 10 API calls by cost:")
    w("")
    w("| Time | Cost | Context | Cache write (for) | Output | Action |")
    w("|---|---|---|---|---|---|")
    for c in sorted(cs, key=lambda c: -(c["cost_turn"] + c["cost_cw"]))[:10]:
        w(f"| {clock(c['ts'])}{' ↳' if c['sub'] else ''} | {usd(c['cost_turn'] + c['cost_cw'])} | {c['context']:,} | {c['cw']:,} ({cell(c['cw_label'], 40)}) | {c['out']:,} | {cell(c['label'], 60)} |")
    w("")
    w("Largest tool results (tokens added to context, chars / 4):")
    w("")
    w("| Tokens | Tool | Substep | toolUseId |")
    w("|---|---|---|---|")
    for _, t in sorted(tus, key=lambda kv: -kv[1]["result_tok"])[:10]:
        w(f"| {t['result_tok']:,}{' ◆' if t['result_tok'] > TH['big_result_tok'] else ''} | {cell(t['short'])} | {cell(t['label'], 60)} | `{t['id']}` |")
    w(f"| **{sum(t['result_tok'] for _, t in tus):,}** | all {len(tus)} tool results | | |")
    w("")
    if past:
        w(f"History ({len(past)} earlier runs): median net {hms(statistics.median(r['net'] for r in past))}, "
          f"tokens {statistics.median(r['tokens'] for r in past):,.0f}, cost {usd(statistics.median(r['cost'] for r in past))}; this run {hms(A['net'])}, {A['tok_total']:,.0f}, {usd(cost_total)}.")
        w("")

    w("## 8. How to reduce tokens")
    w("")
    items, opps, recon = token_savings(A)
    w("Every token added to the main context is cache-written once, then re-read by each later main call until the next compaction, "
      "so an item's **lifetime cost** = cache write + (later calls × cache-read price). This is what each item really cost, not just the call that fetched it.")
    w("")
    if recon:
        w(f"These items account for {usd(recon[0])} of the {usd(recon[1])} main-thread cache-write + cache-read + input cost "
          f"({100.0 * recon[0] / recon[1] if recon[1] else 0:.0f}%; the rest is cache-size estimation error). Output is in section 7.")
        w("")
    w("### 8.1 Where the context tokens went (top 10 by lifetime cost)")
    w("")
    w("| Item | Added | Tokens | Read by | Lifetime cost | % of run | toolUseId |")
    w("|---|---|---|---|---|---|---|")
    for x in items[:10]:
        what = f"{x['t']['short']} · {x['label']}" if x["kind"] == "tool" else x["label"]
        w(f"| {cell(what, 80)} | {clock(x['ts'])} | {x['tokens']:,.0f} | {x['reads'] + 1} calls | {usd(x['cost'])} | "
          f"{100.0 * x['cost'] / cost_total if cost_total else 0:.1f}% | {('`' + x['tid'] + '`') if x.get('tid') else '–'} |")
    w("")
    w("### 8.2 Opportunities, largest saving first")
    w("")
    if opps:
        w("| # | Opportunity | Evidence (this run) | At stake | Est. saving | Assumption | Fix |")
        w("|---|---|---|---|---|---|---|")
        for n, o in enumerate(opps, 1):
            w(f"| {n} | **{cell(o['name'])}** | {cell(o['evidence'], 420)} | {usd(o['stake'])} | **{usd(o['saving'])}** "
              f"({100.0 * o['saving'] / cost_total if cost_total else 0:.0f}%, ~{o['tok']:,} tok) | {cell(o['assumption'])} | {cell(o['fix'])} |")
        w("")
        tot_sav = min(sum(o["saving"] for o in opps), cost_total)
        w(f"Applying all of them would save up to **{usd(tot_sav)}** of {usd(cost_total)} ({100.0 * tot_sav / cost_total if cost_total else 0:.0f}%). "
          "The savings overlap (smaller results also avoid compaction and shorten every later re-read), so treat the sum as an upper bound and start from the top row.")
    else:
        w("No reduction opportunity above the thresholds in this run.")
    w("")

    w("## 9. Hints")
    w("")
    hints = []
    for pr in errs:
        b = pr["t"]["body"]
        if re.search(r"neighbou?rhood", b) and re.search(r"must be one of|only the following", b, re.I):
            hints.append("`get_asset_details` segment name: the MCP schema only accepts `neighborhood` while the backend only accepts `neighbourhood`, "
                         "so the segment cannot be read either way. This is a server bug; report it, and keep counting DQ secondaries as 0.")
            break
    if any("status code '-1'" in pr["t"]["body"].lower() for pr in errs):
        hints.append("NL searches can fail transiently with `422 Status code '-1'`; one identical retry fixed it here. Batch retries into one turn.")
    if opps:
        hints.append(f"Biggest token saving: {opps[0]['name'].lower()} (~{usd(opps[0]['saving'])}); see section 8 for all {len(opps)} opportunities.")
    if compactions:
        hints.append(f"{len(compactions)} compaction(s) cost ~{sum(x['ms'] for x in compactions) / 1000:.0f}s; they also lose detail the model wrote by hand into the details log.")
    if big:
        hints.append(f"{len(big)} result(s) over {TH['big_result_tok']:,} tokens ({', '.join(sorted({t['label'] for t in big}))[:120]}); request counts or aggregations instead of pages.")
    if slow:
        nl = sum(1 for pr in slow if (pr["t"]["input"] or {}).get("mode") == "NL")
        hints.append(f"{len(slow)} slow call(s), {nl} of them NL searches; NL latency is server-side. Issue independent NL searches in one parallel batch.")
    if reg:
        hints.append("Regression vs history: " + "; ".join(reg) + ".")
    if cost_total > TH["max_cost"]:
        hints.append(f"Cost {usd(cost_total)} is over the {usd(TH['max_cost'])} budget; see section 7 for the substeps that drove it.")
    w("\n".join(f"- {h}" for h in hints) or "- none")
    w("")

    w("## 10. Method and sources")
    w("")
    w("- **Time** — active = model time before each API call (split across the tools it emitted) + tool wall time (parallel calls split by latency); "
      "idle = time a user-question tool was open. Subagent calls add tokens, not time (their time is inside the parent call).")
    w("- **Tokens / cost** — a call's input + cache read + output go to the actions it emitted; its cache write to the results added since the previous call. "
      "Compaction is estimated (pre-compaction tokens at cache-read price + summary at output price). Token total = API-call tokens + compaction tokens.")
    w("- **Errors** — a tool result marked `is_error`, or a body with an HTTP 4xx/5xx status. Outcome = the next call with the same tool and substep.")
    w("- **Window** — skill start (details-log `startedAt`) to the last assistant message before your next prompt.")
    w(f"- **Thresholds** — OBS_SLOW_CALL_S={TH['slow_call_s']:g}, OBS_STEP_MEDIAN_X={TH['step_median_x']:g}, OBS_MAX_COST={TH['max_cost']:g}, "
      f"OBS_BIG_RESULT_TOK={TH['big_result_tok']}, OBS_BODY_LINES={TH['body_lines']}, OBS_LARGE_RESULT_TOK={TH['large_result_tok']}, "
      f"OBS_HEAVY_OUT_TOK={TH['heavy_out_tok']}, OBS_LEAN_PREFIX_TOK={TH['lean_prefix_tok']} (env overrides).")
    w("- **Token reduction** — lifetime cost per context item = its share of the next main call's cache write + cache reads by every later main call "
      "before the next compaction. Savings use the assumption stated in each row; they overlap and are not additive.")
    w("- **History** — the metrics line at the end of each earlier observability file in this folder.")
    w("- **Transcript** — `" + meta["transcript"] + "`")
    w("")
    steps_active = collections.defaultdict(float)
    for n, _, _ in steps:
        steps_active[n.split(".")[0]] += step_tot[n]["active"]
    w("<!-- metrics: " + json.dumps(dict(net=round(A["net"], 3), tokens=round(A["tok_total"]), cost=round(cost_total, 4),
                                          steps={k: round(v, 3) for k, v in steps_active.items()})) + " -->")
    summary = (f"{worst} {verdict}: {len(errs)} error(s) ({len(unrec)} unrecovered), {len(slow)} slow call(s), "
               f"{hms(A['net'])} active + {hms(A['idle_total'])} idle, {A['tok_total']:,.0f} tokens, {usd(cost_total)}")
    token_line = format_token_usage_line(
        tot["inp"], tot["out"], tot["cr"], tot["cw"], A["tok_total"], cost_total, len(cs), len(compactions))
    return "\n".join(L) + "\n", summary, token_line


TOKEN_USAGE_RE = re.compile(
    r"^Token usage \(in / out(?: / cache read / cache write)? / total\):.*$", re.M)
PARTIAL_TOKEN_LINE = (
    "Token usage (in / out / cache read / cache write / total): n/a — no transcript data; "
    "rerun scripts/observability.py once the transcript is on disk (see observabilityLog)")


def format_token_usage_line(inp, out, cache_read, cache_write, total, cost, n_calls, n_compactions):
    """Details-log token line. Counts are transcript usage, never filled by the model.

    in is uncached input_tokens. cache read is cache_read_input_tokens. cache write is
    cache_creation_input_tokens. total is the attributed token total, which also includes
    estimated compaction tokens, so the four counts can sum to less than total.
    """
    extra = f" + {n_compactions} compaction(s)" if n_compactions else ""
    return (
        f"Token usage (in / out / cache read / cache write / total): "
        f"{inp:,.0f} / {out:,.0f} / {cache_read:,.0f} / {cache_write:,.0f} / {total:,.0f}"
        f" — est. {usd(cost)} over {n_calls} API calls{extra} (see observabilityLog)"
    )


def build_partial(details, reason):
    """Details-log-only file for when the transcript cannot be read or the full build fails.

    No metrics line, so history ignores it; rerunning the script once the transcript is on disk replaces it.
    """
    text = open(details, encoding="utf-8").read()
    stamp = stamp_of(details)
    html = details_field(text, "html")
    rj = report_json(html) or {}
    status = details_field(text, "overallStatus") or (rj.get("overall") or {}).get("status") or "n/a"
    driving = details_field(text, "drivingMeasure") or (rj.get("overall") or {}).get("drivingMeasure") or "n/a"
    active = re.search(r"^Total time \(active\):\s*(.+)$", text, re.M)
    idle = re.search(r"^Idle \(user wait.*?:\s*(.+)$", text, re.M)
    L = []
    w = L.append
    w(f"# Observability — AI-Ready Data Intelligence run {stamp}")
    w("")
    w(f"> ⚪ **Partial — no transcript data** · readiness **{status}** (weakest: {driving})"
      + (f" · {active.group(1).strip()} active (details log)" if active else ""))
    w("")
    w("| | |")
    w("|---|---|")
    w(f"| **Skill** | {cell(details_field(text, 'skill') or 'ai-ready-data-intelligence')} |")
    w(f"| **Use case** | {cell(details_field(text, 'useCase') or 'n/a')} |")
    if html:
        w(f"| **Report** | [{os.path.basename(html)}]({html}) |")
    w(f"| **Details log** | [{os.path.basename(details)}]({details}) |")
    w("")
    w("## 1. Why this file is partial")
    w("")
    w(f"- {cell(redact(reason))}.")
    w("- Tool calls, errors, latency, tokens and cost come only from an agent session transcript, so they are not shown here. "
      "Hosts that do not store a session transcript always get this file during the run.")
    w("- To get the full file once the transcript is on disk, run this again (it overwrites this file):")
    w("")
    w("```bash")
    w("python3 -I {script} --details {details}".format(
        script=shlex.quote(os.path.abspath(__file__)),
        details=shlex.quote(details),
    ))
    w("```")
    w("")
    w("## 2. Functional: inputs you gave")
    w("")
    sec = text.split("## Inputs", 1)[-1].split("\n## ", 1)[0].strip() if "## Inputs" in text else ""
    w("```text")
    w(redact(sec) or "n/a")
    w("```")
    w("")
    w("## 3. Functional: measures")
    w("")
    w("| # | Measure | Value | Label | Formula |")
    w("|---|---|---|---|---|")
    for i, (name, blk) in enumerate(details_measures(text).items(), 1):
        f = lambda k: (re.search(rf"^{k}:\s*(.+)$", blk, re.M) or [None, "n/a"])[1]
        w(f"| {i} | {cell(name.capitalize())} | {cell(f('value'))} | {cell(f('valueLabel'))} | {cell(f('formula'))} |")
    w("")
    w("## 4. Non-functional: time (from the details log)")
    w("")
    w(f"- **Active** — {active.group(1).strip() if active else 'n/a'}")
    w(f"- **Idle** — {idle.group(1).strip() if idle else 'n/a'}")
    w("- Not cross-checked against a transcript.")
    w("")
    summary = f"⚪ Partial (no transcript data): {redact(reason)}; rerun once the transcript is on disk for calls, errors, tokens and cost"
    token_line = PARTIAL_TOKEN_LINE
    return "\n".join(L) + "\n", summary, token_line


def _atomic_write(path, text):
    """Write via a temp file in the same directory, then replace. An interrupted write does not truncate the target."""
    directory = os.path.dirname(path) or "."
    fd, tmp = tempfile.mkstemp(prefix=".obs-", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def dumps_for_script(payload):
    """JSON for a script element. Every < and > is escaped so a value cannot close the tag."""
    return json.dumps(payload, ensure_ascii=False, indent=2).replace("<", r"\u003c").replace(">", r"\u003e")


def main():
    global _DETAILS_PATH
    try:
        ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
        ap.add_argument("--details", required=True)
        ap.add_argument("--out")
        a = ap.parse_args()
        details = os.path.abspath(a.details)
        _DETAILS_PATH = details
        stamp = stamp_of(details)
        out = a.out or os.path.join(os.path.dirname(details), f"ai-ready-data-intelligence-observability-{stamp}.md")
        reason = "; ".join(ENV_ERRORS)
        if reason:
            md, summary, token_line = build_partial(details, f"invalid observability env: {reason}")
        else:
            try:
                md, summary, token_line = build(details)
            except Skip as e:
                md, summary, token_line = build_partial(details, str(e))
            except Exception as e:  # never block step 7
                md, summary, token_line = build_partial(details, f"observability.py failed ({type(e).__name__}: {e})")
        _atomic_write(out, md)
        text = open(details, encoding="utf-8").read()
        text, replaced = TOKEN_USAGE_RE.subn(lambda _: token_line, text, count=1)
        if replaced == 0:
            print(
                "observability: warning — details log has no Token usage line; token counts were not written",
                file=sys.stderr,
            )
        if "observabilityLog:" not in text:
            text = re.sub(r"^(html:.*)$", lambda m: f"{m.group(1)}\nobservabilityLog: {out}", text, count=1, flags=re.M)
        _atomic_write(details, text)
        print(f"observability: {out} — {summary}")
    except (Exception, SystemExit) as e:
        print(f"observability: partial — observability.py failed ({type(e).__name__}: {e})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
