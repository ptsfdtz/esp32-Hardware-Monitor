"""Read local AI client telemetry. Only numeric status and usage leave this process."""
import argparse
import datetime as dt
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import threading
import time

HOME = Path.home()
APP = Path(os.getenv("LOCALAPPDATA", HOME)) / "ESP32HardwareMonitor"
CLAUDE = APP / "claude-events"
OFF, IDLE, RUN, WAIT, DONE, ERROR, STOP = range(7)
LABELS = ("NO DATA", "IDLE", "WORKING", "WAIT", "DONE", "ERROR", "STOPPED")
PROVIDERS = ("Codex", "Gemini", "Claude")
EMPTY = (OFF, -1, -1)
DATA_ERRORS = (OSError, ValueError, TypeError, OverflowError, AttributeError, KeyError, sqlite3.Error)


def epoch(text):
    return dt.datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()


def window(usage, reset):
    if type(usage) not in (float, int) or not 0 <= usage <= 100:
        return None
    if type(reset) not in (float, int):
        return None
    try:
        if not math.isfinite(reset):
            return None
    except OverflowError:  # JSON integers need not fit in a float.
        return None
    return (int(usage + 0.5), reset)


def snapshot(state, limits, now):
    def used(minutes):
        row = limits.get(str(minutes)) if isinstance(limits, dict) else None
        if not isinstance(row, (list, tuple)) or len(row) != 2:
            return -1
        item = window(*row)
        return item[0] if item and item[1] > now else -1
    return (state, used(300), used(10080))


def codex_limits(bucket):
    if not isinstance(bucket, dict) or bucket.get("limit_id") not in (None, "codex"):
        return {}
    result = {}
    for name in ("primary", "secondary"):
        row = bucket.get(name)
        if not isinstance(row, dict):
            continue
        key = row.get("window_minutes")
        if key in (300, 10080):
            item = window(row.get("used_percent"), row.get("resets_at"))
            if item:
                result[str(int(key))] = item
    return result


def aggregate(events, now):
    # A completed conversation must not hide another running on the same PC.
    if not events:
        return IDLE
    for priority in (WAIT, RUN):
        if any(s == priority and -10 <= now - t < 900 for t, s in events):
            return priority
    t, state = max(events)
    if state in (DONE, STOP, ERROR) and -10 <= now - t < 15:
        return state
    return IDLE


class Codex:
    def __init__(self, root):
        self.root = root
        self.files = {}
        self.next_scan = 0
        self.last_quota = 0
        self.limits = {}

    def update(self, path, record):
        # Windows does not reliably update LastWriteTime while a rollout is open.
        size = path.stat().st_size
        if size == record["pos"]:
            return
        with path.open("rb") as f:
            if size < record["pos"] or size - record["pos"] > 2**20:
                f.seek(max(0, size - 2**20))
                if f.tell():
                    f.readline(2**20)
            else:
                f.seek(record["pos"])
            record["pos"] = f.tell()
            for line in f:
                if not line.endswith(b"\n"):
                    break
                record["pos"] += len(line)
                if b'"type":"event_msg"' not in line[:160]:
                    continue
                try:
                    entry = json.loads(line)
                    event = entry["payload"]
                    stamp = epoch(entry["timestamp"])
                    kind = event["type"]
                    if kind == "token_count" and stamp >= self.last_quota:
                        limits = codex_limits(event.get("rate_limits"))
                        if limits:
                            self.limits, self.last_quota = limits, stamp
                    if kind in ("task_started", "token_count"):
                        record["event"] = stamp, RUN
                    elif kind == "task_complete":
                        record["event"] = stamp, DONE
                    elif kind in ("turn_aborted", "task_aborted"):
                        record["event"] = stamp, STOP
                    elif kind == "error":
                        record["event"] = stamp, ERROR
                except DATA_ERRORS:
                    continue

    def sample(self, now):
        if now >= self.next_scan:
            self.next_scan = now + 5
            paths = []
            for n in range(3):
                folder = self.root / (dt.date.fromtimestamp(now) - dt.timedelta(days=n)).strftime("%Y/%m/%d")
                paths.extend(folder.glob("rollout-*.jsonl"))
            recent = sorted(paths, key=lambda p: p.stat().st_mtime, reverse=True)[:32]
            self.files = {p: self.files.get(p, {"pos": 0}) for p in recent}
        for path, record in self.files.items():
            try:
                self.update(path, record)
            except OSError:
                continue
        events = [r["event"] for r in self.files.values() if "event" in r]
        state = aggregate(events, now) if self.root.is_dir() else OFF
        return snapshot(state, self.limits if now - self.last_quota < 86400 else {}, now)


def gemini_limits(data):
    limits = {}
    for g in data["command"]["data"]["groups"]:
        if not isinstance(g, dict) or not isinstance(g.get("name"), str):
            continue
        if "gemini" not in g["name"].lower() or not isinstance(g.get("buckets"), list):
            continue
        for b in g["buckets"]:
            if not isinstance(b, dict):
                continue
            label = b.get("window")
            name = label.lower().replace("-", "_") if isinstance(label, str) else ""
            mins = {"weekly": "10080", "five_hour": "300", "five_hours": "300",
                    "5h": "300", "5_hour": "300"}.get(name)
            title = b.get("name")
            if not mins and isinstance(title, str) and re.search(r"\b5[- ]hours?\b", title, re.I):
                mins = "300"
            fraction = b.get("remaining_fraction")
            reset = b.get("reset_time")
            if not mins or type(fraction) not in (float, int) or not 0 <= fraction <= 1:
                continue
            if isinstance(reset, str):
                try:
                    limits[mins] = window((1 - fraction) * 100, epoch(reset))
                except (ValueError, OverflowError, OSError):
                    continue
    return limits


