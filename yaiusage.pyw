"""Start yAI Usage. It sits in the tray: left click opens the panel, right click the menu.

  python yaiusage.pyw --show     start with the panel open and stay open (for checking it)
  python yaiusage.pyw --dump     print a summary to the console and exit
"""

import sys


def dump():
    import json
    import time

    from yaiusage import logs, paths, prices, stats

    sys.stdout.reconfigure(encoding="utf-8")
    scanner = logs.Scanner(paths.SCAN_CACHE, paths.claude_dir(), paths.codex_dir())
    scanner.scan()
    table = prices.load(paths.PRICES, paths.PRICES_SNAPSHOT)
    data = stats.aggregate(scanner.events(), 30, "all", table)
    print(f"30 days: {stats.fmt_tokens(data.total)} tokens, about {stats.fmt_money(data.cost)}"
          f" (unpriced {stats.fmt_tokens(data.unpriced)})")
    for model, tool, tokens, cost in data.by_model:
        print(f"  {tool:7}{model:28}{stats.fmt_tokens(tokens):>8}  {stats.fmt_money(cost) if cost is not None else 'no price'}")
    now = time.time()
    try:
        snapshot = json.loads(paths.CLAUDE_LIMITS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        snapshot = None
    for name, windows in (("Claude", stats.claude_windows(snapshot, now)),
                          ("Codex", stats.codex_windows(scanner.codex_limits(), now))):
        for window in windows or []:
            print(f"{name} {window.label}: {window.left:.0f}% left, resets in {stats.fmt_duration(window.resets_at - now)}")
        if not windows:
            print(f"{name}: no limit data yet")
    return 0


def main(argv):
    if argv == ["--dump"]:
        return dump()
    from yaiusage.panel import run
    return run(show=argv == ["--show"], pinned=argv == ["--show"])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
