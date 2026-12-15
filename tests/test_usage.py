"""Run from the project folder: python -m unittest discover -s tests"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from yaiusage import logs, prices, stats  # noqa: E402

TABLE = {
    "claude-opus-5-5": {"input": 4e-6, "output": 2e-5, "write": 5e-6, "write_1h": 8e-6, "read": 2e-7},
    "gpt-5.6-sol": {"input": 4e-6, "output": 2e-5, "write": 5e-6, "read": 4e-7},
}
NOW_ISO = datetime.now().astimezone().isoformat()


def claude_line(msg_id="m1", req="r1", output=10, ts=NOW_ISO, model="claude-opus-5-5", kind="assistant"):
    return json.dumps({
        "type": kind, "timestamp": ts, "requestId": req,
        "message": {"id": msg_id, "model": model, "content": [{"type": "text", "text": "SECRET TEXT"}],
                    "usage": {"input_tokens": 100, "output_tokens": output,
                              "cache_creation_input_tokens": 1000, "cache_read_input_tokens": 5000,
                              "cache_creation": {"ephemeral_1h_input_tokens": 1000, "ephemeral_5m_input_tokens": 0}}},
    }) + "\n"


def codex_record(resp="resp1", ts=NOW_ISO):
    return json.dumps({"type": "token_usage_record", "timestamp": ts, "ordinal": 1, "payload": {
        "response_id": resp, "usage": {"input_tokens": 1000, "cached_input_tokens": 800,
                                       "cache_write_input_tokens": 0, "output_tokens": 50}}}) + "\n"


def codex_count(total=1050, used=37.0, ts=NOW_ISO):
    return json.dumps({"type": "event_msg", "timestamp": ts, "payload": {
        "type": "token_count",
        "info": {"total_token_usage": {"total_tokens": total},
                 "last_token_usage": {"input_tokens": 1000, "cached_input_tokens": 800, "output_tokens": 50}},
        "rate_limits": {"primary": {"used_percent": used, "window_minutes": 300, "resets_at": 2000000000},
                        "secondary": {"used_percent": 14.0, "window_minutes": 10080, "resets_at": 2000000000},
                        "plan_type": "plus"}}}) + "\n"


class ScanTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="yai-test-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.claude = self.dir / "claude"
        self.codex = self.dir / "codex"
        (self.claude / "projects" / "p").mkdir(parents=True)
        (self.codex / "sessions" / "2026").mkdir(parents=True)
        self.cfile = self.claude / "projects" / "p" / "s.jsonl"
        self.xfile = self.codex / "sessions" / "2026" / "rollout-a.jsonl"

    def scanner(self):
        return logs.Scanner(self.dir / "cache.json", self.claude, self.codex)

    def write(self, path, text, mode="a"):
        with open(path, mode, encoding="utf-8", newline="") as fh:
            fh.write(text)

    def test_streaming_duplicates_merge_keeping_final_output(self):
        self.write(self.cfile, claude_line(output=1) + claude_line(output=582) + claude_line("m2", "r2"))
        s = self.scanner()
        s.scan()
        events = s.events()
        self.assertEqual(len(events), 2)
        self.assertEqual(max(e[logs.OUTPUT] for e in events), 582)

    def test_same_message_in_two_files_counts_once(self):
        self.write(self.cfile, claude_line())
        self.write(self.claude / "projects" / "p" / "sub.jsonl", claude_line())
        s = self.scanner()
        s.scan()
        self.assertEqual(len(s.events()), 1)

    def test_synthetic_and_user_lines_ignored(self):
        self.write(self.cfile, claude_line(model="<synthetic>") + claude_line(kind="user") + "not json\n")
        s = self.scanner()
        s.scan()
        self.assertEqual(s.events(), [])

    def test_incremental_and_half_written_line(self):
        full = claude_line("m2", "r2")
        self.write(self.cfile, claude_line() + full[:40])
        s = self.scanner()
        s.scan()
        self.assertEqual(len(s.events()), 1)
        self.write(self.cfile, full[40:])
        self.assertTrue(s.scan())
        self.assertEqual(len(s.events()), 2)
        self.assertFalse(s.scan())

    def test_cache_survives_restart_and_deleted_logs(self):
        self.write(self.cfile, claude_line())
        self.scanner().scan()
        os.remove(self.cfile)
        s = self.scanner()
        s.scan()
        self.assertEqual(len(s.events()), 1)

    def test_rewritten_shorter_file_is_rescanned(self):
        self.write(self.cfile, claude_line() + claude_line("m2", "r2"))
        s = self.scanner()
        s.scan()
        self.write(self.cfile, claude_line("m3", "r3"), "w")
        s.scan()
        self.assertEqual({e[logs.KEY] for e in s.events()}, {"m3:r3"})

    def test_no_message_text_is_stored(self):
        self.write(self.cfile, claude_line())
        self.scanner().scan()
        self.assertNotIn("SECRET TEXT", (self.dir / "cache.json").read_text(encoding="utf-8"))

    def test_codex_prefers_usage_records_and_splits_cached(self):
        ctx = json.dumps({"type": "turn_context", "payload": {"model": "gpt-5.6-sol"}}) + "\n"
        self.write(self.xfile, ctx + codex_record() + codex_count())
        s = self.scanner()
        s.scan()
        events = s.events()
        self.assertEqual(len(events), 1)
        e = events[0]
        self.assertEqual((e[logs.MODEL], e[logs.INPUT], e[logs.READ], e[logs.OUTPUT]), ("gpt-5.6-sol", 200, 800, 50))

    def test_codex_old_format_uses_counts_and_skips_repeats(self):
        ctx = json.dumps({"type": "turn_context", "payload": {"model": "gpt-5.5"}}) + "\n"
        self.write(self.xfile, ctx + codex_count(1050) + codex_count(1050) + codex_count(2100))
        s = self.scanner()
        s.scan()
        self.assertEqual(len(s.events()), 2)

    def test_codex_limits_latest_across_files(self):
        old = (datetime.now().astimezone() - timedelta(days=1)).isoformat()
        self.write(self.xfile, codex_count(used=90.0, ts=old))
        self.write(self.codex / "sessions" / "2026" / "rollout-b.jsonl", codex_count(used=37.0))
        s = self.scanner()
        s.scan()
        report = s.codex_limits()
        self.assertEqual(report["primary"]["used_percent"], 37.0)
        self.assertEqual(report["plan"], "plus")


def event(ts=None, tool="claude", model="claude-opus-5-5", inp=100, out=10, w5=0, w1=1000, read=5000, key="k"):
    return [ts or datetime.now().timestamp(), tool, model, inp, out, w5, w1, read, key]


class CostTests(unittest.TestCase):
    def test_cost_uses_each_token_kind_rate(self):
        cost = prices.event_cost(event(), TABLE["claude-opus-5-5"])
        self.assertAlmostEqual(cost, 100 * 4e-6 + 10 * 2e-5 + 1000 * 8e-6 + 5000 * 2e-7)

    def test_write_1h_falls_back_to_write_rate(self):
        cost = prices.event_cost(event(inp=0, out=0, w1=1000, read=0), {"input": 1e-6, "write": 5e-6})
        self.assertAlmostEqual(cost, 1000 * 5e-6)

    def test_find_strips_date_suffix(self):
        self.assertIs(prices.find(TABLE, "claude-opus-5-5-20261001"), TABLE["claude-opus-5-5"])
        self.assertIs(prices.find(TABLE, "gpt-5.6-sol-2026-10-01"), TABLE["gpt-5.6-sol"])
        self.assertIsNone(prices.find(TABLE, "mystery-model"))

    def test_trim_keeps_only_first_party_prices(self):
        out = prices.trim({"claude-x": {"input_cost_per_token": 1, "output_cost_per_token": 2},
                           "us.anthropic.claude-x": {"input_cost_per_token": 1},
                           "claude-y": {"mode": "chat"}, "sample_spec": {}})
        self.assertEqual(out, {"claude-x": {"input": 1, "output": 2}})

    def test_snapshot_has_models_in_use(self):
        table = prices.load(ROOT / "missing.json", ROOT / "yaiusage" / "prices_snapshot.json")
        self.assertIn("claude-opus-5-5", table)
        self.assertIn("gpt-5.6-sol", table)


class AggregateTests(unittest.TestCase):
    TODAY = date(2026, 11, 6)

    def at(self, day):
        return datetime(day.year, day.month, day.day, 12).timestamp()

    def test_window_totals_and_daily(self):
        events = [event(self.at(self.TODAY), key="a"),
                  event(self.at(self.TODAY - timedelta(days=6)), key="b"),
                  event(self.at(self.TODAY - timedelta(days=7)), key="old")]
        s = stats.aggregate(events, 7, "all", TABLE, self.TODAY)
        self.assertEqual(len(s.days), 7)
        self.assertEqual(s.total, 2 * 6110)
        self.assertEqual(s.days[-1][1]["claude"], 6110)
        self.assertEqual(s.days[0][0], self.TODAY - timedelta(days=6))

    def test_source_filter(self):
        events = [event(self.at(self.TODAY), key="a"),
                  event(self.at(self.TODAY), tool="codex", model="gpt-5.6-sol", key="b")]
        self.assertEqual(stats.aggregate(events, 7, "codex", TABLE, self.TODAY).by_tool["claude"][0], 0)
        both = stats.aggregate(events, 7, "all", TABLE, self.TODAY)
        self.assertGreater(both.by_tool["codex"][0], 0)
        self.assertEqual(len(both.by_model), 2)

    def test_unknown_model_is_reported_not_priced_as_zero(self):
        s = stats.aggregate([event(self.at(self.TODAY), model="mystery")], 7, "all", TABLE, self.TODAY)
        self.assertEqual(s.unpriced, s.total)
        self.assertEqual(s.cost, 0)
        self.assertIsNone(s.by_model[0][3])

    def test_empty_keeps_all_days(self):
        s = stats.aggregate([], 30, "all", TABLE, self.TODAY)
        self.assertEqual((len(s.days), s.total, s.by_model), (30, 0, []))


class FormatTests(unittest.TestCase):
    def test_tokens(self):
        for value, text in ((7_040_000_000, "7,0B"), (572_000_000, "572M"), (1_500_000, "1,5M"), (12_300, "12K"),
                            (1_230, "1,2K"), (999, "999"), (0, "0")):
            self.assertEqual(stats.fmt_tokens(value), text)

    def test_money(self):
        self.assertEqual(stats.fmt_money(3560.4), "$3.560")
        self.assertEqual(stats.fmt_money(12.5), "$12,50")
        self.assertEqual(stats.fmt_money(0), "$0,00")

    def test_duration(self):
        self.assertEqual(stats.fmt_duration(3 * 3600 + 12 * 60), "3sa 12dk")
        self.assertEqual(stats.fmt_duration(2 * 86400 + 5 * 3600), "2g 5sa")
        self.assertEqual(stats.fmt_duration(10), "1dk")

    def test_axis(self):
        self.assertEqual(stats.nice_ceiling(572_000_000), 1_000_000_000)
        self.assertEqual(stats.nice_ceiling(180), 200)
        self.assertEqual(stats.nice_ceiling(0), 1)
        self.assertEqual(stats.nice_ceiling(1000), 1000)


class LimitTests(unittest.TestCase):
    NOW = 1_000_000.0

    def test_claude_windows(self):
        snap = {"five_hour": {"used_percentage": 23.5, "resets_at": self.NOW + 3600},
                "seven_day": {"used_percentage": 41.2, "resets_at": self.NOW + 86400}}
        w = stats.claude_windows(snap, self.NOW)
        self.assertEqual([x.label for x in w], ["5 saatlik", "7 günlük"])
        self.assertAlmostEqual(w[0].left, 76.5)

    def test_passed_reset_means_full(self):
        snap = {"five_hour": {"used_percentage": 99, "resets_at": self.NOW - 1}}
        w = stats.claude_windows(snap, self.NOW)[0]
        self.assertEqual((w.left, w.was_reset), (100.0, True))
        self.assertIsNone(stats.pace_note(w, self.NOW))

    def test_missing_data(self):
        self.assertEqual(stats.claude_windows(None, self.NOW), [])
        self.assertEqual(stats.claude_windows({"five_hour": {"resets_at": 1}}, self.NOW), [])
        self.assertEqual(stats.codex_windows(None, self.NOW), [])

    def test_codex_windows(self):
        rep = {"primary": {"used_percent": 37.0, "window_minutes": 300, "resets_at": self.NOW + 60},
               "secondary": {"used_percent": 14.0, "window_minutes": 10080, "resets_at": self.NOW + 60}}
        w = stats.codex_windows(rep, self.NOW)
        self.assertEqual([(x.label, x.used) for x in w], [("5 saatlik", 37.0), ("7 günlük", 14.0)])

    def test_pace(self):
        # 1 hour into 5: 50% used means 1 more hour, with 4 hours until the reset.
        w = stats.Window("5", 50.0, self.NOW + 4 * 3600, 5 * 3600)
        kind, text = stats.pace_note(w, self.NOW)
        self.assertEqual(kind, "fast")
        self.assertIn("1sa 0dk", text)
        w = stats.Window("5", 10.0, self.NOW + 3600, 5 * 3600)
        self.assertEqual(stats.pace_note(w, self.NOW)[0], "ok")
        self.assertIsNone(stats.pace_note(stats.Window("5", 1.0, self.NOW + 5 * 3600 - 60, 5 * 3600), self.NOW))

    def test_levels(self):
        self.assertEqual([stats.level(x) for x in (80, 34, 14)], ["good", "warning", "critical"])


class WrapTests(unittest.TestCase):
    """Runs a copy of the wrapper for real, with its own data folder."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="yai-wrap-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        shutil.copy(ROOT / "statusline_wrap.py", self.dir)
        (self.dir / "data").mkdir()
        self.snap = self.dir / "data" / "claude_limits.json"

    def original(self, command):
        (self.dir / "data" / "statusline_original.json").write_text(json.dumps({"command": command}), encoding="utf-8")

    def run_wrap(self, payload):
        return subprocess.run([sys.executable, str(self.dir / "statusline_wrap.py")], input=payload,
                              capture_output=True, timeout=30)

    def echo_command(self):
        script = self.dir / "echo.py"
        script.write_text("import sys;d=sys.stdin.buffer.read();sys.stdout.buffer.write(b'LINE:'+d[:5])", encoding="utf-8")
        return f'"{sys.executable}" "{script}"'

    def test_saves_limits_and_passes_everything_to_original(self):
        self.original(self.echo_command())
        body = {"cwd": "C:/secret/path", "rate_limits": {"five_hour": {"used_percentage": 23.5, "resets_at": 5}}}
        result = self.run_wrap(json.dumps(body).encode())
        self.assertEqual(result.stdout, b'LINE:{"cwd')
        saved = json.loads(self.snap.read_text(encoding="utf-8"))
        self.assertEqual(saved["five_hour"], {"used_percentage": 23.5, "resets_at": 5})
        self.assertNotIn("secret", self.snap.read_text(encoding="utf-8"))

    def test_other_window_is_kept_when_one_is_dropped(self):
        self.original("")
        self.run_wrap(json.dumps({"rate_limits": {"seven_day": {"used_percentage": 40, "resets_at": 9},
                                                  "five_hour": {"used_percentage": 90, "resets_at": 5}}}).encode())
        self.run_wrap(json.dumps({"rate_limits": {"seven_day": {"used_percentage": 41, "resets_at": 9}}}).encode())
        saved = json.loads(self.snap.read_text(encoding="utf-8"))
        self.assertEqual((saved["seven_day"]["used_percentage"], saved["five_hour"]["used_percentage"]), (41, 90))

    def test_bad_input_still_runs_original(self):
        self.original(self.echo_command())
        result = self.run_wrap(b"not json")
        self.assertEqual(result.stdout, b"LINE:not j")
        self.assertFalse(self.snap.exists())

    def test_no_rate_limits_leaves_snapshot_alone(self):
        self.original("")
        self.snap.write_text('{"five_hour": {"used_percentage": 1, "resets_at": 2}}', encoding="utf-8")
        self.run_wrap(b'{"cwd": "x"}')
        self.assertIn('"used_percentage": 1', self.snap.read_text(encoding="utf-8"))

    def test_missing_original_file_is_fine(self):
        self.assertEqual(self.run_wrap(b"{}").returncode, 0)


