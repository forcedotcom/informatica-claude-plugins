# Observability file

Optional. Skip it when the host cannot run `python3` or cannot write files. Say so in one line, do not invent token counts, and continue to the chat reply.

Command, using the absolute path of this skill:

```bash
python3 -I "<absolute path of this skill>/scripts/observability.py" --details <absolute details-log path>
```

The script always exits 0. A partial file means the host has no readable session transcript, or the build failed. Mention that partial file in one line. Never retry more than once.

Transcript discovery is optional. Set `OBS_TRANSCRIPT_ROOT` to the directory of per-project transcripts. There is no built-in path, so a host with no transcript gets only the partial file. The script does not scan other projects when the details log has no session id. Model rates are optional in `scripts/pricing.json` or `PERF_PRICING`. Threshold defaults are in `scripts/observability.py`.

Do not commit `artifacts/`.
