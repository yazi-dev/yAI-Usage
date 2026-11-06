"""Sits between Claude Code and your status line.

Claude Code hands its status line the official rate_limits data on stdin. This keeps a
copy of only that part for the panel, then runs your original status line unchanged.
It must never get in the way: any problem here still lets the original run.
"""

import json
import os
import subprocess
import sys
import time

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
SNAPSHOT = os.path.join(DATA, "claude_limits.json")
ORIGINAL = os.path.join(DATA, "statusline_original.json")


def save_limits(raw):
    limits = json.loads(raw).get("rate_limits")
    if not limits:
        return
    try:
        with open(SNAPSHOT, encoding="utf-8") as fh:
            merged = json.load(fh)
    except (OSError, ValueError):
        merged = {}
    # Claude Code drops a window once it resets, so keep what the other window said.
    for key in ("five_hour", "seven_day"):
        report = limits.get(key)
        if report and report.get("used_percentage") is not None:
            merged[key] = {"used_percentage": report["used_percentage"], "resets_at": report.get("resets_at")}
    merged["captured_at"] = time.time()
    temp = f"{SNAPSHOT}.{os.getpid()}.tmp"   # several Claude sessions can run at once
    with open(temp, "w", encoding="utf-8") as fh:
        json.dump(merged, fh)
    os.replace(temp, SNAPSHOT)


def main():
    raw = sys.stdin.buffer.read()
    try:
        save_limits(raw)
    except Exception:
        pass
    try:
        with open(ORIGINAL, encoding="utf-8") as fh:
            command = json.load(fh).get("command")
    except (OSError, ValueError):
        command = None
    if command:
        return subprocess.run(command, input=raw, shell=True, stderr=subprocess.DEVNULL).returncode
    return 0


if __name__ == "__main__":
    sys.exit(main())