class FixTests(unittest.TestCase):
    """One test per bug fixed in the second version."""

    def test_tokens_round_before_choosing_the_unit(self):
        for value, text in ((9_960_000, "10M"), (9_999, "10K"), (999_960, "1,0M"), (999_600_000, "1,0B"),
                            (12_300_000_000, "12B"), (999.6, "1,0K"), (-5, "0")):
            self.assertEqual(stats.fmt_tokens(value), text)

    def test_money_rounds_before_grouping(self):
        self.assertEqual(stats.fmt_money(999.996), "$1.000")
        self.assertEqual(stats.fmt_money(999.994), "$999,99")

    def test_lines_without_ids_are_not_merged(self):
        def line(uuid):
            record = json.loads(claude_line())
            del record["requestId"], record["message"]["id"]
            record["uuid"] = uuid
            return json.dumps(record) + "\n"
        events = [logs.claude_event(line(u).encode()) for u in ("a", "b")]
        self.assertNotEqual(events[0][logs.KEY], events[1][logs.KEY])

    def test_half_line_alone_does_not_rewrite_the_cache(self):
        folder = Path(tempfile.mkdtemp(prefix="yai-half-"))
        self.addCleanup(shutil.rmtree, folder, True)
        (folder / "claude" / "projects").mkdir(parents=True)
        (folder / "claude" / "projects" / "s.jsonl").write_text(claude_line() + claude_line("m2")[:30],
                                                                 encoding="utf-8")
        s = logs.Scanner(folder / "cache.json", folder / "claude", folder / "codex")
        self.assertTrue(s.scan())
        stamp = (folder / "cache.json").stat().st_mtime_ns
        self.assertFalse(s.scan())
        self.assertFalse(s.scan())
        self.assertEqual((folder / "cache.json").stat().st_mtime_ns, stamp)


