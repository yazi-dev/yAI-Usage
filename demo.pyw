"""yAI Usage demo: double-click to try the panel with made-up data.

Nothing is installed, read or written. The demo has its own tray icon and runs beside the
real app; quit it from the tray icon's right-click menu.
"""

import sys

from yaiusage.panel import run

if __name__ == "__main__":
    sys.exit(run(show=True, demo=True))
