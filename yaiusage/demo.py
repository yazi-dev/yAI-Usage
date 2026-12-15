"""Made-up but realistic data for the demo: nothing is read from or written to your computer.

The same seed gives the same 90 days every time, so screenshots stay comparable.
"""

import random
from datetime import datetime, timedelta

from .logs import KEY

SEED = 20261215

# (tool, model, share of that tool's day, output share, cache read share)
MODELS = (
    ("claude", "claude-opus-5-5", 0.86, 0.004, 0.90),
    ("claude", "claude-sonnet-5-5", 0.12, 0.006, 0.88),
    ("claude", "claude-haiku-5-5", 0.02, 0.010, 0.70),
    ("codex", "gpt-6-sol", 0.78, 0.008, 0.82),
    ("codex", "gpt-6-astra", 0.18, 0.010, 0.80),
    ("codex", "codex-auto-review", 0.04, 0.020, 0.60),   # no public price: shows the "unpriced" note
    ("gemini", "gemini-3.1-pro-preview", 0.65, 0.012, 0.55),
    ("gemini", "gemini-3.5-flash", 0.35, 0.015, 0.45),
)
DAILY = {"claude": 32e6, "codex": 4.5e6, "gemini": 6e6}
SKIP = {"claude": 0.0, "codex": 0.3, "gemini": 0.45}      # share of days a tool was not used


def events(now=None, days=90, seed=SEED):
    """Events in the same shape as logs.Scanner.events()."""
    rng = random.Random(seed)
    now = now or datetime.now()
    out = []
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    for back in range(days - 1, -1, -1):
        day = today - timedelta(days=back)
        weekend = day.weekday() >= 5
        # A slow ramp up over the quarter, quieter weekends and a few days off.
        trend = 0.6 + 0.6 * (days - back) / days
        if rng.random() < (0.35 if weekend else 0.06):
            continue
        for tool, base in DAILY.items():
            if rng.random() < SKIP[tool]:
                continue
            total = base * trend * rng.uniform(0.35, 1.5) * (0.45 if weekend else 1.0)
            if back == 0:
                total *= min(1.0, now.hour / 18 + 0.1)   # today is not over yet
            for event_tool, model, share, out_share, read_share in MODELS:
                if event_tool != tool or rng.random() > 0.97:
                    continue
                tokens = total * share * rng.uniform(0.8, 1.2)
                calls = max(1, int(tokens / 400_000))
                for call in range(calls):
                    part = tokens / calls
                    hour = rng.uniform(9, 23) if back else rng.uniform(0, max(0.5, now.hour))
                    ts = (day + timedelta(hours=hour)).timestamp()
                    output = part * out_share
                    read = part * read_share
                    write = 0 if tool == "gemini" else part * 0.06    # Gemini logs no cache writes
                    fresh = max(0.0, part - output - read - write)
                    out.append([ts, tool, model, int(fresh), int(output), int(write * 0.3), int(write * 0.7),
                                int(read), f"demo:{tool}:{back}:{model}:{call}"])
    out.sort(key=lambda e: e[0])
    assert len({e[KEY] for e in out}) == len(out)
    return out


def claude_snapshot(now):
    """Five hours: 62% used, resets in 2h 14m. Seven days: 71% used, resets in 2d 9h."""
    return {
        "five_hour": {"used_percentage": 62, "resets_at": now + 2 * 3600 + 14 * 60},
        "seven_day": {"used_percentage": 71, "resets_at": now + 2 * 86400 + 9 * 3600},
        "captured_at": now - 3 * 60,
    }


def codex_report(now):
    return {
        "at": now - 41 * 60,
        "plan": "plus",
        "primary": {"used_percent": 12.0, "window_minutes": 300, "resets_at": now + 3 * 3600 + 5 * 60},
        "secondary": {"used_percent": 88.0, "window_minutes": 10080, "resets_at": now + 4 * 86400 + 2 * 3600},
    }
