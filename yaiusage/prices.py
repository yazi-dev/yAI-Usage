"""API price lookup. A bundled snapshot works offline; the public LiteLLM table refreshes it weekly."""

import json
import re
import ssl
import time
import urllib.request

URL = "https://raw.githubusercontent.com/BerriAI/litellm/main/model_prices_and_context_window.json"
MAX_AGE = 7 * 24 * 3600
_KEEP = re.compile(r"^(claude-|gpt-|o\d|codex-|gemini-)")
_FIELDS = {
    "input": "input_cost_per_token",
    "output": "output_cost_per_token",
    "write": "cache_creation_input_token_cost",
    "write_1h": "cache_creation_input_token_cost_above_1hr",
    "read": "cache_read_input_token_cost",
}


def trim(table):
    """Only first-party names and the fields needed: 3 MB down to a few KB."""
    out = {}
    for name, entry in table.items():
        if _KEEP.match(name) and isinstance(entry, dict) and entry.get("input_cost_per_token") is not None:
            out[name] = {short: entry[long] for short, long in _FIELDS.items() if entry.get(long) is not None}
    return out


def load(cache_path, snapshot_path):
    """The downloaded table wins; the bundled snapshot fills in models it lacks.

    Merging matters after an update: a week-old cache from before Gemini support would
    otherwise leave every Gemini model unpriced until the next download.
    """
    table = {}
    for path in (snapshot_path, cache_path):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict):
            table.update(data)
    return table


def refresh_if_old(cache_path):
    """Returns True if a new table was saved. Sends nothing but a plain GET. Failure is fine."""
    try:
        if time.time() - cache_path.stat().st_mtime < MAX_AGE:
            return False
    except OSError:
        pass
    try:
        request = urllib.request.Request(URL, headers={"User-Agent": "yai-usage"})
        with urllib.request.urlopen(request, timeout=15, context=ssl.create_default_context()) as response:
            table = trim(json.loads(response.read()))
        if not table:
            return False
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        temp = cache_path.with_suffix(".tmp")
        temp.write_text(json.dumps(table), encoding="utf-8")
        temp.replace(cache_path)
        return True
    except (OSError, ValueError):
        return False


def find(table, model):
    """Exact name first, then without a date suffix such as -20260115 or -2026-01-15."""
    if model in table:
        return table[model]
    return table.get(re.sub(r"-\d{4}-?\d{2}-?\d{2}$", "", model))


def event_cost(event, price):
    from .logs import INPUT, OUTPUT, READ, WRITE_1H, WRITE_5M
    write = price.get("write", price["input"])
    return (event[INPUT] * price["input"]
            + event[OUTPUT] * price.get("output", 0)
            + event[WRITE_5M] * write
            + event[WRITE_1H] * price.get("write_1h", write)
            + event[READ] * price.get("read", price["input"]))