def gemini_reply(msg_id="g1", tokens=True, model="gemini-3.1-pro-preview", ts=NOW_ISO):
    record = {"id": msg_id, "timestamp": ts, "type": "gemini", "model": model,
              "content": [{"text": "SECRET TEXT"}]}
    if tokens:
        record["tokens"] = {"input": 1000, "output": 200, "cached": 600, "thoughts": 100, "tool": 50, "total": 1350}
    return record


class GeminiTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="yai-gemini-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.home = self.dir / ".gemini"
        self.chats = self.home / "tmp" / "my-project" / "chats"
        self.chats.mkdir(parents=True)

    def scanner(self):
        return logs.Scanner(self.dir / "cache.json", self.dir / "none", self.dir / "none", [self.home])

    def jsonl(self, name, *records):
        path = self.chats / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8", newline="") as fh:
            fh.write("".join(json.dumps(r) + "\n" for r in records))

    def test_tokens_split_like_the_gemini_api(self):
        self.jsonl("session-2026-12-15T10-30-a1b2c3d4.jsonl",
                   {"sessionId": "s", "projectHash": "h", "startTime": NOW_ISO, "kind": "main"},
                   {"id": "u1", "timestamp": NOW_ISO, "type": "user", "content": "hi"},
                   gemini_reply(tokens=False),                       # written first, tokens arrive later
                   gemini_reply(),
                   {"$set": {"lastUpdated": NOW_ISO}},
                   {"$patch": {"id": "g1", "content": "edited"}})
        s = self.scanner()
        s.scan()
        events = s.events()
        self.assertEqual(len(events), 1)
        e = events[0]
        # input 1000 includes 600 cached; tool prompt 50 is extra; thoughts 100 are billed as output.
        self.assertEqual((e[logs.TOOL], e[logs.MODEL], e[logs.INPUT], e[logs.READ], e[logs.OUTPUT]),
                         ("gemini", "gemini-3.1-pro-preview", 450, 600, 300))
        self.assertEqual(stats.total_tokens(e), 1350)              # matches Gemini's totalTokenCount
        self.assertNotIn("SECRET TEXT", (self.dir / "cache.json").read_text(encoding="utf-8"))

    def test_subagents_and_older_json_sessions_count(self):
        self.jsonl("parent-session/sub-1.jsonl", gemini_reply("g2"))
        (self.chats / "session-old.json").write_text(json.dumps(
            {"sessionId": "o", "messages": [gemini_reply("g3"), {"id": "u", "type": "user"}]}), encoding="utf-8")
        (self.home / "tmp" / "my-project" / "logs.jsonl").write_text(json.dumps(gemini_reply("not-a-chat")) + "\n",
                                                                       encoding="utf-8")
        s = self.scanner()
        s.scan()
        self.assertEqual({e[logs.KEY] for e in s.events()}, {"gemini:g2", "gemini:g3"})

    def test_older_json_session_is_reread_when_rewritten(self):
        path = self.chats / "session-old.json"
        path.write_text(json.dumps({"messages": [gemini_reply("g1")]}), encoding="utf-8")
        s = self.scanner()
        s.scan()
        path.write_text(json.dumps({"messages": [gemini_reply("g1"), gemini_reply("g2")]}), encoding="utf-8")
        self.assertTrue(s.scan())
        self.assertEqual(len(s.events()), 2)
        self.assertFalse(s.scan())

    def test_gemini_is_priced_and_aggregated(self):
        table = prices.load(ROOT / "missing.json", ROOT / "yaiusage" / "prices_snapshot.json")
        self.assertIn("gemini-3.1-pro-preview", table)
        self.jsonl("session-a.jsonl", gemini_reply())
        s = self.scanner()
        s.scan()
        data = stats.aggregate(s.events(), 7, "gemini", table)
        self.assertEqual(data.unpriced, 0)
        self.assertGreater(data.by_tool["gemini"][1], 0)

    def test_downloaded_prices_win_and_snapshot_fills_gaps(self):
        cache = self.dir / "prices.json"
        cache.write_text(json.dumps({"claude-opus-5-5": {"input": 1.0}}), encoding="utf-8")
        table = prices.load(cache, ROOT / "yaiusage" / "prices_snapshot.json")
        self.assertEqual(table["claude-opus-5-5"], {"input": 1.0})
        self.assertIn("gemini-3.5-flash", table)
        self.assertIn("gemini-x", prices.trim({"gemini-x": {"input_cost_per_token": 1}}))


