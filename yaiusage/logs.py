"""Reads token counts out of local Claude Code, Codex and Gemini CLI session logs.

Only numbers and model names are kept. Message text is parsed past and never stored.
Files are read incrementally, and events stay cached after Claude Code deletes old
logs, so history keeps growing past its cleanup period.
"""

import json
from datetime import datetime
from pathlib import Path

CACHE_VERSION = 2

# Event fields, stored as lists to keep the cache small.
TS, TOOL, MODEL, INPUT, OUTPUT, WRITE_5M, WRITE_1H, READ, KEY = range(9)


def parse_time(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()


def claude_event(line):
    """One Claude Code log line to an event, or None."""
    if b'"usage"' not in line or b'"assistant"' not in line:
        return None
    record = json.loads(line)
    if record.get("type") != "assistant":
        return None
    message = record.get("message") or {}
    usage = message.get("usage")
    model = message.get("model")
    if not usage or not model or model.startswith("<"):   # "<synthetic>" made no API call
        return None
    write = usage.get("cache_creation_input_tokens") or 0
    split = usage.get("cache_creation") or {}
    write_1h = split.get("ephemeral_1h_input_tokens") or 0
    write_5m = split.get("ephemeral_5m_input_tokens") or (write - write_1h if write > write_1h else 0)
    message_id, request_id = message.get("id"), record.get("requestId")
    if message_id or request_id:
        key = f"{message_id}:{request_id}"
    else:   # without ids every such line would share the key "None:None" and all but one would be lost
        key = f"line:{record.get('uuid') or record['timestamp']}"
    return [parse_time(record["timestamp"]), "claude", model, usage.get("input_tokens") or 0,
            usage.get("output_tokens") or 0, write_5m, write_1h, usage.get("cache_read_input_tokens") or 0, key]


def _codex_usage_event(timestamp, usage, model, key):
    cached = usage.get("cached_input_tokens") or 0
    # OpenAI counts cached tokens inside input_tokens; Anthropic counts them separately.
    uncached = max(0, (usage.get("input_tokens") or 0) - cached)
    write = usage.get("cache_write_input_tokens") or 0
    return [parse_time(timestamp), "codex", model or "codex", max(0, uncached - write),
            usage.get("output_tokens") or 0, write, 0, cached, key]


def gemini_message(record, name):
    """One Gemini CLI message record to an event, or None. Only model replies carry tokens.

    Gemini's promptTokenCount includes the cached part (as OpenAI's does), the tool-use prompt
    is counted on top of it, and thinking tokens are billed as output.
    """
    if not isinstance(record, dict) or record.get("type") != "gemini" or not record.get("id"):
        return None
    tokens = record.get("tokens")
    if not tokens:
        return None
    cached = tokens.get("cached") or 0
    fresh = max(0, (tokens.get("input") or 0) - cached) + (tokens.get("tool") or 0)
    output = (tokens.get("output") or 0) + (tokens.get("thoughts") or 0)
    return [parse_time(record["timestamp"]), "gemini", record.get("model") or "gemini", fresh, output,
            0, 0, cached, f"gemini:{record['id']}"]


def gemini_line(line, state, name):
    """A line of a Gemini CLI .jsonl session. A message can be written again with the same id
    once its tokens arrive; events() keeps one per id."""
    if b'"tokens"' not in line:
        return
    event = gemini_message(json.loads(line), name)
    if event:
        state.events.append(event)


def gemini_document(data, name):
    """An older Gemini CLI .json session: one document, rewritten in place."""
    record = json.loads(data)
    return [e for e in (gemini_message(m, name) for m in record.get("messages") or []) if e]


class FileState:
    __slots__ = ("size", "offset", "events", "model", "has_records", "last_total", "limits", "count")

    def __init__(self):
        self.size = self.offset = self.count = 0
        self.events = []
        self.model = None
        self.has_records = False
        self.last_total = None
        self.limits = None

    def dump(self):
        return {name: getattr(self, name) for name in self.__slots__}

    @classmethod
    def load(cls, data):
        state = cls()
        for name in cls.__slots__:
            setattr(state, name, data[name])
        return state


def codex_line(line, state, name):
    if not any(tag in line for tag in (b'"token_usage_record"', b'"token_count"', b'"turn_context"')):
        return
    record = json.loads(line)
    kind = record.get("type")
    payload = record.get("payload") or {}
    if kind == "turn_context":
        state.model = payload.get("model") or state.model
    elif kind == "token_usage_record":
        usage = payload.get("usage")
        if usage:
            state.has_records = True
            key = payload.get("response_id") or f"{name}:{record.get('ordinal')}"
            state.events.append(_codex_usage_event(record["timestamp"], usage,
                                                   payload.get("model") or state.model, key))
    elif kind == "event_msg" and payload.get("type") == "token_count":
        limits = payload.get("rate_limits")
        if limits:
            state.limits = {"at": parse_time(record["timestamp"]), "primary": limits.get("primary"),
                            "secondary": limits.get("secondary"), "plan": limits.get("plan_type")}
        info = payload.get("info") or {}
        last, total = info.get("last_token_usage"), info.get("total_token_usage")
        # Older logs have no usage records. Repeats of the same total are not new usage.
        if last and not state.has_records and total != state.last_total:
            state.last_total = total
            state.count += 1
            state.events.append(_codex_usage_event(record["timestamp"], last, state.model,
                                                   f"{name}:tc{state.count}"))


class Scanner:
    def __init__(self, cache_path, claude_root, codex_root, gemini_roots=()):
        self.cache_path = Path(cache_path)
        self.roots = [("claude", Path(claude_root) / "projects", "**/*.jsonl"),
                      ("codex", Path(codex_root) / "sessions", "**/*.jsonl"),
                      ("codex", Path(codex_root) / "archived_sessions", "**/*.jsonl")]
        for root in gemini_roots:   # ~/.gemini/tmp/<project>/chats/, subagents one folder deeper
            self.roots += [("gemini", Path(root) / "tmp", "*/chats/**/*.jsonl"),
                           ("gemini", Path(root) / "tmp", "*/chats/*.json")]
        self.files = {}
        self._load()

    def _load(self):
        try:
            data = json.loads(self.cache_path.read_text(encoding="utf-8"))
            if data.get("version") == CACHE_VERSION:
                self.files = {k: FileState.load(v) for k, v in data["files"].items()}
        except (OSError, ValueError, KeyError, TypeError):
            self.files = {}

    def _save(self):
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.cache_path.with_suffix(".tmp")
        temp.write_text(json.dumps({"version": CACHE_VERSION,
                                    "files": {k: v.dump() for k, v in self.files.items()}},
                                   separators=(",", ":")), encoding="utf-8")
        temp.replace(self.cache_path)

    def scan(self):
        changed = False
        for tool, root, pattern in self.roots:
            if root.exists():
                for path in root.glob(pattern):
                    changed |= self._scan_file(tool, path)
        if changed:
            self._save()
        return changed

    def _scan_file(self, tool, path):
        try:
            size = path.stat().st_size
        except OSError:
            return False
        key = str(path)
        state = self.files.get(key)
        if state is None or size < state.size:    # new, or rewritten shorter
            state = FileState()
            self.files[key] = state
        if size == state.size:
            return False
        if path.suffix == ".json":         # a whole document, rewritten: read it again from the start
            try:
                events = gemini_document(path.read_bytes(), path.stem)
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                return False                # mid-write; the next scan sees it whole
            state.events, state.offset, state.size = events, size, size
            return True
        try:
            with open(path, "rb") as fh:
                fh.seek(state.offset)
                data = fh.read()
        except OSError:
            return False
        end = data.rfind(b"\n") + 1     # a half-written last line waits for the next scan
        if end == 0:
            return False                # nothing complete yet: no change, so no cache rewrite
        for line in data[:end].splitlines():
            try:
                if tool == "claude":
                    event = claude_event(line)
                    if event:
                        state.events.append(event)
                elif tool == "gemini":
                    gemini_line(line, state, path.stem)
                else:
                    codex_line(line, state, path.stem)
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
        state.offset += end
        state.size = state.offset
        return True

    def events(self):
        """All events, with duplicates merged. Streaming logs one message several times."""
        best = {}
        for state in self.files.values():
            for event in state.events:
                current = best.get(event[KEY])
                if current is None or event[OUTPUT] >= current[OUTPUT]:
                    best[event[KEY]] = event
        return list(best.values())

    def codex_limits(self):
        """The most recent rate-limit report in any Codex log."""
        reports = [s.limits for s in self.files.values() if s.limits]
        return max(reports, key=lambda r: r["at"]) if reports else None