def gemini_state(db, now):
    if not db.is_file():
        return OFF
    conn = sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=0.1)
    try:
        rows = conn.execute("""SELECT status, not_fully_idle, last_modified_time
                               FROM conversation_summaries WHERE killed=0
                               ORDER BY last_modified_time DESC LIMIT 32""")
        events = []
        for status, active, stamp in rows:
            t = epoch(stamp)
            if "WAIT" in status:
                events.append((t, WAIT))
            elif active or status.endswith(("_RUNNING", "_IN_PROGRESS")):
                events.append((t, RUN))
        return aggregate(events, now)
    finally:
        conn.close()


class Gemini:
    def __init__(self):
        self.cache = (0, {})
        self.next_poll = 0
        self.db = HOME / ".gemini/antigravity/conversation_summaries.db"

    def refresh(self, cli):
        try:
            result = subprocess.run([str(cli), "usage", "--json"], timeout=30,
                                    capture_output=True, stdin=subprocess.DEVNULL,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if result.returncode == 0:
                self.cache = time.time(), gemini_limits(json.loads(result.stdout))
        except (subprocess.SubprocessError,) + DATA_ERRORS:
            pass

    def sample(self, now):
        if now >= self.next_poll:
            self.next_poll = now + 300
            for cli in (APP / "agy.exe", APP.parent / "agy/bin/agy.exe", HOME / ".local/bin/agy.exe"):
                if cli.is_file():
                    threading.Thread(target=self.refresh, args=(cli,), daemon=True).start()
                    break
        stamp, limits = self.cache
        try:
            state = gemini_state(self.db, now)
        except DATA_ERRORS:
            state = OFF
        return snapshot(state, limits if now - stamp < 900 else {}, now)


def claude_event(data, folder, now):
    # Do not persist commands, prompts, usernames, session IDs or transcripts.
    folder.mkdir(parents=True, exist_ok=True)
    event = data.get("hook_event_name")
    if not event:
        rates = data.get("rate_limits") or {}
        values = {}
        for name, key in (("five_hour", "300"), ("seven_day", "10080")):
            row = rates.get(name) or {}
            values[key] = window(row.get("used_percentage"), row.get("resets_at"))
        dest = folder / "quota.json"
        record = [now, values]
    else:
        states = {"UserPromptSubmit": RUN, "PreToolUse": RUN, "PostToolUse": RUN,
                  "PostToolUseFailure": RUN, "PermissionRequest": WAIT, "Stop": DONE,
                  "Interrupt": STOP, "StopFailure": ERROR, "SessionEnd": IDLE}
        if event not in states:
            return
        key = hashlib.sha256(data["session_id"].encode()).hexdigest()[:20]
        dest = folder / (key + ".json")
        record = [now, states[event]]
    tmp = dest.with_suffix("." + str(os.getpid()) + ".tmp")
    tmp.write_text(json.dumps(record), encoding="utf-8")
    tmp.replace(dest)
    if not event:
        _, short, week = snapshot(IDLE, values, now)
        print("  ".join(f"{name} {n}%" for name, n in (("5h", short), ("7d", week)) if n >= 0) or "Claude Code")


def claude_sample(folder, now):
    limits, events = {}, []
    for path in folder.glob("*.json"):
        try:
            t, value = json.loads(path.read_text(encoding="utf-8"))
            if path.name == "quota.json":
                if now - t < 86400:
                    limits = value
            elif now - t < 900:
                events.append((t, value))
        except DATA_ERRORS:
            continue
    return snapshot(aggregate(events, now) if events or limits else OFF, limits, now)


def collect(readers):
    now = time.time()
    rows = []
    for read in readers:
        try:
            rows.append(read(now))
        except DATA_ERRORS:
            rows.append(EMPTY)
    return rows


def wire(rows):
    return "AI=" + "|".join(",".join(map(str, row)) for row in rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--claude", action="store_true")
    parser.add_argument("--pipe", action="store_true")
    args = parser.parse_args()
    if args.claude:
        try:
            claude_event(json.load(sys.stdin.buffer), CLAUDE, time.time())
        except DATA_ERRORS:
            pass
    else:
        codex = Codex(Path(os.getenv("CODEX_HOME", HOME / ".codex")) / "sessions")
        gemini = Gemini()
        readers = [codex.sample, gemini.sample, lambda now: claude_sample(CLAUDE, now)]
        if args.pipe:
            for _ in sys.stdin:
                print(wire(collect(readers)), flush=True)
        else:
            gemini.sample(time.time())
            for task in threading.enumerate():
                if task is not threading.main_thread():
                    task.join(31)
            for name, (status, short, week) in zip(PROVIDERS, collect(readers)):
                print(name, LABELS[status], *[k + (str(v) + "%" if v >= 0 else "--")
                      for k, v in (("5h=", short), ("7d=", week))])
