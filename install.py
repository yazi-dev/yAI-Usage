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


def wrap_command():
    # Claude Code on Windows runs this through Git Bash or PowerShell, so forward slashes
    # and no quotes around the program when possible. Both shells then read it the same way.
    python = Path(sys.executable).as_posix()
    script = (HOME / "statusline_wrap.py").as_posix()
    if " " in python or " " in script:
        return f'python "{script}"'
    return f"{python} {script}"


def is_ours(command):
    return "statusline_wrap.py" in (command or "")


def read_settings(path):
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def write_settings(path, settings):
    temp = path.with_suffix(".yai.tmp")
    temp.write_text(json.dumps(settings, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temp.replace(path)


def connect():
    path = settings_path()
    settings = read_settings(path)
    line = settings.get("statusLine") or {}
    current = line.get("command")
    if is_ours(current):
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


def shortcut():
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    script = (
        "$d=[Environment]::GetFolderPath('Desktop');"
        "$s=(New-Object -ComObject WScript.Shell).CreateShortcut(\"$d\\yAI Usage.lnk\");"
        f"$s.TargetPath='{pythonw}';"
        f"$s.Arguments='\"{HOME / 'yaiusage.pyw'}\"';"
        f"$s.WorkingDirectory='{HOME}';"
        f"$s.IconLocation='{ASSETS / 'logo.ico'}';"
        "$s.Description='yAI Usage';$s.Save()"
    )
    done = subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True, text=True)
    print("  created Desktop shortcut" if done.returncode == 0 else f"  no shortcut: {done.stderr[:200]}")


def main():
    if sys.argv[1:] == ["--uninstall"]:
        disconnect()
        return
    if sys.version_info < (3, 11):
        sys.exit("Python 3.11 or newer is required.")
    build_assets()
    connect()
    shortcut()
    print("Done. Start it from the yAI Usage shortcut.")


if __name__ == "__main__":
    main()
