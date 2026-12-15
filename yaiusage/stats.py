"""Turns events and limit reports into what the panel shows. No I/O, time is passed in."""

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from . import prices as price_table
from .logs import INPUT, MODEL, OUTPUT, READ, TOOL, TS, WRITE_1H, WRITE_5M

TOOLS = ("claude", "codex", "gemini")      # also the stacking order in the chart
TOOL_NAMES = {"claude": "Claude", "codex": "Codex", "gemini": "Gemini"}
MONTHS = ("Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara")
SECONDS = {"five_hour": 5 * 3600, "seven_day": 7 * 86400}


def _group(number, separator="."):
    return f"{number:,}".replace(",", separator)


_UNITS = ((1e3, "K"), (1e6, "M"), (1e9, "B"), (1e12, "T"))


def _short(scaled):
    """One decimal below 10, none above. Decided after rounding, so 9,96 becomes 10, not 10,0."""
    text = f"{scaled:.1f}"
    return f"{scaled:.0f}" if float(text) >= 10 else text


def fmt_tokens(value):
    """7000000000 -> 7,0B   572000000 -> 572M   12300 -> 12K   999960 -> 1,0M"""
    value = max(0, int(round(value)))
    if value < 1000:
        return str(value)
    index = max(i for i, (size, _) in enumerate(_UNITS) if value >= size)
    text = _short(value / _UNITS[index][0])
    if float(text) >= 1000 and index + 1 < len(_UNITS):   # 999.960 would round to "1000K"
        index += 1
        text = _short(value / _UNITS[index][0])
    return (text + _UNITS[index][1]).replace(".", ",")


def fmt_money(value):
    """3560.4 -> $3.560   12.5 -> $12,50   999.996 -> $1.000"""
    value = max(0.0, value)
    if round(value, 2) >= 1000:
        return "$" + _group(int(round(value)))
    return "$" + f"{value:.2f}".replace(".", ",")


def fmt_duration(seconds):
    seconds = max(0, int(seconds))
    days, rest = divmod(seconds, 86400)
    hours, rest = divmod(rest, 3600)
    minutes = rest // 60
    if days:
        return f"{days}g {hours}sa"
    if hours:
        return f"{hours}sa {minutes}dk"
    return f"{max(minutes, 1)}dk"


def fmt_age(seconds):
    if seconds < 90:
        return "az önce"
    return f"{fmt_duration(seconds)} önce"


def fmt_day(day):
    return f"{day.day} {MONTHS[day.month - 1]}"


def total_tokens(event):
    return event[INPUT] + event[OUTPUT] + event[WRITE_5M] + event[WRITE_1H] + event[READ]


@dataclass
class TokenStats:
    days: list = field(default_factory=list)     # [(date, {tool: tokens}, cost)]
    total: int = 0
    cost: float = 0.0
    unpriced: int = 0
    by_tool: dict = field(default_factory=dict)  # tool: [tokens, cost]
    by_model: list = field(default_factory=list) # [(model, tool, tokens, cost or None)] largest first


def aggregate(events, day_count, source, table, today=None):
    """`source` is "all" or a tool name. The window ends today, in local time."""
    today = today or date.today()
    start = today - timedelta(days=day_count - 1)
    days = {start + timedelta(days=i): [{}, 0.0] for i in range(day_count)}
    stats = TokenStats(by_tool={t: [0, 0.0] for t in TOOLS})
    models = {}
    for event in events:
        tool = event[TOOL]
        if source != "all" and tool != source:
            continue
        day = datetime.fromtimestamp(event[TS]).date()
        if day not in days:
            continue
        tokens = total_tokens(event)
        price = price_table.find(table, event[MODEL])
        cost = price_table.event_cost(event, price) if price else 0.0
        stats.total += tokens
        stats.cost += cost
        stats.by_tool[tool][0] += tokens
        stats.by_tool[tool][1] += cost
        if not price:
            stats.unpriced += tokens
        bucket = days[day]
        bucket[0][tool] = bucket[0].get(tool, 0) + tokens
        bucket[1] += cost
        entry = models.setdefault((event[MODEL], tool), [0, 0.0, bool(price)])
        entry[0] += tokens
        entry[1] += cost
    stats.days = [(day, bucket[0], bucket[1]) for day, bucket in sorted(days.items())]
    stats.by_model = sorted(((m, t, v[0], v[1] if v[2] else None) for (m, t), v in models.items()),
                            key=lambda row: -row[2])
    return stats


def nice_ceiling(value):
    """The axis top: 1, 2 or 5 times a power of ten, at or above the value."""
    if value <= 0:
        return 1
    power = 10 ** (len(str(int(value))) - 1)
    for step in (1, 2, 5, 10):
        if value <= step * power:
            return step * power
    return 10 * power


@dataclass
class Window:
    label: str
    used: float            # 0..100
    resets_at: float
    length: float          # seconds
    was_reset: bool = False

    @property
    def left(self):
        return max(0.0, 100.0 - self.used)


def make_window(label, length, report, now):
    """`report` has a used percentage and an epoch reset time. A passed reset means a full window."""
    used = report.get("used_percentage", report.get("used_percent"))
    resets_at = report.get("resets_at")
    if used is None or resets_at is None:
        return None
    if resets_at <= now:
        return Window(label, 0.0, resets_at, length, was_reset=True)
    return Window(label, float(used), float(resets_at), length)


def pace_note(window, now):
    """Projects current speed to the end of the window. None while too early to say."""
    if window.was_reset or window.used <= 0:
        return None
    elapsed = window.length - (window.resets_at - now)
    if elapsed < window.length * 0.05:
        return None
    speed = window.used / elapsed
    empty_in = window.left / speed if speed else float("inf")
    remaining = window.resets_at - now
    if empty_in < remaining:
        return ("fast", f"Bu hızla {fmt_duration(empty_in)} içinde biter")
    return ("ok", "Bu hızla sıfırlanmaya kadar yeter")


def claude_windows(snapshot, now):
    if not snapshot:
        return []
    windows = []
    for key, label in (("five_hour", "5 saatlik"), ("seven_day", "7 günlük")):
        report = snapshot.get(key)
        if report:
            window = make_window(label, SECONDS[key], report, now)
            if window:
                windows.append(window)
    return windows


def codex_windows(report, now):
    if not report:
        return []
    windows = []
    for key in ("primary", "secondary"):
        part = report.get(key)
        if not part:
            continue
        minutes = part.get("window_minutes") or 0
        label = "5 saatlik" if minutes == 300 else "7 günlük" if minutes == 10080 else fmt_duration(minutes * 60)
        window = make_window(label, minutes * 60 or SECONDS["five_hour"], part, now)
        if window:
            windows.append(window)
    return windows


def level(left):
    """Status for a remaining percentage."""
    if left < 15:
        return "critical"
    if left < 35:
        return "warning"
    return "good"