class InstallTests(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(ROOT))
        import install
        self.install = install

    def test_command_never_starts_with_a_bare_python(self):
        command = self.install.wrap_command()
        self.assertFalse(command.startswith("python "))
        self.assertIn("statusline_wrap.py", command)
        self.assertNotIn("\\", command)

    def test_other_copy_is_found_in_both_command_forms(self):
        folder = Path(tempfile.mkdtemp(prefix="yai old copy-"))
        self.addCleanup(shutil.rmtree, folder, True)
        (folder / "data").mkdir()
        script = (folder / "statusline_wrap.py").as_posix()
        for command in (f"C:/py/python.exe {script}", f'py -3 "{script}"'):
            if " " in script and not command.startswith("py"):
                continue
            self.assertEqual(self.install.other_copy(command), folder / "data")
        self.assertIsNone(self.install.other_copy(f"python {(ROOT / 'statusline_wrap.py').as_posix()}"))
        self.assertIsNone(self.install.other_copy("npx ccusage statusline"))


class DemoTests(unittest.TestCase):
    def test_demo_is_stable_and_fills_every_view(self):
        from yaiusage import demo
        now = datetime(2026, 12, 15, 15, 0)
        first, second = demo.events(now), demo.events(now)
        self.assertEqual(first, second)
        table = prices.load(ROOT / "missing.json", ROOT / "yaiusage" / "prices_snapshot.json")
        data = stats.aggregate(first, 90, "all", table, now.date())
        self.assertGreater(data.by_tool["codex"][0], 0)
        self.assertGreater(data.by_tool["gemini"][0], 0)
        self.assertGreater(data.by_tool["claude"][0], data.by_tool["codex"][0])
        self.assertGreater(data.unpriced, 0)                  # shows the "unpriced" note
        self.assertTrue(all(row[0] != "codex-auto-review" or row[3] is None for row in data.by_model))
        ts = now.timestamp()
        levels = {stats.level(w.left) for w in stats.claude_windows(demo.claude_snapshot(ts), ts)
                  + stats.codex_windows(demo.codex_report(ts), ts)}
        self.assertEqual(levels, {"good", "warning", "critical"})


