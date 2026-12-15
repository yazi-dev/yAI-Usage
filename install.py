"""Connects yAI Usage to Claude Code and creates a Desktop shortcut.

  python install.py              set up (safe to run again)
  python install.py --uninstall  put your original status line back

The one change outside this folder is statusLine.command in ~/.claude/settings.json, plus
the shortcut. Your original status line keeps running and showing exactly what it showed;
a small wrapper only keeps a copy of the rate-limit numbers Claude Code passes to it.
A backup of settings.json goes to data/settings.backup.json first.
"""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HOME = Path(__file__).resolve().parent
DATA = HOME / "data"
ORIGINAL = DATA / "statusline_original.json"
BACKUP = DATA / "settings.backup.json"
ASSETS = HOME / "assets"


def settings_path():
    root = os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude"
    return Path(root) / "settings.json"


def no_spaces(path):
    """The path with forward slashes and without spaces, or None if Windows has no short name for it."""
    text = str(path)
    if " " not in text:
        return Path(text).as_posix()
    import ctypes
    buffer = ctypes.create_unicode_buffer(32768)
    if ctypes.windll.kernel32.GetShortPathNameW(text, buffer, len(buffer)) and " " not in buffer.value:
        return Path(buffer.value).as_posix()
    return None


def wrap_command():
    # Claude Code on Windows runs this through Git Bash or PowerShell. A quoted program path
    # means different things to the two, so the program is never quoted: forward slashes, and
    # the 8.3 short name when a path has spaces. A bare `python` is not a safe fallback, it can
    # be the Microsoft Store stub that only prints "Python was not found".
    python, script = no_spaces(sys.executable), no_spaces(HOME / "statusline_wrap.py")
    if python and script:
        return f"{python} {script}"
    if python:
        return f'{python} "{(HOME / "statusline_wrap.py").as_posix()}"'
    return f'py -3 "{(HOME / "statusline_wrap.py").as_posix()}"'


def is_ours(command):
    return "statusline_wrap.py" in (command or "")


def other_copy(command):
    """The data folder of another yAI Usage copy that the status line points to, or None."""
    match = re.search(r'"([^"]*statusline_wrap\.py)"|(\S*statusline_wrap\.py)', command or "")
    if not match:
        return None
    folder = Path(match.group(1) or match.group(2)).parent
    try:
        if folder.resolve() == HOME.resolve():
            return None
    except OSError:
        return None
    return folder / "data" if (folder / "data").is_dir() else None


# Carried over from an older copy, so moving to this folder keeps your status line and history.
CARRY = ("statusline_original.json", "claude_limits.json", "scan_cache.json", "prices.json")


def adopt(command):
    source = other_copy(command)
    if not source:
        return False
    DATA.mkdir(exist_ok=True)
    moved = []
    for name in CARRY:
        if (source / name).exists() and not (DATA / name).exists():
            shutil.copy(source / name, DATA / name)
            moved.append(name)
    if moved:
        print(f"  carried over from {source.parent}: {', '.join(moved)}")
    return bool(moved)


def read_settings(path):
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def write_settings(path, settings):
    path.parent.mkdir(parents=True, exist_ok=True)   # ~/.claude does not exist before Claude Code's first run
    temp = path.with_suffix(".yai.tmp")
    temp.write_text(json.dumps(settings, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temp.replace(path)


def connect():
    path = settings_path()
    settings = read_settings(path)
    line = settings.get("statusLine") or {}
    current = line.get("command")
    if is_ours(current):
        adopt(current)                         # another copy was connected: keep its original line
        line["command"] = wrap_command()       # paths may have moved
        settings["statusLine"] = line
        write_settings(path, settings)
        print("  already connected to Claude Code")
        return
    DATA.mkdir(exist_ok=True)
    if path.exists():
        shutil.copy(path, BACKUP)
    ORIGINAL.write_text(json.dumps({"command": current, "had_status_line": bool(line)}), encoding="utf-8")
    settings["statusLine"] = {**line, "type": "command", "command": wrap_command()}
    settings["statusLine"].setdefault("padding", 0)
    write_settings(path, settings)
    print("  connected to Claude Code. Your status line is kept: " + (current or "(none)"))


def disconnect():
    path = settings_path()
    settings = read_settings(path)
    line = settings.get("statusLine") or {}
    if not is_ours(line.get("command")):
        print("  not connected, nothing to undo")
        return
    adopt(line.get("command"))
    saved = json.loads(ORIGINAL.read_text(encoding="utf-8")) if ORIGINAL.exists() else {}
    if saved.get("command"):
        line["command"] = saved["command"]
        settings["statusLine"] = line
    else:
        settings.pop("statusLine", None)
    write_settings(path, settings)
    print("  original status line restored")


def build_assets():
    sys.path.insert(0, str(HOME))
    from yaiusage import gfx
    ASSETS.mkdir(exist_ok=True)
    images = [(size, gfx.gauge_png(size, 0.72, "#D2734A")) for size in (16, 20, 24, 32, 48, 64, 256)]
    (ASSETS / "logo.ico").write_bytes(gfx.ico_bytes(images))
    (ASSETS / "logo.png").write_bytes(images[-1][1])


def ps_quote(value):
    """A PowerShell single-quoted string. A ' in a folder name would otherwise end it early."""
    return "'" + str(value).replace("'", "''") + "'"


def shortcut():
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    script = (
        "$d=[Environment]::GetFolderPath('Desktop');"
        "$s=(New-Object -ComObject WScript.Shell).CreateShortcut(\"$d\\yAI Usage.lnk\");"
        f"$s.TargetPath={ps_quote(pythonw)};"
        f"$s.Arguments={ps_quote(chr(34) + str(HOME / 'yaiusage.pyw') + chr(34))};"
        f"$s.WorkingDirectory={ps_quote(HOME)};"
        f"$s.IconLocation={ps_quote(ASSETS / 'logo.ico')};"
        "$s.Description='yAI Usage';$s.Save()"
    )
    done = subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True, text=True)
    print("  created Desktop shortcut" if done.returncode == 0 else f"  no shortcut: {done.stderr[:200]}")


def login_entry():
    """If start at sign-in is on for another copy, point it here."""
    sys.path.insert(0, str(HOME))
    from yaiusage import tray
    command = tray.login_command()
    current = tray.login_value()
    if current and current != command:
        tray.set_login(True, command)
        print("  start at sign-in now opens this copy")


def main():
    if sys.argv[1:] == ["--uninstall"]:
        disconnect()
        return
    if sys.version_info < (3, 11):
        sys.exit("Python 3.11 or newer is required.")
    build_assets()
    connect()
    shortcut()
    login_entry()
    print("Done. Start it from the yAI Usage shortcut.")


if __name__ == "__main__":
    main()
