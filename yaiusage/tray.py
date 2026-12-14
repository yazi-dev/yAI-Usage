"""Win32 tray icon on its own thread. Clicks and menu choices arrive through a queue."""

import ctypes as C
import sys
import threading
import winreg
from ctypes import wintypes as W
from pathlib import Path

from . import gfx, paths

user32 = C.WinDLL("user32", use_last_error=True)
kernel32 = C.WinDLL("kernel32", use_last_error=True)
shell32 = C.WinDLL("shell32", use_last_error=True)
LRESULT = C.c_ssize_t
WPARAM = C.c_size_t
LPARAM = C.c_ssize_t
WNDPROC = C.WINFUNCTYPE(LRESULT, W.HWND, W.UINT, WPARAM, LPARAM)
WM_TRAY = 0x0400 + 21
WM_LBUTTONUP, WM_RBUTTONUP, WM_DESTROY, WM_CLOSE = 0x202, 0x205, 0x2, 0x10
WM_APP_SHOW = 0x8000 + 5
MSGFLT_ALLOW = 1
NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP = 1, 2, 4
MF_STRING, MF_GRAYED, MF_CHECKED, MF_SEPARATOR = 0, 1, 8, 0x800
TPM_RETURNCMD, TPM_NONOTIFY, TPM_RIGHTBUTTON = 0x100, 0x80, 0x2
CMD_OPEN, CMD_LOGIN, CMD_QUIT = 1, 2, 3
MAIN_CLASS = "yAIUsageTray"
DEMO_CLASS = "yAIUsageDemoTray"
_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_RUN_VALUE = "yAI Usage"


