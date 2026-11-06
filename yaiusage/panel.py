"""The flyout: slides up from the taskbar in the bottom-right corner, closes when it loses focus."""

import base64
import ctypes as C
import json
import logging
import queue
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from ctypes import wintypes as W
from logging.handlers import RotatingFileHandler
from pathlib import Path

from . import gfx, logs, paths, prices, stats, tray

log = logging.getLogger("yaiusage")

BG = "#0F1117"
CARD = "#171A21"
FIELD = "#232732"
HOVER = "#2C3140"
TEXT = "#F4F5F7"
TEXT_2 = "#B4B9C5"
MUTED = "#868C9B"
LINE = "#2A2E38"
ACCENT = "#E8EAEE"
SERIES = {"claude": "#D2734A", "codex": "#6C8CEE"}     # validated: dark surface, CVD delta E above 20
STATUS = {"good": "#2EC98F", "warning": "#E8A33D", "critical": "#F0524A"}
STATUS_WORD = {"good": "", "warning": "Azalıyor", "critical": "Kritik"}

WIDTH = 400
MAX_HEIGHT = 660
MARGIN = 12
SCAN_EVERY = 60
LIMITS_EVERY = 5
PERIODS = [(7, "7 gün"), (30, "30 gün"), (90, "90 gün")]
SOURCES = [("all", "Tümü"), ("claude", "Claude"), ("codex", "Codex")]

dwmapi = C.WinDLL("dwmapi")
user32 = C.WinDLL("user32", use_last_error=True)
kernel32 = C.WinDLL("kernel32", use_last_error=True)
user32.GetForegroundWindow.restype = W.HWND
user32.GetParent.restype = W.HWND
user32.GetParent.argtypes = [W.HWND]
user32.SetForegroundWindow.argtypes = [W.HWND]
user32.keybd_event.argtypes = [C.c_ubyte, C.c_ubyte, W.DWORD, C.c_size_t]
user32.SystemParametersInfoW.argtypes = [W.UINT, W.UINT, C.c_void_p, W.UINT]
user32.SetProcessDpiAwarenessContext.argtypes = [C.c_void_p]
kernel32.CreateMutexW.restype = W.HANDLE
kernel32.CreateMutexW.argtypes = [C.c_void_p, W.BOOL, W.LPCWSTR]
dwmapi.DwmSetWindowAttribute.argtypes = [W.HWND, W.DWORD, C.c_void_p, W.DWORD]


def _image(png):
    return tk.PhotoImage(data=base64.b64encode(png), format="png")


def work_area():
    rect = W.RECT()
    user32.SystemParametersInfoW(0x30, 0, C.byref(rect), 0)   # SPI_GETWORKAREA
    return rect


