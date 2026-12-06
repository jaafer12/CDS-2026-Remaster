"""Mouse helper for Conflict: Desert Storm (parts 1 and 2).

Neither game has a "next weapon" action and both ignore the mouse wheel; items can only
be changed through the inventory: hold Shift, W/S to move the highlight, release Shift
to equip the highlighted item (tested in part 1).
While the game window is in front, this helper turns:
  wheel up   -> item above in the inventory list (W)
  wheel down -> item below (S)
Several quick notches move several items within one inventory opening.
It exits on its own when the game closes.
"""
import ctypes
import ctypes.wintypes as wt
import sys
import threading
import time

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

WH_MOUSE_LL = 14
WM_MOUSEWHEEL = 0x020A
INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP, KEYEVENTF_SCANCODE = 0x2, 0x8

SC_LSHIFT, SC_W, SC_S = 0x2A, 0x11, 0x1F

# Seconds. The inventory needs ~0.3 s to open before W/S register (0.09 s was too short).
OPEN_WAIT = 0.30
STEP_HOLD = 0.08
STEP_GAP = 0.10
IDLE_CLOSE = 0.25  # release Shift (equip) this long after the last notch


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("pt", wt.POINT), ("mouseData", wt.DWORD), ("flags", wt.DWORD),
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


class Switcher:
    """Collects wheel notches and plays them through one inventory opening."""

    def __init__(self):
        self.cond = threading.Condition()
        self.pending = 0  # >0 move up (W), <0 move down (S)
        threading.Thread(target=self._run, daemon=True).start()

    def notch(self, delta):
        # One wheel notch is 120; some mice/remote tools send several notches in one event.
        steps = max(1, round(abs(delta) / 120))
        with self.cond:
            self.pending += steps if delta > 0 else -steps
            self.cond.notify()

    def _take(self, timeout):
        with self.cond:
            if self.pending == 0:
                self.cond.wait(timeout)
            step, self.pending = self.pending, 0
            return step

    def _run(self):
        while True:
            steps = self._take(None)
            if steps == 0:
                continue
            send_key(SC_LSHIFT)
            time.sleep(OPEN_WAIT)
            try:
                while steps:
                    for _ in range(abs(steps)):
                        sc = SC_W if steps > 0 else SC_S
                        send_key(sc)
                        time.sleep(STEP_HOLD)
                        send_key(sc, up=True)
                        time.sleep(STEP_GAP)
                    steps = self._take(IDLE_CLOSE)
            finally:
                send_key(SC_LSHIFT, up=True)  # releasing Shift equips the highlighted item


def main(pid):
    switcher = Switcher()

    @HOOKPROC
    def hook(n, wparam, lparam):
        if n == 0 and wparam == WM_MOUSEWHEEL and game_in_front(pid):
            # Injected wheel events are accepted too (remote desktop tools); the helper never sends wheel.
            info = ctypes.cast(lparam, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
            switcher.notch(ctypes.c_short(info.mouseData >> 16).value)
            return 1  # swallow the notch
        return user32.CallNextHookEx(None, n, wparam, lparam)

    h = user32.SetWindowsHookExW(WH_MOUSE_LL, hook, None, 0)
    if not h:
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
    user32.UnhookWindowsHookEx(h)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        main(int(sys.argv[1]))
