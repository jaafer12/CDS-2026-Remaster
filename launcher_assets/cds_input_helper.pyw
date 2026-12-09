"""Input and comfort helper for Conflict: Desert Storm (parts 1 and 2).

Started by the launcher next to the game (argument: the game's process id); exits on its
own when the game closes. Keys and buttons are only taken while the game window is in front.

Smart weapon wheel
  Neither game has a "next weapon" action and both ignore the mouse wheel; items can only
  be changed through the inventory: hold Shift, W/S to move the highlight, release Shift
  to equip the highlighted item. The wheel is a deliberate "browse, then choose" control:

  wheel            opens the game's inventory and moves the highlight (browse)
  left click       equip the highlighted item now (the click never reaches the game)
  right click      cancel: the highlight goes back and you keep your weapon
  stop scrolling   equips by itself after BROWSE_TIMEOUT seconds
  ` / side tap     quick swap: back to the previous weapon (press again to swap back)

  Wheel deltas are accumulated into whole notches (120), and a fast spin is limited to one
  step per MIN_STEP_GAP, so a free-spinning wheel can't run away.

Squad orders
  hold the side button (or press the second side button): a list of team orders appears;
  scroll to pick, release (or left click) to give it, right click to cancel.

Quick save / load (part 1)
  F5 saves through the pause menu (Save Game, confirm the offered name), F9 opens Load Game
  and loads the newest save. Saves are unlimited (the launcher patches the exe).

Every save is also kept
  each time the game writes a save, a copy goes to launcher_assets\\save_backups\\<game> as a
  dated zip, the same format as the launcher's backups (restore them from its Saves page).
  The newest KEEP_AUTO copies are kept.

Loading notice
  while the game is busy loading (its window doesn't answer), a small "loading" banner
  shows on top, so a long load isn't mistaken for a crash.

Leaving the game for a moment
  Win+D and Alt+Esc minimize the game (the game may swallow them itself); click it on the
  taskbar to come back.
"""
import ctypes
import ctypes.wintypes as wt
import datetime
import glob
import os
import queue
import sys
import threading
import time
import zipfile

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

WH_KEYBOARD_LL, WH_MOUSE_LL = 13, 14
WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP = 0x100, 0x101, 0x104, 0x105
WM_LBUTTONDOWN, WM_LBUTTONUP, WM_RBUTTONDOWN, WM_RBUTTONUP = 0x201, 0x202, 0x204, 0x205
WM_MOUSEWHEEL, WM_XBUTTONDOWN, WM_XBUTTONUP = 0x20A, 0x20B, 0x20C
LLMHF_INJECTED, LLKHF_INJECTED, LLKHF_ALTDOWN = 0x1, 0x10, 0x20
VK_OEM_3, VK_ESCAPE, VK_LWIN, VK_RWIN, VK_F5, VK_F9, VK_D = 0xC0, 0x1B, 0x5B, 0x5C, 0x74, 0x78, 0x44
INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP, KEYEVENTF_SCANCODE = 0x1, 0x2, 0x8
# Scan codes (what DirectInput reads). 0xE0 marks an extended key (arrows).
SC_ESC, SC_RETURN, SC_LALT, SC_LSHIFT, SC_W, SC_S = 0x01, 0x1C, 0x38, 0x2A, 0x11, 0x1F
SC_A, SC_C, SC_F, SC_G, SC_H, SC_V, SC_B = 0x1E, 0x2E, 0x21, 0x22, 0x23, 0x2F, 0x30
SC_D = 0x20
SC_DOWN = 0xE050
NOTCH = 120
# Our own key presses carry this in dwExtraInfo, so the hook can tell them apart from the
# player's: remote desktop tools (RustDesk...) inject the player's keys too, so the
# "injected" flag alone can't be used.
OWN_INPUT = 0xCD52026

# Seconds. The inventory needs ~0.3 s to open before W/S register (0.09 s was too short).
OPEN_WAIT = 0.30
STEP_HOLD = 0.08
STEP_GAP = 0.10
BROWSE_TIMEOUT = 1.2   # equip this long after the last notch if not confirmed by a click
MIN_STEP_GAP = 0.09    # fastest accepted notch rate (free-spin guard)
MAX_QUEUED = 3         # steps waiting to be played; extra notches are dropped
HOLD_FOR_ORDERS = 0.35  # side button held this long opens the order list instead of swapping
MENU_WAIT = 0.7        # pause menu / sub screen opening
CONTINUE_SETTLE = 2.5  # main menu steady this long before "Continue" presses keys
CONTINUE_WAIT = 1.5    # front-end screens slide in more slowly than the pause menu
HANG_SHOW = 1.0        # unresponsive this long before the loading banner shows
KEEP_AUTO = 40         # automatic save copies kept per game
AUTO_TAG = "_حفظ_"     # marks the automatic copies (the launcher's own backups don't have it)

