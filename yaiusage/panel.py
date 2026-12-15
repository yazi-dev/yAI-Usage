"""The flyout: slides up from the taskbar in the bottom-right corner, closes when it loses focus.

The look follows shadcn/ui (zinc, dark): bordered cards, a muted tab list with a raised active
trigger, pill progress bars, outline badges and a chart tooltip card. shadcn itself is React and
cannot run in Tk, so its tokens and shapes are redrawn here with gfx.rounded_rect_png.
"""

import base64
import ctypes as C
import json
import logging
import queue
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from ctypes import wintypes as W
from logging.handlers import RotatingFileHandler

from . import demo as demo_data
from . import gfx, logs, paths, prices, stats, tray

log = logging.getLogger("yaiusage")

# shadcn/ui zinc, dark. Names follow shadcn's tokens where one exists.
BG = "#09090B"              # background
CARD = "#111113"            # card
BORDER = "#27272A"          # border
MUTED_BG = "#1D1D21"        # muted: tab list, progress track
ACTIVE = "#2A2A2F"          # active tab trigger
ACTIVE_BORDER = "#3F3F46"
HOVER = "#202024"           # ghost button hover
BAND = "#19191D"            # chart hover column, on the card
TEXT = "#FAFAFA"            # foreground
TEXT_2 = "#D4D4D8"
MUTED = "#A1A1AA"           # muted-foreground
# Validated together on CARD, all pairs: CVD ΔE >= 9.8, normal vision >= 15, contrast >= 3:1.
SERIES = {"claude": "#D2734A", "codex": "#6C8CEE", "gemini": "#2FA88F"}
STATUS = {"good": "#2EC98F", "warning": "#E8A33D", "critical": "#F0524A"}
STATUS_WORD = {"good": "", "warning": "Azalıyor", "critical": "Kritik"}
ICON_PIN, ICON_PINNED, ICON_REFRESH = "", "", ""

WIDTH = 400
MAX_HEIGHT = 680
MARGIN = 12
SCAN_EVERY = 60
LIMITS_EVERY = 5
TABS = [("limits", "Limitler"), ("tokens", "Tokenler")]
PERIODS = [(7, "7 gün"), (30, "30 gün"), (90, "90 gün")]
ALWAYS = ("claude", "codex")      # Gemini appears once its logs are found, so others see no empty filter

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


def _colorref(hex_color):
    r, g, b = gfx.rgb(hex_color)
    return r | (g << 8) | (b << 16)


def work_area():
    rect = W.RECT()
    user32.SystemParametersInfoW(0x30, 0, C.byref(rect), 0)   # SPI_GETWORKAREA
    return rect


