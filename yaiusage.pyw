"""Start yAI Usage. It sits in the tray: left click opens the panel, right click the menu.

  python yaiusage.pyw                  start in the tray
  python yaiusage.pyw --show           start with the panel open and pinned (for checking it)
  python yaiusage.pyw --demo           made-up data; reads and writes nothing, runs beside the real app
  python yaiusage.pyw --show --tokens  open on the Tokens tab
  python yaiusage.pyw --dump           print a summary to the console and exit (add --demo for sample data)
"""

import sys

FLAGS = {"--show", "--demo", "--tokens", "--dump"}


def dump(demo=False):
    import json
    import time

    from yaiusage import demo as demo_data
    from yaiusage import logs, paths, prices, stats

    sys.stdout.reconfigure(encoding="utf-8")
    now = time.time()
    table = prices.load(paths.PRICES, paths.PRICES_SNAPSHOT)
    if demo:
        events, snapshot, codex = demo_data.events(), demo_data.claude_snapshot(now), demo_data.codex_report(now)
    else:
        scanner = logs.Scanner(paths.SCAN_CACHE, paths.claude_dir(), paths.codex_dir(), paths.gemini_dirs())
        scanner.scan()
        events, codex = scanner.events(), scanner.codex_limits()
        try:
            snapshot = json.loads(paths.CLAUDE_LIMITS.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            snapshot = None
    data = stats.aggregate(events, 30, "all", table)
    print(f"30 days: {stats.fmt_tokens(data.total)} tokens, about {stats.fmt_money(data.cost)}"
          f" (unpriced {stats.fmt_tokens(data.unpriced)})")
    for model, tool, tokens, cost in data.by_model:
        print(f"  {tool:7}{model:28}{stats.fmt_tokens(tokens):>8}  {stats.fmt_money(cost) if cost is not None else 'no price'}")
    for name, windows in (("Claude", stats.claude_windows(snapshot, now)),
                          ("Codex", stats.codex_windows(codex, now))):
        for window in windows or []:
            print(f"{name} {window.label}: {window.left:.0f}% left, resets in {stats.fmt_duration(window.resets_at - now)}")
        if not windows:
            print(f"{name}: no limit data yet")
    if data.by_tool["gemini"][0]:
        print("Gemini: tokens only, Gemini CLI does not record its limits locally")
    return 0


def main(argv):
    args = set(argv)
    unknown = args - FLAGS
    if unknown:
        print(__doc__)
        return 2
    if "--dump" in args:
        return dump(demo="--demo" in args)
    from yaiusage.panel import run
    show = "--show" in args
    return run(show=show, pinned=show, demo="--demo" in args, tab="tokens" if "--tokens" in args else "limits")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