class WNDCLASSW(C.Structure):
    _fields_ = [("style", W.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", C.c_int), ("cbWndExtra", C.c_int),
                ("hInstance", W.HINSTANCE), ("hIcon", W.HANDLE), ("hCursor", W.HANDLE), ("hbrBackground", W.HANDLE),
                ("lpszMenuName", W.LPCWSTR), ("lpszClassName", W.LPCWSTR)]


class NOTIFYICONDATAW(C.Structure):
    _fields_ = [("cbSize", W.DWORD), ("hWnd", W.HWND), ("uID", W.UINT), ("uFlags", W.UINT),
                ("uCallbackMessage", W.UINT), ("hIcon", W.HICON), ("szTip", W.WCHAR * 128), ("dwState", W.DWORD),
                ("dwStateMask", W.DWORD), ("szInfo", W.WCHAR * 256), ("uVersion", W.UINT),
                ("szInfoTitle", W.WCHAR * 64), ("dwInfoFlags", W.DWORD), ("guidItem", C.c_byte * 16),
                ("hBalloonIcon", W.HICON)]


def _sig(dll, name, res, *args):
    fn = getattr(dll, name)
    fn.restype, fn.argtypes = res, args


_sig(user32, "RegisterClassW", W.ATOM, C.POINTER(WNDCLASSW))
_sig(user32, "CreateWindowExW", W.HWND, W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, C.c_int, C.c_int, C.c_int, C.c_int,
     W.HWND, W.HANDLE, W.HINSTANCE, C.c_void_p)
_sig(user32, "DefWindowProcW", LRESULT, W.HWND, W.UINT, WPARAM, LPARAM)
_sig(user32, "GetMessageW", C.c_int, C.POINTER(W.MSG), W.HWND, W.UINT, W.UINT)
_sig(user32, "TranslateMessage", W.BOOL, C.POINTER(W.MSG))
_sig(user32, "DispatchMessageW", LRESULT, C.POINTER(W.MSG))
_sig(user32, "PostMessageW", W.BOOL, W.HWND, W.UINT, WPARAM, LPARAM)
_sig(user32, "PostQuitMessage", None, C.c_int)
_sig(user32, "DestroyWindow", W.BOOL, W.HWND)
_sig(user32, "CreatePopupMenu", W.HMENU)
_sig(user32, "AppendMenuW", W.BOOL, W.HMENU, W.UINT, C.c_size_t, W.LPCWSTR)
_sig(user32, "TrackPopupMenu", W.BOOL, W.HMENU, W.UINT, C.c_int, C.c_int, C.c_int, W.HWND, C.c_void_p)
_sig(user32, "DestroyMenu", W.BOOL, W.HMENU)
_sig(user32, "GetCursorPos", W.BOOL, C.POINTER(W.POINT))
_sig(user32, "SetForegroundWindow", W.BOOL, W.HWND)
_sig(user32, "GetSystemMetrics", C.c_int, C.c_int)
_sig(user32, "CreateIconFromResourceEx", W.HICON, C.c_char_p, W.DWORD, W.BOOL, W.DWORD, C.c_int, C.c_int, W.UINT)
_sig(user32, "DestroyIcon", W.BOOL, W.HICON)
_sig(user32, "RegisterWindowMessageW", W.UINT, W.LPCWSTR)
_sig(user32, "FindWindowW", W.HWND, W.LPCWSTR, W.LPCWSTR)
_sig(user32, "ChangeWindowMessageFilterEx", W.BOOL, W.HWND, W.UINT, W.DWORD, C.c_void_p)
_sig(kernel32, "GetModuleHandleW", W.HMODULE, W.LPCWSTR)
_sig(shell32, "Shell_NotifyIconW", W.BOOL, W.DWORD, C.POINTER(NOTIFYICONDATAW))


def login_value():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as key:
            return winreg.QueryValueEx(key, _RUN_VALUE)[0]
    except OSError:
        return None


def login_enabled():
    return login_value() is not None


def login_command():
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    return f'"{pythonw}" "{paths.HOME / "yaiusage.pyw"}"'


def set_login(enabled, command):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as key:
        if enabled:
            winreg.SetValueEx(key, _RUN_VALUE, 0, winreg.REG_SZ, command)
        elif login_enabled():
            winreg.DeleteValue(key, _RUN_VALUE)


class Tray:
    def __init__(self, events, demo=False):
        self.events = events
        self.demo = demo
        self.class_name = DEMO_CLASS if demo else MAIN_CLASS
        self.hwnd = None
        self._ready = threading.Event()
        self._icons = {}
        threading.Thread(target=self._run, name="tray", daemon=True).start()
        self._ready.wait(5)

    def set(self, fraction, color, tip):
        """Ring state. Quantized to 5% so icons are cached, not redrawn."""
        step = round(fraction * 20)
        key = (step, color)
        if key not in self._icons:
            side = user32.GetSystemMetrics(49)
            png = gfx.gauge_png(side, step / 20, color)
            self._icons[key] = user32.CreateIconFromResourceEx(png, len(png), True, 0x30000, side, side, 0)
        self._data.hIcon = self._icons[key]
        self._data.szTip = tip[:127]
        shell32.Shell_NotifyIconW(NIM_MODIFY if self._added else NIM_ADD, C.byref(self._data))
        self._added = True

    def stop(self):
        if self.hwnd:
            user32.PostMessageW(self.hwnd, WM_CLOSE, 0, 0)

    def _run(self):
        self._proc = WNDPROC(self._message)
        cls = WNDCLASSW()
        cls.lpfnWndProc = self._proc
        cls.hInstance = kernel32.GetModuleHandleW(None)
        cls.lpszClassName = self.class_name
        user32.RegisterClassW(C.byref(cls))
        self._taskbar = user32.RegisterWindowMessageW("TaskbarCreated")
        self.hwnd = user32.CreateWindowExW(0, self.class_name, "yAI Usage", 0, 0, 0, 0, 0, None, None, cls.hInstance, None)
        user32.ChangeWindowMessageFilterEx(self.hwnd, WM_APP_SHOW, MSGFLT_ALLOW, None)
        self._data = NOTIFYICONDATAW()
        self._data.cbSize = C.sizeof(self._data)
        self._data.hWnd = self.hwnd
        self._data.uID = 1
        self._data.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        self._data.uCallbackMessage = WM_TRAY
        self._added = False
        self._ready.set()
        msg = W.MSG()
        while user32.GetMessageW(C.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(C.byref(msg))
            user32.DispatchMessageW(C.byref(msg))

    def _message(self, hwnd, message, wparam, lparam):
        try:
            if message == WM_TRAY:
                event = lparam & 0xFFFF
                if event == WM_LBUTTONUP:
                    self.events.put(("toggle",))
                elif event == WM_RBUTTONUP:
                    self._menu()
                return 0
            if message == WM_APP_SHOW:
                self.events.put(("show",))
                return 0
            if message == self._taskbar:
                self._added = False
                shell32.Shell_NotifyIconW(NIM_ADD, C.byref(self._data))
                self._added = True
                return 0
            if message == WM_DESTROY:
                shell32.Shell_NotifyIconW(NIM_DELETE, C.byref(self._data))
                user32.PostQuitMessage(0)
                self.events.put(("quit",))   # without its tray icon the app could not be reached
                return 0
        except Exception:
            pass
        return user32.DefWindowProcW(hwnd, message, wparam, lparam)

    def _menu(self):
        menu = user32.CreatePopupMenu()
        user32.AppendMenuW(menu, MF_STRING, CMD_OPEN, "Paneli aç")
        if not self.demo:   # the demo never touches the registry
            user32.AppendMenuW(menu, MF_CHECKED if login_enabled() else MF_STRING, CMD_LOGIN,
                               "Oturum açılışında başlat")
        user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(menu, MF_STRING, CMD_QUIT, "Çıkış")
        point = W.POINT()
        user32.GetCursorPos(C.byref(point))
        user32.SetForegroundWindow(self.hwnd)
        chosen = user32.TrackPopupMenu(menu, TPM_RETURNCMD | TPM_NONOTIFY | TPM_RIGHTBUTTON, point.x, point.y, 0,
                                       self.hwnd, None)
        user32.PostMessageW(self.hwnd, 0, 0, 0)
        user32.DestroyMenu(menu)
        if chosen:
            self.events.put({CMD_OPEN: ("show",), CMD_LOGIN: ("login",), CMD_QUIT: ("quit",)}[chosen])