class Panel:
    def __init__(self, root, events, tray_icon, pinned=False, demo=False, tab="limits"):
        self.root = root
        self.events = events
        self.tray = tray_icon
        self.pinned = pinned
        self.demo = demo
        self.scale = max(1.0, root.winfo_fpixels("1i") / 96.0)
        self.tab = tab
        self.period = 30
        self.source = "all"
        self.all_events = []
        self.seen = set(ALWAYS)
        self.codex_report = None
        self.table = prices.load(paths.PRICES, paths.PRICES_SNAPSHOT)
        self.claude_snapshot = None
        self.scanned_at = None
        self.visible = False
        self.scanning = False
        self._hidden_at = 0.0
        self._shapes = {}
        self.scanner = None if demo else logs.Scanner(paths.SCAN_CACHE, paths.claude_dir(), paths.codex_dir(),
                                                      paths.gemini_dirs())
        self._scan_lock = threading.Lock()
        if demo:
            started = time.time()
            self._demo_snapshot = demo_data.claude_snapshot(started)
            self._demo_codex = demo_data.codex_report(started)

        families = set(tkfont.families(root))

        def pick(*names):
            return next((name for name in names if name in families), names[-1])

        text = pick("Segoe UI Variable Text", "Segoe UI")
        semibold = pick("Segoe UI Variable Text Semibold", "Segoe UI Semibold")
        display = pick("Segoe UI Variable Display Semib", "Segoe UI Semibold")
        icons = pick("Segoe Fluent Icons", "Segoe MDL2 Assets")
        self.font = tkfont.Font(root, family=text, size=10)
        self.font_small = tkfont.Font(root, family=text, size=9)
        self.font_medium = tkfont.Font(root, family=semibold, size=10)
        self.font_label = tkfont.Font(root, family=semibold, size=8)
        self.font_title = tkfont.Font(root, family=semibold, size=11)
        self.font_value = tkfont.Font(root, family=display, size=17)
        self.font_hero = tkfont.Font(root, family=display, size=26)
        self.font_icon = tkfont.Font(root, family=icons, size=11)

        root.withdraw()
        root.overrideredirect(True)
        root.configure(bg=BG)
        root.attributes("-topmost", True)
        root.title("yAI Usage Demo" if demo else "yAI Usage")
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

    def shape(self, width, height, radius, fill, border=None, top_only=False):
        """A cached rounded rectangle with transparent corners, ready for a canvas."""
        key = (int(width), int(height), int(radius), fill, border, top_only)
        image = self._shapes.get(key)
        if image is None:
            if len(self._shapes) > 3000:     # bar sizes change with the data; keep the cache bounded
                self._shapes.clear()
            png = gfx.rounded_rect_png(width, height, radius, fill, None, border, max(1, self.s(1)), top_only)
            image = self._shapes[key] = _image(png)
        return image

    # ---- shell ---------------------------------------------------------------

    def _build_shell(self):
        s = self.s
        self.head = tk.Frame(self.root, bg=BG)
        self.head.pack(fill="x", padx=s(12), pady=(s(12), s(8)))
        self.logo = _image(gfx.gauge_png(s(24), 0.72, SERIES["claude"]))
        tk.Label(self.head, image=self.logo, bg=BG, bd=0).pack(side="left", padx=(s(2), s(8)))
        tk.Label(self.head, text="yAI Usage", bg=BG, fg=TEXT, font=self.font_title).pack(side="left")
        if self.demo:
            badge = tk.Canvas(self.head, height=s(22), width=s(120), bg=BG, highlightthickness=0, bd=0)
            right = self.badge(badge, s(120), s(11), "Demo · örnek veri", MUTED, dot=None)
            badge.configure(width=s(120) - right)
            badge.move("all", -right, 0)
            badge.pack(side="left", padx=(s(8), 0))
        self.pin_button, self.pin_glyph = self._icon_button(self.head, ICON_PIN, self.toggle_pin)
        self.refresh_button, self.refresh_glyph = self._icon_button(
            self.head, ICON_REFRESH, lambda: self.start_scan(force_prices=True))
        self._paint_pin()

        self.tabs = tk.Canvas(self.root, width=s(WIDTH), height=s(40), bg=BG, highlightthickness=0, bd=0,
                              cursor="hand2")
        self.tabs.pack(fill="x")
        self.tabs.bind("<Button-1>", self._on_tab_click)

        self.viewport = tk.Canvas(self.root, width=s(WIDTH), bg=BG, highlightthickness=0, bd=0)
        self.viewport.pack(fill="both", expand=True)
        self.body = tk.Frame(self.viewport, bg=BG)
        self.viewport.create_window(0, 0, anchor="nw", window=self.body, width=s(WIDTH))

        self.footer = tk.Label(self.root, bg=BG, fg=MUTED, font=self.font_small, anchor="w",
                               wraplength=s(WIDTH - 32), justify="left")
        self.footer.pack(fill="x", padx=s(16), pady=(s(6), s(12)))

    def _icon_button(self, parent, glyph, command):
        """shadcn's ghost icon button: no fill until hovered."""
        size = self.s(30)
        cv = tk.Canvas(parent, width=size, height=size, bg=BG, highlightthickness=0, bd=0, cursor="hand2")
        hover = cv.create_image(0, 0, anchor="nw", image=self.shape(size, size, self.s(7), HOVER), state="hidden")
        text = cv.create_text(size / 2, size / 2, text=glyph, font=self.font_icon, fill=TEXT_2)
        cv.bind("<Enter>", lambda e: cv.itemconfigure(hover, state="normal"))
        cv.bind("<Leave>", lambda e: cv.itemconfigure(hover, state="hidden"))
        cv.bind("<Button-1>", lambda e: command())
        cv.pack(side="right")
        return cv, text

    def _paint_pin(self):
        self.pin_button.itemconfigure(self.pin_glyph, text=ICON_PINNED if self.pinned else ICON_PIN,
                                      fill=TEXT if self.pinned else TEXT_2)

    def _paint_refresh(self):
        self.refresh_button.itemconfigure(self.refresh_glyph, fill=SERIES["claude"] if self.scanning else TEXT_2)

    def tab_list(self, cv, x, y, width, height, options, value, font):
        """shadcn TabsList: a muted track with the active trigger raised. Returns (segment, inset)."""
        s = self.s
        inset = s(3)
        seg = (width - 2 * inset) / len(options)
        cv.create_image(x, y, anchor="nw", image=self.shape(width, height, s(10), MUTED_BG))
        for index, (key, text) in enumerate(options):
            left = x + inset + seg * index
            active = key == value
            if active:
                cv.create_image(int(left), y + inset, anchor="nw",
                                image=self.shape(int(seg), height - 2 * inset, s(7), ACTIVE, ACTIVE_BORDER))
            cv.create_text(left + seg / 2, y + height / 2, text=text, font=font, fill=TEXT if active else MUTED)
        return seg, inset

    def _draw_tabs(self):
        c = self.tabs
        c.delete("all")
        s = self.s
        self._tab_seg = self.tab_list(c, s(12), s(2), s(WIDTH - 24), s(36), TABS, self.tab, self.font_medium)

    def _on_tab_click(self, event):
        seg, inset = self._tab_seg
        index = min(len(TABS) - 1, max(0, int((event.x - self.s(12) - inset) / seg)))
        if TABS[index][0] != self.tab:
            self.tab = TABS[index][0]
            self.render()
            self._place()

    def toggle_pin(self):
        self.pinned = not self.pinned
        self._paint_pin()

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
        self._window_chrome()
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

    def _window_chrome(self):
        """Rounded corners and a 1px border in the border token (Windows 11; ignored elsewhere)."""
        hwnd = user32.GetParent(self.root.winfo_id())
        value = C.c_int(2)   # DWMWCP_ROUND
        dwmapi.DwmSetWindowAttribute(hwnd, 33, C.byref(value), 4)
        color = C.c_uint(_colorref(ACTIVE_BORDER))
        dwmapi.DwmSetWindowAttribute(hwnd, 34, C.byref(color), 4)   # DWMWA_BORDER_COLOR

    def _chrome(self):
        s = self.s
        return (self.head.winfo_reqheight() + s(20) + self.tabs.winfo_reqheight()
                + self.footer.winfo_reqheight() + s(18))

    def _target(self):
        area = work_area()
        height = self._height()
        return (area.right - self.s(WIDTH) - self.s(MARGIN), area.bottom - height - self.s(MARGIN), height)

    def _height(self):
        self.root.update_idletasks()
        wanted = self.body.winfo_reqheight() + self._chrome()
        area = work_area()
        return min(wanted, self.s(MAX_HEIGHT), area.bottom - area.top - self.s(2 * MARGIN))

    def _fit(self, height):
        self.viewport.configure(height=max(1, height - self._chrome()),
                                scrollregion=(0, 0, self.s(WIDTH), self.body.winfo_reqheight()))

    def _place(self):
        if not self.visible:
            return
        x, y, height = self._target()
        self._fit(height)
        self.root.geometry(f"{self.s(WIDTH)}x{height}+{x}+{y}")

    def _slide(self, frame):
        """Rises a little and fades in, as Windows flyouts do."""
        frames = 8
        x, y, height = self._target()
        self._fit(height)
        t = 1 - (1 - frame / frames) ** 3
        self.root.attributes("-alpha", 0.2 + 0.8 * t)
        self.root.geometry(f"{self.s(WIDTH)}x{height}+{x}+{y + int(self.s(26) * (1 - t))}")
        if frame < frames:
            self.root.after(14, self._slide, frame + 1)

    # ---- data ----------------------------------------------------------------

    def load_limits(self):
        if self.demo:
            self.claude_snapshot = self._demo_snapshot
        else:
            try:
                self.claude_snapshot = json.loads(paths.CLAUDE_LIMITS.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                self.claude_snapshot = None
        self.update_tray()

    def start_scan(self, force_prices=False):
        if self.demo:
            self.events.put(("data", (demo_data.events(), self._demo_codex), False))
            return
        if not self._scan_lock.acquire(blocking=False):
            return
        self.scanning = True
        self._paint_refresh()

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
                self._scan_lock.release()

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
                    tray.set_login(not tray.login_enabled(), tray.login_command())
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
        self.scanning = False
        self._paint_refresh()
        if fetched:
            self.table = prices.load(paths.PRICES, paths.PRICES_SNAPSHOT)
        if result:
            self.all_events, self.codex_report = result
            self.scanned_at = time.time()
            self.seen = set(ALWAYS) | {event[logs.TOOL] for event in self.all_events}
            if self.source not in self.seen and self.source != "all":
                self.source = "all"
        self.update_tray()
        if self.visible:
            top = self.viewport.yview()[0]
            self.render()
            self._place()
            self.viewport.yview_moveto(top)   # a background scan must not jump the scroll

    def _limits_tick(self):
        if not self.demo:
            try:
                stamp = paths.CLAUDE_LIMITS.stat().st_mtime_ns
            except OSError:
                stamp = 0
            if stamp != getattr(self, "_limits_stamp", None):
                self._limits_stamp = stamp
                self.load_limits()
                if self.visible and self.tab == "limits":
                    self.render()
                    self._place()
            else:
                self.update_tray()
        self.root.after(LIMITS_EVERY * 1000, self._limits_tick)

    def _scan_tick(self):
        if not self.demo:
            self.start_scan()
        self.root.after(SCAN_EVERY * 1000, self._scan_tick)

    def update_tray(self):
        now = time.time()
        windows = stats.claude_windows(self.claude_snapshot, now)
        name = "yAI Usage Demo" if self.demo else "Claude"
        if windows:
            five = windows[0]
            parts = [f"{w.label}: %{w.left:.0f} kaldı" for w in windows]
            self.tray.set(five.left / 100, STATUS[stats.level(five.left)], f"{name}  " + "  ·  ".join(parts))
        else:
            self.tray.set(1.0, "#52525B", "yAI Usage: Claude limiti henüz okunmadı")

    # ---- building blocks -----------------------------------------------------

    def render(self):
        for child in self.body.winfo_children():
            child.destroy()
        self._draw_tabs()
        self.viewport.yview_moveto(0)
        if self.tab == "limits":
            self.render_limits()
        else:
            self.render_tokens()
        tk.Frame(self.body, bg=BG, height=self.s(4)).pack()
        self.root.update_idletasks()

    def card(self, height, gap=10):
        """shadcn Card: card fill, 1px border, 12px radius."""
        s = self.s
        width = s(WIDTH - 24)
        cv = tk.Canvas(self.body, width=width, height=height, bg=BG, highlightthickness=0, bd=0)
        cv.create_image(0, 0, anchor="nw", image=self.shape(width, height, s(12), CARD, BORDER), tags="bg")
        cv.pack(padx=s(12), pady=(s(gap), 0))
        return cv

    def badge(self, cv, right, middle, text, color, dot=True):
        """shadcn outline Badge, with a status dot so the state is never colour alone. Returns its left edge."""
        s = self.s
        dot_w = s(10) if dot else 0
        width = self.font_label.measure(text) + s(16) + dot_w
        height = s(20)
        left = right - width
        cv.create_image(left, middle - height / 2, anchor="nw", image=self.shape(width, height, s(6), CARD, BORDER))
        if dot:
            cv.create_oval(left + s(8), middle - s(3), left + s(14), middle + s(3), fill=color, outline="")
        cv.create_text(left + s(8) + dot_w, middle, anchor="w", text=text, font=self.font_label,
                       fill=TEXT_2 if dot else color)
        return left

    def progress(self, cv, x, y, width, height, fraction, color):
        """shadcn Progress: a muted pill with the value filled from the left."""
        radius = height // 2
        cv.create_image(x, y, anchor="nw", image=self.shape(width, height, radius, MUTED_BG))
        fill = int(round(width * max(0.0, min(1.0, fraction))))
        if fill > 0:
            cv.create_image(x, y, anchor="nw", image=self.shape(max(fill, height), height, radius, color))

    def segmented(self, parent, options, value, on_change, width):
        s = self.s
        height = s(34)
        cv = tk.Canvas(parent, width=width, height=height, bg=BG, highlightthickness=0, bd=0, cursor="hand2")
        seg, inset = self.tab_list(cv, 0, 0, width, height, options, value, self.font_small)

        def click(event):
            index = min(len(options) - 1, max(0, int((event.x - inset) / seg)))
            if options[index][0] != value:
                on_change(options[index][0])

        cv.bind("<Button-1>", click)
        return cv

    # ---- limits --------------------------------------------------------------

    def render_limits(self):
        now = time.time()
        snapshot = self.claude_snapshot
        note = None
        if snapshot and snapshot.get("captured_at"):
            note = f"{stats.fmt_age(now - snapshot['captured_at'])} okundu"
        self.limit_card("Claude", "claude", stats.claude_windows(snapshot, now), note,
                        "Claude Code'da bir mesaj gönderince burada görünür.")
        report = self.codex_report
        note = None
        if report:
            plan = f"{report['plan'].capitalize()} · " if report.get("plan") else ""
            note = f"{plan}{stats.fmt_age(now - report['at'])} okundu"
        self.limit_card("Codex", "codex", stats.codex_windows(report, now), note,
                        "Codex günlüğünde limit bilgisi bulunamadı.")
        if "gemini" in self.seen:
            self.limit_card("Gemini", "gemini", [], "yalnızca token",
                            "Gemini CLI limitini yerel dosyalara yazmıyor.")
        footer = ("Claude sayıları Claude Code'un status line'ından gelir; claude.ai sohbetlerinin "
                  "etkisi bir sonraki Claude Code mesajında yansır.")
        if self.demo:
            footer = "Demo: tüm sayılar örnek veridir, bilgisayarındaki hiçbir dosya okunmaz."
        self.footer.configure(text=footer)

    def limit_card(self, title, tool, windows, note, empty_text):
        s = self.s
        width = s(WIDTH - 24)
        head, row = s(48), s(82)
        if windows:
            height = head + row * (len(windows) - 1) + s(64) + s(12)
        else:
            height = head + s(30)
        cv = self.card(height)
        cv.create_oval(s(16), s(20), s(24), s(28), fill=SERIES[tool], outline="")
        cv.create_text(s(32), s(24), anchor="w", text=title, fill=TEXT, font=self.font_title)
        if note:
            cv.create_text(width - s(16), s(24), anchor="e", text=note, fill=MUTED, font=self.font_small)
        if not windows:
            cv.create_text(s(16), head + s(6), anchor="w", text=empty_text, fill=MUTED, font=self.font_small)
            return
        now = time.time()
        y = head
        for index, window in enumerate(windows):
            if index:
                cv.create_line(s(16), y - s(10), width - s(16), y - s(10), fill=BORDER)
            self.limit_row(cv, y, window, now)
            y += row

    def limit_row(self, cv, y, window, now):
        s = self.s
        width = s(WIDTH - 24)
        x0, x1 = s(16), width - s(16)
        left = window.left
        status = stats.level(left)
        color = STATUS[status]
        cv.create_text(x0, y + s(10), anchor="w", text=window.label, fill=TEXT_2, font=self.font_medium)
        if STATUS_WORD[status]:
            self.badge(cv, x0 + self.font_medium.measure(window.label) + s(10) + self._badge_width(STATUS_WORD[status]),
                       y + s(10), STATUS_WORD[status], color)
        suffix = cv.create_text(x1, y + s(17), anchor="se", text="kaldı", fill=MUTED, font=self.font_small)
        cv.create_text(cv.bbox(suffix)[0] - s(4), y + s(20), anchor="se", text=f"%{left:.0f}", fill=TEXT,
                       font=self.font_value)
        self.progress(cv, x0, y + s(28), x1 - x0, s(8), left / 100, color)
        detail = "Sıfırlandı, şu an dolu" if window.was_reset else \
            f"{stats.fmt_duration(window.resets_at - now)} sonra sıfırlanır"
        cv.create_text(x0, y + s(52), anchor="w", text=detail, fill=MUTED, font=self.font_small)
        pace = stats.pace_note(window, now)
        if pace:
            cv.create_text(x1, y + s(52), anchor="e", text=pace[1], font=self.font_small,
                           fill=TEXT_2 if pace[0] == "fast" else MUTED)

    def _badge_width(self, text):
        return self.font_label.measure(text) + self.s(26)

    # ---- tokens --------------------------------------------------------------

    def set_period(self, value):
        self.period = value
        self.render()
        self._place()

    def set_source(self, value):
        self.source = value
        self.render()
        self._place()

    def _tools(self):
        return [t for t in stats.TOOLS if t in self.seen and self.source in ("all", t)]

    def _sources(self):
        return [("all", "Tümü")] + [(t, stats.TOOL_NAMES[t]) for t in stats.TOOLS if t in self.seen]

    def render_tokens(self):
        s = self.s
        controls = tk.Frame(self.body, bg=BG)
        controls.pack(fill="x", padx=s(12), pady=(s(8), 0))
        gap = s(8)
        total = s(WIDTH - 24)
        sources = self._sources()
        first = (total - gap) * (42 if len(sources) > 3 else 45) // 100
        self.segmented(controls, PERIODS, self.period, self.set_period, first).pack(side="left")
        self.segmented(controls, sources, self.source, self.set_source, total - gap - first).pack(side="right")
        data = stats.aggregate(self.all_events, self.period, self.source, self.table)
        self.summary_card(data)
        self.chart_card(data)
        self.model_card(data)
        if self.demo:
            self.footer.configure(text="Demo: tüm sayılar örnek veridir. Maliyet, API fiyatlarıyla bir tahmindir.")
            return
        scanned = stats.fmt_age(time.time() - self.scanned_at) if self.scanned_at else "henüz"
        names = ", ".join(n for t, n in (("claude", "Claude Code"), ("codex", "Codex"), ("gemini", "Gemini CLI"))
                          if t in self.seen)
        self.footer.configure(text=f"Bu bilgisayardaki {names} günlüklerinden, {scanned} tarandı. "
                                   "Maliyet API fiyatlarıyla bir tahmindir, faturan değildir.")

    def summary_card(self, data):
        s = self.s
        width = s(WIDTH - 24)
        extra = s(20) if data.unpriced else 0
        cv = self.card(s(100) + extra + s(58))
        x0 = s(16)
        cv.create_text(x0, s(22), anchor="w", text=f"Toplam token · son {self.period} gün", fill=MUTED,
                       font=self.font_small)
        cv.create_text(x0, s(54), anchor="w", text=stats.fmt_tokens(data.total), fill=TEXT, font=self.font_hero)
        cv.create_text(x0, s(84), anchor="w", fill=TEXT_2, font=self.font_small,
                       text=f"≈ {stats.fmt_money(data.cost)}  API fiyatlarıyla, önbellek dahil")
        y = s(100)
        if data.unpriced:
            cv.create_text(x0, y + s(4), anchor="w", fill=MUTED, font=self.font_small,
                           text=f"Fiyatı bilinmeyen {stats.fmt_tokens(data.unpriced)} token maliyete katılmadı")
            y += extra
        cv.create_line(x0, y + s(6), width - s(16), y + s(6), fill=BORDER)
        tools = self._tools()
        column = (width - 2 * x0) / len(tools)
        for index, tool in enumerate(tools):
            tokens, cost = data.by_tool[tool]
            x = x0 + column * index
            cv.create_rectangle(x, y + s(20), x + s(8), y + s(28), fill=SERIES[tool], outline="")
            cv.create_text(x + s(14), y + s(24), anchor="w", text=stats.TOOL_NAMES[tool], fill=MUTED,
                           font=self.font_small)
            value = cv.create_text(x, y + s(44), anchor="w", text=stats.fmt_tokens(tokens), fill=TEXT,
                                   font=self.font_medium)
            cv.create_text(cv.bbox(value)[2] + s(6), y + s(44), anchor="w", text=stats.fmt_money(cost),
                           fill=MUTED, font=self.font_small)

    def chart_card(self, data):
        s = self.s
        width = s(WIDTH - 24)
        height = s(222)
        cv = self.card(height)
        cv.create_text(s(16), s(22), anchor="w", text="Günlük kullanım", fill=TEXT, font=self.font_title)
        cv.create_text(s(16), s(42), anchor="w", text=f"Token, son {self.period} gün", fill=MUTED,
                       font=self.font_small)
        # Legend, right-aligned: a swatch and the name for each series shown.
        x = width - s(16)
        for tool in reversed(self._tools()):
            name = cv.create_text(x, s(22), anchor="e", text=stats.TOOL_NAMES[tool], fill=TEXT_2,
                                  font=self.font_small)
            left = cv.bbox(name)[0]
            cv.create_rectangle(left - s(13), s(18), left - s(5), s(26), fill=SERIES[tool], outline="")
            x = left - s(24)

        left, right, top, bottom = s(52), width - s(16), s(74), height - s(30)
        peak = max((sum(d[1].values()) for d in data.days), default=0)
        ceiling = stats.nice_ceiling(peak)
        for fraction in (0.5, 1.0):
            y = bottom - (bottom - top) * fraction
            cv.create_line(left, y, right, y, fill=BORDER, dash=(3, 3))
            cv.create_text(left - s(8), y, anchor="e", text=stats.fmt_tokens(ceiling * fraction), fill=MUTED,
                           font=self.font_small)
        cv.create_text(left - s(8), bottom, anchor="e", text="0", fill=MUTED, font=self.font_small)
        cv.create_line(left, bottom, right, bottom, fill=BORDER)

        count = len(data.days)
        step = (right - left) / count
        bar = int(max(s(2), min(s(16), step * 0.68)))
        gap = s(2) if bar > s(5) else s(1)
        peak_at = None
        for index, (day, values, _cost) in enumerate(data.days):
            cx = left + step * (index + 0.5)
            parts = [(tool, values.get(tool, 0)) for tool in stats.TOOLS if values.get(tool)]
            y = bottom
            for number, (tool, tokens) in enumerate(parts):   # fixed order: a tool keeps its place
                h = max(1, int(round((bottom - top) * tokens / ceiling)))
                x0 = int(round(cx - bar / 2))
                radius = min(s(4), bar // 2, h)
                if number == len(parts) - 1 and radius >= s(2):   # round only the data end, at the top
                    cv.create_image(x0, y - h, anchor="nw", tags="mark",
                                    image=self.shape(bar, h, radius, SERIES[tool], top_only=True))
                else:
                    cv.create_rectangle(x0, y - h, x0 + bar, y, fill=SERIES[tool], outline="", tags="mark")
                y -= h + gap
            if peak and sum(values.values()) == peak:
                peak_at = (cx, y)
        if peak_at:
            cx, y = peak_at
            anchor = "e" if cx > right - s(24) else "w" if cx < left + s(24) else "center"
            cv.create_text(cx, y - s(6), text=stats.fmt_tokens(peak), fill=TEXT_2, font=self.font_small,
                           anchor=anchor)
        every = {7: 1, 30: 7, 90: 21}[self.period]
        for index in range(count - 1, -1, -every):
            cx = left + step * (index + 0.5)
            if cx - left < s(14):
                continue
            last = index == count - 1
            cv.create_text(cx + bar / 2 if last else cx, bottom + s(14), anchor="e" if last else "center",
                           text=stats.fmt_day(data.days[index][0]), fill=MUTED, font=self.font_small)
        self._chart_hover(cv, data, left, right, top, bottom, step)

    def _chart_hover(self, cv, data, left, right, top, bottom, step):
        """A muted column behind the day under the cursor and a shadcn-style tooltip card."""
        s = self.s
        width = int(cv.cget("width"))
        drawn = []

        def clear(_event=None):
            for item in drawn:
                cv.delete(item)
            drawn.clear()

        def move(event):
            clear()
            if not (left <= event.x < right and top - s(10) <= event.y <= bottom + s(4)):
                return
            index = min(len(data.days) - 1, int((event.x - left) / step))
            day, values, cost = data.days[index]
            cx = left + step * (index + 0.5)
            band = cv.create_rectangle(cx - step / 2 + 1, top - s(6), cx + step / 2 - 1, bottom, fill=BAND,
                                       outline="")
            cv.tag_raise(band, "bg")      # above the card, below the bars
            drawn.append(band)

            rows = [(t, stats.fmt_tokens(values[t])) for t in stats.TOOLS if values.get(t)]
            title = stats.fmt_day(day)
            name_w = max([self.font_small.measure(stats.TOOL_NAMES[t]) for t, _ in rows] + [0])
            value_w = max([self.font_medium.measure(v) for _, v in rows] + [0])
            line = s(18)
            lines = 1 + max(1, len(rows)) + (1 if cost else 0)
            box_w = max(self.font_medium.measure(title), s(14) + name_w + s(18) + value_w,
                        self.font_small.measure("≈ " + stats.fmt_money(cost))) + s(24)
            box_h = line * lines + s(12)
            x = cx + s(12) if cx + s(12) + box_w < width - s(6) else cx - s(12) - box_w
            y = top - s(8)
            drawn.append(cv.create_image(int(x), int(y), anchor="nw", image=self.shape(box_w, box_h, s(8), BG, BORDER)))
            tx, ty = x + s(12), y + s(6) + line / 2
            drawn.append(cv.create_text(tx, ty, anchor="w", text=title, fill=TEXT, font=self.font_medium))
            if not rows:
                ty += line
                drawn.append(cv.create_text(tx, ty, anchor="w", text="Kullanım yok", fill=MUTED, font=self.font_small))
            for tool, value in rows:
                ty += line
                drawn.append(cv.create_rectangle(tx, ty - s(4), tx + s(8), ty + s(4), fill=SERIES[tool], outline=""))
                drawn.append(cv.create_text(tx + s(14), ty, anchor="w", text=stats.TOOL_NAMES[tool], fill=MUTED,
                                            font=self.font_small))
                drawn.append(cv.create_text(x + box_w - s(12), ty, anchor="e", text=value, fill=TEXT,
                                            font=self.font_medium))
            if cost:
                ty += line
                drawn.append(cv.create_text(tx, ty, anchor="w", text="≈ " + stats.fmt_money(cost), fill=MUTED,
                                            font=self.font_small))

        cv.bind("<Motion>", move)
        cv.bind("<Leave>", clear)

    def model_card(self, data):
        s = self.s
        rows = data.by_model[:8]
        rest = data.by_model[8:]
        row_h = s(40)
        count = len(rows) + (1 if rest else 0)
        cv = self.card(s(48) + (row_h * count if rows else s(28)) + s(6))
        width = s(WIDTH - 24)
        x0, x1 = s(16), width - s(16)
        cv.create_text(x0, s(24), anchor="w", text="Modele göre", fill=TEXT, font=self.font_title)
        if not rows:
            cv.create_text(x0, s(56), anchor="w", text="Bu aralıkta kullanım yok.", fill=MUTED, font=self.font_small)
            return
        top_tokens = rows[0][2] or 1
        y = s(46)
        for model, tool, tokens, cost in rows:
            cv.create_text(x0, y + s(9), anchor="w", text=model, fill=TEXT_2, font=self.font_small)
            money = cv.create_text(x1, y + s(9), anchor="e", fill=MUTED, font=self.font_small,
                                   text=stats.fmt_money(cost) if cost is not None else "fiyat yok")
            cv.create_text(cv.bbox(money)[0] - s(8), y + s(9), anchor="e", fill=TEXT, font=self.font_medium,
                           text=stats.fmt_tokens(tokens))
            self.progress(cv, x0, y + s(21), x1 - x0, s(4), tokens / top_tokens, SERIES[tool])
            y += row_h
        if rest:
            tokens = sum(r[2] for r in rest)
            cost = sum(r[3] or 0 for r in rest)
            cv.create_text(x0, y + s(9), anchor="w", text=f"Diğer {len(rest)} model", fill=MUTED, font=self.font_small)
            cv.create_text(x1, y + s(9), anchor="e", fill=MUTED, font=self.font_small,
                           text=f"{stats.fmt_tokens(tokens)}  ·  {stats.fmt_money(cost)}")


def setup_logging():
    paths.DATA.mkdir(exist_ok=True)
    handler = RotatingFileHandler(paths.LOG, maxBytes=128 * 1024, backupCount=1, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)


def run(show=False, pinned=False, demo=False, tab="limits"):
    """`demo` uses made-up data, writes nothing and runs beside the real app."""
    user32.SetProcessDpiAwarenessContext(C.c_void_p(-4))
    if not demo:
        setup_logging()
    mutex = kernel32.CreateMutexW(None, False, "Local\\yAIUsageDemo" if demo else "Local\\yAIUsageSingleInstance")
    if C.get_last_error() in (183, 5):
        existing = tray.user32.FindWindowW(tray.DEMO_CLASS if demo else tray.MAIN_CLASS, None)
        if existing:
            tray.user32.PostMessageW(existing, tray.WM_APP_SHOW, 0, 0)
        return 0
    events = queue.SimpleQueue()
    root = tk.Tk()
    icon = tray.Tray(events, demo=demo)
    panel = Panel(root, events, icon, pinned=pinned, demo=demo, tab=tab)
    log.info("started%s", " (demo)" if demo else "")
    if show:
        root.after(600, panel.show)
    root.report_callback_exception = lambda *exc: log.error("ui error", exc_info=exc)
    try:
        root.mainloop()
    finally:
        icon.stop()
    del mutex
    return 0
