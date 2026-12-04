# plan-trace-search

Search a whole directory of approval traces at once.

A trace is one run of an InspectablePlan (the `trace.jsonl` format
from
[plan-trace](https://github.com/anubhav9369/plan-trace):
one JSON event per line with `step_id`, `ts`, `modality`, `kind`,
`ref`, `note`). After a few weeks of runs there are dozens of trace
files, and finding the one step where a human approved a refund — or
the one irreversible send that happened after 09:00 — means grepping
by hand. This tool searches every `*.jsonl` file in a directory in
one pass: free-text terms matched against the note, ref, step id,
kind and modality, plus filters for modality, kind, step and a time
window.

Terms match case-insensitively and must ALL match by default
(`--any` switches to OR). A term in the note scores 2, elsewhere 1,
so `--sort score` puts the most relevant step first; the default
order is by timestamp. Malformed lines are skipped with a warning,
never fatal — one bad line should not hide the rest of a trace.

Part of the Week 4 multimodal-tracing toolset for
BRJP26100123 — Building Trustworthy AI Systems through Explainability
and Human-in-the-Loop Control (BITS-RMIT).

## Usage

```bash
python3 plan_trace_search.py <dir> <term> [<term> ...]
    [--any] [--modality M] [--kind K] [--step S]
    [--after ISO] [--before ISO] [--recursive]
    [--json] [--count] [--limit N] [--sort score|ts]
```

Exit codes: `0` = matches found; `1` = no matches; `3` = INVALID
input (missing directory, bad date, no trace files, or neither terms
nor a filter given). Stdlib only — no dependencies.

## Example

`examples/traces/` holds two traces: a deploy run
(`deploy-trace.jsonl`, 6 events) and a review run
(`review-trace.jsonl`, 4 events). Full output in
`examples/search-output.txt`:

```bash
python3 plan_trace_search.py examples/traces refund
# review-trace.jsonl:1 s1 2026-12-04T10:00:00Z [text/note] - — Reviewer asked for the refund policy wording to be checked
# review-trace.jsonl:2 s2 2026-12-04T10:02:00Z [audio/note] evidence/review-call.mp3 — Voice note: refund window is 30 days, not 14
# review-trace.jsonl:3 s2 2026-12-04T10:05:00Z [text/approve] - — Approved after the refund wording was fixed to 30 days

python3 plan_trace_search.py examples/traces production --kind send
# deploy-trace.jsonl:4 s3 2026-12-04T09:11:00Z [text/send] - — Production deploy sent to 12,000 users

python3 plan_trace_search.py examples/traces deploy --count
# 3
```

## Tests

```bash
python3 -m unittest discover -s tests -v
```