HERE = os.path.dirname(os.path.abspath(__file__))
BACKUPS_DIR = os.path.join(HERE, "save_backups")

# (label, keys): keys is a scan code, or (SC_LALT, code) for orders given through the
# ORDER key (Left Alt), as in the games' key files.
ORDERS = [
    ("الفريق كله: اتبعوني", SC_V),
    ("الفريق كله: اثبتوا مكانكم", SC_B),
    ("الجندي المحدد: اتبعني", (SC_LALT, SC_F)),
    ("الجندي المحدد: اثبت", (SC_LALT, SC_H)),
    ("الجندي المحدد: تقدّم إلى حيث أنظر", (SC_LALT, SC_A)),
    ("الفريق كله: انبطحوا", (SC_LALT, SC_C)),
    ("إطلاق النار: حر / بأمري", (SC_LALT, SC_G)),
]

# Part 1 ignores the separate "all follow" / "all hold" binds (V / B); its own order is
# ORDER + D, which toggles the whole squad between following and holding.
CDS1_SQUAD_ORDERS = [("الفريق كله: اتبعوني / اثبتوا (تبديل)", (SC_LALT, SC_D))]


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("pt", wt.POINT), ("mouseData", wt.DWORD), ("flags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wt.DWORD), ("scanCode", wt.DWORD), ("flags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _U(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("pad", ctypes.c_byte * 32)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wt.DWORD), ("u", _U)]


HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wt.WPARAM, wt.LPARAM)
WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wt.HINSTANCE, wt.DWORD]
user32.SetWindowsHookExW.restype = wt.HHOOK
user32.CallNextHookEx.argtypes = [wt.HHOOK, ctypes.c_int, wt.WPARAM, wt.LPARAM]
user32.CallNextHookEx.restype = ctypes.c_ssize_t
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.DefWindowProcW.restype = ctypes.c_ssize_t
user32.SendMessageTimeoutW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM, wt.UINT, wt.UINT,
                                       ctypes.POINTER(ctypes.c_size_t)]
user32.CreateWindowExW.restype = wt.HWND
user32.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.HWND, wt.HMENU,
                                   wt.HINSTANCE, wt.LPVOID]
gdi32.CreateFontW.restype = wt.HFONT
kernel32.GetModuleHandleW.restype = wt.HMODULE
kernel32.GetModuleHandleW.argtypes = [wt.LPCWSTR]
user32.BeginPaint.restype = wt.HDC
user32.BeginPaint.argtypes = [wt.HWND, ctypes.c_void_p]
user32.EndPaint.argtypes = [wt.HWND, ctypes.c_void_p]
user32.GetClientRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
user32.FillRect.argtypes = [wt.HDC, ctypes.POINTER(wt.RECT), wt.HBRUSH]
user32.DrawTextW.argtypes = [wt.HDC, wt.LPCWSTR, ctypes.c_int, ctypes.POINTER(wt.RECT), wt.UINT]
user32.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.UINT]
user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
user32.ShowWindowAsync.argtypes = [wt.HWND, ctypes.c_int]
user32.IsIconic.argtypes = [wt.HWND]
user32.IsWindowVisible.argtypes = [wt.HWND]
user32.InvalidateRect.argtypes = [wt.HWND, ctypes.c_void_p, wt.BOOL]
user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.SetLayeredWindowAttributes.argtypes = [wt.HWND, wt.COLORREF, wt.BYTE, wt.DWORD]
user32.SetTimer.argtypes = [wt.HWND, ctypes.c_size_t, wt.UINT, ctypes.c_void_p]
user32.GetForegroundWindow.restype = wt.HWND
user32.GetClipCursor.argtypes = [ctypes.POINTER(wt.RECT)]
user32.ClipCursor.argtypes = [ctypes.c_void_p]
user32.GetShellWindow.restype = wt.HWND
user32.SetForegroundWindow.argtypes = [wt.HWND]
user32.AttachThreadInput.argtypes = [wt.DWORD, wt.DWORD, wt.BOOL]
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.EnumWindows.argtypes = [WNDENUMPROC, wt.LPARAM]
gdi32.CreateSolidBrush.restype = wt.HBRUSH
gdi32.SelectObject.restype = wt.HGDIOBJ
gdi32.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
gdi32.DeleteObject.argtypes = [wt.HGDIOBJ]
gdi32.SetBkMode.argtypes = [wt.HDC, ctypes.c_int]
gdi32.SetTextColor.argtypes = [wt.HDC, wt.COLORREF]
gdi32.GetTextExtentPoint32W.argtypes = [wt.HDC, wt.LPCWSTR, ctypes.c_int, ctypes.POINTER(wt.SIZE)]
user32.GetDC.restype = wt.HDC
user32.GetDC.argtypes = [wt.HWND]
user32.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
kernel32.OpenProcess.restype = wt.HANDLE
kernel32.CloseHandle.argtypes = [wt.HANDLE]
kernel32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
kernel32.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]