class ShapeTests(unittest.TestCase):
    def test_rounded_rect_corners_are_transparent_and_centre_solid(self):
        import struct
        import zlib
        from yaiusage import gfx
        png = gfx.rounded_rect_png(20, 12, 6, "#111113", None, "#27272A")
        width, height = struct.unpack(">II", png[16:24])
        self.assertEqual((width, height), (20, 12))
        raw = zlib.decompress(png[png.index(b"IDAT") + 4:png.index(b"IEND") - 8])
        row = lambda y: raw[y * (width * 4 + 1) + 1:(y + 1) * (width * 4 + 1)]
        self.assertEqual(row(0)[3], 0)                         # top-left corner: transparent
        self.assertEqual(row(6)[10 * 4:10 * 4 + 4], bytes((0x11, 0x11, 0x13, 255)))   # centre: card fill
        self.assertEqual(row(6)[0:4], bytes((0x27, 0x27, 0x2A, 255)))                  # left edge: border

    def test_bar_rounds_only_the_top(self):
        import zlib
        from yaiusage import gfx
        png = gfx.rounded_rect_png(8, 10, 4, "#D2734A", top_only=True)
        raw = zlib.decompress(png[png.index(b"IDAT") + 4:png.index(b"IEND") - 8])
        self.assertEqual(raw[1 + 3], 0)                        # top-left: transparent
        self.assertEqual(raw[9 * 33 + 1 + 3], 255)             # bottom-left: square, solid


if __name__ == "__main__":
    unittest.main()
