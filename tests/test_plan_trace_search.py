"""Tests for plan_trace_search.py — 12 tests, stdlib only."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import plan_trace_search as pts


def write_trace(directory, name, events, subdir=None):
    target = os.path.join(directory, subdir) if subdir else directory
    os.makedirs(target, exist_ok=True)
    path = os.path.join(target, name)
    with open(path, "w", encoding="utf-8") as f:
        for event in events:
            f.write(json.dumps(event) + "\n")
    return path


def event(step, ts, modality="text", kind="note", ref="", note=""):
    return {"step_id": step, "ts": ts, "modality": modality,
            "kind": kind, "ref": ref, "note": note}


class SearchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        write_trace(self.dir, "a.jsonl", [
            event("s1", "2026-12-04T09:00:00Z", kind="approve",
                  note="Approved the refund for order 4417"),
            event("s2", "2026-12-04T09:05:00Z", kind="send",
                  note="Refund sent to the customer"),
            event("s3", "2026-12-04T09:10:00Z", modality="image",
                  kind="note", ref="evidence/chart.png",
                  note="Chart shows refund volume rising"),
        ])
        write_trace(self.dir, "b.jsonl", [
            event("s1", "2026-12-04T10:00:00Z", kind="approve",
                  note="Production deploy approved"),
            event("s2", "2026-12-04T10:05:00Z", kind="send",
                  note="Deploy sent to production"),
        ])

    def tearDown(self):
        self.tmp.cleanup()

    def files(self, matches):
        return sorted((m["file"], m["line"]) for m in matches)

    def test_term_in_note(self):
        found, _ = pts.search(self.dir, ["refund"])
        self.assertEqual(len(found), 3)
        self.assertEqual(self.files(found),
                         [("a.jsonl", 1), ("a.jsonl", 2), ("a.jsonl", 3)])

    def test_term_in_ref(self):
        found, _ = pts.search(self.dir, ["chart.png"])
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["event"]["step_id"], "s3")

    def test_case_insensitive(self):
        found, _ = pts.search(self.dir, ["REFUND"])
        self.assertEqual(len(found), 3)

    def test_terms_default_and(self):
        found, _ = pts.search(self.dir, ["refund", "customer"])
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["line"], 2)

    def test_any_switch_or(self):
        found, _ = pts.search(self.dir, ["refund", "deploy"], any_mode=True)
        self.assertEqual(len(found), 5)

    def test_modality_filter(self):
        found, _ = pts.search(self.dir, ["refund"], modality="image")
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["event"]["modality"], "image")

    def test_kind_filter(self):
        found, _ = pts.search(self.dir, ["refund"], kind="approve")
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["event"]["kind"], "approve")

    def test_time_window(self):
        after = pts.parse_ts("2026-12-04T09:30:00Z")
        before = pts.parse_ts("2026-12-04T10:30:00Z")
        found, _ = pts.search(self.dir, ["deploy"], after=after, before=before)
        self.assertEqual(len(found), 2)
        self.assertEqual(self.files(found),
                         [("b.jsonl", 1), ("b.jsonl", 2)])

    def test_no_matches(self):
        found, _ = pts.search(self.dir, ["no-such-word"])
        self.assertEqual(found, [])

    def test_malformed_lines_skipped(self):
        with open(os.path.join(self.dir, "a.jsonl"), "a") as f:
            f.write("this is not json\n")
            f.write('{"no_step_id": true}\n')
        found, skipped = pts.search(self.dir, ["refund"])
        self.assertEqual(len(found), 3)
        self.assertEqual(skipped, 2)

    def test_recursive_discovers_nested(self):
        write_trace(self.dir, "c.jsonl", [
            event("s1", "2026-12-04T11:00:00Z",
                  note="Nested refund case"),
        ], subdir="archive")
        found, _ = pts.search(self.dir, ["refund"])
        self.assertEqual(len(found), 3)
        found, _ = pts.search(self.dir, ["refund"], recursive=True)
        self.assertEqual(len(found), 4)

    def test_main_exit_codes(self):
        self.assertEqual(pts.main([self.dir, "refund"]), 0)
        self.assertEqual(pts.main([self.dir, "no-such-word"]), 1)
        self.assertEqual(pts.main(["/does/not/exist", "refund"]), 3)
        self.assertEqual(pts.main([self.dir]), 3)
        self.assertEqual(pts.main([self.dir, "refund", "--after", "junk"]), 3)


if __name__ == "__main__":
    unittest.main()