def send_key(sc, up=False):
    flags = KEYEVENTF_SCANCODE | (KEYEVENTF_KEYUP if up else 0)
    if sc > 0xFF:
        flags |= KEYEVENTF_EXTENDEDKEY
    i = INPUT(type=INPUT_KEYBOARD)
    i.u.ki = KEYBDINPUT(0, sc & 0xFF, flags, 0, OWN_INPUT)
    user32.SendInput(1, ctypes.byref(i), ctypes.sizeof(INPUT))


def send_vk(vk):
    """Tap a virtual key (no scan code), e.g. an unassigned one that nothing reacts to."""
    for flags in (0, KEYEVENTF_KEYUP):
        i = INPUT(type=INPUT_KEYBOARD)
        i.u.ki = KEYBDINPUT(vk, 0, flags, 0, OWN_INPUT)
        user32.SendInput(1, ctypes.byref(i), ctypes.sizeof(INPUT))


def tap(sc, hold=0.08, gap=0.08):
    send_key(sc)
    time.sleep(hold)
    send_key(sc, True)
    time.sleep(gap)


def game_in_front(pid):
    p = wt.DWORD()
    user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), ctypes.byref(p))
    return p.value == pid


def game_window(pid):
    """The game's largest visible top-level window."""
    best = [None, 0]

    @WNDENUMPROC
    def cb(hwnd, _):
        p = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
        if p.value == pid and user32.IsWindowVisible(hwnd):
            r = wt.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(r))
            area = (r.right - r.left) * (r.bottom - r.top)
            if area > best[1]:
                best[:] = [hwnd, area]
        return True

    user32.EnumWindows(cb, 0)
    return best[0]


def process_name(pid):
    h = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ""
    buf = ctypes.create_unicode_buffer(520)
    n = wt.DWORD(520)
    ok = kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n))
    kernel32.CloseHandle(h)
    return os.path.basename(buf.value).lower() if ok else ""


def documents_dir():
    buf = ctypes.create_unicode_buffer(260)
    if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0 and buf.value:
        return buf.value
    return os.path.join(os.path.expanduser("~"), "Documents")