class Panel:
    def __init__(self, root, events, tray_icon, pinned=False):
        self.root = root
        self.events = events
        self.tray = tray_icon
        self.pinned = pinned
        self.scale = max(1.0, root.winfo_fpixels("1i") / 96.0)
        self.tab = "limits"
        self.period = 30
        self.source = "all"
        self.all_events = []
        self.codex_report = None
        self.table = prices.load(paths.PRICES, paths.PRICES_SNAPSHOT)
        self.claude_snapshot = None
        self.scanned_at = None
        self.visible = False
        self._hidden_at = 0.0
        self.images = []
        self._cards = {}
        self.scanner = logs.Scanner(paths.SCAN_CACHE, paths.claude_dir(), paths.codex_dir())
        self._scanning = threading.Lock()

        self.font = tkfont.Font(root, family="Segoe UI", size=10)
        self.font_small = tkfont.Font(root, family="Segoe UI", size=9)
        self.font_bold = tkfont.Font(root, family="Segoe UI Semibold", size=10)
        self.font_label = tkfont.Font(root, family="Segoe UI Semibold", size=8)
        self.font_hero = tkfont.Font(root, family="Segoe UI Semibold", size=22)
        self.font_big = tkfont.Font(root, family="Segoe UI Semibold", size=16)

        root.withdraw()
        root.overrideredirect(True)
        root.configure(bg=BG)
        root.attributes("-topmost", True)
        root.title("yAI Usage")
        root.bind("<FocusOut>", self._on_focus_out)
        root.bind("<Escape>", lambda e: self.hide(force=True))
        root.bind_all("<MouseWheel>", self._on_wheel)
        self._build_shell()
        self.load_limits()
        self.start_scan(force_prices=False)
        root.after(100, self._pump)
        root.after(LIMITS_EVERY * 1000, self._limits_tick)
        root.after(SCAN_EVERY * 1000, self._scan_tick)

    def s(self, value):
        return int(round(value * self.scale))

    # ---- shell ---------------------------------------------------------------

    def _build_shell(self):
        s = self.s
        self.head = tk.Frame(self.root, bg=BG)
        self.head.pack(fill="x", padx=s(14), pady=(s(12), s(4)))
        png = gfx.gauge_png(s(22), 0.72, SERIES["claude"])
        self.logo = _image(png)
        tk.Label(self.head, image=self.logo, bg=BG, bd=0).pack(side="left", padx=(0, s(8)))
        tk.Label(self.head, text="yAI Usage", bg=BG, fg=TEXT, font=self.font_bold).pack(side="left")
        self.pin_button = self._icon_button(self.head, "⚲", self.toggle_pin, "Açık tut")
        self.refresh_button = self._icon_button(self.head, "⟳", lambda: self.start_scan(force_prices=True), "Yenile")

        self.tabs = tk.Canvas(self.root, width=s(WIDTH), height=s(34), bg=BG, highlightthickness=0, bd=0, cursor="hand2")
        self.tabs.pack(fill="x")
        self.tabs.bind("<Button-1>", self._on_tab_click)

        self.viewport = tk.Canvas(self.root, width=s(WIDTH), bg=BG, highlightthickness=0, bd=0)
        self.viewport.pack(fill="both", expand=True)
        self.body = tk.Frame(self.viewport, bg=BG)
        self.viewport.create_window(0, 0, anchor="nw", window=self.body, width=s(WIDTH))

        self.footer = tk.Label(self.root, bg=BG, fg=MUTED, font=self.font_small, anchor="w", wraplength=s(WIDTH - 28),
                               justify="left")
        self.footer.pack(fill="x", padx=s(14), pady=(s(4), s(10)))

    def _icon_button(self, parent, glyph, command, _tip):
        label = tk.Label(parent, text=glyph, bg=BG, fg=TEXT_2, font=self.font_big, cursor="hand2", padx=self.s(6))
        label.bind("<Button-1>", lambda e: command())
        label.bind("<Enter>", lambda e: label.configure(fg=TEXT))
        label.bind("<Leave>", lambda e: label.configure(fg=ACCENT if self.pinned and label is self.pin_button else TEXT_2))
        label.pack(side="right")
        return label

    def _draw_tabs(self):
        c = self.tabs
        c.delete("all")
        s = self.s
        half = s(WIDTH) // 2
        for index, (key, text) in enumerate((("limits", "Limitler"), ("tokens", "Tokenler"))):
            active = key == self.tab
            c.create_text(half * index + half // 2, s(15), text=text, fill=TEXT if active else MUTED, font=self.font)
            if active:
                c.create_rectangle(half * index + s(14), s(30), half * (index + 1) - s(14), s(32), fill=SERIES["claude"],
                                   outline="")
        c.create_line(s(14), s(33), s(WIDTH - 14), s(33), fill=LINE)

    def _on_tab_click(self, event):
        self.tab = "limits" if event.x < self.s(WIDTH) // 2 else "tokens"
        self.render()

    def toggle_pin(self):
        self.pinned = not self.pinned
        self.pin_button.configure(fg=ACCENT if self.pinned else TEXT_2)

    def _on_wheel(self, event):
        if self.visible:
            self.viewport.yview_scroll(-event.delta // 60, "units")

    # ---- show / hide ---------------------------------------------------------

    def toggle(self):
        if self.visible:
            self.hide(force=True)
        elif time.monotonic() - self._hidden_at > 0.25:   # that click is what just closed it
            self.show()

    def show(self):
        self.load_limits()
        self.render()
        self.root.deiconify()
        self.root.update_idletasks()
        self._round_corners()
        self.visible = True
        self._slide(0)
        self.root.lift()
        self._take_focus()
        self.start_scan()

    def _take_focus(self):
        """The panel must own the focus, or clicking elsewhere could not close it."""
        hwnd = user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()
        if not user32.SetForegroundWindow(hwnd):
            # Windows only lets the process that saw the last input take the foreground.
            # An unassigned key press makes that this process. Nothing receives it.
            for flags in (0, 2):
                user32.keybd_event(0xE8, 0, flags, 0)
            user32.SetForegroundWindow(hwnd)
        self.root.focus_force()

    def hide(self, force=False):
        if self.visible and (force or not self.pinned):
            self.visible = False
            self._hidden_at = time.monotonic()
            self.root.withdraw()

    def _on_focus_out(self, _event):
        self.root.after(120, self._check_focus)

    def _check_focus(self):
        if self.visible and not self.pinned:
            own = {user32.GetParent(self.root.winfo_id()), self.root.winfo_id()}
            if user32.GetForegroundWindow() not in own:
                self.hide()

    def _round_corners(self):
        hwnd = user32.GetParent(self.root.winfo_id())
        value = C.c_int(2)   # DWMWCP_ROUND
        dwmapi.DwmSetWindowAttribute(hwnd, 33, C.byref(value), 4)

    def _target(self):
        area = work_area()
        height = self._height()
        return (area.right - self.s(WIDTH) - self.s(MARGIN), area.bottom - height - self.s(MARGIN), height)

    def _height(self):
        self.root.update_idletasks()
        chrome = self.head.winfo_reqheight() + self.tabs.winfo_reqheight() + self.footer.winfo_reqheight() + self.s(30)
        wanted = self.body.winfo_reqheight() + chrome
        area = work_area()
        return min(wanted, self.s(MAX_HEIGHT), area.bottom - area.top - self.s(2 * MARGIN))

    def _place(self):
        x, y, height = self._target()
        chrome = self.head.winfo_reqheight() + self.tabs.winfo_reqheight() + self.footer.winfo_reqheight() + self.s(30)
        self.viewport.configure(height=max(1, height - chrome),
                                scrollregion=(0, 0, self.s(WIDTH), self.body.winfo_reqheight()))
        self.root.geometry(f"{self.s(WIDTH)}x{height}+{x}+{y}")

    def _slide(self, frame):
        """Rises a little and fades in, as Windows flyouts do."""
        frames = 8
        x, y, height = self._target()
        chrome = self.head.winfo_reqheight() + self.tabs.winfo_reqheight() + self.footer.winfo_reqheight() + self.s(30)
        self.viewport.configure(height=max(1, height - chrome),
                                scrollregion=(0, 0, self.s(WIDTH), self.body.winfo_reqheight()))
        t = 1 - (1 - frame / frames) ** 3
        self.root.attributes("-alpha", 0.2 + 0.8 * t)
        self.root.geometry(f"{self.s(WIDTH)}x{height}+{x}+{y + int(self.s(26) * (1 - t))}")
        if frame < frames:
            self.root.after(14, self._slide, frame + 1)

    # ---- data ----------------------------------------------------------------

    def load_limits(self):
        try:
            self.claude_snapshot = json.loads(paths.CLAUDE_LIMITS.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.claude_snapshot = None
        self.update_tray()

    def start_scan(self, force_prices=False):
        if not self._scanning.acquire(blocking=False):
            return
        self.refresh_button.configure(fg=SERIES["claude"])

        def work():
            try:
                self.scanner.scan()
                result = (self.scanner.events(), self.scanner.codex_limits())
                if force_prices:
                    try:
                        paths.PRICES.unlink()
                    except OSError:
                        pass
                fetched = prices.refresh_if_old(paths.PRICES)
                self.events.put(("data", result, fetched))
            except Exception:
                log.exception("scan failed")
                self.events.put(("data", None, False))
            finally:
                self._scanning.release()

        threading.Thread(target=work, name="scan", daemon=True).start()

    def _pump(self):
        try:
            while True:
                item = self.events.get_nowait()
                kind = item[0]
                if kind == "toggle":
                    self.toggle()
                elif kind == "show":
                    if not self.visible:
                        self.show()
                elif kind == "login":
                    self._toggle_login()
                elif kind == "quit":
                    self.tray.stop()
                    self.root.destroy()
                    return
                elif kind == "data":
                    self._on_data(item[1], item[2])
        except queue.Empty:
            pass
        self.root.after(100, self._pump)

    def _on_data(self, result, fetched):
        self.refresh_button.configure(fg=TEXT_2)
        if fetched:
            self.table = prices.load(paths.PRICES, paths.PRICES_SNAPSHOT)
        if result:
            self.all_events, self.codex_report = result
            self.scanned_at = time.time()
        self.update_tray()
        if self.visible:
            self.render()
            self._place()

    def _limits_tick(self):
        before = paths.CLAUDE_LIMITS.stat().st_mtime_ns if paths.CLAUDE_LIMITS.exists() else 0
        if before != getattr(self, "_limits_stamp", None):
            self._limits_stamp = before
            self.load_limits()
            if self.visible and self.tab == "limits":
                self.render()
        else:
            self.update_tray()
        self.root.after(LIMITS_EVERY * 1000, self._limits_tick)

    def _scan_tick(self):
        self.start_scan()
        self.root.after(SCAN_EVERY * 1000, self._scan_tick)

    def _toggle_login(self):
        pythonw = Path(sys.executable).with_name("pythonw.exe")
        tray.set_login(not tray.login_enabled(), f'"{pythonw}" "{paths.HOME / "yaiusage.pyw"}"')

    def update_tray(self):
        now = time.time()
        windows = stats.claude_windows(self.claude_snapshot, now)
        if windows:
            five = windows[0]
            parts = [f"{w.label}: %{w.left:.0f} kaldı" for w in windows]
            self.tray.set(five.left / 100, STATUS[stats.level(five.left)], "Claude  " + "  ·  ".join(parts))
        else:
            self.tray.set(1.0, "#5A606E", "yAI Usage: Claude limiti henüz okunmadı")

    # ---- render --------------------------------------------------------------

    def render(self):
        for child in self.body.winfo_children():
            child.destroy()
        self.images = []
        self._draw_tabs()
        self.viewport.yview_moveto(0)
        if self.tab == "limits":
            self.render_limits()
        else:
            self.render_tokens()
        self.root.update_idletasks()

    def card(self, height):
        s = self.s
        width = s(WIDTH - 24)
        cv = tk.Canvas(self.body, width=width, height=height, bg=BG, highlightthickness=0, bd=0)
        key = (width, height)
        png = self._cards.get(key)
        if png is None:
            png = self._cards[key] = gfx.rounded_rect_png(width, height, s(10), CARD, BG)
        image = _image(png)
        self.images.append(image)
        cv.create_image(0, 0, anchor="nw", image=image)
        cv.pack(padx=s(12), pady=(s(8), 0))
        return cv

    def render_limits(self):
        now = time.time()
        snapshot = self.claude_snapshot
        windows = stats.claude_windows(snapshot, now)
        note = None
        if snapshot and snapshot.get("captured_at"):
            note = f"Claude Code'dan {stats.fmt_age(now - snapshot['captured_at'])} okundu"
        self.limit_group("Claude", SERIES["claude"], windows, note,
                         "Claude Code'da bir mesaj gönderince burada görünür.")
        report = self.codex_report
        windows = stats.codex_windows(report, now)
        note = None
        if report:
            plan = f"{report['plan'].capitalize()} planı · " if report.get("plan") else ""
            note = f"{plan}Codex'ten {stats.fmt_age(now - report['at'])} okundu"
        self.limit_group("Codex", SERIES["codex"], windows, note, "Codex günlüğünde limit bilgisi bulunamadı.")
        self.footer.configure(text="Limit sayıları son kullanımdaki değerdir. claude.ai sohbetlerinin etkisi "
                                   "bir sonraki Claude Code mesajında yansır.")

    def limit_group(self, title, color, windows, note, empty_text):
        s = self.s
        row_h = s(70)
        height = s(38) + (row_h * len(windows) if windows else s(30)) + (s(22) if note and windows else 0)
        cv = self.card(height)
        cv.create_rectangle(s(14), s(14), s(24), s(24), fill=color, outline="")
        cv.create_text(s(30), s(19), anchor="w", text=title, fill=TEXT, font=self.font_bold)
        if not windows:
            cv.create_text(s(14), s(46), anchor="w", text=empty_text, fill=MUTED, font=self.font_small)
            return
        y = s(36)
        now = time.time()
        for window in windows:
            self.limit_row(cv, y, window, now)
            y += row_h
        if note:
            cv.create_text(s(14), y + s(6), anchor="w", text=note, fill=MUTED, font=self.font_small)

    def limit_row(self, cv, y, window, now):
        s = self.s
        width = s(WIDTH - 24)
        left = window.left
        status = stats.level(left)
        color = STATUS[status]
        cv.create_text(s(14), y + s(12), anchor="w", text=window.label, fill=TEXT_2, font=self.font)
        cv.create_text(width - s(14), y + s(10), anchor="e", text=f"%{left:.0f} kaldı", fill=TEXT, font=self.font_big)
        word = STATUS_WORD[status]
        if word:
            right = width - s(14) - self.font_big.measure(f"%{left:.0f} kaldı") - s(8)
            cv.create_text(right, y + s(11), anchor="e", text=word, fill=color, font=self.font_small)
        # Track with the remaining part filled. A 2px surface gap separates it from the used part.
        x0, x1 = s(14), width - s(14)
        top, bottom = y + s(25), y + s(33)
        cv.create_rectangle(x0, top, x1, bottom, fill=FIELD, outline="")
        fill = x0 + int((x1 - x0) * left / 100)
        if fill > x0:
            cv.create_rectangle(x0, top, fill, bottom, fill=color, outline="")
            if fill < x1:
                cv.create_rectangle(fill, top, fill + s(2), bottom, fill=CARD, outline="")
        if window.was_reset:
            detail = "Sıfırlandı"
        else:
            detail = f"{stats.fmt_duration(window.resets_at - now)} sonra sıfırlanır"
        cv.create_text(s(14), y + s(46), anchor="w", text=detail, fill=MUTED, font=self.font_small)
        pace = stats.pace_note(window, now)
        if pace:
            cv.create_text(width - s(14), y + s(46), anchor="e", text=pace[1], font=self.font_small,
                           fill=TEXT_2 if pace[0] == "fast" else MUTED)

    def segmented(self, parent, options, value, on_change, width):
        s = self.s
        height = s(28)
        cv = tk.Canvas(parent, width=width, height=height, bg=BG, highlightthickness=0, bd=0, cursor="hand2")
        image = _image(gfx.rounded_rect_png(width, height, s(7), FIELD, BG))
        self.images.append(image)
        cv.create_image(0, 0, anchor="nw", image=image)
        seg = (width - s(6)) / len(options)
        mark = _image(gfx.rounded_rect_png(int(seg), height - s(6), s(5), HOVER, FIELD))
        self.images.append(mark)
        for index, (key, text) in enumerate(options):
            x = s(3) + seg * index
            if key == value:
                cv.create_image(x, s(3), anchor="nw", image=mark)
            cv.create_text(x + seg / 2, height / 2, text=text, font=self.font_small, fill=TEXT if key == value else MUTED)

        def click(event):
            index = min(len(options) - 1, max(0, int((event.x - s(3)) / seg)))
            on_change(options[index][0])

        cv.bind("<Button-1>", click)
        return cv

    def set_period(self, value):
        self.period = value
        self.render()
        self._place()

    def set_source(self, value):
        self.source = value
        self.render()
        self._place()

    def render_tokens(self):
        s = self.s
        controls = tk.Frame(self.body, bg=BG)
        controls.pack(fill="x", padx=s(12), pady=(s(10), 0))
        gap = s(8)
        half = (s(WIDTH - 24) - gap) // 2
        self.segmented(controls, PERIODS, self.period, self.set_period, half).pack(side="left")
        self.segmented(controls, SOURCES, self.source, self.set_source, half).pack(side="right")
        data = stats.aggregate(self.all_events, self.period, self.source, self.table)
        self.summary_card(data)
        self.chart_card(data)
        self.model_card(data)
        scanned = stats.fmt_age(time.time() - self.scanned_at) if self.scanned_at else "henüz"
        self.footer.configure(text=f"Yerel Claude Code ve Codex günlüklerinden, {scanned} tarandı. "
                                   "claude.ai sohbetleri dahil değil. Maliyet tahminidir, faturan değildir.")

    def summary_card(self, data):
        s = self.s
        height = s(114) + (s(18) if data.unpriced else 0)
        cv = self.card(height)
        cv.create_text(s(14), s(26), anchor="w", text=stats.fmt_tokens(data.total), fill=TEXT, font=self.font_hero)
        cv.create_text(s(14), s(52), anchor="w", fill=MUTED, font=self.font_small,
                       text=f"Toplam token, son {self.period} gün")
        cv.create_text(s(14), s(72), anchor="w", fill=TEXT, font=self.font,
                       text=f"≈ {stats.fmt_money(data.cost)} API fiyatlarıyla, önbellek dahil")
        y = s(95)
        if data.unpriced:
            cv.create_text(s(14), y, anchor="w", fill=MUTED, font=self.font_small,
                           text=f"Dahil değil: fiyatı bilinmeyen modellerden {stats.fmt_tokens(data.unpriced)} token")
            y += s(16)
        x = s(14)
        for tool in stats.TOOLS:
            if self.source != "all" and tool != self.source:
                continue
            tokens, cost = data.by_tool[tool]
            cv.create_rectangle(x, y - s(4), x + s(8), y + s(4), fill=SERIES[tool], outline="")
            text = f"{stats.TOOL_NAMES[tool]}  {stats.fmt_tokens(tokens)}  ·  {stats.fmt_money(cost)}"
            item = cv.create_text(x + s(13), y, anchor="w", fill=TEXT_2, font=self.font_small, text=text)
            x = cv.bbox(item)[2] + s(16)

    def chart_card(self, data):
        s = self.s
        width = s(WIDTH - 24)
        height = s(176)
        cv = self.card(height)
        cv.create_text(s(14), s(18), anchor="w", text="Günlük", fill=TEXT, font=self.font_bold)
        left, right, top, bottom = s(46), width - s(12), s(36), height - s(26)
        peak = max((sum(d[1].values()) for d in data.days), default=0)
        ceiling = stats.nice_ceiling(peak)
        for fraction in (0.5, 1.0):
            y = bottom - (bottom - top) * fraction
            cv.create_line(left, y, right, y, fill=LINE)
            cv.create_text(left - s(6), y, anchor="e", text=stats.fmt_tokens(ceiling * fraction), fill=MUTED,
                           font=self.font_small)
        cv.create_line(left, bottom, right, bottom, fill=LINE)
        count = len(data.days)
        step = (right - left) / count
        bar = max(s(2), min(s(14), step - max(s(1), step * 0.25)))
        gap = s(2) if step > s(5) else s(1)
        peak_index = None
        for index, (day, values, _cost) in enumerate(data.days):
            cx = left + step * (index + 0.5)
            y = bottom
            for tool in stats.TOOLS:      # fixed order, so a tool never changes place or colour
                tokens = values.get(tool, 0)
                if not tokens:
                    continue
                h = max(s(1), (bottom - top) * tokens / ceiling)
                self._bar(cv, cx - bar / 2, y - h, cx + bar / 2, y, SERIES[tool])
                y -= h + gap
            if sum(values.values()) == peak and peak:
                peak_index = (index, cx, y)
        if peak_index:
            _, cx, y = peak_index
            anchor = "e" if cx > right - s(24) else "w" if cx < left + s(24) else "center"
            cv.create_text(cx, y - s(6), text=stats.fmt_tokens(peak), fill=TEXT_2, font=self.font_small, anchor=anchor)
        ticks = {7: 1, 30: 7, 90: 21}[self.period]
        for index in range(count - 1, -1, -ticks):
            cx = left + step * (index + 0.5)
            anchor = "e" if index == count - 1 else "center"
            x = cx + bar / 2 if index == count - 1 else cx
            if cx - left < s(14):
                continue
            cv.create_text(x, bottom + s(13), anchor=anchor, text=stats.fmt_day(data.days[index][0]), fill=MUTED,
                           font=self.font_small)
        self._chart_hover(cv, data, left, right, top, bottom, step)

    @staticmethod
    def _bar(cv, x0, y0, x1, y1, color):
        """A thin bar with its corners clipped by a pixel, because Tk cannot round them."""
        if x1 - x0 < 4 or y1 - y0 < 3:
            cv.create_rectangle(x0, y0, x1, y1, fill=color, outline="")
            return
        cv.create_polygon(x0 + 1, y0, x1 - 1, y0, x1, y0 + 1, x1, y1, x0, y1, x0, y0 + 1, fill=color, outline="")

    def _chart_hover(self, cv, data, left, right, top, bottom, step):
        s = self.s
        width = int(cv.cget("width"))
        marker = []

        def clear(_event=None):
            for item in marker:
                cv.delete(item)
            marker.clear()

        def move(event):
            clear()
            if not (left <= event.x < right and top - s(10) <= event.y <= bottom + s(4)):
                return
            index = min(len(data.days) - 1, int((event.x - left) / step))
            day, values, cost = data.days[index]
            cx = left + step * (index + 0.5)
            marker.append(cv.create_line(cx, top, cx, bottom, fill=MUTED, dash=(2, 3)))
            lines = [fmt for fmt in (
                f"{stats.TOOL_NAMES[t]}  {stats.fmt_tokens(values[t])}" for t in stats.TOOLS if values.get(t))]
            text = "\n".join([stats.fmt_day(day)] + (lines or ["Kullanım yok"]) + ([stats.fmt_money(cost)] if cost else []))
            label = cv.create_text(0, 0, text=text, anchor="nw", fill=TEXT, font=self.font_small)
            x0, y0, x1, y1 = cv.bbox(label)
            w, h = x1 - x0 + s(14), y1 - y0 + s(10)
            x = cx + s(10) if cx + s(10) + w < width - s(4) else cx - s(10) - w
            y = top - s(6)
            box = cv.create_rectangle(x, y, x + w, y + h, fill=FIELD, outline=LINE)
            cv.coords(label, x + s(7), y + s(5))
            cv.tag_raise(label, box)
            marker.extend((box, label))

        cv.bind("<Motion>", move)
        cv.bind("<Leave>", clear)

    def model_card(self, data):
        s = self.s
        rows = data.by_model[:8]
        rest = data.by_model[8:]
        row_h = s(38)
        count = len(rows) + (1 if rest else 0)
        cv = self.card(s(36) + (row_h * count if rows else s(26)))
        width = s(WIDTH - 24)
        cv.create_text(s(14), s(18), anchor="w", text="Modele göre", fill=TEXT, font=self.font_bold)
        if not rows:
            cv.create_text(s(14), s(44), anchor="w", text="Bu aralıkta kullanım yok.", fill=MUTED, font=self.font_small)
            return
        top_tokens = rows[0][2]
        y = s(34)
        for model, tool, tokens, cost in rows:
            cv.create_text(s(14), y + s(10), anchor="w", text=model, fill=TEXT_2, font=self.font_small)
            money = stats.fmt_money(cost) if cost is not None else "fiyat yok"
            cv.create_text(width - s(14), y + s(10), anchor="e", fill=TEXT, font=self.font_small,
                           text=f"{stats.fmt_tokens(tokens)}  ·  {money}")
            x0, x1 = s(14), width - s(14)
            cv.create_rectangle(x0, y + s(21), x0 + max(s(2), (x1 - x0) * tokens / top_tokens), y + s(25),
                                fill=SERIES[tool], outline="")
            y += row_h
        if rest:
            tokens = sum(r[2] for r in rest)
            cost = sum(r[3] or 0 for r in rest)
            cv.create_text(s(14), y + s(10), anchor="w", text=f"Diğer {len(rest)} model", fill=MUTED, font=self.font_small)
            cv.create_text(width - s(14), y + s(10), anchor="e", fill=MUTED, font=self.font_small,
                           text=f"{stats.fmt_tokens(tokens)}  ·  {stats.fmt_money(cost)}")


def setup_logging():
    paths.DATA.mkdir(exist_ok=True)
    handler = RotatingFileHandler(paths.LOG, maxBytes=128 * 1024, backupCount=1, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)


def run(show=False, pinned=False):
    user32.SetProcessDpiAwarenessContext(C.c_void_p(-4))
    setup_logging()
    mutex = kernel32.CreateMutexW(None, False, "Local\\yAIUsageSingleInstance")
    if C.get_last_error() in (183, 5):
        existing = tray.user32.FindWindowW(tray.MAIN_CLASS, None)
        if existing:
            tray.user32.PostMessageW(existing, tray.WM_APP_SHOW, 0, 0)
        return 0
    events = queue.SimpleQueue()
    root = tk.Tk()
    icon = tray.Tray(events)
    panel = Panel(root, events, icon, pinned=pinned)
    log.info("started")
    if show:
        root.after(600, panel.show)
    root.report_callback_exception = lambda *exc: log.error("ui error", exc_info=exc)
    try:
        root.mainloop()
    finally:
        icon.stop()
    del mutex
    return 0
