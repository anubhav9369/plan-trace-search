#!/usr/bin/env python3
"""Search approval traces for steps matching a query.

A trace is one run of an InspectablePlan (the ``trace.jsonl`` format
from `plan-trace <https://github.com/anubhav9369/plan-trace>`_: one
JSON event per line with ``step_id``, ``ts``, ``modality``, ``kind``,
``ref``, ``note``). Once a team has weeks of traces, finding the one
step where a human approved a refund, or the one irreversible send
that happened after a given time, means grepping by hand. This tool
searches a whole directory of traces at once: free-text terms matched
against the note, ref, step id, kind and modality, plus filters for
modality, kind, step and a time window.

Usage::

    python3 plan_trace_search.py <dir> <term> [<term> ...]
        [--any] [--modality M] [--kind K] [--step S]
        [--after ISO] [--before ISO] [--recursive]
        [--json] [--count] [--limit N] [--sort score|ts]

Terms match case-insensitively and must ALL match by default
(``--any`` switches to OR). Exit codes: ``0`` = matches found,
``1`` = no matches, ``3`` = INVALID input (missing directory, bad
date, no trace files, or neither terms nor a filter given).
Stdlib only — no dependencies.

Part of the Week 4 multimodal-tracing toolset for BRJP26100123 —
Building Trustworthy AI Systems through Explainability and
Human-in-the-Loop Control (BITS-RMIT).
"""

import argparse
import json
import os
import sys
from datetime import datetime, timezone

MODALITIES = ("text", "image", "audio", "video")
KINDS = ("approve", "reject", "refine", "note", "send", "run")


def parse_ts(value):
    """Parse an ISO timestamp, accepting a trailing Z."""
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError("not an ISO timestamp: %r" % value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def discover(directory, recursive):
    """Return sorted *.jsonl trace files under directory."""
    found = []
    if recursive:
        for root, _dirs, files in os.walk(directory):
            for name in files:
                if name.endswith(".jsonl"):
                    found.append(os.path.join(root, name))
    else:
        for name in os.listdir(directory):
            path = os.path.join(directory, name)
            if name.endswith(".jsonl") and os.path.isfile(path):
                found.append(path)
    return sorted(found)


def load_events(path):
    """Load one trace file. Returns (events, skipped).

    Each event is (line_number, dict). Malformed lines are skipped
    and counted, never fatal — one bad line should not hide the rest
    of a trace.
    """
    events, skipped = [], 0
    with open(path, "r", encoding="utf-8") as f:
        for lineno, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                skipped += 1
                continue
            if not isinstance(event, dict) or "step_id" not in event:
                skipped += 1
                continue
            events.append((lineno, event))
    return events, skipped


def event_text(event):
    """All searchable text of an event, lower-cased."""
    return " ".join(
        str(event.get(field, "")) for field in
        ("step_id", "kind", "modality", "ref", "note")
    ).lower()


def term_hits(event, term):
    """Score for one term: 2 if in the note, 1 if elsewhere, else 0."""
    term = term.lower()
    if term in str(event.get("note", "")).lower():
        return 2
    if term in event_text(event):
        return 1
    return 0


def matches(event, terms, any_mode, modality, kind, step, after, before):
    """True if the event passes every filter and the term rule."""
    if modality and event.get("modality") != modality:
        return False
    if kind and event.get("kind") != kind:
        return False
    if step and event.get("step_id") != step:
        return False
    ts = event.get("ts", "")
    if after or before:
        try:
            event_ts = parse_ts(ts)
        except ValueError:
            return False
        if after and event_ts < after:
            return False
        if before and event_ts > before:
            return False
    if not terms:
        return True
    hits = [term_hits(event, t) for t in terms]
    if any_mode:
        return any(h > 0 for h in hits)
    return all(h > 0 for h in hits)


def search(directory, terms, any_mode=False, modality=None, kind=None,
           step=None, after=None, before=None, recursive=False):
    """Search all traces under directory. Returns (matches, skipped).

    Each match is a dict with file, line, score and the event itself.
    """
    matches_out, skipped = [], 0
    for path in discover(directory, recursive):
        events, bad = load_events(path)
        skipped += bad
        for lineno, event in events:
            if matches(event, terms, any_mode, modality, kind, step,
                       after, before):
                score = sum(term_hits(event, t) for t in terms)
                matches_out.append({
                    "file": os.path.basename(path),
                    "line": lineno,
                    "score": score,
                    "event": event,
                })
    return matches_out, skipped


def format_match(match):
    event = match["event"]
    return "%s:%d %s %s [%s/%s] %s — %s" % (
        match["file"], match["line"], event.get("step_id", "?"),
        event.get("ts", "?"), event.get("modality", "?"),
        event.get("kind", "?"), event.get("ref", "") or "-",
        event.get("note", ""))


def build_parser():
    parser = argparse.ArgumentParser(
        description="Search approval traces (trace.jsonl files) in a directory.")
    parser.add_argument("directory", help="directory holding trace .jsonl files")
    parser.add_argument("terms", nargs="*", help="search terms (AND by default)")
    parser.add_argument("--any", action="store_true",
                        help="match if ANY term hits instead of all")
    parser.add_argument("--modality", choices=MODALITIES,
                        help="only events of this modality")
    parser.add_argument("--kind", choices=KINDS,
                        help="only events of this kind")
    parser.add_argument("--step", help="only events with this step_id")
    parser.add_argument("--after", help="only events at or after this ISO time")
    parser.add_argument("--before", help="only events at or before this ISO time")
    parser.add_argument("--recursive", action="store_true",
                        help="search subdirectories too")
    parser.add_argument("--json", action="store_true",
                        help="print matches as JSON")
    parser.add_argument("--count", action="store_true",
                        help="print only the match count")
    parser.add_argument("--limit", type=int, default=0,
                        help="show at most N matches (0 = all)")
    parser.add_argument("--sort", choices=("score", "ts"), default="ts",
                        help="order matches by score or timestamp")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    if not os.path.isdir(args.directory):
        print("INVALID: no such directory: %s" % args.directory, file=sys.stderr)
        return 3
    if not args.terms and not (args.modality or args.kind or args.step
                               or args.after or args.before):
        print("INVALID: give search terms or at least one filter",
              file=sys.stderr)
        return 3
    try:
        after = parse_ts(args.after) if args.after else None
        before = parse_ts(args.before) if args.before else None
    except ValueError as e:
        print("INVALID: %s" % e, file=sys.stderr)
        return 3
    if args.limit < 0:
        print("INVALID: --limit must be >= 0", file=sys.stderr)
        return 3

    found, skipped = search(
        args.directory, args.terms, any_mode=args.any,
        modality=args.modality, kind=args.kind, step=args.step,
        after=after, before=before, recursive=args.recursive)
    if args.sort == "score":
        found.sort(key=lambda m: (-m["score"], m["event"].get("ts", ""),
                                  m["file"], m["line"]))
    else:
        found.sort(key=lambda m: (m["event"].get("ts", ""),
                                  m["file"], m["line"]))
    total = len(found)
    if args.limit:
        found = found[:args.limit]
    if args.count:
        print(total)
    elif args.json:
        print(json.dumps(found, indent=2))
    else:
        for match in found:
            print(format_match(match))
    if skipped:
        print("warning: skipped %d malformed line(s)" % skipped,
              file=sys.stderr)
    if total == 0:
        print("No matches.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
