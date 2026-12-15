"""Where everything lives. Own data stays next to the app, in data/."""

import os
from pathlib import Path

HOME = Path(__file__).resolve().parent.parent
DATA = HOME / "data"
ASSETS = HOME / "assets"
SCAN_CACHE = DATA / "scan_cache.json"
CLAUDE_LIMITS = DATA / "claude_limits.json"
PRICES = DATA / "prices.json"
PRICES_SNAPSHOT = Path(__file__).resolve().parent / "prices_snapshot.json"
STATUSLINE_ORIGINAL = DATA / "statusline_original.json"
SETTINGS_BACKUP = DATA / "settings.backup.json"
LOG = DATA / "yaiusage.log"


def claude_dir():
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")


def codex_dir():
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")


def gemini_dirs():
    """Gemini CLI keeps ~/.gemini under GEMINI_CLI_HOME when set; sandboxed runs use ~/.cache/.gemini."""
    home = Path(os.environ.get("GEMINI_CLI_HOME") or Path.home())
    return [home / ".gemini", home / ".cache" / ".gemini"]