# ---------------------------------------------------------------- on-screen banner
class Overlay:
    """A small always-on-top banner that never takes focus or clicks (the game pauses when
    it loses focus). Lines are drawn right-aligned (Arabic); one may be highlighted.
    show()/hide() are safe from any thread."""
    WM_APP_UPDATE = 0x8001

    def __init__(self):
        self.lines, self.hi, self.until = [], -1, 0.0
        self.lock = threading.Lock()
        self.hwnd = None
        self.ready = threading.Event()
        threading.Thread(target=self._run, daemon=True).start()
        self.ready.wait(3)

    def show(self, lines, hi=-1, seconds=0.0):
        with self.lock:
            self.lines, self.hi = list(lines), hi
            self.until = time.monotonic() + seconds if seconds else 0.0
        if self.hwnd:
            user32.PostMessageW(self.hwnd, self.WM_APP_UPDATE, 0, 0)

    def hide(self):
        self.show([])

    def _layout(self):
        with self.lock:
            lines = list(self.lines)
        if not lines:
            user32.ShowWindow(self.hwnd, 0)
            return
        sw, sh = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
        lh = max(28, sh // 26)
        h = lh * len(lines) + lh // 2
        # measure the longest line in the font _paint will use
        pad = 0 if h < 40 else h // 12
        fh = int((h - pad) // len(lines) * 0.62)
        hdc = user32.GetDC(None)
        font = gdi32.CreateFontW(-fh, 0, 0, 0, 600, 0, 0, 0, 0, 0, 0, 5, 0, "Tahoma")
        old = gdi32.SelectObject(hdc, font)
        size = wt.SIZE()
        widest = 0
        for t in lines:
            gdi32.GetTextExtentPoint32W(hdc, t, len(t), ctypes.byref(size))
            widest = max(widest, size.cx)
        gdi32.SelectObject(hdc, old)
        gdi32.DeleteObject(font)
        user32.ReleaseDC(None, hdc)
        w = min(sw - 40, widest + lh * 2)
        x, y = (sw - w) // 2, sh // 9
        # HWND_TOPMOST, SWP_NOACTIVATE | SWP_SHOWWINDOW
        user32.SetWindowPos(self.hwnd, wt.HWND(-1), x, y, w, h, 0x0010 | 0x0040)
        user32.InvalidateRect(self.hwnd, None, True)

    def _paint(self, hwnd):
        ps = (ctypes.c_byte * 72)()
        hdc = user32.BeginPaint(hwnd, ps)
        r = wt.RECT()
        user32.GetClientRect(hwnd, ctypes.byref(r))
        with self.lock:
            lines, hi = list(self.lines), self.hi
        bg = gdi32.CreateSolidBrush(0x1E1E1E)
        user32.FillRect(hdc, ctypes.byref(r), bg)
        gdi32.DeleteObject(bg)
        if lines:
            lh = (r.bottom - lh_pad(r)) // len(lines)
            font = gdi32.CreateFontW(-int(lh * 0.62), 0, 0, 0, 600, 0, 0, 0, 0, 0, 0, 5, 0, "Tahoma")
            old = gdi32.SelectObject(hdc, font)
            gdi32.SetBkMode(hdc, 1)  # transparent
            top = lh_pad(r) // 2
            for i, t in enumerate(lines):
                lr = wt.RECT(r.left + 12, top + i * lh, r.right - 16, top + (i + 1) * lh)
                if i == hi:
                    hb = gdi32.CreateSolidBrush(0x2E7D32)  # green, like the game's menus
                    user32.FillRect(hdc, ctypes.byref(wt.RECT(r.left + 4, lr.top, r.right - 4, lr.bottom)), hb)
                    gdi32.DeleteObject(hb)
                gdi32.SetTextColor(hdc, 0xFFFFFF if i == hi or hi < 0 else 0xB0B0B0)
                # DT_RIGHT | DT_VCENTER | DT_SINGLELINE | DT_RTLREADING | DT_NOPREFIX
                user32.DrawTextW(hdc, t, -1, ctypes.byref(lr), 0x2 | 0x4 | 0x20 | 0x20000 | 0x800)
            gdi32.SelectObject(hdc, old)
            gdi32.DeleteObject(font)
        user32.EndPaint(hwnd, ps)

    def _run(self):
        hinst = kernel32.GetModuleHandleW(None)

        @WNDPROC
        def proc(hwnd, msg, wp, lp):
            if msg == self.WM_APP_UPDATE:
                self._layout()
                return 0
            if msg == 0x000F:  # WM_PAINT
                self._paint(hwnd)
                return 0
            if msg == 0x0084:  # WM_NCHITTEST -> HTTRANSPARENT: clicks go through
                return -1
            return user32.DefWindowProcW(hwnd, msg, wp, lp)

        self._proc = proc  # keep the callback alive

        class WNDCLASSW(ctypes.Structure):
            _fields_ = [("style", wt.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                        ("cbWndExtra", ctypes.c_int), ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON),
                        ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH),
                        ("lpszMenuName", wt.LPCWSTR), ("lpszClassName", wt.LPCWSTR)]

        wc = WNDCLASSW(0, proc, 0, 0, hinst, None, None, None, None, "CDS2026Banner")
        user32.RegisterClassW(ctypes.byref(wc))
        # WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE
        ex = 0x8 | 0x80 | 0x80000 | 0x20 | 0x08000000
        self.hwnd = user32.CreateWindowExW(ex, "CDS2026Banner", "CDS 2026", 0x80000000,  # WS_POPUP
                                           0, 0, 10, 10, None, None, hinst, None)
        user32.SetLayeredWindowAttributes(self.hwnd, 0, 225, 0x2)  # LWA_ALPHA
        user32.SetTimer(self.hwnd, 1, 250, None)
        self.ready.set()
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == 0x0113:  # WM_TIMER: timed banners disappear by themselves
                with self.lock:
                    expired = self.until and time.monotonic() > self.until
                if expired:
                    self.hide()
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))


