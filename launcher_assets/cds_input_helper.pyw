"""Smart weapon wheel for Conflict: Desert Storm (parts 1 and 2).

Neither game has a "next weapon" action and both ignore the mouse wheel; items can only
be changed through the inventory: hold Shift, W/S to move the highlight, release Shift
to equip the highlighted item.

The old helper equipped on every notch, which felt frantic: one accidental touch changed
the weapon, and smooth-scrolling mice/touchpads (many small wheel deltas per notch) raced
through the list. This helper makes the wheel a deliberate "browse, then choose" control:

  wheel            opens the game's inventory and moves the highlight (browse);
                   the inventory stays open while you keep scrolling
  left click       equip the highlighted item now (the click never reaches the game,
                   so it doesn't fire or "use" the item)
  right click      cancel: the highlight goes back and you keep your weapon
  stop scrolling   equips by itself after BROWSE_TIMEOUT seconds
  side button / `  quick swap: back to the previous weapon (press again to swap back)

Wheel deltas are accumulated into whole notches (120), and a fast spin is limited to one
step per MIN_STEP_GAP, so a free-spinning wheel can't run away.
Only active while the game window is in front. Exits on its own when the game closes.
"""
import ctypes
import ctypes.wintypes as wt
import queue
import sys
import threading
import time

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

WH_KEYBOARD_LL, WH_MOUSE_LL = 13, 14
WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP = 0x100, 0x101, 0x104, 0x105
WM_LBUTTONDOWN, WM_LBUTTONUP, WM_RBUTTONDOWN, WM_RBUTTONUP = 0x201, 0x202, 0x204, 0x205
WM_MOUSEWHEEL, WM_XBUTTONDOWN, WM_XBUTTONUP = 0x20A, 0x20B, 0x20C
LLMHF_INJECTED, LLKHF_INJECTED = 0x1, 0x10
VK_OEM_3 = 0xC0  # ` key
INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP, KEYEVENTF_SCANCODE = 0x2, 0x8
SC_LSHIFT, SC_W, SC_S = 0x2A, 0x11, 0x1F
NOTCH = 120

# Seconds. The inventory needs ~0.3 s to open before W/S register (0.09 s was too short).
OPEN_WAIT = 0.30
STEP_HOLD = 0.08
STEP_GAP = 0.10
BROWSE_TIMEOUT = 1.2   # equip this long after the last notch if not confirmed by a click
MIN_STEP_GAP = 0.09    # fastest accepted notch rate (free-spin guard)
MAX_QUEUED = 3         # steps waiting to be played; extra notches are dropped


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
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wt.HINSTANCE, wt.DWORD]
user32.SetWindowsHookExW.restype = wt.HHOOK
user32.CallNextHookEx.argtypes = [wt.HHOOK, ctypes.c_int, wt.WPARAM, wt.LPARAM]
user32.CallNextHookEx.restype = ctypes.c_ssize_t
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]


def send_key(sc, up=False):
    i = INPUT(type=INPUT_KEYBOARD)
    i.u.ki = KEYBDINPUT(0, sc, KEYEVENTF_SCANCODE | (KEYEVENTF_KEYUP if up else 0), 0, 0)
    user32.SendInput(1, ctypes.byref(i), ctypes.sizeof(INPUT))


def game_in_front(pid):
    p = wt.DWORD()
    user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), ctypes.byref(p))
    return p.value == pid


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


def main(pid):
    wheel = SmartWheel()
    threading.Thread(target=wheel.run, daemon=True).start()
    eaten_up = set()  # button-up messages to swallow because we took their button-down

    @HOOKPROC
    def mouse_hook(n, wparam, lparam):
        if n == 0 and game_in_front(pid):
            info = ctypes.cast(lparam, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
            if wparam == WM_MOUSEWHEEL:
                # Injected wheel events are accepted too (remote desktop tools); we never send wheel.
                if wheel.wheel(ctypes.c_short(info.mouseData >> 16).value):
                    return 1
            elif wparam in (WM_LBUTTONDOWN, WM_RBUTTONDOWN) and wheel.browsing.is_set():
                (wheel.confirm if wparam == WM_LBUTTONDOWN else wheel.cancel)()
                eaten_up.add(wparam + 1)
                return 1
            elif wparam in (WM_LBUTTONUP, WM_RBUTTONUP) and wparam in eaten_up:
                eaten_up.discard(wparam)
                return 1
            elif wparam == WM_XBUTTONDOWN:
                wheel.swap()
                eaten_up.add(WM_XBUTTONUP)
                return 1
            elif wparam == WM_XBUTTONUP and WM_XBUTTONUP in eaten_up:
                eaten_up.discard(WM_XBUTTONUP)
                return 1
        return user32.CallNextHookEx(None, n, wparam, lparam)

    @HOOKPROC
    def key_hook(n, wparam, lparam):
        if n == 0 and game_in_front(pid):
            info = ctypes.cast(lparam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
            if info.vkCode == VK_OEM_3 and not info.flags & LLKHF_INJECTED:
                if wparam in (WM_KEYDOWN, WM_SYSKEYDOWN):
                    wheel.swap()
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
    if wheel.browsing.is_set():
        send_key(SC_LSHIFT, up=True)
    user32.UnhookWindowsHookEx(hm)
    if hk:
        user32.UnhookWindowsHookEx(hk)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        main(int(sys.argv[1]))
