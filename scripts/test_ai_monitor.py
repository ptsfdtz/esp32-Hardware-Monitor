import contextlib
import datetime as dt
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest

import ai_monitor as ai


class AiTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        self.now = time.time()
        self.future = self.now + 600

    def test_snapshot_ignores_only_the_invalid_window(self):
        for row in ([7], [7, self.future, 0], ["unknown", self.future], [101, self.future],
                    [True, self.future], [7, "later"], [7, float("inf")], [7, 10**400], {"used": 7}):
            with self.subTest(row=row):
                limits = {"300": row, "10080": [19, self.future]}
                self.assertEqual(ai.snapshot(ai.RUN, limits, self.now), (ai.RUN, -1, 19))
        self.assertEqual(ai.snapshot(ai.RUN, [], self.now), (ai.RUN, -1, -1))

    def test_codex_bad_quota_does_not_replace_valid_measurements(self):
        weekly = {"window_minutes": 10080, "used_percent": 19, "resets_at": self.future}
        for primary in ("invalid", dict(weekly, window_minutes=300, used_percent=-1)):
            with self.subTest(primary=primary):
                self.assertEqual(ai.codex_limits({"primary": primary, "secondary": weekly}),
                                 {"10080": (19, self.future)})
                self.assertEqual(ai.codex_limits({"primary": primary}), {})

    def test_codex_incremental_and_expired(self):
        root = self.folder / dt.date.today().strftime("%Y/%m/%d")
        root.mkdir(parents=True)
        f = root / "rollout-test.jsonl"
        reader = ai.Codex(self.folder)

        def event(kind, **kwargs):
            return json.dumps(dict(type="event_msg", timestamp=dt.datetime.now(dt.timezone.utc).isoformat(),
                                   payload=dict(type=kind, **kwargs)), separators=(",", ":"))
        q = {"primary": {"window_minutes": 10080, "used_percent": 5, "resets_at": self.future}}
        f.write_text(event("token_count", rate_limits=q) + "\n" + event("task_complete")[:24])
        self.assertEqual(reader.sample(self.now), (ai.RUN, -1, 5))
        with f.open("a") as out:
            out.write(event("task_complete")[24:] + "\n")
        self.assertEqual(reader.sample(self.now + 1), (ai.DONE, -1, 5))
        self.assertEqual(reader.sample(self.future), (ai.IDLE, -1, -1))

    def test_gemini_used_not_remaining(self):
        reset = dt.datetime.fromtimestamp(self.future, dt.timezone.utc).isoformat()
        b = {"window": "weekly", "remaining_fraction": 0.72, "reset_time": reset}
        data = {"command": {"data": {"groups": [
            {"name": "Gemini Models", "buckets": [b]},
            {"name": "Other", "buckets": [dict(b, remaining_fraction=0)]}]}}}
        self.assertEqual(ai.snapshot(ai.IDLE, ai.gemini_limits(data), self.now), (ai.IDLE, -1, 28))
        b["remaining_fraction"] = 1
        self.assertEqual(ai.snapshot(ai.IDLE, ai.gemini_limits(data), self.now)[2], 0)

    def test_gemini_invalid_bucket_does_not_hide_weekly(self):
        reset = dt.datetime.fromtimestamp(self.future, dt.timezone.utc).isoformat()
        weekly = {"window": "weekly", "remaining_fraction": 0.8, "reset_time": reset}
        buckets = [dict(weekly, window="5h", reset_time="bad-date"), None, weekly]
        data = {"command": {"data": {"groups": [
            {"name": "Gemini", "buckets": buckets}, {"name": "Gemini"}, None]}}}
        self.assertEqual(ai.snapshot(ai.IDLE, ai.gemini_limits(data), self.now), (ai.IDLE, -1, 20))

    def test_gemini_five_hour_name_is_a_whole_duration(self):
        reset = dt.datetime.fromtimestamp(self.future, dt.timezone.utc).isoformat()
        bucket = {"name": "15-hour limit", "remaining_fraction": 0.7, "reset_time": reset}
        data = {"command": {"data": {"groups": [{"name": "Gemini", "buckets": [bucket]}]}}}
        self.assertEqual(ai.gemini_limits(data), {})
        bucket["name"] = "5-hour limit"
        self.assertEqual(ai.snapshot(ai.IDLE, ai.gemini_limits(data), self.now), (ai.IDLE, 30, -1))

    def test_antigravity_busy_is_bounded(self):
        db = self.folder / "ag.db"
        with sqlite3.connect(db) as conn:
            conn.execute("CREATE TABLE conversation_summaries(status,not_fully_idle,last_modified_time,killed)")
            conn.execute("INSERT INTO conversation_summaries VALUES ('CASCADE_RUN_STATUS_RUNNING',1,?,0)",
                         (dt.datetime.now(dt.timezone.utc).isoformat(),))
        conn.close()
        self.assertEqual(ai.gemini_state(db, self.now), ai.RUN)
        self.assertEqual(ai.gemini_state(db, self.now + 901), ai.IDLE)

    def test_claude_multiple_sessions_and_privacy(self):
        q = {"five_hour": {"used_percentage": 32.6, "resets_at": self.future},
             "seven_day": {"used_percentage": 0, "resets_at": self.future}}
        with contextlib.redirect_stdout(io.StringIO()):
            ai.claude_event({"rate_limits": q}, self.folder, self.now)
        for session, event, state in [
            ("one", "UserPromptSubmit", ai.RUN), ("two", "Stop", ai.RUN),
            ("one", "PermissionRequest", ai.WAIT), ("one", "Stop", ai.DONE)]:
            ai.claude_event({"session_id": session, "hook_event_name": event, "prompt": "private"},
                            self.folder, self.now)
            self.assertEqual(ai.claude_sample(self.folder, self.now), (state, 33, 0))
        self.assertTrue(all("private" not in p.read_text() for p in self.folder.iterdir()))

    def test_wire(self):
        self.assertEqual(ai.wire([(ai.RUN, -1, 5), (ai.IDLE, -1, 0), ai.EMPTY]),
                         "AI=2,-1,5|1,-1,0|0,-1,-1")


if __name__ == "__main__":
    unittest.main()