def lh_pad(r):
    return 0 if r.bottom < 40 else (r.bottom // 12)


# ---------------------------------------------------------------- weapon wheel
class SmartWheel:
    """Turns wheel/click/swap events into inventory key presses, on its own thread.

    `send(scancode, up)` and `sleep(seconds)` are injectable so the logic can be tested
    without a game.
    """

    def __init__(self, send=send_key, sleep=time.sleep, clock=time.monotonic):
        self.send, self.sleep, self.clock = send, sleep, clock
        self.events = queue.Queue()
        self.browsing = threading.Event()  # read by the hooks: clicks are ours while set
        self.acc = 0              # wheel delta not yet a whole notch
        self.last_step = -1.0
        self.queued = 0
        self.last_offset = 0      # net move of the last equip, for quick swap
        self.lock = threading.Lock()

    # ---- called from the hooks (must return fast) ----
    def wheel(self, delta):
        """Return True if the wheel event was used."""
        with self.lock:
            if self.acc and (delta > 0) != (self.acc > 0):
                self.acc = 0      # direction changed: start a new notch
            self.acc += delta
            steps = int(self.acc / NOTCH)
            if not steps:
                return True
            self.acc -= steps * NOTCH
            now = self.clock()
            if now - self.last_step < MIN_STEP_GAP or self.queued >= MAX_QUEUED:
                return True       # free-spin / runaway guard
            self.last_step = now
            self.queued += 1
        self.browsing.set()
        self.events.put(("step", 1 if steps > 0 else -1))
        return True

    def confirm(self):
        self.events.put(("confirm", 0))

    def cancel(self):
        self.events.put(("cancel", 0))

    def swap(self):
        if not self.browsing.is_set():
            self.events.put(("swap", 0))

    # ---- worker ----
    def _tap(self, steps):
        for _ in range(abs(steps)):
            sc = SC_W if steps > 0 else SC_S
            self.send(sc, False)
            self.sleep(STEP_HOLD)
            self.send(sc, True)
            self.sleep(STEP_GAP)

    def _open(self):
        self.send(SC_LSHIFT, False)
        self.sleep(OPEN_WAIT)

    def _close(self):
        self.send(SC_LSHIFT, True)   # releasing Shift equips the highlighted item

    def run(self, stop=None):
        net = 0
        open_ = False
        while stop is None or not stop.is_set():
            try:
                kind, n = self.events.get(timeout=BROWSE_TIMEOUT if open_ else 0.5)
            except queue.Empty:
                if open_:
                    kind, n = "confirm", 0
                else:
                    continue
            if kind == "step":
                with self.lock:
                    self.queued = max(0, self.queued - 1)
                if not open_:
                    self._open()
                    open_, net = True, 0
                self._tap(n)
                net += n
            elif kind in ("confirm", "cancel") and open_:
                if kind == "cancel" and net:
                    self._tap(-net)
                self._close()
                if kind == "confirm" and net:
                    self.last_offset = net
                open_, net = False, 0
                self.browsing.clear()
            elif kind == "swap" and not open_ and self.last_offset:
                self._open()
                self._tap(-self.last_offset)
                self._close()
                self.last_offset = -self.last_offset


# ---------------------------------------------------------------- squad orders
class OrderMenu:
    """The order list: opened by the side button, scrolled with the wheel."""

    def __init__(self, overlay, jobs):
        self.overlay, self.jobs = overlay, jobs
        self.open = False
        self.sel = 0
        self.acc = 0

    def _draw(self):
        lines = ["أوامر الفريق — العجلة للاختيار، اترك الزر للتنفيذ"] + [t for t, _ in ORDERS]
        self.overlay.show(lines, self.sel + 1)

    def show(self):
        self.open, self.acc = True, 0
        self._draw()

    def wheel(self, delta):
        self.acc += delta
        steps = int(self.acc / NOTCH)
        if steps:
            self.acc -= steps * NOTCH
            self.sel = (self.sel - (1 if steps > 0 else -1)) % len(ORDERS)
            self._draw()

    def choose(self):
        if self.open:
            self.open = False
            label, keys = ORDERS[self.sel]
            self.overlay.show(["✓ " + label], seconds=1.2)
            self.jobs.put(("order", keys))

    def cancel(self):
        if self.open:
            self.open = False
            self.overlay.hide()


def give_order(keys):
    if isinstance(keys, tuple):
        mod, sc = keys
        send_key(mod)
        time.sleep(0.25)        # the order menu opens while Alt is held
        tap(sc, 0.1, 0.15)
        send_key(mod, True)
    else:
        tap(keys, 0.1)


# ---------------------------------------------------------------- quick save / load
def quick_save(overlay):
    tap(SC_ESC)                 # pause menu; "Save Game" is the first item
    time.sleep(MENU_WAIT)
    tap(SC_RETURN)              # save screen with a name already filled in
    time.sleep(MENU_WAIT)
    tap(SC_RETURN)              # confirm the name
    time.sleep(1.5)             # writing the save
    tap(SC_ESC)                 # back to the mission


def quick_load(overlay):
    overlay.show(["جارٍ تحميل آخر حفظ..."], seconds=3)
    tap(SC_ESC)                 # pause menu; "Load Game" is the second item
    time.sleep(MENU_WAIT)
    tap(SC_DOWN)
    tap(SC_RETURN)              # the list of saves, newest first
    time.sleep(MENU_WAIT)
    tap(SC_RETURN)              # load it


# ---------------------------------------------------------------- continue
def has_module(pid, name):
    """Is a DLL loaded in the (32-bit) game? Its menus live in FrontEnd.dll."""
    psapi = ctypes.WinDLL("psapi")
    h = kernel32.OpenProcess(0x0410, False, pid)  # QUERY_INFORMATION | VM_READ
    if not h:
        return False
    try:
        arr = (ctypes.c_void_p * 1024)()
        need = wt.DWORD()
        if not psapi.EnumProcessModulesEx(h, arr, ctypes.sizeof(arr), ctypes.byref(need), 3):
            return False
        buf = ctypes.create_unicode_buffer(260)
        for i in range(min(need.value // ctypes.sizeof(ctypes.c_void_p), 1024)):
            psapi.GetModuleBaseNameW(h, ctypes.c_void_p(arr[i]), buf, 260)
            if buf.value.lower() == name:
                return True
        return False
    finally:
        kernel32.CloseHandle(h)


def responsive(pid):
    hwnd = game_window(pid)
    if not hwnd:
        return False
    res = ctypes.c_size_t()
    return bool(user32.SendMessageTimeoutW(hwnd, 0, 0, 0, 0x0002, 300, ctypes.byref(res)))


def auto_continue(pid, overlay, busy):
    """Launcher's "Continue" button (part 1): from the main menu open Single Player > Load Game
    and load the newest save (the list puts it first)."""
    t_end = time.monotonic() + 90
    calm_since = None
    # The main menu is up once FrontEnd.dll is loaded, the game is in front and it keeps
    # answering for a moment (splash screens and the first menu build block it briefly).
    while time.monotonic() < t_end:
        if has_module(pid, "frontend.dll") and game_in_front(pid) and responsive(pid):
            calm_since = calm_since or time.monotonic()
            if time.monotonic() - calm_since >= CONTINUE_SETTLE:
                break
        else:
            calm_since = None
        time.sleep(0.25)
    else:
        return
    busy.set()
    try:
        overlay.show(["جارٍ متابعة آخر حفظ..."], seconds=4)
        tap(SC_RETURN)              # Single Player
        time.sleep(CONTINUE_WAIT)
        tap(SC_DOWN)                # Training > Campaign > Load Game
        tap(SC_DOWN)
        tap(SC_RETURN)
        time.sleep(CONTINUE_WAIT)
        tap(SC_RETURN)              # newest save
    finally:
        busy.clear()


# ---------------------------------------------------------------- save copies
def watch_saves(game, overlay, stop):
    save_dir = os.path.join(documents_dir(), "SCi", "DesertStorm" if game == "cds1" else "CDSII")
    out_dir = os.path.join(BACKUPS_DIR, game)

    def snapshot():
        return {f: os.path.getmtime(f) for f in glob.glob(os.path.join(save_dir, "**", "*.sav"), recursive=True)}

    seen = snapshot()
    while not stop.wait(2.0):
        try:
            now = snapshot()
        except OSError:
            continue
        for f, mt in now.items():
            if seen.get(f) == mt:
                continue
            time.sleep(1.0)     # let the game finish writing
            try:
                os.makedirs(out_dir, exist_ok=True)
                name = os.path.splitext(os.path.basename(f))[0]
                ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
                safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in name)
                z = os.path.join(out_dir, f"{ts}{AUTO_TAG}{safe}.zip")
                with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
                    zf.write(f, os.path.relpath(f, save_dir))
                overlay.show([f"✓ تم الحفظ: {name}  (ونسخة احتياطية)"], seconds=2.5)
                autos = sorted(glob.glob(os.path.join(out_dir, f"*{AUTO_TAG}*.zip")))
                for old in autos[:-KEEP_AUTO]:
                    os.remove(old)
            except OSError:
                pass
            now[f] = os.path.getmtime(f) if os.path.exists(f) else mt
        seen = now


# ---------------------------------------------------------------- loading banner
def watch_hang(pid, overlay, stop, busy):
    hung_since = None
    shown = False
    res = ctypes.c_size_t()
    while not stop.wait(0.4):
        hwnd = game_window(pid)
        if not hwnd or user32.IsIconic(hwnd):
            continue
        # SMTO_ABORTIFHUNG | SMTO_BLOCK; WM_NULL
        ok = user32.SendMessageTimeoutW(hwnd, 0, 0, 0, 0x2 | 0x1, 300, ctypes.byref(res))
        if not ok:
            hung_since = hung_since or time.monotonic()
            if not shown and time.monotonic() - hung_since >= HANG_SHOW and not busy.is_set():
                overlay.show(["جارٍ التحميل... انتظر قليلاً ولا تغلق اللعبة"])
                shown = True
        else:
            hung_since = None
            if shown:
                overlay.hide()
                shown = False


def release_mouse():
    """The game confines the cursor to its window (ClipCursor) and doesn't let go when it is
    minimized or loses focus, which leaves the mouse stuck at the top of the screen."""
    r = wt.RECT()
    if user32.GetClipCursor(ctypes.byref(r)):
        vw, vh = user32.GetSystemMetrics(78), user32.GetSystemMetrics(79)  # virtual screen
        if r.right - r.left < vw or r.bottom - r.top < vh:
            user32.ClipCursor(None)


def watch_mouse(pid, stop):
    while not stop.wait(0.25):
        if not game_in_front(pid):
            release_mouse()


def _to_desktop(hwnd, desk):
    # Sharing the game's input state for a moment lets us move the foreground (the game
    # owns it now, so Windows' foreground lock would refuse otherwise).
    game_tid = user32.GetWindowThreadProcessId(hwnd, None)
    me = kernel32.GetCurrentThreadId()
    attached = user32.AttachThreadInput(me, game_tid, True)
    ok = user32.SetForegroundWindow(desk)
    if attached:
        user32.AttachThreadInput(me, game_tid, False)
    return ok


def minimize_game(pid):
    """Hand the foreground to the desktop, then minimize the game without activating anything.

    The game must really lose the foreground: while it has it (even minimized) DirectInput
    keeps the mouse to itself, and the pointer stays frozen. A plain minimize lets Windows
    activate the next window in line instead, and if that one runs as administrator (Task
    Manager...) it blocks input from normal programs, remote desktop tools included."""
    hwnd = game_window(pid)
    if not hwnd:
        return
    desk = user32.GetShellWindow()
    if desk:
        # Windows refuses while Alt / Win (of Alt+Esc / Win+D) is still down: wait for them.
        t_end = time.monotonic() + 1.5
        while time.monotonic() < t_end and any(user32.GetAsyncKeyState(k) & 0x8000 for k in (0x12, VK_LWIN, VK_RWIN)):
            time.sleep(0.02)
        ok = _to_desktop(hwnd, desk)
        if not ok:
            # A key press of our own counts as the latest input, which also unlocks it.
            send_key(SC_LALT)
            send_key(SC_LALT, True)
            time.sleep(0.05)
            ok = _to_desktop(hwnd, desk)
    user32.ShowWindowAsync(hwnd, 7)  # SW_SHOWMINNOACTIVE
    time.sleep(0.15)
    release_mouse()


# ---------------------------------------------------------------- main
def main(pid):
    try:
        user32.SetProcessDPIAware()
    except Exception:
        pass
    game = "cds1" if process_name(pid) == "desertstorm.exe" else "cds2"
    if game == "cds1":
        ORDERS[:2] = CDS1_SQUAD_ORDERS
    overlay = Overlay()
    wheel = SmartWheel()
    threading.Thread(target=wheel.run, daemon=True).start()
    jobs = queue.Queue()        # macros (quick save/load, orders) run off the hook thread
    busy = threading.Event()    # a macro is pressing keys
    orders = OrderMenu(overlay, jobs)
    stop = threading.Event()

    def worker():
        while True:
            kind, arg = jobs.get()
            busy.set()
            try:
                if kind == "save":
                    quick_save(overlay)
                elif kind == "load":
                    quick_load(overlay)
                elif kind == "order":
                    give_order(arg)
                elif kind == "minimize":
                    minimize_game(pid)
            finally:
                busy.clear()

    threading.Thread(target=worker, daemon=True).start()
    threading.Thread(target=watch_saves, args=(game, overlay, stop), daemon=True).start()
    threading.Thread(target=watch_hang, args=(pid, overlay, stop, busy), daemon=True).start()
    threading.Thread(target=watch_mouse, args=(pid, stop), daemon=True).start()
    if game == "cds1" and "--continue" in sys.argv:
        threading.Thread(target=auto_continue, args=(pid, overlay, busy), daemon=True).start()

    eaten_up = set()  # button-up messages to swallow because we took their button-down
    side = {"down": None, "timer": None}
    win_down = set()

    def side_held():
        if side["down"] is not None and not orders.open:
            orders.show()

    @HOOKPROC
    def mouse_hook(n, wparam, lparam):
        if n == 0 and game_in_front(pid):
            info = ctypes.cast(lparam, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
            if wparam == WM_MOUSEWHEEL:
                # Injected wheel events are accepted too (remote desktop tools); we never send wheel.
                delta = ctypes.c_short(info.mouseData >> 16).value
                if orders.open:
                    orders.wheel(delta)
                    return 1
                if wheel.wheel(delta):
                    return 1
            elif wparam in (WM_LBUTTONDOWN, WM_RBUTTONDOWN) and orders.open:
                (orders.choose if wparam == WM_LBUTTONDOWN else orders.cancel)()
                side["down"] = None
                eaten_up.add(wparam + 1)
                return 1
            elif wparam in (WM_LBUTTONDOWN, WM_RBUTTONDOWN) and wheel.browsing.is_set():
                (wheel.confirm if wparam == WM_LBUTTONDOWN else wheel.cancel)()
                eaten_up.add(wparam + 1)
                return 1
            elif wparam in (WM_LBUTTONUP, WM_RBUTTONUP) and wparam in eaten_up:
                eaten_up.discard(wparam)
                return 1
            elif wparam == WM_XBUTTONDOWN:
                which = info.mouseData >> 16      # 1 = back (usual side button), 2 = forward
                if which == 2:
                    orders.show()
                    side["down"] = time.monotonic()
                else:
                    side["down"] = time.monotonic()
                    t = threading.Timer(HOLD_FOR_ORDERS, side_held)
                    t.daemon = True
                    side["timer"] = t
                    t.start()
                eaten_up.add(WM_XBUTTONUP)
                return 1
            elif wparam == WM_XBUTTONUP and WM_XBUTTONUP in eaten_up:
                eaten_up.discard(WM_XBUTTONUP)
                if side["timer"]:
                    side["timer"].cancel()
                    side["timer"] = None
                if orders.open:
                    orders.choose()
                elif side["down"] is not None:
                    wheel.swap()                  # a quick tap: previous weapon
                side["down"] = None
                return 1
        return user32.CallNextHookEx(None, n, wparam, lparam)

    @HOOKPROC
    def key_hook(n, wparam, lparam):
        if n == 0:
            info = ctypes.cast(lparam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
            down = wparam in (WM_KEYDOWN, WM_SYSKEYDOWN)
            vk = info.vkCode
            if vk in (VK_LWIN, VK_RWIN):          # tracked here: the game may block the Win key
                (win_down.add if down else win_down.discard)(vk)
            if game_in_front(pid) and info.dwExtraInfo != OWN_INPUT:
                if vk == VK_ESCAPE and info.flags & LLKHF_ALTDOWN:
                    # Taken from Windows: its own Alt+Esc would activate the next window in line
                    # before we can hand the foreground to the desktop.
                    if down:
                        jobs.put(("minimize", 0))
                    return 1
                if vk == VK_D and win_down and not any(user32.GetAsyncKeyState(w) & 0x8000 for w in win_down):
                    win_down.clear()   # a Win key-up we never saw: plain D (strafe) belongs to the game
                if vk == VK_D and win_down:
                    # The game swallows Win+D itself, so we do it; D must not reach the game
                    # (strafe), and an unused key in between stops Win from opening Start.
                    if down:
                        send_vk(0xE8)
                        jobs.put(("minimize", 0))
                    return 1
                elif vk == VK_OEM_3:
                    if down:
                        wheel.swap()
                    return 1
                elif game == "cds1" and vk in (VK_F5, VK_F9):
                    if down and not busy.is_set() and jobs.empty():
                        jobs.put(("save" if vk == VK_F5 else "load", 0))
                    return 1
        return user32.CallNextHookEx(None, n, wparam, lparam)

    hm = user32.SetWindowsHookExW(WH_MOUSE_LL, mouse_hook, None, 0)
    hk = user32.SetWindowsHookExW(WH_KEYBOARD_LL, key_hook, None, 0)
    if not hm:
        return

    proc = kernel32.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
    main_tid = kernel32.GetCurrentThreadId()

    def watch():
        kernel32.WaitForSingleObject(proc, 0xFFFFFFFF)
        user32.PostThreadMessageW(main_tid, 0x0012, 0, 0)  # WM_QUIT

    threading.Thread(target=watch, daemon=True).start()
    msg = wt.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        pass
    stop.set()
    if wheel.browsing.is_set():
        send_key(SC_LSHIFT, up=True)
    user32.UnhookWindowsHookEx(hm)
    if hk:
        user32.UnhookWindowsHookEx(hk)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        main(int(sys.argv[1]))
