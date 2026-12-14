"""Builds web-demo/index.html from template.html and the app's own demo data.

  python web-demo/build.py

The numbers come from yaiusage.demo and yaiusage.stats, so the web demo shows exactly what
`python yaiusage.pyw --demo` shows. "Today" is pinned so the page does not change on every build.
"""

import json
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

from yaiusage import demo, prices, stats  # noqa: E402

TODAY = datetime(2026, 12, 15, 15, 0)


def windows(items, now):
    return [{"label": w.label, "left": round(w.left), "resetsIn": round(w.resets_at - now),
             "level": stats.level(w.left), "pace": stats.pace_note(w, now)} for w in items]


def data():
    now = TODAY.timestamp()
    table = prices.load(ROOT / "missing.json", ROOT / "yaiusage" / "prices_snapshot.json")
    events = demo.events(TODAY)
    views = {}
    for period in (7, 30, 90):
        for source in ("all", "claude", "codex"):
            d = stats.aggregate(events, period, source, table, TODAY.date())
            views[f"{period}-{source}"] = {
                "total": d.total, "cost": round(d.cost, 2), "unpriced": d.unpriced,
                "byTool": {t: [v[0], round(v[1], 2)] for t, v in d.by_tool.items()},
                "days": [[day.isoformat(), v.get("claude", 0), v.get("codex", 0), round(c, 2)] for day, v, c in d.days],
                "byModel": [[m, t, n, None if c is None else round(c, 2)] for m, t, n, c in d.by_model],
            }
    snapshot, codex = demo.claude_snapshot(now), demo.codex_report(now)
    return {
        "views": views,
        "claude": windows(stats.claude_windows(snapshot, now), now),
        "codex": windows(stats.codex_windows(codex, now), now),
        "claudeAge": round(now - snapshot["captured_at"]),
        "codexAge": round(now - codex["at"]),
        "codexPlan": codex["plan"].capitalize(),
    }


def main():
    template = (HERE / "template.html").read_text(encoding="utf-8")
    page = template.replace("__DATA__", json.dumps(data(), ensure_ascii=False, separators=(",", ":")))
    (HERE / "index.html").write_text(page, encoding="utf-8")
    print(f"wrote {HERE / 'index.html'} ({len(page) // 1024} KB)")


if __name__ == "__main__":
    main()
