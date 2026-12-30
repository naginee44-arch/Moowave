import ctypes
from ctypes import wintypes
import json
import math
import os
import re
import statistics
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox
import winsound

try:
    import cv2  # type: ignore[import-not-found]
    import numpy as np  # type: ignore[import-not-found]
    from PIL import ImageGrab  # type: ignore[import-not-found]
    HAS_CV2 = True
except Exception:
    cv2 = None
    np = None
    ImageGrab = None
    HAS_CV2 = False

# ---------------------------------------------------------------------------
# DPI Awareness (must be set before creating Tk or querying screen coords)
# ---------------------------------------------------------------------------
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)  # Per-Monitor DPI Aware
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
shell32 = ctypes.windll.shell32
kernel32 = ctypes.windll.kernel32

# Explicit 64-bit safe prototypes for Win32 clipboard APIs
kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalUnlock.restype = wintypes.BOOL
user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.OpenClipboard.restype = wintypes.BOOL
user32.EmptyClipboard.argtypes = []
user32.EmptyClipboard.restype = wintypes.BOOL
user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
user32.SetClipboardData.restype = wintypes.HANDLE
user32.CloseClipboard.argtypes = []
user32.CloseClipboard.restype = wintypes.BOOL

# Win32 Constants
VK_LBUTTON = 0x01
VK_RBUTTON = 0x02
VK_END = 0x23
VK_BACK = 0x08
VK_RETURN = 0x0D
VK_CONTROL = 0x11
VK_A = 0x41
VK_V = 0x56
GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_NOACTIVATE = 0x08000000
GA_ROOT = 2
SW_SHOW = 5
SW_MINIMIZE = 6
SW_RESTORE = 9
HWND_TOPMOST = -1
HWND_NOTOPMOST = -2
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_SHOWWINDOW = 0x0040
VK_MENU = 0x12

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
KEYEVENTF_SCANCODE = 0x0008
KEYEVENTF_KEYUP = 0x0002
SCAN_ESC = 0x01
SCAN_1 = 0x02
SCAN_2 = 0x03
SCAN_3 = 0x04
SCAN_E = 0x12
SCAN_T = 0x14
SCAN_H = 0x23  # Hardware scan code for 'H' key (works in FiveM / DirectInput)
SCAN_SPACE = 0x39  # Hardware scan code for Spacebar (fishing skill-check)
VK_SPACE = 0x20
VK_E = 0x45
CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002

TRANSPARENT_KEY = "#010101"
APP_NAME = "MooWave"
APP_VERSION = "2.5.47"
DEFAULT_OV_REL = (0.2351, 0.8502, 0.5385, 0.0733)
DEFAULT_HUNGER_REL = (0.1451, 0.9100)
DEFAULT_FISH_REL = (0.4550, 0.4250, 0.1600)  # (x/fw, y/fh, size/fh) centered on FiveM
# WAVEVY JOB shallow fishing: Level -> base wait seconds before minigame
FISH_LEVEL_BASE_SEC = {1: 12, 2: 10, 3: 8, 4: 7, 5: 6}
BREED_TO_BEEF = {
    "Charolais": "A1",
    "Angus": "A2",
    "Brahman": "A3",
}

if getattr(sys, "frozen", False):
    RESOURCE_DIR = sys._MEIPASS  # type: ignore[attr-defined]
    EXE_DIR = os.path.dirname(sys.executable)
else:
    RESOURCE_DIR = os.path.dirname(os.path.abspath(__file__))
    EXE_DIR = RESOURCE_DIR

APPDATA_DIR = os.path.join(os.environ.get("APPDATA", EXE_DIR), APP_NAME)
try:
    os.makedirs(APPDATA_DIR, exist_ok=True)
    CONFIG_PATH = os.path.join(APPDATA_DIR, "config.json")
except Exception:
    CONFIG_PATH = os.path.join(EXE_DIR, "config.json")
LEGACY_CONFIG_PATH = os.path.join(EXE_DIR, "config.json")
FISHING_LOG_PATH = os.path.join(os.path.dirname(CONFIG_PATH), "fishing_log.jsonl")
MISSED_WHEELS_DIR = os.path.join(os.path.dirname(CONFIG_PATH), "missed_wheels")

OCR_SCRIPT_PATH = os.path.join(RESOURCE_DIR, "ocr_timer.ps1")
TEMPLATES_DIR = os.path.join(RESOURCE_DIR, "assets", "templates")
ICON_ICO_PATH = os.path.join(RESOURCE_DIR, "assets", "moowave.ico")
ICON_PNG_22_PATH = os.path.join(RESOURCE_DIR, "assets", "moowave_22.png")
CREATE_NO_WINDOW = 0x08000000


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong)),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong)),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("_union",)
    _fields_ = [("type", wintypes.DWORD), ("_union", _INPUT_UNION)]


def is_admin() -> bool:
    try:
        return bool(shell32.IsUserAnAdmin())
    except Exception:
        return False


def get_cursor_pos() -> tuple[int, int]:
    pt = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def get_window_title(hwnd) -> str:
    if not hwnd:
        return ""
    length = user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


def get_foreground_window_title() -> str:
    return get_window_title(user32.GetForegroundWindow())


def get_root_window_at(x: int, y: int):
    """Return top-level HWND visible at screen point (x, y)."""
    pt = wintypes.POINT(int(x), int(y))
    hwnd = user32.WindowFromPoint(pt)
    if not hwnd:
        return 0
    root = user32.GetAncestor(hwnd, GA_ROOT)
    return root or hwnd


def find_fivem_window() -> int:
    """Find the top-level FiveM game window HWND even when minimized or covered."""
    exact: list[int] = []
    fallback: list[int] = []
    EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def _cb(hwnd, _lparam):
        if user32.IsWindowVisible(hwnd):
            title = get_window_title(hwnd).lower()
            if "moowave" in title:
                return True
            if "fivem" in title and ("cfx.re" in title or "fivem®" in title):
                exact.append(hwnd)
                return False
            if "fivem" in title:
                fallback.append(hwnd)
        return True

    try:
        user32.EnumWindows(EnumWindowsProc(_cb), 0)
    except Exception:
        pass
    if exact:
        return exact[0]
    return fallback[0] if fallback else 0


def is_window_minimized(hwnd) -> bool:
    if not hwnd:
        return False
    try:
        return bool(user32.IsIconic(hwnd))
    except Exception:
        return False


def get_window_rect(hwnd) -> tuple[int, int, int, int] | None:
    """Return (left, top, width, height) for a visible, non-minimized window, else None."""
    if not hwnd or not user32.IsWindow(hwnd) or is_window_minimized(hwnd):
        return None
    try:
        rect = wintypes.RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return None
        w = rect.right - rect.left
        h = rect.bottom - rect.top
        if w < 400 or h < 300:
            return None
        return (int(rect.left), int(rect.top), int(w), int(h))
    except Exception:
        return None


def minimize_window(hwnd):
    if not hwnd:
        return
    try:
        user32.ShowWindow(hwnd, SW_MINIMIZE)
    except Exception:
        pass


def restore_window(hwnd):
    """Reliably un-minimize and bring hwnd to the very front without sending Alt (which can trap NUI clicks)."""
    if not hwnd:
        return
    try:
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, SW_RESTORE)
            time.sleep(0.35)
        else:
            user32.ShowWindow(hwnd, SW_SHOW)
        focus_window(hwnd)
        user32.BringWindowToTop(hwnd)
        user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)
        user32.SetWindowPos(hwnd, HWND_NOTOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)
        user32.SetForegroundWindow(hwnd)
    except Exception:
        pass


def focus_window(hwnd):
    """
    Bring hwnd to foreground reliably using AllowSetForegroundWindow + AttachThreadInput,
    with a verified fallback when switching directly away from MooWave's own Tk window.
    """
    if not hwnd:
        return
    try:
        fg = user32.GetForegroundWindow()
        if fg == hwnd:
            return
        try:
            user32.AllowSetForegroundWindow(0xFFFFFFFF)
        except Exception:
            pass
        cur_tid = ctypes.windll.kernel32.GetCurrentThreadId()
        fg_tid = user32.GetWindowThreadProcessId(fg, None) if fg else 0
        tgt_tid = user32.GetWindowThreadProcessId(hwnd, None)
        if fg_tid and fg_tid != cur_tid:
            user32.AttachThreadInput(cur_tid, fg_tid, True)
        if tgt_tid and tgt_tid != cur_tid:
            user32.AttachThreadInput(cur_tid, tgt_tid, True)
        if fg_tid and tgt_tid and fg_tid != tgt_tid:
            user32.AttachThreadInput(fg_tid, tgt_tid, True)
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
        if fg_tid and tgt_tid and fg_tid != tgt_tid:
            user32.AttachThreadInput(fg_tid, tgt_tid, False)
        if fg_tid and fg_tid != cur_tid:
            user32.AttachThreadInput(cur_tid, fg_tid, False)
        if tgt_tid and tgt_tid != cur_tid:
            user32.AttachThreadInput(cur_tid, tgt_tid, False)

        # Verify: if Windows still kept focus on MooWave's own window, click FiveM's top title bar
        # harmlessly (and immediately restore cursor) to guarantee foreground activation!
        if user32.GetForegroundWindow() != hwnd:
            rect = get_window_rect(hwnd)
            if rect:
                fx, fy, fw, _fh = rect
                saved_pos = get_cursor_pos()
                click_at(fx + fw // 2, fy + 16, rest_pos=saved_pos, pre=0.012, hold=0.025, post=0.012)
    except Exception:
        pass


def fast_focus_space_hop(fivem_hwnd: int, prev_hwnd: int):
    """
    Ultra-fast (~42ms total), ZERO-mouse-move atomic focus hop for cross-monitor fishing SPACE:
    keeps AttachThreadInput attached across Focus(FiveM) -> SPACE -> Focus(prev) so the user
    barely feels any interruption and the cursor never jumps across monitors.
    """
    if not fivem_hwnd:
        return
    prev_pos = get_cursor_pos()
    cur_tid = ctypes.windll.kernel32.GetCurrentThreadId()
    fg_tid = user32.GetWindowThreadProcessId(prev_hwnd, None) if prev_hwnd else 0
    tgt_tid = user32.GetWindowThreadProcessId(fivem_hwnd, None)
    att_cf = att_ct = att_ft = False
    try:
        try:
            user32.AllowSetForegroundWindow(0xFFFFFFFF)
        except Exception:
            pass
        if fg_tid and fg_tid != cur_tid:
            att_cf = bool(user32.AttachThreadInput(cur_tid, fg_tid, True))
        if tgt_tid and tgt_tid != cur_tid:
            att_ct = bool(user32.AttachThreadInput(cur_tid, tgt_tid, True))
        if fg_tid and tgt_tid and fg_tid != tgt_tid:
            att_ft = bool(user32.AttachThreadInput(fg_tid, tgt_tid, True))

        user32.SetForegroundWindow(fivem_hwnd)
        if user32.GetForegroundWindow() != fivem_hwnd:
            user32.BringWindowToTop(fivem_hwnd)
            user32.SetForegroundWindow(fivem_hwnd)

        time.sleep(0.022)
        send_space_key(hold=0.054, post_delay=0.005)

        if prev_hwnd and prev_hwnd != fivem_hwnd:
            user32.SetForegroundWindow(prev_hwnd)
    except Exception:
        pass
    finally:
        try:
            if att_ft:
                user32.AttachThreadInput(fg_tid, tgt_tid, False)
            if att_cf:
                user32.AttachThreadInput(cur_tid, fg_tid, False)
            if att_ct:
                user32.AttachThreadInput(cur_tid, tgt_tid, False)
        except Exception:
            pass
        # Only re-pin cursor if FiveM actually pulled it INTO FiveM's window when it started outside!
        # (Never yank the cursor backwards when the user is naturally moving their mouse on another monitor!)
        cur_pos = get_cursor_pos()
        frect = get_window_rect(fivem_hwnd)
        if frect:
            fx, fy, fw, fh = frect
            started_in_fivem = (fx <= prev_pos[0] <= fx + fw) and (fy <= prev_pos[1] <= fy + fh)
            now_in_fivem = (fx <= cur_pos[0] <= fx + fw) and (fy <= cur_pos[1] <= fy + fh)
            if (not started_in_fivem) and now_in_fivem:
                user32.SetCursorPos(int(prev_pos[0]), int(prev_pos[1]))


def fast_focus_hold_e_hop(fivem_hwnd: int, prev_hwnd: int, hold: float = 1.45, pre_wait: float = 0.045):
    """
    Fast, zero-yank atomic focus hop for holding E in FiveM:
    - Uses AttachThreadInput (no HWND_TOPMOST flash / no heavy window yank)
    - Waits briefly if user is mid-mouse-drag on Monitor 2
    - Only restores cursor if FiveM actually pulled it inside FiveM's window (never yanks user's mouse!)
    - Returns keyboard/window focus back to prev_hwnd immediately after releasing E
    """
    if not fivem_hwnd:
        return
    t_wait = time.time()
    while (user32.GetAsyncKeyState(0x01) & 0x8000) and (time.time() - t_wait) < 0.40:
        time.sleep(0.02)

    prev_pos = get_cursor_pos()
    frect = get_window_rect(fivem_hwnd)
    started_in_fivem = False
    if frect:
        fx, fy, fw, fh = frect
        started_in_fivem = (fx <= prev_pos[0] <= fx + fw) and (fy <= prev_pos[1] <= fy + fh)

    cur_tid = ctypes.windll.kernel32.GetCurrentThreadId()
    fg_tid = user32.GetWindowThreadProcessId(prev_hwnd, None) if prev_hwnd else 0
    tgt_tid = user32.GetWindowThreadProcessId(fivem_hwnd, None)
    att_cf = att_ct = att_ft = False
    try:
        try:
            user32.AllowSetForegroundWindow(0xFFFFFFFF)
        except Exception:
            pass
        if fg_tid and fg_tid != cur_tid:
            att_cf = bool(user32.AttachThreadInput(cur_tid, fg_tid, True))
        if tgt_tid and tgt_tid != cur_tid:
            att_ct = bool(user32.AttachThreadInput(cur_tid, tgt_tid, True))
        if fg_tid and tgt_tid and fg_tid != tgt_tid:
            att_ft = bool(user32.AttachThreadInput(fg_tid, tgt_tid, True))

        if user32.IsIconic(fivem_hwnd):
            user32.ShowWindow(fivem_hwnd, SW_RESTORE)
        user32.SetForegroundWindow(fivem_hwnd)
        if user32.GetForegroundWindow() != fivem_hwnd:
            user32.BringWindowToTop(fivem_hwnd)
            user32.SetForegroundWindow(fivem_hwnd)

        time.sleep(max(0.025, pre_wait))
        if not started_in_fivem and frect:
            cp = get_cursor_pos()
            if (frect[0] <= cp[0] <= frect[0] + frect[2]) and (frect[1] <= cp[1] <= frect[1] + frect[3]):
                user32.SetCursorPos(int(prev_pos[0]), int(prev_pos[1]))

        send_hold_e(hold=hold)
        time.sleep(0.012)

        if prev_hwnd and prev_hwnd != fivem_hwnd:
            user32.SetForegroundWindow(prev_hwnd)
    except Exception:
        pass
    finally:
        try:
            if att_ft:
                user32.AttachThreadInput(fg_tid, tgt_tid, False)
            if att_cf:
                user32.AttachThreadInput(cur_tid, fg_tid, False)
            if att_ct:
                user32.AttachThreadInput(cur_tid, tgt_tid, False)
        except Exception:
            pass
        if not started_in_fivem and frect:
            cur_pos = get_cursor_pos()
            if (frect[0] <= cur_pos[0] <= frect[0] + frect[2]) and (frect[1] <= cur_pos[1] <= frect[1] + frect[3]):
                user32.SetCursorPos(int(prev_pos[0]), int(prev_pos[1]))


def set_click_through(window: tk.Toplevel, enabled: bool):
    """Toggle WS_EX_TRANSPARENT so clicks pass straight through to FiveM."""
    try:
        window.update_idletasks()
        hwnd = user32.GetParent(window.winfo_id()) or window.winfo_id()
        ex_style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        if enabled:
            ex_style |= WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE
        else:
            ex_style = (ex_style | WS_EX_LAYERED) & ~WS_EX_TRANSPARENT & ~WS_EX_NOACTIVATE
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex_style)
    except Exception:
        pass


def sample_button_color(x: int, y: int) -> tuple[int, int, int]:
    """
    Sample 7 pixels around (x, y) and take median per channel.
    Uses a single BitBlt screenshot (~3ms) when Pillow/numpy is available instead of 7 slow DWM GetPixel calls.
    """
    offsets = [
        (-22, 0),
        (-11, 0),
        (0, -5),
        (0, 0),
        (0, 5),
        (11, 0),
        (22, 0),
    ]
    if HAS_CV2 and ImageGrab is not None and np is not None:
        try:
            x0, y0 = int(x - 24), int(y - 7)
            shot = ImageGrab.grab(bbox=(x0, y0, x0 + 49, y0 + 15), all_screens=True)
            arr = np.array(shot)
            rs = [int(arr[7 + dy, 24 + dx, 0]) for dx, dy in offsets]
            gs = [int(arr[7 + dy, 24 + dx, 1]) for dx, dy in offsets]
            bs = [int(arr[7 + dy, 24 + dx, 2]) for dx, dy in offsets]
            return (
                int(statistics.median(rs)),
                int(statistics.median(gs)),
                int(statistics.median(bs)),
            )
        except Exception:
            pass

    hdc = user32.GetDC(0)
    rs, gs, bs = [], [], []
    try:
        for dx, dy in offsets:
            color_ref = gdi32.GetPixel(hdc, int(x + dx), int(y + dy))
            if color_ref == -1 or color_ref == 0xFFFFFFFF:
                continue
            rs.append(color_ref & 0xFF)
            gs.append((color_ref >> 8) & 0xFF)
            bs.append((color_ref >> 16) & 0xFF)
    finally:
        user32.ReleaseDC(0, hdc)

    if not rs:
        return (0, 0, 0)
    return (
        int(statistics.median(rs)),
        int(statistics.median(gs)),
        int(statistics.median(bs)),
    )


def sample_buttons_and_footer_fast(
    centers: list[tuple[int, int]],
    box_h: int,
) -> tuple[list[tuple[int, int, int]], list[tuple[int, int, int]]]:
    """
    Grab ONE single BitBlt strip covering all 5 buttons AND the footer bar below them (~5ms total!)
    instead of 70 slow Windows DWM GetPixel calls (~1,000ms).
    Returns (button_samples, footer_samples).
    """
    if not centers:
        return [], []
    below_y_offset = int(box_h * 0.75) + 4
    offsets = [(-22, 0), (-11, 0), (0, -5), (0, 0), (0, 5), (11, 0), (22, 0)]
    if HAS_CV2 and ImageGrab is not None and np is not None:
        try:
            min_x = min(cx for cx, _cy in centers) - 24
            max_x = max(cx for cx, _cy in centers) + 25
            min_y = min(cy for _cx, cy in centers) - 7
            max_y = max(cy for _cx, cy in centers) + below_y_offset + 8
            shot = ImageGrab.grab(bbox=(int(min_x), int(min_y), int(max_x), int(max_y)), all_screens=True)
            arr = np.array(shot)
            hh, hw = arr.shape[:2]
            btn_samples: list[tuple[int, int, int]] = []
            ftr_samples: list[tuple[int, int, int]] = []
            for cx, cy in centers:
                rs, gs, bs = [], [], []
                for dx, dy in offsets:
                    px = int(cx + dx - min_x)
                    py = int(cy + dy - min_y)
                    if 0 <= px < hw and 0 <= py < hh:
                        rs.append(int(arr[py, px, 0]))
                        gs.append(int(arr[py, px, 1]))
                        bs.append(int(arr[py, px, 2]))
                btn_samples.append(
                    (int(statistics.median(rs)), int(statistics.median(gs)), int(statistics.median(bs)))
                    if rs else (0, 0, 0)
                )
                frs, fgs, fbs = [], [], []
                for dx, dy in offsets:
                    px = int(cx + dx - min_x)
                    py = int(cy + below_y_offset + dy - min_y)
                    if 0 <= px < hw and 0 <= py < hh:
                        frs.append(int(arr[py, px, 0]))
                        fgs.append(int(arr[py, px, 1]))
                        fbs.append(int(arr[py, px, 2]))
                ftr_samples.append(
                    (int(statistics.median(frs)), int(statistics.median(fgs)), int(statistics.median(fbs)))
                    if frs else (0, 0, 0)
                )
            return btn_samples, ftr_samples
        except Exception:
            pass
    btn_s = [sample_button_color(cx, cy) for cx, cy in centers]
    ftr_s = [sample_button_color(cx, cy + below_y_offset) for cx, cy in centers]
    return btn_s, ftr_s


def click_at(
    x: int,
    y: int,
    rest_pos: tuple[int, int] | None = None,
    pre: float = 0.04,
    hold: float = 0.05,
    post: float = 0.04,
):
    """Move cursor to (x, y), send left click via SendInput, then park cursor."""
    user32.SetCursorPos(int(x), int(y))
    if pre > 0:
        time.sleep(pre)

    extra = ctypes.c_ulong(0)
    down = INPUT(
        type=INPUT_MOUSE,
        mi=MOUSEINPUT(0, 0, 0, MOUSEEVENTF_LEFTDOWN, 0, ctypes.pointer(extra)),
    )
    up = INPUT(
        type=INPUT_MOUSE,
        mi=MOUSEINPUT(0, 0, 0, MOUSEEVENTF_LEFTUP, 0, ctypes.pointer(extra)),
    )

    user32.SendInput(1, ctypes.byref(down), ctypes.sizeof(INPUT))
    time.sleep(hold)
    user32.SendInput(1, ctypes.byref(up), ctypes.sizeof(INPUT))
    if post > 0:
        time.sleep(post)

    if rest_pos is not None:
        user32.SetCursorPos(int(rest_pos[0]), int(rest_pos[1]))


def double_click_at(x: int, y: int, rest_pos: tuple[int, int] | None = None):
    """
    Move cursor onto (x, y) with a 1px hover nudge so FiveM Chromium NUI registers :hover,
    fire 1 focus/blur click (in case Search input was focused) + crisp double-click (55ms apart)
    at the exact same pixel so CEF dblclick ALWAYS triggers 100%, then optionally park cursor.
    """
    tx, ty = int(x), int(y)
    extra = ctypes.c_ulong(0)
    user32.SetCursorPos(tx - 1, ty)
    time.sleep(0.012)
    move_nudge = INPUT(
        type=INPUT_MOUSE,
        mi=MOUSEINPUT(1, 0, 0, MOUSEEVENTF_MOVE, 0, ctypes.pointer(extra)),
    )
    user32.SendInput(1, ctypes.byref(move_nudge), ctypes.sizeof(INPUT))
    user32.SetCursorPos(tx, ty)
    time.sleep(0.018)

    down = INPUT(
        type=INPUT_MOUSE,
        mi=MOUSEINPUT(0, 0, 0, MOUSEEVENTF_LEFTDOWN, 0, ctypes.pointer(extra)),
    )
    up = INPUT(
        type=INPUT_MOUSE,
        mi=MOUSEINPUT(0, 0, 0, MOUSEEVENTF_LEFTUP, 0, ctypes.pointer(extra)),
    )

    # Click #1: blurs Search <input> and focuses the item slot in Chromium NUI
    user32.SendInput(1, ctypes.byref(down), ctypes.sizeof(INPUT))
    time.sleep(0.020)
    user32.SendInput(1, ctypes.byref(up), ctypes.sizeof(INPUT))
    time.sleep(0.040)

    # Click #2 & #3: crisp double-click (40ms apart) -> guaranteed CEF dblclick!
    user32.SendInput(1, ctypes.byref(down), ctypes.sizeof(INPUT))
    time.sleep(0.020)
    user32.SendInput(1, ctypes.byref(up), ctypes.sizeof(INPUT))
    time.sleep(0.040)
    user32.SendInput(1, ctypes.byref(down), ctypes.sizeof(INPUT))
    time.sleep(0.020)
    user32.SendInput(1, ctypes.byref(up), ctypes.sizeof(INPUT))
    time.sleep(0.040)

    if rest_pos is not None:
        user32.SetCursorPos(int(rest_pos[0]), int(rest_pos[1]))


def right_click_at(x: int, y: int):
    """Move cursor to (x, y) and send a right click via SendInput."""
    user32.SetCursorPos(int(x), int(y))
    time.sleep(0.05)

    extra = ctypes.c_ulong(0)
    down = INPUT(
        type=INPUT_MOUSE,
        mi=MOUSEINPUT(0, 0, 0, MOUSEEVENTF_RIGHTDOWN, 0, ctypes.pointer(extra)),
    )
    up = INPUT(
        type=INPUT_MOUSE,
        mi=MOUSEINPUT(0, 0, 0, MOUSEEVENTF_RIGHTUP, 0, ctypes.pointer(extra)),
    )
    user32.SendInput(1, ctypes.byref(down), ctypes.sizeof(INPUT))
    time.sleep(0.05)
    user32.SendInput(1, ctypes.byref(up), ctypes.sizeof(INPUT))
    time.sleep(0.05)


def drag_from_to(x1: int, y1: int, x2: int, y2: int, steps: int = 8, duration: float = 0.22):
    """Smooth left-button drag from (x1, y1) to (x2, y2) for FiveM NUI inventory transfers."""
    user32.SetCursorPos(int(x1), int(y1))
    time.sleep(0.08)
    extra = ctypes.c_ulong(0)
    down = INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(0, 0, 0, MOUSEEVENTF_LEFTDOWN, 0, ctypes.pointer(extra)))
    up = INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(0, 0, 0, MOUSEEVENTF_LEFTUP, 0, ctypes.pointer(extra)))
    user32.SendInput(1, ctypes.byref(down), ctypes.sizeof(INPUT))
    time.sleep(0.08)
    step_delay = duration / max(1, steps)
    for s in range(1, steps + 1):
        nx = int(round(x1 + (x2 - x1) * (s / steps)))
        ny = int(round(y1 + (y2 - y1) * (s / steps)))
        user32.SetCursorPos(nx, ny)
        time.sleep(step_delay)
    time.sleep(0.08)
    user32.SendInput(1, ctypes.byref(up), ctypes.sizeof(INPUT))
    time.sleep(0.08)


def send_scan_key(scan_code: int, hold: float = 0.07):
    """Send a hardware scan code key press/release via SendInput."""
    extra = ctypes.c_ulong(0)
    down = INPUT(
        type=INPUT_KEYBOARD,
        ki=KEYBDINPUT(0, scan_code, KEYEVENTF_SCANCODE, 0, ctypes.pointer(extra)),
    )
    up = INPUT(
        type=INPUT_KEYBOARD,
        ki=KEYBDINPUT(0, scan_code, KEYEVENTF_SCANCODE | KEYEVENTF_KEYUP, 0, ctypes.pointer(extra)),
    )
    user32.SendInput(1, ctypes.byref(down), ctypes.sizeof(INPUT))
    time.sleep(hold)
    user32.SendInput(1, ctypes.byref(up), ctypes.sizeof(INPUT))
    time.sleep(0.06)


def send_key_both(vk_code: int, scan_code: int, hold: float = 0.045):
    """
    Send a key with BOTH Virtual-Key (wVk) and hardware Scan Code (wScan).
    Works reliably for BOTH FiveM Chromium NUI (keydown) and GTA V DirectInput!
    """
    extra = ctypes.c_ulong(0)
    down = INPUT(
        type=INPUT_KEYBOARD,
        ki=KEYBDINPUT(vk_code, scan_code, 0, 0, ctypes.pointer(extra)),
    )
    up = INPUT(
        type=INPUT_KEYBOARD,
        ki=KEYBDINPUT(vk_code, scan_code, KEYEVENTF_KEYUP, 0, ctypes.pointer(extra)),
    )
    user32.SendInput(1, ctypes.byref(down), ctypes.sizeof(INPUT))
    time.sleep(hold)
    user32.SendInput(1, ctypes.byref(up), ctypes.sizeof(INPUT))
    time.sleep(0.03)


def send_space_key(hold: float = 0.055, post_delay: float = 0.03):
    """Send Spacebar via keybd_event with BOTH VK_SPACE (0x20) and SCAN_SPACE (0x39)."""
    user32.keybd_event(VK_SPACE, SCAN_SPACE, 0, 0)
    time.sleep(hold)
    user32.keybd_event(VK_SPACE, SCAN_SPACE, KEYEVENTF_KEYUP, 0)
    if post_delay > 0:
        time.sleep(post_delay)


def send_background_space(hwnd: int, hold: float = 0.050):
    """
    Send Spacebar directly to FiveM + any child NUI/CEF HWNDs via PostMessageW
    WITHOUT stealing window focus or moving the mouse cursor!
    """
    if not hwnd:
        return
    WM_KEYDOWN = 0x0100
    WM_KEYUP = 0x0101
    WM_CHAR = 0x0102
    lparam_down = 1 | (SCAN_SPACE << 16)
    lparam_up = 1 | (SCAN_SPACE << 16) | (1 << 30) | (1 << 31)

    targets: list[int] = [int(hwnd)]
    try:
        EnumChildProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def _child_cb(child_hwnd, _lparam):
            targets.append(int(child_hwnd))
            return True

        user32.EnumChildWindows(hwnd, EnumChildProc(_child_cb), 0)
    except Exception:
        pass

    for th in targets:
        try:
            user32.PostMessageW(th, WM_KEYDOWN, VK_SPACE, lparam_down)
            user32.PostMessageW(th, WM_CHAR, VK_SPACE, lparam_down)
        except Exception:
            pass
    time.sleep(hold)
    for th in targets:
        try:
            user32.PostMessageW(th, WM_KEYUP, VK_SPACE, lparam_up)
        except Exception:
            pass
    time.sleep(0.03)


def send_hold_e(hold: float = 1.35):
    """Hold 'E' using hardware scan code (KEYEVENTF_SCANCODE) for GTA V / FiveM DirectInput."""
    send_scan_key(SCAN_E, hold=hold)


def send_vk_key(vk_code: int, hold: float = 0.04):
    extra = ctypes.c_ulong(0)
    down = INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(vk_code, 0, 0, 0, ctypes.pointer(extra)))
    up = INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(vk_code, 0, KEYEVENTF_KEYUP, 0, ctypes.pointer(extra)))
    user32.SendInput(1, ctypes.byref(down), ctypes.sizeof(INPUT))
    time.sleep(hold)
    user32.SendInput(1, ctypes.byref(up), ctypes.sizeof(INPUT))
    time.sleep(0.04)


def send_hotbar_key(vk_code: int, scan_code: int, hold: float = 0.09):
    """Send BOTH wVk and wScan so FiveM RegisterKeyMapping AND DirectInput both receive 1/2/3."""
    extra = ctypes.c_ulong(0)
    down = INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(vk_code, scan_code, 0, 0, ctypes.pointer(extra)))
    up = INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(vk_code, scan_code, KEYEVENTF_KEYUP, 0, ctypes.pointer(extra)))
    user32.SendInput(1, ctypes.byref(down), ctypes.sizeof(INPUT))
    time.sleep(hold)
    user32.SendInput(1, ctypes.byref(up), ctypes.sizeof(INPUT))
    time.sleep(0.06)


def send_vk_combo(mod_vk: int, key_vk: int):
    """Send a key combination like Ctrl+A or Ctrl+V."""
    extra = ctypes.c_ulong(0)
    m_dn = INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(mod_vk, 0, 0, 0, ctypes.pointer(extra)))
    k_dn = INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(key_vk, 0, 0, 0, ctypes.pointer(extra)))
    k_up = INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(key_vk, 0, KEYEVENTF_KEYUP, 0, ctypes.pointer(extra)))
    m_up = INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(mod_vk, 0, KEYEVENTF_KEYUP, 0, ctypes.pointer(extra)))
    user32.SendInput(1, ctypes.byref(m_dn), ctypes.sizeof(INPUT))
    time.sleep(0.03)
    user32.SendInput(1, ctypes.byref(k_dn), ctypes.sizeof(INPUT))
    time.sleep(0.04)
    user32.SendInput(1, ctypes.byref(k_up), ctypes.sizeof(INPUT))
    time.sleep(0.03)
    user32.SendInput(1, ctypes.byref(m_up), ctypes.sizeof(INPUT))
    time.sleep(0.05)


def set_clipboard_text(text: str) -> bool:
    """Copy Unicode text to Windows clipboard using 64-bit safe Win32 APIs."""
    encoded = (text + "\x00").encode("utf-16-le")
    for _ in range(5):
        if user32.OpenClipboard(None):
            try:
                user32.EmptyClipboard()
                hmem = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(encoded))
                if not hmem:
                    return False
                ptr = kernel32.GlobalLock(hmem)
                if not ptr:
                    return False
                try:
                    ctypes.memmove(ptr, encoded, len(encoded))
                finally:
                    kernel32.GlobalUnlock(hmem)
                user32.SetClipboardData(CF_UNICODETEXT, hmem)
                return True
            finally:
                user32.CloseClipboard()
        time.sleep(0.05)
    return False


def paste_text_at(x: int, y: int, text: str):
    """Click an input box, clear it cleanly, and paste Unicode text (fast ~180ms for Thai & English in FiveM NUI)."""
    click_at(x, y, rest_pos=None, pre=0.012, hold=0.018, post=0.012)
    time.sleep(0.04)
    send_vk_combo(VK_CONTROL, VK_A)
    time.sleep(0.025)
    send_vk_key(VK_BACK)
    time.sleep(0.025)
    if text:
        set_clipboard_text(text)
        time.sleep(0.025)
        send_vk_combo(VK_CONTROL, VK_V)
        time.sleep(0.04)


def click_and_restore(
    x: int,
    y: int,
    rest_pos: tuple[int, int] | None = None,
    target_hwnd=0,
):
    """
    Click (x, y). If user is currently working in another window/monitor,
    briefly focus FiveM, click, then restore user's cursor and active window.
    """
    prev_hwnd = user32.GetForegroundWindow()
    prev_title = get_window_title(prev_hwnd).lower()
    was_in_fivem = "fivem" in prev_title

    # Micro-polite guard when user is on another monitor: never yank mid-click/mid-drag or mid-fast-swipe!
    # Zero delay (0ms) when the user's hand is idle.
    if not was_in_fivem:
        wait_end = time.time() + 0.35
        while time.time() < wait_end:
            btn_held = bool((user32.GetAsyncKeyState(VK_LBUTTON) | user32.GetAsyncKeyState(VK_RBUTTON)) & 0x8000)
            if not btn_held:
                break
            time.sleep(0.02)
        p0 = get_cursor_pos()
        time.sleep(0.025)
        p1 = get_cursor_pos()
        if abs(p1[0] - p0[0]) + abs(p1[1] - p0[1]) > 18:
            # Hand is actively sweeping across screen -> wait briefly (up to 0.22s) for pause
            swipe_end = time.time() + 0.22
            last_p = p1
            while time.time() < swipe_end:
                time.sleep(0.03)
                cur_p = get_cursor_pos()
                if abs(cur_p[0] - last_p[0]) + abs(cur_p[1] - last_p[1]) <= 6:
                    break
                last_p = cur_p

    prev_pos = get_cursor_pos()

    if not was_in_fivem and target_hwnd:
        focus_window(target_hwnd)
        time.sleep(0.06)

    click_at(x, y, rest_pos=rest_pos if was_in_fivem else None)

    if not was_in_fivem:
        time.sleep(0.04)
        user32.SetCursorPos(int(prev_pos[0]), int(prev_pos[1]))
        if prev_hwnd:
            focus_window(prev_hwnd)


def click_all_and_restore(
    points: list[tuple[int, int]],
    rest_pos: tuple[int, int] | None = None,
    target_hwnd=0,
    click_delay: float = 0.024,
):
    """
    Ultra-fast atomic cross-monitor farm sweep (~110ms for 1 slot, ~290ms for 5 slots):
    keeps AttachThreadInput attached across Focus(FiveM) -> clicks (#5 -> #1) -> Focus(prev)
    and restores exact cursor immediately so the user barely feels any interruption!
    """
    if not points:
        return
    prev_hwnd = user32.GetForegroundWindow()
    prev_title = get_window_title(prev_hwnd).lower()
    was_in_fivem = "fivem" in prev_title

    # Micro-polite guard when user is on another monitor: never yank mid-click/mid-drag or mid-fast-swipe!
    # Zero delay (0ms) when the user's hand is idle.
    if not was_in_fivem:
        wait_end = time.time() + 0.35
        while time.time() < wait_end:
            btn_held = bool((user32.GetAsyncKeyState(VK_LBUTTON) | user32.GetAsyncKeyState(VK_RBUTTON)) & 0x8000)
            if not btn_held:
                break
            time.sleep(0.02)
        p0 = get_cursor_pos()
        time.sleep(0.025)
        p1 = get_cursor_pos()
        if abs(p1[0] - p0[0]) + abs(p1[1] - p0[1]) > 18:
            # Hand is actively sweeping across screen -> wait briefly (up to 0.22s) for pause
            swipe_end = time.time() + 0.22
            last_p = p1
            while time.time() < swipe_end:
                time.sleep(0.03)
                cur_p = get_cursor_pos()
                if abs(cur_p[0] - last_p[0]) + abs(cur_p[1] - last_p[1]) <= 6:
                    break
                last_p = cur_p

    prev_pos = get_cursor_pos()

    cur_tid = ctypes.windll.kernel32.GetCurrentThreadId()
    fg_tid = user32.GetWindowThreadProcessId(prev_hwnd, None) if prev_hwnd else 0
    tgt_tid = user32.GetWindowThreadProcessId(target_hwnd, None) if target_hwnd else 0
    att_cf = att_ct = att_ft = False

    try:
        if not was_in_fivem and target_hwnd:
            try:
                user32.AllowSetForegroundWindow(0xFFFFFFFF)
            except Exception:
                pass
            if fg_tid and fg_tid != cur_tid:
                att_cf = bool(user32.AttachThreadInput(cur_tid, fg_tid, True))
            if tgt_tid and tgt_tid != cur_tid:
                att_ct = bool(user32.AttachThreadInput(cur_tid, tgt_tid, True))
            if fg_tid and tgt_tid and fg_tid != tgt_tid:
                att_ft = bool(user32.AttachThreadInput(fg_tid, tgt_tid, True))

            user32.SetForegroundWindow(target_hwnd)
            if user32.GetForegroundWindow() != target_hwnd:
                user32.BringWindowToTop(target_hwnd)
                user32.SetForegroundWindow(target_hwnd)
            time.sleep(0.015)
            # Quick NUI focus-wake click on harmless spot above buttons so #5 is never swallowed
            wake_x, wake_y = rest_pos if rest_pos else (points[0][0], points[0][1] - 90)
            click_at(wake_x, wake_y, rest_pos=None, pre=0.006, hold=0.014, post=0.006)
            time.sleep(0.015)

        # Reverse order (right-to-left: #5 -> #4 -> #3 -> #2 -> #1)
        ordered = list(reversed(points))
        for idx, (x, y) in enumerate(ordered):
            click_at(
                x,
                y,
                rest_pos=rest_pos if (was_in_fivem and idx == len(ordered) - 1) else None,
                pre=0.008,
                hold=0.016,
                post=0.008,
            )
            if idx < len(ordered) - 1:
                time.sleep(click_delay)

        if not was_in_fivem:
            time.sleep(0.014)
            # Restore cursor BEFORE handing focus back so cursor never flashes on FiveM's monitor!
            user32.SetCursorPos(int(prev_pos[0]), int(prev_pos[1]))
            if prev_hwnd and prev_hwnd != target_hwnd:
                user32.SetForegroundWindow(prev_hwnd)
    finally:
        try:
            if att_ft:
                user32.AttachThreadInput(fg_tid, tgt_tid, False)
            if att_cf:
                user32.AttachThreadInput(cur_tid, fg_tid, False)
            if att_ct:
                user32.AttachThreadInput(cur_tid, tgt_tid, False)
        except Exception:
            pass
        if not was_in_fivem:
            cur_p = get_cursor_pos()
            if abs(cur_p[0] - prev_pos[0]) > 4 or abs(cur_p[1] - prev_pos[1]) > 4:
                user32.SetCursorPos(int(prev_pos[0]), int(prev_pos[1]))


def press_h_and_restore(target_hwnd=0):
    """
    Ultra-fast (~55ms) atomic hardware scan code 'H' hop to FiveM with zero mouse movement.
    """
    prev_hwnd = user32.GetForegroundWindow()
    prev_title = get_window_title(prev_hwnd).lower()
    was_in_fivem = "fivem" in prev_title

    # Micro-polite guard when user is on another monitor: never yank mid-click/mid-drag or mid-fast-swipe!
    # Zero delay (0ms) when the user's hand is idle.
    if not was_in_fivem:
        wait_end = time.time() + 0.35
        while time.time() < wait_end:
            btn_held = bool((user32.GetAsyncKeyState(VK_LBUTTON) | user32.GetAsyncKeyState(VK_RBUTTON)) & 0x8000)
            if not btn_held:
                break
            time.sleep(0.02)
        p0 = get_cursor_pos()
        time.sleep(0.025)
        p1 = get_cursor_pos()
        if abs(p1[0] - p0[0]) + abs(p1[1] - p0[1]) > 18:
            # Hand is actively sweeping across screen -> wait briefly (up to 0.22s) for pause
            swipe_end = time.time() + 0.22
            last_p = p1
            while time.time() < swipe_end:
                time.sleep(0.03)
                cur_p = get_cursor_pos()
                if abs(cur_p[0] - last_p[0]) + abs(cur_p[1] - last_p[1]) <= 6:
                    break
                last_p = cur_p

    prev_pos = get_cursor_pos()

    cur_tid = ctypes.windll.kernel32.GetCurrentThreadId()
    fg_tid = user32.GetWindowThreadProcessId(prev_hwnd, None) if prev_hwnd else 0
    tgt_tid = user32.GetWindowThreadProcessId(target_hwnd, None) if target_hwnd else 0
    att_cf = att_ct = att_ft = False

    try:
        if not was_in_fivem and target_hwnd:
            try:
                user32.AllowSetForegroundWindow(0xFFFFFFFF)
            except Exception:
                pass
            if fg_tid and fg_tid != cur_tid:
                att_cf = bool(user32.AttachThreadInput(cur_tid, fg_tid, True))
            if tgt_tid and tgt_tid != cur_tid:
                att_ct = bool(user32.AttachThreadInput(cur_tid, tgt_tid, True))
            if fg_tid and tgt_tid and fg_tid != tgt_tid:
                att_ft = bool(user32.AttachThreadInput(fg_tid, tgt_tid, True))

            user32.SetForegroundWindow(target_hwnd)
            if user32.GetForegroundWindow() != target_hwnd:
                user32.BringWindowToTop(target_hwnd)
                user32.SetForegroundWindow(target_hwnd)
            time.sleep(0.015)

        extra = ctypes.c_ulong(0)
        down = INPUT(
            type=INPUT_KEYBOARD,
            ki=KEYBDINPUT(0, SCAN_H, KEYEVENTF_SCANCODE, 0, ctypes.pointer(extra)),
        )
        up = INPUT(
            type=INPUT_KEYBOARD,
            ki=KEYBDINPUT(0, SCAN_H, KEYEVENTF_SCANCODE | KEYEVENTF_KEYUP, 0, ctypes.pointer(extra)),
        )
        user32.SendInput(1, ctypes.byref(down), ctypes.sizeof(INPUT))
        time.sleep(0.032)
        user32.SendInput(1, ctypes.byref(up), ctypes.sizeof(INPUT))
        time.sleep(0.010)

        if not was_in_fivem and prev_hwnd and prev_hwnd != target_hwnd:
            user32.SetForegroundWindow(prev_hwnd)
    finally:
        try:
            if att_ft:
                user32.AttachThreadInput(fg_tid, tgt_tid, False)
            if att_cf:
                user32.AttachThreadInput(cur_tid, fg_tid, False)
            if att_ct:
                user32.AttachThreadInput(cur_tid, tgt_tid, False)
        except Exception:
            pass
        if not was_in_fivem:
            cur_pos = get_cursor_pos()
            if abs(cur_pos[0] - prev_pos[0]) > 4 or abs(cur_pos[1] - prev_pos[1]) > 4:
                user32.SetCursorPos(int(prev_pos[0]), int(prev_pos[1]))


def is_farm_menu_closed(
    centers: list[tuple[int, int]],
    samples: list[tuple[int, int, int]],
    box_h: int,
    footer_samples: list[tuple[int, int, int]] | None = None,
) -> bool:
    """
    Detect whether the dark Wavevy Farm panel is closed (e.g. showing snowy ground).
    Checks both the slot samples and the dark footer bar just below the buttons.
    """
    if not samples:
        return False

    # 1) Most button slots look like bright neutral snow/ground
    bright_neutral = sum(
        1
        for (r, g, b) in samples
        if ((r + g + b) / 3.0) > 110 and (max(r, g, b) - min(r, g, b)) < 35
    )
    if len(samples) >= 3 and bright_neutral >= len(samples) - 1:
        return True

    # 2) Check the dark panel footer bar right below the button row (~box_h*0.75 below center)
    # When the Farm menu is open, this bar is always very dark navy (brightness < 45, blue-tinted, never green grass/brown).
    if footer_samples is None:
        below_y_offset = int(box_h * 0.75) + 4
        footer_samples = [sample_button_color(cx, cy + below_y_offset) for cx, cy in centers]
    not_dark_footer = 0
    for r, g, b in footer_samples:
        bright = (r + g + b) / 3.0
        if bright > 50 or g > b + 6 or r > b + 10:
            not_dark_footer += 1
    if len(footer_samples) >= 3 and not_dark_footer >= len(footer_samples) - 1:
        return True

    return False


def classify_button(
    cur: tuple[int, int, int],
    base: tuple[int, int, int],
    sensitivity: int,
) -> tuple[str, bool, str]:
    """
    Returns (label, should_click, border_hex_color).
    """
    r, g, b = cur
    br, bg, bb = base

    diff = abs(r - br) + abs(g - bg) + abs(b - bb)
    brightness = (r + g + b) / 3.0
    saturation = max(r, g, b) - min(r, g, b)

    # 1) Green harvest button (100%)
    if g >= r + 25 and g >= b + 20 and g >= 80:
        return ("เก็บเกี่ยว", True, "#22c55e")

    # 1.5) Red dead-cow button ('เก็บซาก') — strictly crimson red (low G & B) so orange 'ให้อาหาร' never matches!
    if r >= 150 and g <= 85 and b <= 85 and r >= g + 85:
        return ("เก็บซาก", True, "#ef4444")

    # 2) Warm orange/amber 'ให้อาหาร' button ONLY — require strong warm red/orange hue (r >> b)
    # so bright white snow, blue sky, or semi-transparent gray/navy flicker behind 'กำลังโต' NEVER triggers!
    if r >= 135 and g >= 70 and r >= b + 45 and r >= g - 15 and diff >= max(25, sensitivity // 2):
        return ("ให้อาหาร", True, "#f59e0b")

    return ("กำลังโต", False, "#475569")


class PersistentOCRWorker:
    """
    Keeps ONE persistent hidden PowerShell WinRT OCR process alive so every OCR call
    completes in ~30-150ms instead of ~2,000ms cold PowerShell startup!
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._proc: subprocess.Popen | None = None

    def _ensure_started(self) -> bool:
        if not os.path.exists(OCR_SCRIPT_PATH):
            return False
        if self._proc is not None and self._proc.poll() is None:
            return True
        self.stop()
        try:
            proc = subprocess.Popen(
                [
                    "powershell",
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-File",
                    OCR_SCRIPT_PATH,
                    "-Server",
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="ignore",
                bufsize=1,
                creationflags=CREATE_NO_WINDOW,
            )
            ready = proc.stdout.readline() if proc.stdout else ""
            if "___OCR_READY___" in ready:
                self._proc = proc
                return True
            proc.terminate()
        except Exception:
            pass
        return False

    def recognize(self, x: int, y: int, w: int, h: int, invert: bool = False) -> str:
        if w < 20 or h < 10:
            return ""
        with self._lock:
            if not self._ensure_started() or not self._proc or not self._proc.stdin or not self._proc.stdout:
                return ""
            try:
                inv_int = 1 if invert else 0
                self._proc.stdin.write(f"{int(x)} {int(y)} {int(w)} {int(h)} {inv_int}\n")
                self._proc.stdin.flush()
                lines: list[str] = []
                while True:
                    line = self._proc.stdout.readline()
                    if not line:
                        # Worker crashed; restart on next call
                        self.stop()
                        break
                    stripped = line.rstrip("\r\n")
                    if stripped == "___OCR_DONE___":
                        break
                    lines.append(stripped)
                return " ".join(lines).strip()
            except Exception:
                self.stop()
                return ""

    def stop(self):
        if self._proc is not None:
            try:
                if self._proc.stdin:
                    self._proc.stdin.write("QUIT\n")
                    self._proc.stdin.flush()
            except Exception:
                pass
            try:
                self._proc.terminate()
            except Exception:
                pass
            self._proc = None


_OCR_WORKER = PersistentOCRWorker()


def read_text_from_screen(x: int, y: int, w: int, h: int, invert: bool = False) -> str:
    """Capture a screen rectangle and recognize text using the persistent Windows OCR worker (~40ms)."""
    return _OCR_WORKER.recognize(x, y, w, h, invert=invert)


def parse_stack_count(ocr_text: str) -> int | None:
    """
    Parse inventory stack counts like '5|10', '8|10', '30|60', '8 10', or OCR-merged '8110'/'30160'
    (Windows OCR frequently reads '|' as '1' or drops it into a space).
    """
    if not ocr_text:
        return None
    # 1) Explicit separator: 5|10, 30/60, 10I10
    m = re.search(r"(\d{1,3})\s*[|/Il!]\s*(\d{1,3})", ocr_text)
    if m:
        return int(m.group(1))
    # 2) '|' misread as '1' or space before known stack caps (10, 60, 100): e.g. '8110' -> 8, '8 10' -> 8, '30160' -> 30
    m2 = re.search(r"(?<!\d)(\d{1,2})(?:1|\s+)(10|60|100)(?!\d)", ocr_text)
    if m2:
        return int(m2.group(1))
    return None


def find_all_stack_counts(ocr_text: str) -> list[int]:
    """Extract all inventory stack counts in left-to-right order from a row OCR string."""
    if not ocr_text:
        return []
    results: list[int] = []
    for m in re.finditer(r"(?<!\d)(\d{1,2})\s*(?:[|/Il!]\s*\d{1,3}|1(?:10|60|100))(?!\d)", ocr_text):
        results.append(int(m.group(1)))
    return results


def parse_trunk_weight(ocr_text: str) -> tuple[float, float] | None:
    """Parse car trunk weight like '10 / 10 KG' or '0 / 10 KG' from bottom-right of Dual Inventory."""
    if not ocr_text:
        return None
    m = re.search(r"(\d+(?:\.\d+)?)\s*/\s*(\d+(?:\.\d+)?)\s*k?g", ocr_text, re.IGNORECASE)
    if m:
        return float(m.group(1)), float(m.group(2))
    m2 = re.search(r"(\d+(?:\.\d+)?)\s*/\s*(\d+(?:\.\d+)?)", ocr_text)
    if m2:
        return float(m2.group(1)), float(m2.group(2))
    return None


def parse_animal_count(ocr_text: str) -> tuple[int, int] | None:
    """Parse 'สัตว์ 5/5' or '0/5' (including OCR 'O/5') badge from the top-right of Wavevy Farm UI."""
    if not ocr_text:
        return None
    m = re.search(r"([0-6Oo])\s*[/|Il]\s*([1-6])", ocr_text)
    if m:
        raw_cur = "0" if m.group(1) in ("O", "o") else m.group(1)
        cur, mx = int(raw_cur), int(m.group(2))
        if cur <= mx:
            return cur, mx
    return None


def parse_hunger_value(ocr_text: str) -> int | None:
    """Parse hunger integer (0..100) from the HUD hunger badge."""
    if not ocr_text:
        return None
    nums = [int(n) for n in re.findall(r"\b(\d{1,3})\b", ocr_text) if 0 <= int(n) <= 100]
    if not nums:
        return None
    return nums[0]


def read_hunger_arc_percent(x: int, y: int, w: int, h: int) -> int | None:
    """
    Measure hunger % (0..100) directly from the circular blue progress ring
    around the white food icon inside (x, y, w, h).
    Uses a single BitBlt screenshot (~2ms!) instead of ~500 slow DWM GetPixel calls.
    """
    if w < 30 or h < 30:
        return None
    if HAS_CV2 and ImageGrab is not None and np is not None:
        try:
            ix, iy, iw, ih = int(x), int(y), int(w), int(h)
            shot = ImageGrab.grab(bbox=(ix, iy, ix + iw, iy + ih), all_screens=True)
            arr = np.array(shot)
            hh, hw = arr.shape[:2]
            # 1) Dark HUD circle centroid (brightness < 45) — immune to white snow outside the circle
            sub = arr[4:max(5, int(ih * 0.82)), 4:max(5, iw - 4)].astype(np.int32)
            dark_mask = ((sub[:, :, 0] + sub[:, :, 1] + sub[:, :, 2]) < 135)
            ys_d, xs_d = np.where(dark_mask)
            if len(xs_d) < 40:
                return None
            cx = float(np.mean(xs_d)) + 4.0
            cy = float(np.mean(ys_d)) + 4.0

            # 1.5) Refine center using white rice-bowl icon strictly within 11px of dark center
            rx0, rx1 = max(0, int(round(cx - 11))), min(hw, int(round(cx + 12)))
            ry0, ry1 = max(0, int(round(cy - 11))), min(hh, int(round(cy + 12)))
            patch = arr[ry0:ry1, rx0:rx1]
            w_mask = (patch[:, :, 0] > 195) & (patch[:, :, 1] > 195) & (patch[:, :, 2] > 195)
            ys_w, xs_w = np.where(w_mask)
            if len(xs_w) < 6:
                return None
            cx = float(np.mean(xs_w)) + rx0
            cy = float(np.mean(ys_w)) + ry0

            # Verify dark circular HUD interior around icon
            dark_ring = 0
            total_ring = 0
            for deg in range(0, 360, 30):
                rad = math.radians(deg)
                px = int(round(cx + 10 * math.sin(rad)))
                py = int(round(cy - 10 * math.cos(rad)))
                if 0 <= px < hw and 0 <= py < hh:
                    total_ring += 1
                    r, g, b = int(arr[py, px, 0]), int(arr[py, px, 1]), int(arr[py, px, 2])
                    if ((r + g + b) / 3.0) < 60:
                        dark_ring += 1
            if total_ring < 6 or (dark_ring / total_ring) < 0.55:
                return None

            # 2) High-precision 360-degree polar scan right on the ring centerline (r=13.0px)
            # Completely avoids outer decorative blue water-splash droplets (r>=17px) -> accurate within 0-1%!
            filled = 0
            for deg in range(360):
                rad = math.radians(deg)
                px = int(round(cx + 13.0 * math.sin(rad)))
                py = int(round(cy - 13.0 * math.cos(rad)))
                if 0 <= px < hw and 0 <= py < hh:
                    r, g, b = int(arr[py, px, 0]), int(arr[py, px, 1]), int(arr[py, px, 2])
                    if b > 140 and r < 95 and (b - r) > 75:
                        filled += 1
            return max(0, min(100, int(round(filled / 3.6))))
        except Exception:
            pass
    hdc = user32.GetDC(0)
    try:
        # 1) Locate the dark HUD circle centroid first (brightness < 45) so bright white snow
        # outside the circle NEVER pulls the center off-target!
        dx_sum = 0.0
        dy_sum = 0.0
        dc = 0
        x0, x1 = int(x + 4), int(x + w - 4)
        y0, y1 = int(y + 4), int(y + int(h * 0.82))
        for py in range(y0, y1, 2):
            for px in range(x0, x1, 2):
                cref = gdi32.GetPixel(hdc, px, py)
                if cref == -1 or cref == 0xFFFFFFFF:
                    continue
                r = cref & 0xFF
                g = (cref >> 8) & 0xFF
                b = (cref >> 16) & 0xFF
                if ((r + g + b) / 3.0) < 45:
                    dx_sum += px
                    dy_sum += py
                    dc += 1
        if dc < 20:
            return None
        cx = dx_sum / dc
        cy = dy_sum / dc

        # 1.5) Refine center using ONLY the white rice-bowl icon pixels strictly inside the dark circle (<= 11px)
        wx = 0.0
        wy = 0.0
        wc = 0
        rx0, rx1 = int(round(cx - 11)), int(round(cx + 11))
        ry0, ry1 = int(round(cy - 11)), int(round(cy + 11))
        for py in range(ry0, ry1 + 1, 2):
            for px in range(rx0, rx1 + 1, 2):
                cref = gdi32.GetPixel(hdc, px, py)
                if cref == -1 or cref == 0xFFFFFFFF:
                    continue
                r = cref & 0xFF
                g = (cref >> 8) & 0xFF
                b = (cref >> 16) & 0xFF
                if r > 195 and g > 195 and b > 195:
                    wx += px
                    wy += py
                    wc += 1
        if wc < 4:
            return None
        cx = wx / wc
        cy = wy / wc

        # Verify dark circular HUD interior around the food icon (prevents reading white browser/desktop as 0%)
        dark_ring = 0
        total_ring = 0
        for deg in range(0, 360, 30):
            rad = math.radians(deg)
            px = int(round(cx + 10 * math.sin(rad)))
            py = int(round(cy - 10 * math.cos(rad)))
            cref = gdi32.GetPixel(hdc, px, py)
            if cref == -1 or cref == 0xFFFFFFFF:
                continue
            r = cref & 0xFF
            g = (cref >> 8) & 0xFF
            b = (cref >> 16) & 0xFF
            total_ring += 1
            if ((r + g + b) / 3.0) < 60:
                dark_ring += 1
        if total_ring < 6 or (dark_ring / total_ring) < 0.55:
            return None

        # 2) Probe 100 angular bins (3.6 deg each) around (cx, cy) strictly inside the ring track
        # (radii 13..19 avoids outer decorative blue water-splash droplets at r>=21)
        filled = 0
        radii = (13, 15, 17, 19)
        for b_idx in range(100):
            rad = math.radians(b_idx * 3.6)
            sin_r = math.sin(rad)
            cos_r = math.cos(rad)
            for rad_px in radii:
                px = int(round(cx + rad_px * sin_r))
                py = int(round(cy - rad_px * cos_r))
                cref = gdi32.GetPixel(hdc, px, py)
                if cref == -1 or cref == 0xFFFFFFFF:
                    continue
                r = cref & 0xFF
                g = (cref >> 8) & 0xFF
                b = (cref >> 16) & 0xFF
                if b > 140 and r < 95 and (b - r) > 75:
                    filled += 1
                    break
        # Subtract 2% to compensate for the rounded stroke end-caps of the arc
        return max(0, filled - 2)
    finally:
        user32.ReleaseDC(0, hdc)


def is_buy_btn_bright(x: int, y: int) -> bool:
    """
    Detect the glowing bright cyan-blue 'ซื้อ' button (visible whenever farm < 5/5).
    When full (5/5), the button is dim muted teal 'เต็มแล้ว' (B < 150).
    """
    hdc = user32.GetDC(0)
    hits = 0
    try:
        for dx in (-16, -8, 0, 8, 16):
            cref = gdi32.GetPixel(hdc, int(x + dx), int(y))
            if cref == -1 or cref == 0xFFFFFFFF:
                continue
            r = cref & 0xFF
            g = (cref >> 8) & 0xFF
            b = (cref >> 16) & 0xFF
            if b > 175 and g > 125:
                hits += 1
    finally:
        user32.ReleaseDC(0, hdc)
    return hits >= 2


def is_charolais_icon(ov_x: int, ov_w: int, ctrl_y: int) -> bool:
    """
    Detect the bright cream-white Charolais cow icon to the left of the breed name
    (fast pixel fallback when Windows OCR returns empty on small white-on-dark text).
    """
    hdc = user32.GetDC(0)
    hits = 0
    try:
        x0 = int(ov_x + 0.045 * ov_w)
        x1 = int(ov_x + 0.088 * ov_w)
        y0 = int(ctrl_y - 0.022 * ov_w)
        y1 = int(ctrl_y + 0.022 * ov_w)
        for py in range(y0, y1, 3):
            for px in range(x0, x1, 3):
                cref = gdi32.GetPixel(hdc, px, py)
                if cref == -1 or cref == 0xFFFFFFFF:
                    continue
                r = cref & 0xFF
                g = (cref >> 8) & 0xFF
                b = (cref >> 16) & 0xFF
                if r > 175 and g > 160 and b > 130 and r >= b:
                    hits += 1
    finally:
        user32.ReleaseDC(0, hdc)
    return hits >= 5


_TEMPLATE_CACHE: dict[str, object] = {}


def _load_template(name: str):
    if not HAS_CV2:
        return None
    if name in _TEMPLATE_CACHE:
        return _TEMPLATE_CACHE[name]
    path = os.path.join(TEMPLATES_DIR, name)
    if not os.path.exists(path):
        return None
    try:
        # Unicode-safe image load on Windows
        data = np.fromfile(path, dtype=np.uint8)
        img = cv2.imdecode(data, cv2.IMREAD_COLOR)
        _TEMPLATE_CACHE[name] = img
        return img
    except Exception:
        return None


def find_template_in_rect(
    template_name: str, x: int, y: int, w: int, h: int, threshold: float = 0.65
) -> tuple[int, int, float] | None:
    """
    Multi-scale OpenCV template match inside screen rect (x, y, w, h).
    Returns (abs_center_x, abs_center_y, confidence) or None.
    Fast (~15ms), zero OCR dependency!
    """
    if not HAS_CV2 or w < 30 or h < 30:
        return None
    tpl = _load_template(template_name)
    if tpl is None:
        return None
    try:
        shot = ImageGrab.grab(bbox=(int(x), int(y), int(x + w), int(y + h)), all_screens=True)
        hay = cv2.cvtColor(np.array(shot), cv2.COLOR_RGB2BGR)
        hh, hw = hay.shape[:2]
        th, tw = tpl.shape[:2]
        best_val = -1.0
        best_center: tuple[int, int] | None = None
        for scale in (0.80, 0.90, 1.0, 1.10, 1.25):
            nw, nh = int(tw * scale), int(th * scale)
            if nw < 16 or nh < 16 or nw >= hw or nh >= hh:
                continue
            resized = tpl if scale == 1.0 else cv2.resize(tpl, (nw, nh), interpolation=cv2.INTER_AREA)
            res = cv2.matchTemplate(hay, resized, cv2.TM_CCOEFF_NORMED)
            _min_v, max_v, _min_loc, max_loc = cv2.minMaxLoc(res)
            if max_v > best_val:
                best_val = float(max_v)
                best_center = (int(x + max_loc[0] + nw // 2), int(y + max_loc[1] + nh // 2))
        if best_center is not None and best_val >= threshold:
            return (best_center[0], best_center[1], best_val)
    except Exception:
        pass
    return None


def read_trunk_bar_ratio(fivem_hwnd) -> float | None:
    """
    1ms pixel check of the 20-segment glowing cyan capacity bar at the bottom-right
    of WAVEVY Dual Trunk UI (x=0.785..0.900, y=0.938). Returns 0.0..1.0 (e.g. 1.0 = 10/10 KG FULL).
    """
    frect = get_window_rect(fivem_hwnd)
    if not frect:
        return None
    fx, fy, fw, fh = frect
    y_mid = int(fy + fh * 0.938)
    x_start = fx + fw * 0.785
    x_end = fx + fw * 0.900
    hdc = user32.GetDC(0)
    filled = 0
    try:
        for i in range(20):
            px = int(round(x_start + (x_end - x_start) * (i / 19.0)))
            hit = False
            for dy in (-3, 0, 3):
                cref = gdi32.GetPixel(hdc, px, y_mid + dy)
                if cref == -1 or cref == 0xFFFFFFFF:
                    continue
                r = cref & 0xFF
                g = (cref >> 8) & 0xFF
                b = (cref >> 16) & 0xFF
                if b > 155 and g > 115 and r < 95:
                    hit = True
                    break
            if hit:
                filled += 1
    finally:
        user32.ReleaseDC(0, hdc)
    return filled / 20.0


def is_car_ready(car_x: int, car_y: int) -> str:
    """
    Check the status badge of a Garage vehicle card around (car_x, car_y).
    Wide vertical scan (-220..+40) works whether the user calibrated the top, middle, or bottom of the card!
    Returns 'ready' (cyan 'พร้อมใช้งาน'), 'not_ready' (red 'ไม่พร้อมใช้งาน'), or 'unknown'.
    """
    hdc = user32.GetDC(0)
    cyan_hits = 0
    red_hits = 0
    try:
        for dy in range(-220, 40, 4):
            for dx in range(-40, 140, 4):
                cref = gdi32.GetPixel(hdc, int(car_x + dx), int(car_y + dy))
                if cref == -1 or cref == 0xFFFFFFFF:
                    continue
                r = cref & 0xFF
                g = (cref >> 8) & 0xFF
                b = (cref >> 16) & 0xFF
                if b > 155 and g > 120 and r < 95:
                    cyan_hits += 1
                elif r > 125 and g < 75 and b < 85:
                    red_hits += 1
    finally:
        user32.ReleaseDC(0, hdc)
    if red_hits >= 4 and red_hits > cyan_hits:
        return "not_ready"
    if cyan_hits >= 3:
        return "ready"
    return "unknown"


def has_item_in_slot(cx: int, cy: int) -> bool:
    """
    Fast, zero-false-positive pixel check (~2ms) to verify whether an inventory slot at (cx, cy)
    contains a real item card by checking white text pixels in BOTH the top stack-count band
    (e.g. '6|10') and bottom item-name band (e.g. 'ข้าวหน้า...').
    Wide vertical tolerance (-58..-18 and +18..+62) works even if Slot 1 calibration is slightly off-center.
    """
    hdc = user32.GetDC(0)
    top_white = 0
    bot_white = 0
    try:
        for dy in range(-58, -16, 2):
            for dx in range(-22, 23, 2):
                cref = gdi32.GetPixel(hdc, int(cx + dx), int(cy + dy))
                if cref == -1 or cref == 0xFFFFFFFF:
                    continue
                if (cref & 0xFF) > 175 and ((cref >> 8) & 0xFF) > 175 and ((cref >> 16) & 0xFF) > 175:
                    top_white += 1
        for dy in range(16, 62, 2):
            for dx in range(-32, 33, 2):
                cref = gdi32.GetPixel(hdc, int(cx + dx), int(cy + dy))
                if cref == -1 or cref == 0xFFFFFFFF:
                    continue
                if (cref & 0xFF) > 175 and ((cref >> 8) & 0xFF) > 175 and ((cref >> 16) & 0xFF) > 175:
                    bot_white += 1
    finally:
        user32.ReleaseDC(0, hdc)
    return top_white >= 2 and bot_white >= 3


def has_item_in_hotbar_slot(cx: int, cy: int) -> bool:
    """
    Tight pixel check strictly inside one 86px-tall WAVEVY Hotbar slot (dy -40..-16 and +16..+40)
    so an empty Slot 1 never accidentally sees Slot 2's top stack count!
    """
    hdc = user32.GetDC(0)
    top_white = 0
    bot_white = 0
    try:
        for dy in range(-40, -16, 2):
            for dx in range(-22, 23, 2):
                cref = gdi32.GetPixel(hdc, int(cx + dx), int(cy + dy))
                if cref == -1 or cref == 0xFFFFFFFF:
                    continue
                if (cref & 0xFF) > 175 and ((cref >> 8) & 0xFF) > 175 and ((cref >> 16) & 0xFF) > 175:
                    top_white += 1
        for dy in range(16, 42, 2):
            for dx in range(-30, 31, 2):
                cref = gdi32.GetPixel(hdc, int(cx + dx), int(cy + dy))
                if cref == -1 or cref == 0xFFFFFFFF:
                    continue
                if (cref & 0xFF) > 175 and ((cref >> 8) & 0xFF) > 175 and ((cref >> 16) & 0xFF) > 175:
                    bot_white += 1
    finally:
        user32.ReleaseDC(0, hdc)
    return top_white >= 2 and bot_white >= 3


def pick_smart_timer_seconds(timers: list[int]) -> int:
    """
    Pick the optimal countdown in seconds from OCR'd slot timers,
    filtering out OCR outlier spikes (e.g. '1:04' misread as '7:04').
    """
    if not timers:
        return 0
    if len(timers) == 1:
        return timers[0]
    med = statistics.median(timers)
    # Reject crazy high OCR outliers (> median + 45s)
    clean = [t for t in timers if t <= med + 45] or timers
    # Only group cows within <=5s of each other; otherwise ALWAYS follow the earliest cow (min)
    # so no cow ever sits hungry waiting for staggered cows!
    if max(clean) - min(clean) <= 5:
        return max(clean) + 1
    return min(clean) + 1


def read_timers_from_screen(x: int, y: int, w: int, h: int) -> list[int]:
    """
    Capture the timer strip above the 5 buttons using Windows built-in OCR
    and return a list of detected countdowns in seconds.
    Handles 'M:SS', 'M.SS', and colon-dropped 'MSS' (e.g. '104' -> 1:04, '044' -> 0:44).
    """
    out = read_text_from_screen(x, y, w, h)
    if not out:
        return []
    timers: list[int] = []
    # 1) Explicit separator: M:SS, M.SS, M;SS
    for m_str, s_str in re.findall(r"(?<!\d)(\d{1,2})\s*[:.;]\s*(\d{2})(?!\d)", out):
        m, s = int(m_str), int(s_str)
        if 0 <= m <= 20 and 0 <= s <= 59:
            total = m * 60 + s
            if 1 <= total <= 1200:
                timers.append(total)
    # 2) Fallback for colon-dropped 3-digit timers (e.g. '102' -> 1:02, '044' -> 0:44), excluding '100%'
    if len(timers) < 2:
        for m_str, s_str in re.findall(r"(?<!\d)([0-9])([0-5]\d)(?!\d|%)", out):
            m, s = int(m_str), int(s_str)
            total = m * 60 + s
            if 5 <= total <= 600:
                timers.append(total)
    return timers


def smart_baseline(samples: list[tuple[int, int, int]]) -> list[tuple[int, int, int]]:
    """
    Use sampled dark button colors as baseline. If any slot is already bright/green
    when calibrated, replace it with the median of the dark slots (or default navy).
    """
    dark = [
        c
        for c in samples
        if ((c[0] + c[1] + c[2]) / 3.0) < 95 and (max(c) - min(c)) < 45
    ]
    if dark:
        fallback = (
            int(statistics.median(c[0] for c in dark)),
            int(statistics.median(c[1] for c in dark)),
            int(statistics.median(c[2] for c in dark)),
        )
    else:
        fallback = (28, 35, 48)

    result = []
    for c in samples:
        if ((c[0] + c[1] + c[2]) / 3.0) < 95 and (max(c) - min(c)) < 45:
            result.append(c)
        else:
            result.append(fallback)
    return result


# ---------------------------------------------------------------------------
# Transparent Overlay Strip (แปะตรงปุ่มทั้ง 5 ช่อง)
# ---------------------------------------------------------------------------
class TargetOverlay:
    HEADER_H = 26

    def __init__(self, master: tk.Tk, on_geometry_changed):
        self.master = master
        self.on_geometry_changed = on_geometry_changed

        self.win = tk.Toplevel(master)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg=TRANSPARENT_KEY)
        self.win.wm_attributes("-transparentcolor", TRANSPARENT_KEY)

        self.x = 460
        self.y = 740
        self.w = 880
        self.h = 68  # HEADER_H + button box height
        self.num_slots = 5
        self.gap_px = 14
        self.locked = False

        # Per-slot visual status: (label, color)
        self.slot_visuals: list[tuple[str, str]] = [("กำลังโต", "#38bdf8")] * 6

        # Drag / resize state
        self._drag_mode: str | None = None
        self._drag_start_x = 0
        self._drag_start_y = 0
        self._orig_geom = (self.x, self.y, self.w, self.h)

        self.canvas = tk.Canvas(
            self.win,
            bg=TRANSPARENT_KEY,
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack(fill="both", expand=True)

        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)

        self._apply_geometry()
        self.redraw()

    def _apply_geometry(self):
        self.win.geometry(f"{int(self.w)}x{int(self.h)}+{int(self.x)}+{int(self.y)}")

    def set_geometry(self, x: int, y: int, w: int, h: int):
        self.x = int(x)
        self.y = int(y)
        self.w = max(180, int(w))
        self.h = max(self.HEADER_H + 26, int(h))
        self._apply_geometry()
        self.redraw()

    def set_num_slots(self, n: int):
        self.num_slots = max(1, min(6, int(n)))
        self.redraw()

    def set_locked(self, locked: bool):
        self.locked = locked
        self.redraw()
        set_click_through(self.win, locked)

    def set_slot_visual(self, idx: int, label: str, color: str):
        if 0 <= idx < len(self.slot_visuals):
            if self.slot_visuals[idx] != (label, color):
                self.slot_visuals[idx] = (label, color)
                self.redraw()

    def get_slot_rects(self) -> list[tuple[int, int, int, int]]:
        """Local canvas rects (x1, y1, x2, y2) for each slot box."""
        n = self.num_slots
        pad_x = 4
        gap = self.gap_px if n > 1 else 0
        total_w = max(40, self.w - pad_x * 2 - gap * (n - 1))
        box_w = total_w / n
        y1 = self.HEADER_H + 2
        y2 = self.h - 3
        rects = []
        for i in range(n):
            bx1 = int(round(pad_x + i * (box_w + gap)))
            bx2 = int(round(bx1 + box_w))
            rects.append((bx1, y1, bx2, y2))
        return rects

    def get_timer_scan_rect(self) -> tuple[int, int, int, int]:
        """Screen rect (x, y, w, h) covering the 'หิวใน M:SS' row above the 5 buttons."""
        btn_y = self.y + self.HEADER_H + 2
        box_h = max(24, self.h - self.HEADER_H - 5)
        scan_y = btn_y - int(box_h * 3.2)
        scan_h = int(box_h * 2.6)
        return (int(self.x), int(scan_y), int(self.w), int(scan_h))

    def get_farm_controls(self, shrunk: bool = False) -> dict:
        """
        Compute proportional coordinates of Wavevy Farm UI controls
        relative to the 5-button overlay (ov_x, btn_top, ov_w).
        When the farm is empty (0/5), the panel shrinks vertically so the top bar sits lower.
        """
        w = max(200, int(self.w))
        btn_top = int(self.y + self.HEADER_H)
        panel_top = btn_top - int((0.235 if shrunk else 0.375) * w)
        ctrl_y = panel_top + int(0.100 * w)
        return {
            "prev_btn": (int(self.x + 0.018 * w), ctrl_y),
            "next_btn": (int(self.x + 0.245 * w), ctrl_y),
            "buy_btn": (int(self.x + 0.308 * w), ctrl_y),
            "close_btn": (int(self.x + 0.983 * w), int(panel_top + (0.024 if shrunk else 0.036) * w)),
            "breed_rect": (
                int(self.x + 0.090 * w),
                int(ctrl_y - 0.036 * w),
                int(0.145 * w),
                int(0.072 * w),
            ),
            "count_rect": (
                int(self.x + 0.73 * w),
                int(panel_top + 0.018 * w),
                int(0.15 * w),
                int(0.058 * w),
            ),
        }

    def get_screen_centers(self) -> list[tuple[int, int]]:
        """Absolute screen center (x, y) of each slot box."""
        centers = []
        for x1, y1, x2, y2 in self.get_slot_rects():
            cx = self.x + (x1 + x2) // 2
            cy = self.y + (y1 + y2) // 2
            centers.append((cx, cy))
        return centers

    def redraw(self):
        c = self.canvas
        c.delete("all")

        # Top drag header (only visible when unlocked)
        if not self.locked:
            c.create_rectangle(
                2, 2, self.w - 2, self.HEADER_H - 2,
                fill="#0f172a", outline="#38bdf8", width=1,
            )
            c.create_text(
                10, self.HEADER_H // 2,
                text="✥ ลากแถบนี้วางทับปุ่ม 'กำลังโต'  |  ลากมุมขวาล่าง ◢ เพื่อยืดให้ตรงทุกช่อง",
                anchor="w",
                fill="#e0f2fe",
                font=("Segoe UI", 9, "bold"),
            )

        rects = self.get_slot_rects()
        for i, (x1, y1, x2, y2) in enumerate(rects):
            if self.locked:
                label, color = self.slot_visuals[i]
                width = 2
            else:
                label, color = f"ช่อง {i + 1}", "#38bdf8"
                width = 2

            # Hollow frame (center stays TRANSPARENT_KEY so game button shows cleanly!)
            c.create_rectangle(x1, y1, x2, y2, outline=color, width=width, fill=TRANSPARENT_KEY)

            # Corner accents for sleek HUD feel
            cl = 8
            for px, py, dx, dy in (
                (x1, y1, cl, cl),
                (x2, y1, -cl, cl),
                (x1, y2, cl, -cl),
                (x2, y2, -cl, -cl),
            ):
                c.create_line(px, py, px + dx, py, fill=color, width=3)
                c.create_line(px, py, px, py + dy, fill=color, width=3)

            # Small pill tag sitting on the top border (never blocks button center)
            tag_text = f"#{i + 1} {label}" if self.locked else f"#{i + 1}"
            tag_w = max(28, len(tag_text) * 6 + 10)
            c.create_rectangle(x1 + 4, y1 - 9, x1 + 4 + tag_w, y1 + 5, fill="#0f172a", outline=color, width=1)
            c.create_text(
                x1 + 4 + tag_w // 2, y1 - 2,
                text=tag_text,
                fill=color,
                font=("Segoe UI", 7, "bold"),
            )

        # Resize grip at bottom-right when unlocked
        if not self.locked:
            gx, gy = self.w - 3, self.h - 3
            c.create_polygon(
                gx, gy, gx - 16, gy, gx, gy - 16,
                fill="#38bdf8", outline="#0f172a",
            )

    def _on_press(self, event):
        if self.locked:
            return
        self._drag_start_x = event.x_root
        self._drag_start_y = event.y_root
        self._orig_geom = (self.x, self.y, self.w, self.h)

        # Bottom-right 22x22 corner = resize; anywhere else = move
        if event.x >= self.w - 22 and event.y >= self.h - 22:
            self._drag_mode = "resize"
        else:
            self._drag_mode = "move"

    def _on_drag(self, event):
        if self.locked or not self._drag_mode:
            return
        dx = event.x_root - self._drag_start_x
        dy = event.y_root - self._drag_start_y
        ox, oy, ow, oh = self._orig_geom

        if self._drag_mode == "move":
            self.x = ox + dx
            self.y = oy + dy
        elif self._drag_mode == "resize":
            self.w = max(200, ow + dx)
            self.h = max(self.HEADER_H + 26, min(140, oh + dy))

        self._apply_geometry()
        self.redraw()

    def _on_release(self, _event):
        if self._drag_mode:
            self._drag_mode = None
            self.on_geometry_changed()


# ---------------------------------------------------------------------------
# Mini Draggable Overlay for Hunger HUD Number (ลากไปแปะทับตัวเลขความหิว)
# ---------------------------------------------------------------------------
class HungerOverlay:
    HEADER_H = 18

    def __init__(self, master: tk.Tk, on_moved):
        self.master = master
        self.on_moved = on_moved

        self.win = tk.Toplevel(master)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg=TRANSPARENT_KEY)
        self.win.wm_attributes("-transparentcolor", TRANSPARENT_KEY)

        self.x = 120
        self.y = 950
        self.w = 66
        self.h = 72
        self.locked = False
        self.visible = False
        self.last_val: int | None = None

        self._drag_x = 0
        self._drag_y = 0
        self._orig = (0, 0)

        self.canvas = tk.Canvas(
            self.win,
            bg=TRANSPARENT_KEY,
            highlightthickness=0,
            bd=0,
            cursor="fleur",
        )
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)

        self._apply_geometry()
        self.redraw()
        self.win.withdraw()

    def set_visible(self, visible: bool):
        self.visible = visible
        if visible:
            self.win.deiconify()
            self.win.attributes("-topmost", True)
            if self.locked:
                set_click_through(self.win, True)
        else:
            self.win.withdraw()

    def set_geometry(self, x: int, y: int, w: int = 66, h: int = 72):
        self.x = int(x)
        self.y = int(y)
        self.w = max(56, int(w))
        self.h = max(66, int(h))
        self._apply_geometry()
        self.redraw()

    def _apply_geometry(self):
        self.win.geometry(f"{self.w}x{self.h}+{self.x}+{self.y}")

    def set_locked(self, locked: bool):
        self.locked = locked
        set_click_through(self.win, locked)
        self.canvas.config(cursor="arrow" if locked else "fleur")
        self.redraw()

    def set_value(self, val: int | None):
        self.last_val = val
        self.redraw()

    def get_scan_rect(self) -> tuple[int, int, int, int]:
        return (int(self.x + 2), int(self.y + self.HEADER_H), int(self.w - 4), int(self.h - self.HEADER_H - 2))

    def redraw(self):
        c = self.canvas
        c.delete("all")
        w, h = self.w, self.h
        hh = self.HEADER_H
        col = "#f97316" if (self.last_val is None or self.last_val > 10) else "#ef4444"
        lbl = f"หิว {self.last_val}%" if self.last_val is not None else "หิว"
        c.create_rectangle(1, 1, w - 2, hh - 1, fill="#0f172a", outline=col, width=1)
        c.create_text(w // 2, hh // 2, text=lbl, fill=col, font=("Segoe UI", 8, "bold"))
        c.create_rectangle(2, hh + 1, w - 3, h - 3, outline=col, width=2, fill=TRANSPARENT_KEY)

    def _on_press(self, event):
        if self.locked:
            return
        self._drag_x = event.x_root
        self._drag_y = event.y_root
        self._orig = (self.x, self.y)

    def _on_drag(self, event):
        if self.locked:
            return
        self.x = self._orig[0] + (event.x_root - self._drag_x)
        self.y = self._orig[1] + (event.y_root - self._drag_y)
        self._apply_geometry()

    def _on_release(self, _event):
        if not self.locked:
            self.on_moved()


# ---------------------------------------------------------------------------
# Color-Agnostic Circular Fishing Skill-Check Detector (60-100 FPS)
# ---------------------------------------------------------------------------
_FISH_ANGLES_RAD = (
    np.deg2rad(np.arange(360, dtype=np.float32)) if np is not None else None
)
_FISH_COS = np.cos(_FISH_ANGLES_RAD) if _FISH_ANGLES_RAD is not None else None
_FISH_SIN = np.sin(_FISH_ANGLES_RAD) if _FISH_ANGLES_RAD is not None else None


def _find_circular_runs(mask: "np.ndarray") -> list[tuple[int, int]]:
    """
    Find contiguous True runs on a 360-degree circular boolean mask.
    Returns list of (start_deg, length_deg) tuples, handling 0/360 wrap-around.
    """
    if not bool(np.any(mask)):
        return []
    if bool(np.all(mask)):
        return [(0, 360)]
    doubled = np.concatenate([mask, mask])
    runs: list[tuple[int, int]] = []
    # Find first False so we start cleanly outside any wrapped run
    first_false = int(np.argmin(mask))
    i = first_false
    end = first_false + 360
    while i < end:
        if doubled[i]:
            j = i
            while j < end and doubled[j]:
                j += 1
            runs.append((i % 360, j - i))
            i = j
        else:
            i += 1
    return runs


def is_fishing_panel_visible(fivem_hwnd: int) -> bool:
    """
    Fast ~2ms BitBlt check for the 'WAVEVY CITY FISHING SYSTEM' panel on the bottom-left of FiveM:
    checks dark navy card + glowing cyan EXP bar + bright white header in x=0.018..0.153, y=0.53..0.78.
    """
    if not (HAS_CV2 and ImageGrab is not None and np is not None and fivem_hwnd):
        return False
    frect = get_window_rect(fivem_hwnd)
    if not frect:
        return False
    fx, fy, fw, fh = frect
    x0 = int(fx + fw * 0.018)
    y0 = int(fy + fh * 0.53)
    w = max(80, int(fw * 0.135))
    h = max(80, int(fh * 0.25))
    try:
        shot = ImageGrab.grab(bbox=(x0, y0, x0 + w, y0 + h), all_screens=True)
        arr = np.array(shot)
        # 1) Dark navy card interior (>=55% dark pixels)
        dark_ratio = float(np.count_nonzero(np.max(arr, axis=2) < 62)) / max(1, arr.shape[0] * arr.shape[1])
        # 2) Glowing cyan EXP bar / header in upper half (night water never has bright cyan here!)
        top_half = arr[: max(1, arr.shape[0] // 2), :, :]
        cyan_px = int(
            np.count_nonzero((top_half[:, :, 2] > 165) & (top_half[:, :, 1] > 125) & (top_half[:, :, 0] < 95))
        )
        # 3) White 'FISHING SYSTEM' title pixels in top third
        top_third = arr[: max(1, arr.shape[0] // 3), :, :]
        white_px = int(
            np.count_nonzero((top_third[:, :, 0] > 180) & (top_third[:, :, 1] > 180) & (top_third[:, :, 2] > 180))
        )
        return dark_ratio >= 0.55 and cyan_px >= 25 and white_px >= 35
    except Exception:
        return False


def _parse_bait_number(ocr_text: str) -> int | None:
    """Extract the bait count integer from the 'YOUR BALANCE / เหยื่อตกปลา > NNN' OCR band."""
    if not ocr_text:
        return None
    txt = ocr_text
    idx = txt.upper().find("BALANCE")
    segment = txt[idx + 7 :] if idx != -1 else txt
    nums = re.findall(r"(?<![xX×])\b(\d{1,5})\b", segment)
    if nums:
        return int(nums[-1])
    if idx != -1:
        nums_all = re.findall(r"(?<![xX×])\b(\d{1,5})\b", txt)
        if nums_all:
            return int(nums_all[-1])
    return None


def read_fishing_bait_count(fivem_hwnd: int) -> int | None:
    """
    Read the actual bait count ('เหยื่อตกปลา > 268') directly from the FISHING SYSTEM panel
    using the persistent Windows WinRT OCR worker (~40ms).
    Returns an int (e.g. 268, 0) when readable, or None if panel is closed / unreadable.
    """
    if not fivem_hwnd or not is_fishing_panel_visible(fivem_hwnd):
        return None
    frect = get_window_rect(fivem_hwnd)
    if not frect:
        return None
    fx, fy, fw, fh = frect
    x0 = int(fx + fw * 0.018)
    y0 = int(fy + fh * 0.745)
    w = max(80, int(fw * 0.152))
    h = max(36, int(fh * 0.082))
    try:
        txt = read_text_from_screen(x0, y0, w, h, invert=False)
        val = _parse_bait_number(txt)
        if val is not None:
            return val
        txt_inv = read_text_from_screen(x0, y0, w, h, invert=True)
        return _parse_bait_number(txt_inv)
    except Exception:
        return None


def _angle_in_arc(angle: float, start: float, length: float, margin: float = 0.0) -> bool:
    """Return True if angle (0..360) lies inside circular arc [start+margin, start+length-margin]."""
    eff_len = length - 2.0 * margin
    if eff_len <= 0:
        eff_len = length
        margin = 0.0
    offset = (angle - (start + margin)) % 360.0
    return offset <= eff_len


def _log_fishing_event(record: dict, miss_shot=None):
    """Append fishing color/hit/miss telemetry to fishing_log.jsonl and save PNG on miss."""
    try:
        record["ts"] = time.strftime("%Y-%m-%d %H:%M:%S")
        if miss_shot is not None:
            os.makedirs(MISSED_WHEELS_DIR, exist_ok=True)
            fname = f"miss_{time.strftime('%Y%m%d_%H%M%S')}.png"
            fpath = os.path.join(MISSED_WHEELS_DIR, fname)
            miss_shot.save(fpath)
            record["snapshot"] = fname
            # Keep max 30 latest missed snapshots
            existing = sorted(
                f for f in os.listdir(MISSED_WHEELS_DIR) if f.endswith(".png")
            )
            for old in existing[:-30]:
                try:
                    os.remove(os.path.join(MISSED_WHEELS_DIR, old))
                except Exception:
                    pass
        with open(FISHING_LOG_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    except Exception:
        pass


def auto_locate_fishing_wheel(fivem_hwnd: int) -> tuple[int, int, int] | None:
    """
    Automatically locate the Wavevy fishing skill-check circle (cx, cy, radius)
    anywhere near the center of the FiveM window — zero manual circle alignment needed!
    Detects the signature teal-cyan ring (~[54,94,108]) + dark interior + white 'SPACE' text.
    """
    if not (HAS_CV2 and cv2 is not None and ImageGrab is not None and np is not None and fivem_hwnd):
        return None
    frect = get_window_rect(fivem_hwnd)
    if not frect:
        return None
    fx, fy, fw, fh = frect
    x0 = int(fx + fw * 0.30)
    y0 = int(fy + fh * 0.30)
    w = max(120, int(fw * 0.40))
    h = max(120, int(fh * 0.40))
    try:
        shot = ImageGrab.grab(bbox=(x0, y0, x0 + w, y0 + h), all_screens=True)
        rgb = np.array(shot, dtype=np.float32)
    except Exception:
        return None

    hh, hw = rgb.shape[:2]
    if hh < 60 or hw < 60:
        return None

    r_ch = rgb[:, :, 0]
    g_ch = rgb[:, :, 1]
    b_ch = rgb[:, :, 2]
    teal = (
        (b_ch >= 75.0) & (b_ch <= 165.0)
        & (g_ch >= 65.0) & (g_ch <= 155.0)
        & (r_ch >= 20.0) & (r_ch <= 95.0)
        & (b_ch >= r_ch + 20.0)
        & (g_ch >= r_ch + 12.0)
        & (np.abs(b_ch - g_ch) <= 35.0)
    )
    if int(np.count_nonzero(teal)) < 60:
        return None

    mask_u8 = cv2.GaussianBlur((teal.astype(np.uint8) * 255), (5, 5), 1.2)
    min_r = max(24, int(fh * 0.042))
    max_r = max(min_r + 12, int(fh * 0.125))
    circles = cv2.HoughCircles(
        mask_u8,
        cv2.HOUGH_GRADIENT,
        dp=1.2,
        minDist=36,
        param1=80,
        param2=16,
        minRadius=min_r,
        maxRadius=max_r,
    )
    if circles is None or len(circles[0]) == 0:
        return None

    best_cand: tuple[float, int, int, int] | None = None
    cos72 = _FISH_COS[::5]
    sin72 = _FISH_SIN[::5]
    cos36 = _FISH_COS[::10]
    sin36 = _FISH_SIN[::10]

    for ccx, ccy, cr in circles[0][:8]:
        ccx_f, ccy_f, cr_f = float(ccx), float(ccy), float(cr)
        if ccx_f - cr_f < 2 or ccx_f + cr_f >= hw - 2 or ccy_f - cr_f < 2 or ccy_f + cr_f >= hh - 2:
            continue

        # 1) Verify teal ring coverage along circumference (real wheel has ~70-88% teal ring)
        hits = np.zeros(len(cos72), dtype=bool)
        for rr in (cr_f * 0.96, cr_f, cr_f * 1.04):
            xs = np.clip(np.round(ccx_f + rr * cos72).astype(int), 0, hw - 1)
            ys = np.clip(np.round(ccy_f + rr * sin72).astype(int), 0, hh - 1)
            hits |= teal[ys, xs]
        teal_cov = float(np.count_nonzero(hits)) / float(len(cos72))
        if teal_cov < 0.42:
            continue

        # 2) Verify dark interior circle
        ixs = np.clip(np.round(ccx_f + 0.56 * cr_f * cos36).astype(int), 0, hw - 1)
        iys = np.clip(np.round(ccy_f + 0.56 * cr_f * sin36).astype(int), 0, hh - 1)
        inner_pix = rgb[iys, ixs]
        dark_cov = float(np.count_nonzero(np.max(inner_pix, axis=1) < 88.0)) / float(len(cos36))
        if dark_cov < 0.68:
            continue

        # 3) Verify crisp white 'SPACE' text at center
        tx0 = max(0, int(ccx_f - 0.42 * cr_f))
        tx1 = min(hw, int(ccx_f + 0.42 * cr_f))
        ty0 = max(0, int(ccy_f - 0.20 * cr_f))
        ty1 = min(hh, int(ccy_f + 0.20 * cr_f))
        c_rgb = rgb[ty0:ty1, tx0:tx1]
        c_max = np.max(c_rgb, axis=2)
        c_min = np.min(c_rgb, axis=2)
        white_px = int(np.count_nonzero((c_max >= 195.0) & ((c_max - c_min) < 42.0)))
        if white_px < 20 or white_px > 400:
            continue

        score = teal_cov + 0.5 * dark_cov
        if best_cand is None or score > best_cand[0]:
            best_cand = (score, int(x0 + round(ccx_f)), int(y0 + round(ccy_f)), int(round(cr_f)))

    if best_cand is None:
        return None
    return (best_cand[1], best_cand[2], best_cand[3])


def detect_fishing_wheel(
    cx: int,
    cy: int,
    radius: int,
    sat_thresh: int = 125,
    need_target: bool = True,
    debug_out: dict | None = None,
    prev_rgb: "np.ndarray | None" = None,
    prev_needle_hint: float | None = None,
    prefer_motion: bool = False,
) -> tuple[bool, float | None, tuple[float, float] | None, "np.ndarray | None"]:
    """
    Universal dual-mode detector for circular fishing skill-check wheels:
    - Static RGB-distance detector for bright/pastel/colored needles & target arcs
    - Frame-to-frame motion detector (|rgb - prev_rgb| across 0.48R..1.14R) fallback
      so even ultra-dark charcoal/maroon/black needles (same brightness as the dark
      wheel interior!) are tracked accurately!
    """
    if not (ImageGrab is not None and np is not None and _FISH_COS is not None):
        return (False, None, None, None)

    R = max(24, int(radius))
    pad = int(R * 1.18) + 6
    x0, y0 = int(cx - pad), int(cy - pad)
    x1, y1 = int(cx + pad), int(cy + pad)

    try:
        shot = ImageGrab.grab(bbox=(x0, y0, x1, y1), all_screens=True)
        rgb = np.array(shot, dtype=np.float32)
    except Exception:
        return (False, None, None, None)

    hh, hw = rgb.shape[:2]
    if hh < 20 or hw < 20:
        return (False, None, None, None)

    lcx, lcy = pad, pad

    # 1) Strict wheel-visibility check (prevents daytime snowy dock from faking a wheel!):
    #    Real wheel: 25..360 white 'SPACE' pixels, >=72% dark interior, median interior <=68.
    cx0 = max(0, int(lcx - 0.42 * R))
    cx1 = min(hw, int(lcx + 0.42 * R))
    cy0 = max(0, int(lcy - 0.20 * R))
    cy1 = min(hh, int(lcy + 0.20 * R))
    center_rgb = rgb[cy0:cy1, cx0:cx1]
    c_max = np.max(center_rgb, axis=2)
    c_min = np.min(center_rgb, axis=2)
    white_px = int(np.count_nonzero((c_max >= 195.0) & ((c_max - c_min) < 42.0)))
    if white_px < 25 or white_px > 380:
        return (False, None, None, None)

    inner_radii = np.linspace(0.46 * R, 0.70 * R, 10)
    bg_samples = [
        rgb[
            np.clip(np.round(lcy + r * _FISH_SIN[::6]).astype(int), 0, hh - 1),
            np.clip(np.round(lcx + r * _FISH_COS[::6]).astype(int), 0, hw - 1),
        ]
        for r in inner_radii[::3]
    ]
    bg_stack = np.vstack(bg_samples)
    dark_ratio = float(np.count_nonzero(np.max(bg_stack, axis=1) < 85.0)) / max(1, len(bg_stack))
    if dark_ratio < 0.72:
        return (False, None, None, None)
    med_in = np.median(bg_stack, axis=0)
    if float(np.max(med_in)) > 68.0:
        return (False, None, None, None)

    # 2) Universal needle detection on 0.68R .. 0.82R (COMPLETELY outside 'SPACE' and
    #    completely below the '5..0' countdown digit so 5->4->3->0 never fakes needle=88 deg
    #    and never blocks the motion-diff fallback for ultra-dark maroon/burgundy needles!)
    needle_radii = np.linspace(0.68 * R, 0.82 * R, 9)
    needle_score = np.zeros(360, dtype=np.int16)
    for r in needle_radii:
        xs = np.clip(np.round(lcx + r * _FISH_COS).astype(int), 0, hw - 1)
        ys = np.clip(np.round(lcy + r * _FISH_SIN).astype(int), 0, hh - 1)
        pix = rgb[ys, xs]
        d = np.sum(np.abs(pix - med_in), axis=1)
        chroma = np.max(pix, axis=1) - np.min(pix, axis=1)
        is_needle_px = ((d >= 26.0) & (chroma >= 14.0)) | (d >= 64.0)
        needle_score += is_needle_px.astype(np.int16)

    needle_runs = [
        (st, ln)
        for (st, ln) in _find_circular_runs(needle_score >= 3)
        if 2 <= ln <= 24
    ]
    needle_angle: float | None = None
    if not prefer_motion and needle_runs:
        best = max(
            needle_runs,
            key=lambda run: int(
                max(needle_score[(run[0] + k) % 360] for k in range(run[1]))
            ),
        )
        needle_angle = (best[0] + (best[1] - 1) / 2.0) % 360.0

    # 2b) Frame-diff motion detector for ultra-dark black/charcoal/forest/plum needles!
    #     Samples 18 dense radii across 0.68R .. 1.16R (catching the dark needle both where it
    #     cuts across the bright teal ring 0.95R..1.04R AND where its tip sticks past 1.05R..1.16R!).
    if needle_angle is None and prev_rgb is not None and prev_rgb.shape == rgb.shape:
        diff_map = np.sum(np.abs(rgb - prev_rgb), axis=2)
        motion_score = np.zeros(360, dtype=np.int16)
        for r in np.linspace(0.68 * R, 1.16 * R, 18):
            xs = np.clip(np.round(lcx + r * _FISH_COS).astype(int), 0, hw - 1)
            ys = np.clip(np.round(lcy + r * _FISH_SIN).astype(int), 0, hh - 1)
            hit_m = diff_map[ys, xs] >= 9.0
            motion_score += hit_m.astype(np.int16)
        m_runs = [
            (st, ln)
            for (st, ln) in _find_circular_runs(motion_score >= 2)
            if 2 <= ln <= 28
        ]
        if m_runs:
            # Prefer the clockwise-leading edge (needle moves clockwise from old -> new)
            candidates = [((st + (ln - 1) / 2.0) % 360.0, st, ln) for (st, ln) in m_runs]
            if prev_needle_hint is not None:
                # Pick candidate strictly clockwise ahead of prev_needle_hint within 1..45 deg
                cw = [c for c in candidates if 0.5 <= ((c[0] - prev_needle_hint) % 360.0) <= 45.0]
                if cw:
                    needle_angle = min(cw, key=lambda c: (c[0] - prev_needle_hint) % 360.0)[0]
                else:
                    needle_angle = max(candidates, key=lambda c: c[2])[0]
            else:
                # Two peaks (old & new): take the clockwise-ahead one if they are <= 35 deg apart
                if len(candidates) >= 2:
                    a0, a1 = candidates[0][0], candidates[1][0]
                    if 0.0 < ((a1 - a0) % 360.0) <= 35.0:
                        needle_angle = a1
                    elif 0.0 < ((a0 - a1) % 360.0) <= 35.0:
                        needle_angle = a0
                    else:
                        needle_angle = max(candidates, key=lambda c: c[2])[0]
                else:
                    needle_angle = candidates[0][0]

    if debug_out is not None:
        debug_out["shot"] = shot
        debug_out["med_in"] = [int(v) for v in med_in]
        if needle_angle is not None:
            na_rad = math.radians(needle_angle)
            nx = int(np.clip(round(lcx + 0.58 * R * math.cos(na_rad)), 0, hw - 1))
            ny = int(np.clip(round(lcy + 0.58 * R * math.sin(na_rad)), 0, hh - 1))
            debug_out["needle_rgb"] = [int(v) for v in rgb[ny, nx]]

    if not need_target:
        return (True, needle_angle, None, rgb)

    # 3) Universal target arc detection via pure RGB distance from median ring color!
    #    Covers 0.84R .. 1.05R (tight around the real 1.00R ring so shirt/hat outside don't bleed in!)
    ring_radii = np.linspace(0.84 * R, 1.05 * R, 14)
    best_rgb = np.zeros((360, 3), dtype=np.float32)
    best_d_dark = np.full(360, -1.0, dtype=np.float32)
    thick_count = np.zeros(360, dtype=np.int16)
    ring_samples = []
    for r in ring_radii:
        xs = np.clip(np.round(lcx + r * _FISH_COS).astype(int), 0, hw - 1)
        ys = np.clip(np.round(lcy + r * _FISH_SIN).astype(int), 0, hh - 1)
        pix = rgb[ys, xs]
        ring_samples.append(pix)
        dd = np.sum(np.abs(pix - med_in), axis=1)
        thick_count += (dd >= 55.0).astype(np.int16)
        upd = dd > best_d_dark
        best_d_dark = np.where(upd, dd, best_d_dark)
        best_rgb[upd] = pix[upd]

    med_ring = np.median(best_rgb, axis=0)
    dist = np.sum(np.abs(best_rgb - med_ring), axis=1)
    if needle_angle is not None:
        na_int = int(round(needle_angle))
        for d in range(-12, 13):
            dist[(na_int + d) % 360] = 0.0

    # Cap threshold at 115 and use 94th percentile (not max!) so a stray bright pixel outside
    # the wheel can NEVER hide a very dark target arc.
    # Lowered black-gap cutoff from 58 -> 44 so dark forest green ([22,62,22]) and deep royal blue
    # ([19,22,102]) are NEVER clipped!
    p94 = float(np.percentile(dist, 94))
    thr = min(115.0, max(48.0, p94 * 0.52))
    not_black_gap = np.max(best_rgb, axis=1) >= 44.0
    t_mask = (dist >= thr) & not_black_gap

    bridged = t_mask.copy()
    for a in range(360):
        if not bridged[a] and t_mask[(a - 1) % 360] and t_mask[(a + 1) % 360]:
            bridged[a] = True

    raw_runs = _find_circular_runs(bridged)
    # Real Wavevy fishing target arcs are 32..45 deg wide; the needle tip is only 12..21 deg wide.
    # Requiring ln >= 26 prevents the needle itself from EVER being mistaken for a fake narrow target arc!
    target_runs = [
        (st, ln)
        for (st, ln) in raw_runs
        if 26 <= ln <= 82
    ]

    # If a bright hat/shirt merged with a pastel target arc into a run > 82 deg, re-threshold
    # tighter to split out the true 26..65 deg colored bar!
    if not target_runs and any(ln > 82 for (_st, ln) in raw_runs):
        tight_mask = (dist >= min(160.0, thr * 1.35)) & not_black_gap
        target_runs = [
            (st, ln)
            for (st, ln) in _find_circular_runs(tight_mask)
            if 26 <= ln <= 82
        ]

    # Dark/Black target arc fallback (e.g. pitch-dark navy/black bar [15,25,35] where max_channel < 44!):
    # Detect where the thin teal base ring (med_ring) completely disappears across a 34..74 deg dark gap,
    # then trim 8 deg off each end to strip the two ~8-deg endcaps!
    if not target_runs:
        teal_present = np.zeros(360, dtype=bool)
        for pix in ring_samples[-6:]:  # outer half 0.94R..1.03R where thin teal ring sits
            d_ring = np.sum(np.abs(pix - med_ring), axis=1)
            teal_present |= (d_ring <= 46.0)
        dark_gap = (~teal_present) & (np.max(best_rgb, axis=1) < 92.0)
        if needle_angle is not None:
            na_int = int(round(needle_angle))
            for d in range(-10, 11):
                dark_gap[(na_int + d) % 360] = False
        gap_runs = [
            (st, ln)
            for (st, ln) in _find_circular_runs(dark_gap)
            if 32 <= ln <= 76
        ]
        if gap_runs:
            best_g = max(gap_runs, key=lambda run: run[1])
            trim = 8
            target_runs = [((best_g[0] + trim) % 360, max(14, best_g[1] - trim * 2))]

    # Inner-band (0.84R..0.92R) color-agnostic thickness fallback:
    # Even when the target bar is the EXACT SAME TEAL color as the thin base ring (e.g. [69,121,114] vs [67,97,106]),
    # the target bar extends inward to 0.85R..0.92R where the rest of the circle is pure dark interior!
    if not target_runs:
        inner_bar = np.zeros(360, dtype=np.int16)
        for pix in ring_samples[:6]:  # strictly inside the thin teal ring (0.84R..0.92R)
            dd_in = np.sum(np.abs(pix - med_in), axis=1)
            inner_bar += (dd_in >= 42.0).astype(np.int16)
        if needle_angle is not None:
            na_int = int(round(needle_angle))
            for d in range(-12, 13):
                inner_bar[(na_int + d) % 360] = 0
        ib_runs = [
            (st, ln)
            for (st, ln) in _find_circular_runs(inner_bar >= 3)
            if 24 <= ln <= 82
        ]
        if ib_runs:
            target_runs = [max(ib_runs, key=lambda run: run[1])]

    # Geometric thickness fallback: even if the target arc is muted teal/slate-blue (almost the
    # same RGB as the thin teal ring!), it is 2x thicker radially -> thick_count >= med + 2!
    if not target_runs:
        tc = thick_count.copy()
        if needle_angle is not None:
            na_int = int(round(needle_angle))
            for d in range(-12, 13):
                tc[(na_int + d) % 360] = 0
        med_tc = float(np.median(tc))
        t_thick = tc >= max(4, int(round(med_tc)) + 2)
        thick_all = [
            (st, ln)
            for (st, ln) in _find_circular_runs(t_thick)
            if 14 <= ln <= 82
        ]
        thick_wide = [r for r in thick_all if r[1] >= 22]
        if thick_wide:
            target_runs = [max(thick_wide, key=lambda run: run[1])]
        elif thick_all:
            target_runs = [max(thick_all, key=lambda run: run[1])]

    target_arc: tuple[float, float] | None = None
    if target_runs:
        # Prefer runs closest to the real WAVEVY target arc width (~35..50 deg)
        # so a stray 18-deg shirt edge doesn't beat a true 42-deg target bar!
        best_t = max(
            target_runs,
            key=lambda run: (1 if 26 <= run[1] <= 62 else 0, run[1]),
        )
        target_arc = (float(best_t[0]), float(best_t[1]))

    if debug_out is not None:
        debug_out["med_ring"] = [int(v) for v in med_ring]
        debug_out["p94"] = round(p94, 1)
        debug_out["thr"] = round(thr, 1)
        debug_out["max_dist"] = round(float(dist.max()), 1)
        if target_arc is not None:
            mid_deg = int(round((target_arc[0] + target_arc[1] / 2.0) % 360))
            debug_out["arc_rgb"] = [int(v) for v in best_rgb[mid_deg]]

    return (True, needle_angle, target_arc, rgb)


# ---------------------------------------------------------------------------
# Transparent Fishing Circle Overlay (กรอบวงกลมแปะทับวงตกปลา)
# ---------------------------------------------------------------------------
class FishingOverlay:
    HEADER_H = 24

    def __init__(self, master: tk.Tk, on_geometry_changed):
        self.master = master
        self.on_geometry_changed = on_geometry_changed

        self.win = tk.Toplevel(master)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg=TRANSPARENT_KEY)
        self.win.wm_attributes("-transparentcolor", TRANSPARENT_KEY)

        self.x = 760
        self.y = 440
        self.size = 170  # diameter + margin
        self.locked = False
        self.visible = False
        self.ring_color = "#38bdf8"
        self.status_tag = "ตกปลา"

        self._drag_mode: str | None = None
        self._drag_start_x = 0
        self._drag_start_y = 0
        self._orig = (self.x, self.y, self.size)

        self.canvas = tk.Canvas(self.win, bg=TRANSPARENT_KEY, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)

        self._apply_geometry()
        self.redraw()
        self.win.withdraw()

    def _apply_geometry(self):
        h = self.HEADER_H + self.size
        self.win.geometry(f"{int(self.size)}x{int(h)}+{int(self.x)}+{int(self.y)}")

    def set_geometry(self, x: int, y: int, size: int):
        self.x = int(x)
        self.y = int(y)
        self.size = max(110, min(420, int(size)))
        self._apply_geometry()
        self.redraw()

    def set_visible(self, visible: bool):
        self.visible = bool(visible)
        if self.visible and not self.locked:
            self.win.deiconify()
            self.win.attributes("-topmost", True)
            self.redraw()
            set_click_through(self.win, False)
        else:
            self.win.withdraw()

    def set_locked(self, locked: bool):
        self.locked = bool(locked)
        if self.visible:
            if self.locked:
                # Completely hide overlay while bot runs so ZERO overlay pixels ever touch the wheel!
                self.win.withdraw()
            else:
                self.win.deiconify()
                self.win.attributes("-topmost", True)
                self.redraw()
                set_click_through(self.win, False)

    def flash_hit(self):
        self.ring_color = "#22c55e"
        self.status_tag = "SPACE!"
        self.redraw()
        self.win.after(260, self._reset_ring_color)

    def _reset_ring_color(self):
        self.ring_color = "#38bdf8"
        self.status_tag = "เฝ้าดู..."
        self.redraw()

    def get_wheel_circle(self) -> tuple[int, int, int]:
        """Return (center_x, center_y, ring_radius) in absolute screen coords."""
        cx = self.x + self.size // 2
        cy = self.y + self.HEADER_H + self.size // 2
        # Ring sits slightly inside the square box (radius ~0.40 * size)
        radius = int(round(self.size * 0.40))
        return (int(cx), int(cy), max(24, radius))

    def redraw(self):
        c = self.canvas
        c.delete("all")
        w = self.size
        h = self.HEADER_H + self.size
        cy = self.HEADER_H + w // 2
        cx = w // 2
        r = int(round(w * 0.40))
        col = self.ring_color if self.locked else "#38bdf8"

        if not self.locked:
            c.create_rectangle(2, 2, w - 2, self.HEADER_H - 2, fill="#0f172a", outline="#38bdf8", width=1)
            c.create_text(
                w // 2, self.HEADER_H // 2,
                text="🎣 ลากวางตรงวงตกปลา",
                fill="#e0f2fe",
                font=("Segoe UI", 8, "bold"),
            )
            # Outer square guide + bottom-right resize grip
            c.create_rectangle(2, self.HEADER_H, w - 2, h - 2, outline="#1e293b", width=1, dash=(3, 3))
            c.create_polygon(w - 2, h - 2, w - 18, h - 2, w - 2, h - 18, fill="#38bdf8", outline="#0f172a")
            # Tiny center crosshair for easy alignment
            c.create_line(cx - 7, cy, cx + 7, cy, fill="#38bdf8", width=1)
            c.create_line(cx, cy - 7, cx, cy + 7, fill="#38bdf8", width=1)

        # Target ring circle:
        # - Unlocked (setup): dashed alignment circle at exact scan radius r (0.40*w)
        # - Locked (running): outer halo at 0.49*w (well OUTSIDE 1.08*r scan zone!) so our
        #   own cyan overlay line NEVER overlaps or blinds the color detector!
        if self.locked:
            r_halo = max(r + 12, int(round(w * 0.49)))
            c.create_oval(
                cx - r_halo, cy - r_halo, cx + r_halo, cy + r_halo,
                outline=col,
                width=2,
            )
            c.create_rectangle(cx - 42, self.HEADER_H - 12, cx + 42, self.HEADER_H + 4, fill="#0f172a", outline=col)
            c.create_text(cx, self.HEADER_H - 4, text=self.status_tag, fill=col, font=("Segoe UI", 7, "bold"))
        else:
            c.create_oval(
                cx - r, cy - r, cx + r, cy + r,
                outline=col,
                width=3,
                dash=(6, 4),
            )

    def _on_press(self, event):
        if self.locked:
            return
        self._drag_start_x = event.x_root
        self._drag_start_y = event.y_root
        self._orig = (self.x, self.y, self.size)
        h = self.HEADER_H + self.size
        if event.x >= self.size - 24 and event.y >= h - 24:
            self._drag_mode = "resize"
        else:
            self._drag_mode = "move"

    def _on_drag(self, event):
        if self.locked or not self._drag_mode:
            return
        dx = event.x_root - self._drag_start_x
        dy = event.y_root - self._drag_start_y
        ox, oy, osz = self._orig
        if self._drag_mode == "move":
            self.x = ox + dx
            self.y = oy + dy
        elif self._drag_mode == "resize":
            delta = max(dx, dy) if abs(dx) >= abs(dy) else dy
            self.size = max(110, min(420, osz + delta))
        self._apply_geometry()
        self.redraw()

    def _on_release(self, _event):
        if self._drag_mode:
            self._drag_mode = None
            self.on_geometry_changed()


# ---------------------------------------------------------------------------
# Floating Control HUD (แถบควบคุมหลัก สวยๆ ลอยบนจอ)
# ---------------------------------------------------------------------------
class FarmBotHUD:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(f"{APP_NAME} — FiveM Farm Helper")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.configure(bg="#38bdf8")  # 1px glowing border
        if os.path.exists(ICON_ICO_PATH):
            try:
                self.root.iconbitmap(ICON_ICO_PATH)
            except Exception:
                pass
        self._logo_img = None
        if os.path.exists(ICON_PNG_22_PATH):
            try:
                self._logo_img = tk.PhotoImage(file=ICON_PNG_22_PATH)
            except Exception:
                pass

        # State
        self.running = False
        self.stop_event = threading.Event()
        self.worker_thread: threading.Thread | None = None
        self.base_colors: list[tuple[int, int, int]] = []
        self.last_click_times: list[float] = [0.0] * 6
        self.click_count = 0
        self.settings_open = False
        self._end_prev = False

        # Drag state for HUD
        self._hud_drag_x = 0
        self._hud_drag_y = 0
        self.hud_x = 460
        self.hud_y = 660

        # Variables
        self.num_slots_var = tk.IntVar(value=5)
        self.sensitivity_var = tk.IntVar(value=55)
        self.cooldown_var = tk.DoubleVar(value=3.0)
        self.pause_unfocused_var = tk.BooleanVar(value=False)
        self.color_mode_var = tk.BooleanVar(value=True)
        self.auto_ocr_var = tk.BooleanVar(value=True)
        self.auto_open_h_var = tk.BooleanVar(value=True)
        self.auto_minimize_var = tk.BooleanVar(value=False)
        self.stop_after_harvest_var = tk.BooleanVar(value=False)
        self.polite_mouse_var = tk.BooleanVar(value=False)
        self.auto_eat_var = tk.BooleanVar(value=False)
        self.hunger_thresh_var = tk.IntVar(value=10)
        self.auto_manage_cows_var = tk.BooleanVar(value=False)
        self.min_pet_food_var = tk.IntVar(value=30)
        self.auto_trunk_var = tk.BooleanVar(value=False)
        self.trunk_cars_var = tk.IntVar(value=2)
        self.timer_mode_var = tk.BooleanVar(value=False)
        self.timer_min_var = tk.IntVar(value=7)
        self.timer_sec_var = tk.IntVar(value=20)
        self.mode_var = tk.StringVar(value="farm")  # "farm" or "fish"
        self.fish_level_var = tk.IntVar(value=1)
        self.fish_lead_ms_var = tk.IntVar(value=45)
        self.fish_sat_var = tk.IntVar(value=125)
        self.fish_auto_e_var = tk.BooleanVar(value=True)
        self.fish_bg_space_var = tk.BooleanVar(value=False)
        self.fish_idle_e_sec_var = tk.IntVar(value=18)
        self.fish_stop_enabled_var = tk.BooleanVar(value=True)
        self.fish_stop_limit_var = tk.IntVar(value=300)
        self.fish_run_count = 0
        self.fish_bait_count: int | None = None
        self.next_timer_ts = 0.0
        self.last_ocr_attempt = 0.0
        self.ocr_in_progress = False
        self.last_h_press_ts = 0.0
        self.closed_streak = 0
        self._bot_minimized = False
        self._minimized_for_cycle = False
        self.last_hunger_check_ts = 0.0
        self.last_eat_ts = 0.0
        self.last_cow_check_ts = 0.0
        self.last_inv_guard_ts = 0.0
        self.last_ocr_sync_ts = 0.0
        self._startup_menu_checked = False
        self._manual_action_active = False
        self._harvested_this_run = False
        self.all_trunks_full = False
        self.last_fivem_hwnd = 0
        self._log_lines: list[str] = ["พร้อมทำงาน (คีย์ลัด เริ่ม/หยุด: ปุ่ม End)"]
        self.inv_search_pos: tuple[int, int] = (0, 0)
        self.inv_slot1_pos: tuple[int, int] = (0, 0)
        self.farm_close_pos: tuple[int, int] = (0, 0)
        self.hotbar1_pos: tuple[int, int] = (0, 0)
        self.trunk_car1_pos: tuple[int, int] = (0, 0)
        self.trunk_left_pos: tuple[int, int] = (0, 0)
        self.trunk_right_pos: tuple[int, int] = (0, 0)
        # FiveM-window-relative ratios (built-in WAVEVY defaults -> zero setup needed!)
        self.ov_rel: tuple[float, float, float, float] | None = DEFAULT_OV_REL
        self.hunger_rel: tuple[float, float] | None = DEFAULT_HUNGER_REL
        self.fish_rel: tuple[float, float, float] | None = DEFAULT_FISH_REL
        self.inv_search_rel: tuple[float, float] | None = None
        self.inv_slot1_rel: tuple[float, float] | None = None
        self.farm_close_rel: tuple[float, float] | None = None
        self.hotbar1_rel: tuple[float, float] | None = None
        self.trunk_car1_rel: tuple[float, float] | None = None
        self.trunk_left_rel: tuple[float, float] | None = None
        self.trunk_right_rel: tuple[float, float] | None = None
        self._last_fivem_rect: tuple[int, int, int, int] | None = None

        # Build HUD + Overlays
        self._build_hud()
        self.overlay = TargetOverlay(self.root, self._on_overlay_moved)
        self.hunger_overlay = HungerOverlay(self.root, self._on_hunger_moved)
        self.fish_overlay = FishingOverlay(self.root, self._on_fish_moved)
        self.root.bind("<Map>", self._on_root_map)

        self._load_config()
        self._position_hud()
        # Pre-warm persistent OCR engine in background so first scan is instant
        threading.Thread(target=_OCR_WORKER._ensure_started, daemon=True).start()
        self.root.after(80, self._poll_hotkey)
        self.root.after(500, self._poll_fivem_anchor)

    def _build_hud(self):
        bg = "#0b1120"
        panel = tk.Frame(self.root, bg=bg)
        panel.pack(fill="both", expand=True, padx=1, pady=1)

        # Bright top color accent strip so current mode (Blue=Fishing, Amber=Farming) is unmistakable at a glance!
        self.mode_accent = tk.Frame(panel, bg="#d97706", height=3)
        self.mode_accent.pack(fill="x")

        # Top compact bar
        bar = tk.Frame(panel, bg=bg, padx=10, pady=7)
        bar.pack(fill="x")

        # Drag grip + Logo + Title
        if self._logo_img is not None:
            logo_lbl = tk.Label(bar, image=self._logo_img, bg=bg, cursor="fleur")
            logo_lbl.pack(side="left", padx=(0, 5))
            logo_lbl.bind("<ButtonPress-1>", self._hud_press)
            logo_lbl.bind("<B1-Motion>", self._hud_drag)
            logo_lbl.bind("<ButtonRelease-1>", lambda _e: self._save_config())

        self.dot_label = tk.Label(bar, text="●", font=("Segoe UI", 10), bg=bg, fg="#64748b", cursor="fleur")
        self.dot_label.pack(side="left")

        title = tk.Label(
            bar,
            text=f"MooWave v{APP_VERSION}",
            font=("Segoe UI", 10, "bold"),
            bg=bg,
            fg="#38bdf8",
            cursor="fleur",
        )
        title.pack(side="left", padx=(4, 10))

        for w in (bar, self.dot_label, title):
            w.bind("<ButtonPress-1>", self._hud_press)
            w.bind("<B1-Motion>", self._hud_drag)
            w.bind("<ButtonRelease-1>", lambda _e: self._save_config())

        # Mode switcher (Farm / Fishing) — high-contrast color-coded pill so active mode is unmistakable!
        self.mode_btn = tk.Button(
            bar,
            text="🐄 โหมด: เลี้ยงสัตว์",
            font=("Segoe UI", 9, "bold"),
            bg="#d97706",
            fg="white",
            activebackground="#b45309",
            activeforeground="white",
            relief="flat",
            padx=10,
            pady=3,
            cursor="hand2",
            command=self.toggle_mode,
        )
        self.mode_btn.pack(side="left", padx=(0, 6))

        # Buttons
        self.lock_btn = tk.Button(
            bar,
            text="🔓 จัดวางกรอบ",
            font=("Segoe UI", 9, "bold"),
            bg="#1e293b",
            fg="#e2e8f0",
            activebackground="#334155",
            activeforeground="white",
            relief="flat",
            padx=9,
            pady=3,
            cursor="hand2",
            command=self.toggle_lock,
        )
        self.lock_btn.pack(side="left", padx=(0, 6))

        self.start_btn = tk.Button(
            bar,
            text="▶ เริ่มบอท",
            font=("Segoe UI", 9, "bold"),
            bg="#16a34a",
            fg="white",
            activebackground="#15803d",
            activeforeground="white",
            relief="flat",
            padx=11,
            pady=3,
            cursor="hand2",
            command=self.toggle_bot,
        )
        self.start_btn.pack(side="left", padx=(0, 8))

        self.count_lbl = tk.Label(
            bar,
            text="กดแล้ว 0",
            font=("Segoe UI", 9, "bold"),
            bg="#1e293b",
            fg="#38bdf8",
            padx=8,
            pady=3,
        )
        self.count_lbl.pack(side="left", padx=(0, 6))

        self.timer_badge = tk.Label(
            bar,
            text="",
            font=("Consolas", 9, "bold"),
            bg="#1e293b",
            fg="#fbbf24",
            padx=6,
            pady=3,
        )
        self.timer_badge.pack(side="left", padx=(0, 4))

        self.gear_btn = tk.Button(
            bar,
            text="⚙",
            font=("Segoe UI", 10),
            bg=bg,
            fg="#94a3b8",
            activebackground="#1e293b",
            activeforeground="white",
            relief="flat",
            padx=6,
            pady=1,
            cursor="hand2",
            command=self.toggle_settings,
        )
        self.gear_btn.pack(side="left")

        close_btn = tk.Button(
            bar,
            text="✕",
            font=("Segoe UI", 9, "bold"),
            bg=bg,
            fg="#94a3b8",
            activebackground="#dc2626",
            activeforeground="white",
            relief="flat",
            padx=6,
            pady=1,
            cursor="hand2",
            command=self._on_close,
        )
        close_btn.pack(side="right")

        min_btn = tk.Button(
            bar,
            text="─",
            font=("Segoe UI", 9, "bold"),
            bg=bg,
            fg="#94a3b8",
            activebackground="#1e293b",
            activeforeground="white",
            relief="flat",
            padx=6,
            pady=1,
            cursor="hand2",
            command=self._minimize_bot,
        )
        min_btn.pack(side="right")

        # Subtle status strip
        self.status_lbl = tk.Label(
            panel,
            text="ลากกรอบสีฟ้าไปแปะทับปุ่ม 'กำลังโต' ให้ตรงทั้ง 5 ช่อง แล้วกด ▶ เริ่มบอท",
            font=("Segoe UI", 8),
            bg="#0f172a",
            fg="#94a3b8",
            anchor="w",
            padx=10,
            pady=4,
        )
        self.status_lbl.pack(fill="x")

        if not is_admin():
            tk.Label(
                panel,
                text="ทิป: ถ้าคลิกใน FiveM ไม่ติด ให้คลิกขวา MooWave.exe > Run as administrator",
                font=("Segoe UI", 8),
                bg="#451a03",
                fg="#fde68a",
                anchor="w",
                padx=10,
                pady=2,
            ).pack(fill="x")

        # Collapsible settings drawer
        self.drawer = tk.Frame(panel, bg="#111827", padx=10, pady=8)

        r1 = tk.Frame(self.drawer, bg="#111827")
        r1.pack(fill="x", pady=(0, 6))

        tk.Label(r1, text="จำนวนช่อง:", bg="#111827", fg="#e2e8f0", font=("Segoe UI", 9)).pack(side="left")
        tk.Spinbox(
            r1, from_=1, to=6, width=4, textvariable=self.num_slots_var, command=self._on_slots_changed
        ).pack(side="left", padx=(4, 12))

        tk.Label(r1, text="ความไวสี:", bg="#111827", fg="#e2e8f0", font=("Segoe UI", 9)).pack(side="left")
        tk.Spinbox(r1, from_=20, to=150, increment=5, width=4, textvariable=self.sensitivity_var).pack(
            side="left", padx=(4, 12)
        )

        tk.Label(r1, text="คูลดาวน์(วิ):", bg="#111827", fg="#e2e8f0", font=("Segoe UI", 9)).pack(side="left")
        tk.Spinbox(r1, from_=1.0, to=15.0, increment=0.5, width=4, textvariable=self.cooldown_var).pack(
            side="left", padx=(4, 0)
        )

        r2 = tk.Frame(self.drawer, bg="#111827")
        r2.pack(fill="x", pady=(0, 6))

        tk.Checkbutton(
            r2,
            text="อ่านเวลาจากจออัตโนมัติ (หิวใน)",
            variable=self.auto_ocr_var,
            command=self._on_auto_ocr_toggle,
            bg="#111827",
            fg="#38bdf8",
            selectcolor="#0f172a",
            activebackground="#111827",
            activeforeground="#38bdf8",
            font=("Segoe UI", 9, "bold"),
        ).pack(side="left", padx=(0, 8))

        tk.Checkbutton(
            r2,
            text="จับสีปุ่ม",
            variable=self.color_mode_var,
            bg="#111827",
            fg="#e2e8f0",
            selectcolor="#0f172a",
            activebackground="#111827",
            activeforeground="white",
            font=("Segoe UI", 9),
        ).pack(side="left", padx=(0, 6))

        tk.Checkbutton(
            r2,
            text="กด H เปิดเมนูเอง",
            variable=self.auto_open_h_var,
            bg="#111827",
            fg="#4ade80",
            selectcolor="#0f172a",
            activebackground="#111827",
            activeforeground="#4ade80",
            font=("Segoe UI", 9),
        ).pack(side="left", padx=(0, 6))

        tk.Checkbutton(
            r2,
            text="หยุดเมื่อใช้อีกจอ",
            variable=self.pause_unfocused_var,
            bg="#111827",
            fg="#e2e8f0",
            selectcolor="#0f172a",
            activebackground="#111827",
            activeforeground="white",
            font=("Segoe UI", 9),
        ).pack(side="left")

        r2b = tk.Frame(self.drawer, bg="#111827")
        r2b.pack(fill="x", pady=(0, 6))

        tk.Checkbutton(
            r2b,
            text="พับ FiveM + บอทหลังอ่านเวลา (ปลุกก่อน 30 วิ มาจับสีปุ่ม + อ่านเวลาใหม่)",
            variable=self.auto_minimize_var,
            command=self._on_auto_minimize_toggle,
            bg="#111827",
            fg="#a78bfa",
            selectcolor="#0f172a",
            activebackground="#111827",
            activeforeground="#a78bfa",
            font=("Segoe UI", 9, "bold"),
        ).pack(side="left")

        r2b2 = tk.Frame(self.drawer, bg="#111827")
        r2b2.pack(fill="x", pady=(0, 6))

        tk.Checkbutton(
            r2b2,
            text="หยุดบอทหลังเก็บผลผลิตครบ 1 รอบ (คอกว่าง 0/5 ให้ไปเก็บของ/ซื้ออาหารเอง แล้วค่อยเริ่มใหม่)",
            variable=self.stop_after_harvest_var,
            command=self._save_config,
            bg="#111827",
            fg="#4ade80",
            selectcolor="#0f172a",
            activebackground="#111827",
            activeforeground="#4ade80",
            font=("Segoe UI", 9, "bold"),
        ).pack(side="left")

        r2b3 = tk.Frame(self.drawer, bg="#111827")
        r2b3.pack(fill="x", pady=(0, 6))

        tk.Checkbutton(
            r2b3,
            text="เตือน + รอปล่อยคลิกเมาส์ก่อนดึงเมาส์ (กันขัดจังหวะตอนเล่นเกมอื่นอีกจอ)",
            variable=self.polite_mouse_var,
            command=self._save_config,
            bg="#111827",
            fg="#fbbf24",
            selectcolor="#0f172a",
            activebackground="#111827",
            activeforeground="#fbbf24",
            font=("Segoe UI", 9, "bold"),
        ).pack(side="left")

        r_fish = tk.Frame(self.drawer, bg="#111827")
        r_fish.pack(fill="x", pady=(0, 6))

        tk.Label(
            r_fish,
            text="🎣 ตกปลา LV:",
            bg="#111827",
            fg="#38bdf8",
            font=("Segoe UI", 9, "bold"),
        ).pack(side="left")

        tk.Spinbox(
            r_fish,
            from_=1,
            to=5,
            increment=1,
            width=3,
            textvariable=self.fish_level_var,
            command=self._on_fish_level_change,
        ).pack(side="left", padx=(3, 4))

        self.fish_lv_lbl = tk.Label(
            r_fish,
            text="(12วิ)",
            bg="#111827",
            fg="#94a3b8",
            font=("Segoe UI", 8),
        )
        self.fish_lv_lbl.pack(side="left", padx=(0, 8))

        tk.Label(r_fish, text="ล่วงหน้า(ms):", bg="#111827", fg="#e2e8f0", font=("Segoe UI", 9)).pack(side="left")
        tk.Spinbox(r_fish, from_=0, to=150, increment=5, width=4, textvariable=self.fish_lead_ms_var).pack(
            side="left", padx=(3, 8)
        )

        tk.Label(r_fish, text="สี(S):", bg="#111827", fg="#e2e8f0", font=("Segoe UI", 9)).pack(side="left")
        tk.Spinbox(r_fish, from_=70, to=200, increment=5, width=4, textvariable=self.fish_sat_var).pack(
            side="left", padx=(3, 8)
        )

        r_fish2 = tk.Frame(self.drawer, bg="#111827")
        r_fish2.pack(fill="x", pady=(0, 6))

        tk.Checkbutton(
            r_fish2,
            text="หยุดบอทอัตโนมัติเมื่อเหยื่อหมด (อ่านเลขเหยื่อจากหน้าต่างตกปลา = 0)",
            variable=self.fish_stop_enabled_var,
            command=self._save_config,
            bg="#111827",
            fg="#fbbf24",
            selectcolor="#0f172a",
            activebackground="#111827",
            activeforeground="#fbbf24",
            font=("Segoe UI", 9, "bold"),
        ).pack(side="left")

        r2c = tk.Frame(self.drawer, bg="#111827")
        r2c.pack(fill="x", pady=(0, 6))

        tk.Checkbutton(
            r2c,
            text="กินข้าวเองเมื่อหิว ≤",
            variable=self.auto_eat_var,
            command=self._on_auto_eat_toggle,
            bg="#111827",
            fg="#f97316",
            selectcolor="#0f172a",
            activebackground="#111827",
            activeforeground="#f97316",
            font=("Segoe UI", 9, "bold"),
        ).pack(side="left")

        tk.Spinbox(r2c, from_=1, to=80, width=3, textvariable=self.hunger_thresh_var).pack(side="left", padx=(2, 2))
        tk.Label(r2c, text="%", bg="#111827", fg="#f97316", font=("Segoe UI", 9)).pack(side="left", padx=(0, 8))

        tk.Button(
            r2c,
            text="ตั้งจุดกระเป๋า (Search + ช่อง 1)",
            font=("Segoe UI", 8),
            bg="#1e293b",
            fg="#22d3ee",
            relief="flat",
            padx=8,
            pady=2,
            cursor="hand2",
            command=self._calibrate_inventory_points,
        ).pack(side="left", padx=(0, 6))

        tk.Button(
            r2c,
            text="ตั้งจุดปุ่มปิด (×)",
            font=("Segoe UI", 8),
            bg="#1e293b",
            fg="#fb923c",
            relief="flat",
            padx=8,
            pady=2,
            cursor="hand2",
            command=self._calibrate_eat_points,
        ).pack(side="left", padx=(0, 6))

        tk.Button(
            r2c,
            text="ทดสอบกินข้าว",
            font=("Segoe UI", 8),
            bg="#1e293b",
            fg="#f97316",
            relief="flat",
            padx=8,
            pady=2,
            cursor="hand2",
            command=self._test_eat_now,
        ).pack(side="left")

        r3 = tk.Frame(self.drawer, bg="#111827")
        r3.pack(fill="x", pady=(0, 6))

        self.inv_cal_lbl = tk.Label(
            r3,
            text="(ยังไม่ตั้งจุด — แนะนำกด 'ตั้งจุดกระเป๋า')",
            font=("Segoe UI", 8),
            bg="#111827",
            fg="#94a3b8",
        )
        self.inv_cal_lbl.pack(side="left")

        tk.Button(
            r3,
            text="อ่านเวลาตอนนี้",
            font=("Segoe UI", 8),
            bg="#1e293b",
            fg="#38bdf8",
            relief="flat",
            padx=7,
            pady=2,
            cursor="hand2",
            command=self._trigger_ocr_async,
        ).pack(side="right", padx=(4, 0))

        tk.Button(
            r3,
            text="ทดสอบคลิก #1",
            font=("Segoe UI", 8),
            bg="#1e293b",
            fg="#e2e8f0",
            relief="flat",
            padx=7,
            pady=2,
            cursor="hand2",
            command=self._test_click_slot1,
        ).pack(side="right")

        self.log_lbl = tk.Label(
            self.drawer,
            text="พร้อมทำงาน (คีย์ลัด เริ่ม/หยุด: ปุ่ม End)",
            font=("Consolas", 8),
            bg="#0f172a",
            fg="#94a3b8",
            anchor="w",
            justify="left",
            padx=6,
            pady=4,
        )
        self.log_lbl.pack(fill="x")

    # -----------------------------------------------------------------------
    # HUD Positioning & Settings Drawer
    # -----------------------------------------------------------------------
    def _position_hud(self):
        self.root.update_idletasks()
        self.root.geometry(f"+{int(self.hud_x)}+{int(self.hud_y)}")

    def _hud_press(self, event):
        self._hud_drag_x = event.x_root - self.hud_x
        self._hud_drag_y = event.y_root - self.hud_y

    def _hud_drag(self, event):
        self.hud_x = event.x_root - self._hud_drag_x
        self.hud_y = event.y_root - self._hud_drag_y
        self.root.geometry(f"+{int(self.hud_x)}+{int(self.hud_y)}")

    def toggle_settings(self):
        self.settings_open = not self.settings_open
        if self.settings_open:
            self.drawer.pack(fill="x")
            self.gear_btn.config(fg="#38bdf8")
        else:
            self.drawer.pack_forget()
            self.gear_btn.config(fg="#94a3b8")

    def _set_status(self, text: str, color: str = "#94a3b8"):
        def _apply():
            self.status_lbl.config(text=text, fg=color)
            entry = f"[{time.strftime('%H:%M:%S')}] {text}"
            self._log_lines.append(entry)
            if len(self._log_lines) > 4:
                self._log_lines = self._log_lines[-4:]
            self.log_lbl.config(text="\n".join(self._log_lines))
            if self.mode_var.get() == "fish":
                if self.fish_bait_count is not None:
                    self.count_lbl.config(text=f"ตกแล้ว {self.fish_run_count} | เหยื่อ {self.fish_bait_count}")
                else:
                    self.count_lbl.config(text=f"ตกแล้ว {self.fish_run_count}")
            else:
                self.count_lbl.config(text=f"กดแล้ว {self.click_count}")

        self.root.after(0, _apply)

    def _on_slots_changed(self):
        n = int(self.num_slots_var.get())
        self.overlay.set_num_slots(n)
        self.base_colors.clear()
        self._save_config()

    def _get_current_fivem_rect(self) -> tuple[int, int, int, int] | None:
        hwnd = self.last_fivem_hwnd if (self.last_fivem_hwnd and user32.IsWindow(self.last_fivem_hwnd)) else find_fivem_window()
        if hwnd:
            self.last_fivem_hwnd = hwnd
        return get_window_rect(hwnd)

    def _capture_overlay_rel(self):
        frect = self._get_current_fivem_rect()
        if not frect:
            return
        fx, fy, fw, fh = frect
        self.ov_rel = (
            (self.overlay.x - fx) / fw,
            (self.overlay.y - fy) / fh,
            self.overlay.w / fw,
            self.overlay.h / fh,
        )
        self._last_fivem_rect = frect

    def _capture_hunger_rel(self):
        frect = self._get_current_fivem_rect()
        if not frect:
            return
        fx, fy, fw, fh = frect
        self.hunger_rel = (
            (self.hunger_overlay.x - fx) / fw,
            (self.hunger_overlay.y - fy) / fh,
        )

    def _capture_fish_rel(self):
        """Record FishingOverlay position/size relative to FiveM's live window rect."""
        frect = self._get_current_fivem_rect()
        if not frect:
            return
        fx, fy, fw, fh = frect
        self.fish_rel = (
            (self.fish_overlay.x - fx) / fw,
            (self.fish_overlay.y - fy) / fh,
            self.fish_overlay.size / fh,
        )

    def _snap_fish_to_fivem(self):
        frect = self._get_current_fivem_rect()
        if not frect or self.fish_rel is None:
            return
        fx, fy, fw, fh = frect
        rx, ry, rsz = self.fish_rel
        self.fish_overlay.set_geometry(
            int(round(fx + rx * fw)),
            int(round(fy + ry * fh)),
            int(round(rsz * fh)),
        )

    def _poll_fivem_anchor(self):
        """Auto-snap 5-slot overlay, hunger overlay & fishing circle to follow FiveM window if moved/resized/reopened."""
        try:
            if (
                not self._bot_minimized
                and not self.overlay._drag_mode
                and not self.fish_overlay._drag_mode
            ):
                frect = self._get_current_fivem_rect()
                if frect and frect != self._last_fivem_rect:
                    fx, fy, fw, fh = frect
                    self._last_fivem_rect = frect
                    if self.ov_rel is not None:
                        rx, ry, rw, rh = self.ov_rel
                        self.overlay.set_geometry(
                            int(round(fx + rx * fw)),
                            int(round(fy + ry * fh)),
                            int(round(rw * fw)),
                            int(round(rh * fh)),
                        )
                    if self.hunger_rel is not None:
                        hx, hy = self.hunger_rel
                        self.hunger_overlay.set_geometry(
                            int(round(fx + hx * fw)),
                            int(round(fy + hy * fh)),
                        )
                    if self.fish_rel is not None:
                        frx, fry, frsz = self.fish_rel
                        self.fish_overlay.set_geometry(
                            int(round(fx + frx * fw)),
                            int(round(fy + fry * fh)),
                            int(round(frsz * fh)),
                        )
        except Exception:
            pass
        self.root.after(800, self._poll_fivem_anchor)

    def _on_overlay_moved(self):
        # Clear cached colors when moved so next start samples fresh colors at new spot
        self.base_colors.clear()
        self._capture_overlay_rel()
        self._save_config()
        self._set_status("อัปเดตตำแหน่งกรอบแล้ว (ผูกตามหน้าต่าง FiveM อัตโนมัติ)", "#38bdf8")

    def _on_hunger_moved(self):
        self._capture_hunger_rel()
        self._save_config()

    def _on_fish_level_change(self):
        lv = max(1, min(5, int(self.fish_level_var.get())))
        self.fish_level_var.set(lv)
        base_sec = FISH_LEVEL_BASE_SEC.get(lv, 12)
        auto_e_sec = base_sec + 6
        self.fish_idle_e_sec_var.set(auto_e_sec)
        self.fish_lv_lbl.config(text=f"({base_sec}วิ)")
        self._save_config()
        self._set_status(
            f"🎣 ตั้งเลเวลตกปลา LV.{lv} (รอปลากิน {base_sec} วิ -> กด E อัตโนมัติหากหลุดเกิน {auto_e_sec} วิ)",
            "#38bdf8",
        )

    def _on_fish_moved(self):
        self._capture_fish_rel()
        self._save_config()
        self._set_status("อัปเดตตำแหน่งวงตกปลาแล้ว (ผูกตามกรอบ FiveM อัตโนมัติ)", "#38bdf8")

    def toggle_mode(self):
        if self.running:
            self.stop_bot()
        new_mode = "fish" if self.mode_var.get() == "farm" else "farm"
        self._apply_mode(new_mode)
        self._save_config()

    def _apply_mode(self, mode: str):
        self.mode_var.set(mode)
        if mode == "fish":
            self.mode_btn.config(
                text="🎣 โหมด: ตกปลา",
                bg="#0284c7",
                fg="white",
                activebackground="#0369a1",
            )
            self.mode_accent.config(bg="#38bdf8")
            self.root.configure(bg="#38bdf8")
            self.overlay.win.withdraw()
            self.hunger_overlay.set_visible(False)
            self._snap_fish_to_fivem()
            # Auto-detect fishing wheel: hide all overlays so nothing clutters the game!
            self.fish_overlay.set_visible(False)
            self.fish_overlay.set_locked(True)
            self.hunger_overlay.set_locked(True)
            self.lock_btn.config(text="🔓 แก้ตำแหน่ง", bg="#1e293b", fg="#fbbf24")
            self._set_status("🎣 โหมดตกปลา — จับวงตกปลาอัตโนมัติ (ซ่อนกรอบให้แล้ว ไม่เกะกะจอ!)", "#38bdf8")
        else:
            self.mode_btn.config(
                text="🐄 โหมด: เลี้ยงสัตว์",
                bg="#d97706",
                fg="white",
                activebackground="#b45309",
            )
            self.mode_accent.config(bg="#f59e0b")
            self.root.configure(bg="#f59e0b")
            self.fish_overlay.set_visible(False)
            # Hide overlays by default (frames still track FiveM silently; click '🔓 แก้ตำแหน่ง' to show/edit)
            self.overlay.win.withdraw()
            self.overlay.set_locked(True)
            self.hunger_overlay.set_visible(False)
            self.hunger_overlay.set_locked(True)
            self.lock_btn.config(text="🔓 แก้ตำแหน่ง", bg="#1e293b", fg="#fbbf24")
            self._set_status("🐄 โหมดเลี้ยงสัตว์ — ซ่อนกรอบให้แล้ว (กด '🔓 แก้ตำแหน่ง' ถ้าต้องการขยับกรอบ)", "#fbbf24")

    # -----------------------------------------------------------------------
    # Lock / Calibration / Test
    # -----------------------------------------------------------------------
    def toggle_lock(self):
        if self.mode_var.get() == "fish":
            if self.running:
                self.stop_bot()
            new_lock = not self.hunger_overlay.locked
            self.fish_overlay.set_locked(True)
            self.fish_overlay.set_visible(False)
            self.hunger_overlay.set_locked(new_lock)
            self.hunger_overlay.set_visible((not new_lock) and bool(self.auto_eat_var.get()))
            if new_lock:
                self.lock_btn.config(text="🔓 แก้ตำแหน่ง", bg="#1e293b", fg="#fbbf24")
                self._set_status("ซ่อนและล็อกกรอบแล้ว", "#38bdf8")
            else:
                self.lock_btn.config(text="🔒 ซ่อน/ล็อก", bg="#0f172a", fg="#38bdf8")
                self._set_status("โหมดจัดวาง — ลากกรอบหิวได้เลย (วงตกปลาจับอัตโนมัติ)", "#94a3b8")
            return

        if self.running:
            self.stop_bot()
            self.overlay.win.deiconify()
            self.overlay.win.attributes("-topmost", True)
            self.overlay.set_locked(False)
            self.hunger_overlay.set_visible(bool(self.auto_eat_var.get()))
            self.hunger_overlay.set_locked(False)
            self.lock_btn.config(text="🔒 ซ่อน/ล็อก", bg="#0f172a", fg="#38bdf8")
            self._set_status("แสดงกรอบแล้ว — ลากจัดตำแหน่งได้เลย (กด '🔒 ซ่อน/ล็อก' เพื่อซ่อนกลับ)", "#38bdf8")
            return

        new_lock = not self.overlay.locked
        self.overlay.set_locked(new_lock)
        self.hunger_overlay.set_locked(new_lock)
        if new_lock:
            self.overlay.win.withdraw()
            self.hunger_overlay.set_visible(False)
            self.lock_btn.config(text="🔓 แก้ตำแหน่ง", bg="#1e293b", fg="#fbbf24")
            self._set_status("ซ่อนและล็อกกรอบแล้ว (ทำงานเบื้องหลังแบบไม่เกะกะจอ)", "#38bdf8")
        else:
            self.overlay.win.deiconify()
            self.overlay.win.attributes("-topmost", True)
            self.hunger_overlay.set_visible(bool(self.auto_eat_var.get()))
            self.lock_btn.config(text="🔒 ซ่อน/ล็อก", bg="#0f172a", fg="#38bdf8")
            self._set_status("โหมดจัดวาง — ลากกรอบทับปุ่ม 'กำลังโต' แล้วกด '🔒 ซ่อน/ล็อก'", "#94a3b8")

    def recalibrate_colors(self):
        was_locked = self.overlay.locked
        if not was_locked:
            self.overlay.set_locked(True)
            self.root.update()
            time.sleep(0.06)
        centers = self.overlay.get_screen_centers()
        samples = [sample_button_color(x, y) for (x, y) in centers]
        self.base_colors = smart_baseline(samples)
        if not was_locked:
            self.overlay.set_locked(False)
        self._save_config()
        self._set_status(f"จำสีปกติครบ {len(self.base_colors)} ช่องแล้ว", "#4ade80")

    def _test_click_slot1(self):
        centers = self.overlay.get_screen_centers()
        if not centers:
            return
        was_locked = self.overlay.locked
        self.overlay.set_locked(True)
        cx, cy = centers[0]
        rest = (cx, cy - 75)
        self._set_status(f"กำลังทดสอบคลิกช่อง 1 ({cx}, {cy})...", "#38bdf8")

        def _do():
            click_at(cx, cy, rest_pos=rest)
            if not was_locked and not self.running:
                self.overlay.set_locked(False)

        self.root.after(600, _do)

    # -----------------------------------------------------------------------
    # Start / Stop Bot
    # -----------------------------------------------------------------------
    def _poll_hotkey(self):
        pressed = bool(user32.GetAsyncKeyState(VK_END) & 0x8000)
        if pressed and not self._end_prev:
            self.toggle_bot()
        self._end_prev = pressed
        self.root.after(80, self._poll_hotkey)

    def toggle_bot(self):
        if self.running:
            self.stop_bot()
        else:
            self.start_bot()

    def _on_auto_ocr_toggle(self):
        if self.auto_ocr_var.get():
            self.timer_mode_var.set(False)
            self.next_timer_ts = 0.0
            if self.running:
                self._trigger_ocr_async()
        else:
            if not self.timer_mode_var.get():
                self._update_timer_badge("")
        self._save_config()

    def _on_timer_toggle(self):
        if self.timer_mode_var.get():
            self.auto_ocr_var.set(False)
            if self.running:
                period = max(5, int(self.timer_min_var.get()) * 60 + int(self.timer_sec_var.get()))
                self.next_timer_ts = time.time() + period
        elif not self.auto_ocr_var.get():
            self._update_timer_badge("")
        self._save_config()

    def _trigger_ocr_async(self, silent: bool = False):
        if self.ocr_in_progress:
            return
        self.ocr_in_progress = True
        self.last_ocr_attempt = time.time()

        def _worker():
            try:
                capture_ts = time.time()
                sx, sy, sw, sh = self.overlay.get_timer_scan_rect()
                timers = read_timers_from_screen(sx, sy, sw, sh)
                if timers:
                    chosen = pick_smart_timer_seconds(timers)
                    # Anchor to capture_ts (before OCR ran) so OCR latency (~2s) doesn't make us late!
                    self.next_timer_ts = capture_ts + chosen
                    self.last_ocr_sync_ts = time.time()
                    remain_now = max(1, int(self.next_timer_ts - time.time()))
                    mm, ss = divmod(remain_now, 60)
                    found_str = ", ".join(f"{t // 60}:{t % 60:02d}" for t in timers[:5])
                    prefix = "ซิงค์เวลาจากจอ" if silent else "อ่านเวลาจากจอได้"
                    self._set_status(f"{prefix} ({found_str}) -> กดใน {mm:02d}:{ss:02d}", "#38bdf8")
                elif not silent:
                    self._set_status("ยังไม่พบตัวเลขเวลา 'หิวใน' บนจอ (จะลองอ่านใหม่อัตโนมัติ)", "#fbbf24")
            finally:
                self.ocr_in_progress = False

        threading.Thread(target=_worker, daemon=True).start()

    def _on_auto_minimize_toggle(self):
        if self.auto_minimize_var.get():
            self.pause_unfocused_var.set(False)
            self._minimized_for_cycle = False
        self._save_config()

    def _on_auto_eat_toggle(self):
        self.hunger_overlay.set_visible(
            bool(self.auto_eat_var.get()) and (not self.hunger_overlay.locked) and (not self._bot_minimized)
        )
        if self.auto_eat_var.get():
            self._set_status("เปิดกินข้าวอัตโนมัติแล้ว (กด '🔓 แก้ตำแหน่ง' ถ้าต้องการขยับจุดอ่านหลอดหิว)", "#f97316")
        self._save_config()

    def _update_inv_cal_label(self):
        parts: list[str] = []
        if self.inv_search_pos[0] > 0 and self.inv_slot1_pos[0] > 0:
            parts.append("กระเป๋า ✓")
        if self.farm_close_pos[0] > 0:
            parts.append("ปุ่ม × ✓")
        if parts:
            self.inv_cal_lbl.config(
                text=" | ".join(parts) + " (ผูกตามจอ FiveM)",
                fg="#4ade80",
            )
        else:
            self.inv_cal_lbl.config(
                text="(ยังไม่ตั้งจุด — แนะนำกด 'ตั้งจุดกระเป๋า')",
                fg="#94a3b8",
            )

    def _calibrate_eat_points(self):
        """1-step hover calibration for Farm '×' close button."""
        def _worker():
            self._manual_action_active = True
            try:
                for sec in (3, 2, 1):
                    self._set_status(
                        f"เปิดเมนูเลี้ยงสัตว์ (H) แล้วเอาเมาส์ชี้ตรงปุ่ม '×' มุมขวาบน... ({sec} วิ)",
                        "#fb923c",
                    )
                    time.sleep(1.0)
                self.farm_close_pos = get_cursor_pos()
                frect = self._get_current_fivem_rect()
                if frect:
                    fx, fy, fw, fh = frect
                    self.farm_close_rel = ((self.farm_close_pos[0] - fx) / fw, (self.farm_close_pos[1] - fy) / fh)
                self._save_config()
                self.root.after(0, self._update_inv_cal_label)
                self._set_status(
                    f"บันทึกจุดปุ่มปิด (×) แล้ว! {self.farm_close_pos}",
                    "#4ade80",
                )
            finally:
                self._manual_action_active = False

        threading.Thread(target=_worker, daemon=True).start()

    def _get_eat_coords(self, fivem_hwnd) -> tuple[tuple[int, int] | None, tuple[int, int], int]:
        """Return (calibrated_farm_close_pos | None, hotbar1_pos, hotbar_dy) anchored to FiveM window."""
        rect = wintypes.RECT()
        user32.GetWindowRect(fivem_hwnd, ctypes.byref(rect))
        fw = max(800, rect.right - rect.left)
        fh = max(600, rect.bottom - rect.top)

        if self.farm_close_rel is not None:
            close_pos: tuple[int, int] | None = (
                rect.left + int(round(self.farm_close_rel[0] * fw)),
                rect.top + int(round(self.farm_close_rel[1] * fh)),
            )
        elif self.farm_close_pos[0] > 0:
            close_pos = self.farm_close_pos
        else:
            close_pos = None

        if self.hotbar1_rel is not None:
            hb1_pos = (
                rect.left + int(round(self.hotbar1_rel[0] * fw)),
                rect.top + int(round(self.hotbar1_rel[1] * fh)),
            )
        elif self.hotbar1_pos[0] > 0:
            hb1_pos = self.hotbar1_pos
        else:
            # Default proportional position for WAVEVY Left Hotbar Slot 1
            search_pos, slot1_pos, _slot_dx, _use_btn_dy = self._get_inv_coords(fivem_hwnd)
            hb1_pos = (max(20, slot1_pos[0] - int(fh * 0.145)), search_pos[1] + int(fh * 0.025))

        # Measured WAVEVY Hotbar vertical pitch (~87px on 1600x900/1080p)
        hotbar_dy = max(68, min(105, int(round(fh * 0.0935))))
        return close_pos, hb1_pos, hotbar_dy

    def _calibrate_inventory_points(self):
        """2-step 3s hover calibration for Wavevy Inventory Search bar & Slot 1."""
        def _worker():
            self._manual_action_active = True
            try:
                for sec in (3, 2, 1):
                    self._set_status(f"[1/2] เปิดกระเป๋า (T) แล้วเอาเมาส์ชี้ที่ช่อง Search... ({sec} วิ)", "#22d3ee")
                    time.sleep(1.0)
                self.inv_search_pos = get_cursor_pos()
                for sec in (3, 2, 1):
                    self._set_status(f"[2/2] เอาเมาส์ชี้ตรงกลางไอเทมช่องแรก (ซ้ายบน)... ({sec} วิ)", "#22d3ee")
                    time.sleep(1.0)
                self.inv_slot1_pos = get_cursor_pos()
                frect = self._get_current_fivem_rect()
                if frect:
                    fx, fy, fw, fh = frect
                    self.inv_search_rel = ((self.inv_search_pos[0] - fx) / fw, (self.inv_search_pos[1] - fy) / fh)
                    self.inv_slot1_rel = ((self.inv_slot1_pos[0] - fx) / fw, (self.inv_slot1_pos[1] - fy) / fh)
                self._save_config()
                self.root.after(0, self._update_inv_cal_label)
                self._set_status(
                    f"บันทึกจุดกระเป๋าแล้ว (ผูกตามหน้าต่าง FiveM)! Search={self.inv_search_pos}, ช่อง 1={self.inv_slot1_pos}",
                    "#4ade80",
                )
            finally:
                self._manual_action_active = False

        threading.Thread(target=_worker, daemon=True).start()

    def _get_inv_coords(self, fivem_hwnd) -> tuple[tuple[int, int], tuple[int, int], int, int]:
        """Return (search_pos, slot1_pos, slot_dx, use_btn_dy) anchored to FiveM's live window rect."""
        rect = wintypes.RECT()
        user32.GetWindowRect(fivem_hwnd, ctypes.byref(rect))
        fw = max(800, rect.right - rect.left)
        fh = max(600, rect.bottom - rect.top)

        if self.inv_search_rel is not None and self.inv_slot1_rel is not None:
            search_pos = (
                rect.left + int(round(self.inv_search_rel[0] * fw)),
                rect.top + int(round(self.inv_search_rel[1] * fh)),
            )
            slot1_pos = (
                rect.left + int(round(self.inv_slot1_rel[0] * fw)),
                rect.top + int(round(self.inv_slot1_rel[1] * fh)),
            )
        elif self.inv_search_pos != (0, 0) and self.inv_slot1_pos != (0, 0):
            search_pos = self.inv_search_pos
            slot1_pos = self.inv_slot1_pos
        else:
            # Default proportional positions for centered Wavevy Inventory
            search_pos = (rect.left + int(fw * 0.655), rect.top + int(fh * 0.228))
            slot1_pos = (rect.left + int(fw * 0.365), rect.top + int(fh * 0.325))

        slot_dx = int(fh * 0.098)   # ~106px on 1080p
        use_btn_dy = int(fh * 0.023)  # ~25px above center ('ใช้' button in right-click menu)
        return search_pos, slot1_pos, slot_dx, use_btn_dy

    def _calibrate_trunk_points(self):
        """3-step hover calibration for Red Locker: Car 1 card, Dual-Inv Left Slot 1, Dual-Inv Right Trunk."""
        def _worker():
            self._manual_action_active = True
            try:
                for sec in (3, 2, 1):
                    self._set_status(f"[1/3] กด E เปิดตู้แดง แล้วเอาเมาส์ชี้ที่ 'การ์ดรถคันที่ 1'... ({sec} วิ)", "#f472b6")
                    time.sleep(1.0)
                self.trunk_car1_pos = get_cursor_pos()
                for sec in (4, 3, 2, 1):
                    self._set_status(f"[2/3] คลิกขวา Open Trunk แล้วเอาเมาส์ชี้ 'ช่องไอเทม 1 ฝั่งซ้าย'... ({sec} วิ)", "#f472b6")
                    time.sleep(1.0)
                self.trunk_left_pos = get_cursor_pos()
                for sec in (3, 2, 1):
                    self._set_status(f"[3/3] เอาเมาส์ชี้พื้นที่ว่าง 'ฝั่งขวา (ท้ายรถ)'... ({sec} วิ)", "#f472b6")
                    time.sleep(1.0)
                self.trunk_right_pos = get_cursor_pos()
                frect = self._get_current_fivem_rect()
                if frect:
                    fx, fy, fw, fh = frect
                    self.trunk_car1_rel = ((self.trunk_car1_pos[0] - fx) / fw, (self.trunk_car1_pos[1] - fy) / fh)
                    self.trunk_left_rel = ((self.trunk_left_pos[0] - fx) / fw, (self.trunk_left_pos[1] - fy) / fh)
                    self.trunk_right_rel = ((self.trunk_right_pos[0] - fx) / fw, (self.trunk_right_pos[1] - fy) / fh)
                self._save_config()
                self._set_status(
                    f"บันทึกจุดตู้แดงแล้ว (ผูกตามหน้าต่าง FiveM)! รถ1={self.trunk_car1_pos}",
                    "#4ade80",
                )
            finally:
                self._manual_action_active = False

        threading.Thread(target=_worker, daemon=True).start()

    def _get_trunk_coords(self, fivem_hwnd) -> dict:
        """Return FiveM-anchored coordinates for Red Locker garage & Dual Trunk UI."""
        rect = wintypes.RECT()
        user32.GetWindowRect(fivem_hwnd, ctypes.byref(rect))
        fw = max(800, rect.right - rect.left)
        fh = max(600, rect.bottom - rect.top)

        if self.trunk_car1_rel is not None:
            car1 = (rect.left + int(round(self.trunk_car1_rel[0] * fw)), rect.top + int(round(self.trunk_car1_rel[1] * fh)))
        elif self.trunk_car1_pos[0] > 0:
            car1 = self.trunk_car1_pos
        else:
            car1 = (rect.left + int(fw * 0.275), rect.top + int(fh * 0.48))

        if self.trunk_left_rel is not None:
            left_slot1 = (rect.left + int(round(self.trunk_left_rel[0] * fw)), rect.top + int(round(self.trunk_left_rel[1] * fh)))
        elif self.trunk_left_pos[0] > 0:
            left_slot1 = self.trunk_left_pos
        else:
            left_slot1 = (rect.left + int(fw * 0.175), rect.top + int(fh * 0.255))

        if self.trunk_right_rel is not None:
            right_drop = (rect.left + int(round(self.trunk_right_rel[0] * fw)), rect.top + int(round(self.trunk_right_rel[1] * fh)))
        elif self.trunk_right_pos[0] > 0:
            right_drop = self.trunk_right_pos
        else:
            right_drop = (rect.left + int(fw * 0.68), rect.top + int(fh * 0.38))
        return {
            "car1": car1,
            "car_dx": int(fw * 0.175),
            "open_trunk_dy": int(fh * 0.015),
            "dual_search": (rect.left + int(fw * 0.805), rect.top + int(fh * 0.195)),
            "left_slot1": left_slot1,
            "right_drop": right_drop,
            "weight_rect": (
                rect.left + int(fw * 0.74),
                rect.top + int(fh * 0.78),
                int(fw * 0.22),
                int(fh * 0.17),
            ),
        }

    def _deposit_a1_to_trunk(
        self, fivem_hwnd, centers: list[tuple[int, int]], box_h: int, a1_count: int = 10, manual_test: bool = False
    ) -> bool:
        """
        Close Farm (H) -> press E (Red Locker) -> try Car 1..N:
        Right-click Car -> Open Trunk -> check 'X / 10 KG' -> if space available,
        search 'A1 Beef' -> drag from left Slot 1 to right Trunk -> confirm Enter -> close & reopen Farm.
        Returns True if A1 Beef was deposited into a car trunk; False if all trunks are full.
        """
        tc = self._get_trunk_coords(fivem_hwnd)
        num_cars = max(1, int(self.trunk_cars_var.get()))
        deposited = False
        full_trunks = 0

        for car_idx in range(num_cars):
            if not manual_test and self.stop_event.is_set():
                break
            restore_window(fivem_hwnd)
            time.sleep(0.20)
            if centers:
                click_at(centers[0][0], int(centers[0][1] - 75), rest_pos=None)
                time.sleep(0.15)

            # Close Farm menu safely via its '×' button
            self._close_farm_menu_safely(fivem_hwnd, centers, box_h)

            # Open Red Locker (E)
            self._set_status(f"A1 เต็ม 10 -> กด E เปิดตู้แดงเช็กท้ายรถคันที่ {car_idx + 1}/{num_cars}...", "#f472b6")
            send_scan_key(SCAN_E, hold=0.08)
            time.sleep(0.65)

            car_x = tc["car1"][0] + car_idx * tc["car_dx"]
            car_y = tc["car1"][1]
            car_state = is_car_ready(car_x, car_y)
            if car_state == "not_ready":
                self._set_status(
                    f"รถคันที่ {car_idx + 1} ไม่พร้อมใช้งาน (สีแดง) -> ข้ามไปคันถัดไป",
                    "#94a3b8",
                )
                send_scan_key(SCAN_ESC)
                time.sleep(0.35)
                continue
            right_click_at(car_x, car_y)
            time.sleep(0.28)
            click_at(car_x, car_y - tc["open_trunk_dy"], rest_pos=None)
            time.sleep(0.70)

            # Check trunk weight via fast 40ms inverted OCR ('0 / 10 KG' or '10 / 10 KG')
            w_txt = read_text_from_screen(*tc["weight_rect"], invert=True)
            weight = parse_trunk_weight(w_txt)
            if weight is not None:
                used_kg, max_kg = weight
                free_kg_f = max(0.0, max_kg - used_kg)
                if free_kg_f < 0.9:
                    full_trunks += 1
                    self._set_status(
                        f"ท้ายรถคันที่ {car_idx + 1} เต็มแล้ว ({used_kg:.0f}/{max_kg:.0f} KG) -> ลองคันถัดไป",
                        "#fbbf24",
                    )
                    send_scan_key(SCAN_ESC)
                    time.sleep(0.35)
                    continue
                move_qty = min(a1_count, max(1, int(free_kg_f)))
            else:
                move_qty = a1_count

            # Search 'A1 Beef' in Dual Inventory top-right Search bar
            paste_text_at(tc["dual_search"][0], tc["dual_search"][1], "A1 Beef")
            time.sleep(0.30)

            # Locate A1 Beef icon via OpenCV template matching first, fallback to calibrated left_slot1
            src_x, src_y = tc["left_slot1"]
            frect_now = get_window_rect(fivem_hwnd)
            if frect_now:
                fx, fy, fw, fh = frect_now
                m_a1 = find_template_in_rect("a1_beef.png", fx + int(fw * 0.10), fy + int(fh * 0.15), int(fw * 0.42), int(fh * 0.45), threshold=0.62)
                if m_a1 is not None:
                    src_x, src_y = m_a1[0], m_a1[1]

            if has_item_in_slot(src_x, src_y):
                drag_from_to(
                    src_x,
                    src_y,
                    tc["right_drop"][0],
                    tc["right_drop"][1],
                )
                time.sleep(0.25)
                # Confirm quantity dialog (if server prompts for amount)
                set_clipboard_text(str(move_qty))
                time.sleep(0.04)
                send_vk_combo(VK_CONTROL, VK_A)
                send_vk_combo(VK_CONTROL, VK_V)
                time.sleep(0.08)
                send_vk_key(VK_RETURN)
                time.sleep(0.50)
                deposited = True
                self._set_status(
                    f"ฝาก A1 Beef ({move_qty} ชิ้น) เข้าท้ายรถคันที่ {car_idx + 1} เรียบร้อยแล้ว!",
                    "#4ade80",
                )

            # Clear search bar & close Dual Inventory
            paste_text_at(tc["dual_search"][0], tc["dual_search"][1], "")
            time.sleep(0.10)
            send_scan_key(SCAN_ESC)
            time.sleep(0.40)
            if deposited:
                break

        if not deposited:
            if full_trunks > 0:
                self.all_trunks_full = True
                self._set_status("ท้ายรถทุกคันเต็มแล้ว (10/10 KG) — ไม่สามารถฝาก A1 เพิ่มได้", "#fbbf24")
            else:
                self._set_status("เปิดท้ายรถไม่สำเร็จ (ลองยืนชิดตู้แดง + ตั้งจุดตู้แดงชี้กลางรูปรถคันที่ 1)", "#f87171")

        # Reopen Farm menu (H)
        _sh, parsed_farm = self._detect_farm_panel_state()
        if parsed_farm is None:
            press_h_and_restore(target_hwnd=fivem_hwnd)
            time.sleep(1.10)
        return deposited

    def _test_deposit_trunk_now(self):
        """Manual 1-click test for Red Locker -> Open Trunk -> Deposit A1 Beef."""
        def _worker():
            self._manual_action_active = True
            try:
                fivem_hwnd = self.last_fivem_hwnd if (self.last_fivem_hwnd and user32.IsWindow(self.last_fivem_hwnd)) else find_fivem_window()
                if not fivem_hwnd:
                    self._set_status("ไม่พบหน้าต่าง FiveM สำหรับทดสอบฝากท้ายรถ", "#f87171")
                    return
                centers = self.overlay.get_screen_centers()
                box_h = max(24, self.overlay.h - self.overlay.HEADER_H - 5)
                self._deposit_a1_to_trunk(fivem_hwnd, centers, box_h, a1_count=10, manual_test=True)
            finally:
                self._manual_action_active = False

        threading.Thread(target=_worker, daemon=True).start()

    def _minimize_bot(self):
        if self._bot_minimized:
            return
        self._bot_minimized = True
        try:
            self.overlay.win.withdraw()
            self.hunger_overlay.win.withdraw()
            self.root.overrideredirect(False)
            self.root.iconify()
        except Exception:
            self._bot_minimized = False

    def _on_root_map(self, event):
        if event.widget is self.root and self._bot_minimized:
            try:
                if self.root.state() == "normal":
                    self.root.after(30, self._restore_bot)
            except Exception:
                pass

    def _restore_bot(self):
        if not self._bot_minimized:
            return
        self._bot_minimized = False
        try:
            if self.root.state() == "iconic":
                self.root.deiconify()
            self.root.overrideredirect(True)
            self.root.attributes("-topmost", True)
            self._position_hud()
            if not self.overlay.locked and self.mode_var.get() != "fish":
                self.overlay.win.deiconify()
                self.overlay.win.attributes("-topmost", True)
            if not self.hunger_overlay.locked and self.auto_eat_var.get():
                self.hunger_overlay.set_visible(True)
        except Exception:
            pass

    def _update_timer_badge(self, text: str):
        def _apply():
            self.timer_badge.config(text=text)
            if self._bot_minimized and text:
                self.root.title(f"{APP_NAME} {text}")
            else:
                self.root.title(f"{APP_NAME} — FiveM Farm Helper")

        self.root.after(0, _apply)

    def start_bot(self):
        if self.mode_var.get() == "fish":
            self.fish_overlay.set_visible(False)
            self.fish_overlay.set_locked(True)
            self.hunger_overlay.set_visible(False)
            self.hunger_overlay.set_locked(True)
            self.lock_btn.config(text="🔓 แก้ตำแหน่ง", bg="#1e293b", fg="#fbbf24")
            self.root.update()
            time.sleep(0.05)
            self._save_config()
            self.fish_run_count = 0
            self.fish_bait_count = None
            self.running = True
            self.stop_event.clear()
            self.start_btn.config(text="⏹ หยุดบอท", bg="#dc2626", activebackground="#b91c1c")
            self.dot_label.config(fg="#22c55e")
            if self.fish_stop_enabled_var.get():
                self._set_status(
                    "🎣 โหมดตกปลาทำงานอยู่ (หยุดอัตโนมัติเมื่อเหยื่อหมด/กระเป๋าเต็ม) — รอวงตกปลาขึ้น!",
                    "#4ade80",
                )
            else:
                self._set_status("🎣 โหมดตกปลาทำงานอยู่ — รอวงตกปลาขึ้นแล้วจะกด SPACE ให้ทันที!", "#4ade80")
            self.worker_thread = threading.Thread(target=self._fishing_loop, daemon=True)
            self.worker_thread.start()
            return

        self.overlay.set_locked(True)
        self.overlay.win.withdraw()
        self.hunger_overlay.set_locked(True)
        self.hunger_overlay.set_visible(False)
        self.lock_btn.config(text="🔓 แก้ตำแหน่ง", bg="#1e293b", fg="#fbbf24")
        self.root.update()
        time.sleep(0.06)

        centers = self.overlay.get_screen_centers()
        if len(self.base_colors) != len(centers):
            samples = [sample_button_color(x, y) for (x, y) in centers]
            self.base_colors = smart_baseline(samples)

        self._save_config()
        self.running = True
        self.stop_event.clear()
        self.last_click_times = [0.0] * len(centers)
        self.next_timer_ts = 0.0
        self.last_ocr_attempt = 0.0
        self.last_cow_check_ts = 0.0
        self._minimized_for_cycle = False
        self._startup_menu_checked = False
        self._manual_action_active = False
        self._harvested_this_run = False
        self.all_trunks_full = False

        if self.timer_mode_var.get():
            period = max(5, int(self.timer_min_var.get()) * 60 + int(self.timer_sec_var.get()))
            self.next_timer_ts = time.time() + period
        elif self.auto_ocr_var.get():
            # Let _bot_loop open Farm (H) first if closed, then trigger OCR immediately without lock contention
            self.last_ocr_attempt = 0.0

        self.start_btn.config(text="⏹ หยุดบอท", bg="#dc2626", activebackground="#b91c1c")
        self.dot_label.config(fg="#22c55e")
        self._set_status("กำลังเฝ้าดูทั้ง 5 ช่อง + อ่านเวลาจากจอ... (เล่นเว็บอีกจอได้เลย)", "#4ade80")

        self.worker_thread = threading.Thread(target=self._bot_loop, daemon=True)
        self.worker_thread.start()

    def stop_bot(self, status_text: str | None = None, status_color: str = "#94a3b8"):
        self.running = False
        self.stop_event.set()
        self._minimized_for_cycle = False
        self._restore_bot()
        self.start_btn.config(text="▶ เริ่มบอท", bg="#16a34a", activebackground="#15803d")
        self.dot_label.config(fg="#64748b")
        self._update_timer_badge("")
        if status_text:
            self._set_status(status_text, status_color)
        else:
            self._set_status("หยุดทำงานแล้ว (กด '🔓 แก้ตำแหน่ง' เพื่อขยับกรอบ)", "#94a3b8")

    def _fishing_loop(self):
        """High-speed (~60-100 FPS) color-agnostic circular fishing skill-check loop with auto-E recast."""
        cached_arc: tuple[float, float] | None = None
        cached_arc_hits = 0
        cached_arc_ts = 0.0
        prev_needle: float | None = None
        prev_ts = 0.0
        moved_frames = 0
        total_cw_travel = 0.0
        omega = 150.0  # clockwise angular velocity (deg/sec)
        last_press_ts = 0.0
        last_wheel_ts = time.time()
        last_e_ts = 0.0
        wheel_seen_start = 0.0
        pressed_this_wheel = False
        panel_seen_while_fishing = False
        post_space_check_ts = 0.0
        post_e_panel_check_ts = 0.0
        invisible_streak = 0
        consecutive_e_no_wheel = 0
        consecutive_e_no_panel = 0
        last_bait_read_ts = 0.0
        zero_bait_streak = 0
        auto_circle: tuple[int, int, int] | None = None
        auto_circle_frect: tuple[int, int, int, int] | None = None
        last_auto_scan_ts = 0.0
        eat_thread: threading.Thread | None = None
        bait_thread: threading.Thread | None = None
        pending_return_after_space: tuple[int, tuple[int, int]] | None = None
        round_dbg: dict = {}
        prev_wheel_rgb = None

        def _get_active_wheel_circle() -> tuple[int, int, int]:
            nonlocal auto_circle, auto_circle_frect
            fh = (
                self.last_fivem_hwnd
                if (self.last_fivem_hwnd and user32.IsWindow(self.last_fivem_hwnd))
                else find_fivem_window()
            )
            if fh:
                self.last_fivem_hwnd = fh
                frect = get_window_rect(fh)
                if frect:
                    if auto_circle is not None and frect == auto_circle_frect:
                        return auto_circle
                    if frect != auto_circle_frect:
                        auto_circle = None
                        auto_circle_frect = frect
                    fx, fy, fw, fh_px = frect
                    return (int(fx + fw * 0.50), int(fy + fh_px * 0.50), max(30, int(fh_px * 0.068)))
            return self.fish_overlay.get_wheel_circle()

        def _update_bait_badge(val: int):
            self.fish_bait_count = val
            self.root.after(
                0,
                lambda c=self.fish_run_count, b=val: self.count_lbl.config(text=f"ตกแล้ว {c} | เหยื่อ {b}"),
            )

        def _focus_fivem_reliable(hwnd: int):
            """Switch foreground to FiveM from MooWave's own Tk main thread first (Windows allows
            the foreground thread to hand off focus unconditionally!), then verify with focus_window."""
            if not hwnd:
                return
            done_ev = threading.Event()

            def _ui_focus():
                try:
                    user32.AllowSetForegroundWindow(0xFFFFFFFF)
                    if user32.IsIconic(hwnd):
                        user32.ShowWindow(hwnd, SW_RESTORE)
                    user32.BringWindowToTop(hwnd)
                    user32.SetForegroundWindow(hwnd)
                except Exception:
                    pass
                finally:
                    done_ev.set()

            try:
                self.root.after(0, _ui_focus)
                done_ev.wait(0.25)
            except Exception:
                pass
            if user32.GetForegroundWindow() != hwnd:
                restore_window(hwnd)
                focus_window(hwnd)

        def _do_hold_e(
            reason: str,
            focus_wait: float = 0.045,
            restore_after: bool = True,
            hold: float = 1.45,
            force_reliable_focus: bool = False,
        ) -> bool:
            """Hold E to cast. Uses zero-yank atomic hop during fishing, and guaranteed reliable focus on startup."""
            nonlocal last_e_ts, last_wheel_ts, consecutive_e_no_wheel, post_e_panel_check_ts
            nonlocal pending_return_after_space
            fivem_hwnd = (
                self.last_fivem_hwnd
                if (self.last_fivem_hwnd and user32.IsWindow(self.last_fivem_hwnd))
                else find_fivem_window()
            )
            if not fivem_hwnd:
                self._set_status("🎣 ไม่พบหน้าต่าง FiveM สำหรับกด E", "#f87171")
                return False
            self.last_fivem_hwnd = fivem_hwnd
            prev_hwnd = user32.GetForegroundWindow()
            prev_title = get_window_title(prev_hwnd).lower()
            was_in_fivem = "fivem" in prev_title
            from_moowave = "moowave" in prev_title
            self._set_status(reason, "#38bdf8")
            if force_reliable_focus or from_moowave:
                # Guaranteed foreground switch (even if overrideredirect HUD left was_in_fivem=True
                # while Tk still held mouse capture!):
                prev_pos = get_cursor_pos()
                _focus_fivem_reliable(fivem_hwnd)
                if focus_wait > 0 and self.stop_event.wait(focus_wait):
                    return False
                if user32.GetForegroundWindow() != fivem_hwnd:
                    _focus_fivem_reliable(fivem_hwnd)
                    time.sleep(0.04)
                send_hold_e(hold=hold)
                if restore_after and prev_hwnd and prev_hwnd != fivem_hwnd and not from_moowave and not was_in_fivem:
                    focus_window(prev_hwnd)
                    user32.SetCursorPos(int(prev_pos[0]), int(prev_pos[1]))
            elif was_in_fivem:
                send_hold_e(hold=hold)
            elif restore_after:
                fast_focus_hold_e_hop(fivem_hwnd, prev_hwnd, hold=hold, pre_wait=focus_wait)
            else:
                prev_pos = get_cursor_pos()
                _focus_fivem_reliable(fivem_hwnd)
                if focus_wait > 0 and self.stop_event.wait(focus_wait):
                    return False
                send_hold_e(hold=hold)
                pending_return_after_space = (prev_hwnd, prev_pos)
            last_e_ts = time.time()
            last_wheel_ts = last_e_ts
            consecutive_e_no_wheel += 1
            # Schedule non-blocking panel check 1.2s later (fast retry if FiveM missed E, never wait 18s!)
            post_e_panel_check_ts = last_e_ts + 1.2
            self._set_status("🎣 กด E ค้างเหวี่ยงเบ็ดแล้ว! กำลังรอวงตกปลาขึ้น...", "#4ade80")
            return False

        # On bot start: wait for Start-button mouse release -> guaranteed FiveM focus -> Hold E (1.55s) IMMEDIATELY!
        if not self.stop_event.is_set():
            t_rel = time.time()
            while (user32.GetAsyncKeyState(VK_LBUTTON) & 0x8000) and (time.time() - t_rel) < 0.35:
                time.sleep(0.015)
            time.sleep(0.04)
            cx0, cy0, rad0 = _get_active_wheel_circle()
            vis0, _, _, _ = detect_fishing_wheel(cx0, cy0, rad0, sat_thresh=int(self.fish_sat_var.get()))
            if not vis0:
                if _do_hold_e(
                    "🎣 เริ่มบอทตกปลา -> โฟกัสจอเกมและกด E ค้างทันที...",
                    focus_wait=0.06,
                    restore_after=True,
                    hold=1.55,
                    force_reliable_focus=True,
                ):
                    return

        while not self.stop_event.is_set():
            try:
                cx, cy, radius = _get_active_wheel_circle()
                sat_thresh = int(self.fish_sat_var.get())
                lead_ms = int(self.fish_lead_ms_var.get())
                auto_e = True
                lv_now = max(1, min(5, int(self.fish_level_var.get())))
                idle_e_sec = FISH_LEVEL_BASE_SEC.get(lv_now, 12) + 6
                now = time.time()

                # ALWAYS auto-locate the exact pixel-perfect circle with OpenCV first whenever
                # auto_circle is not yet locked — never rely on a rough 0.50/0.50 guess!
                if auto_circle is None and (now - last_auto_scan_ts) >= 0.06:
                    last_auto_scan_ts = now
                    fh_scan = (
                        self.last_fivem_hwnd
                        if (self.last_fivem_hwnd and user32.IsWindow(self.last_fivem_hwnd))
                        else find_fivem_window()
                    )
                    if fh_scan:
                        found_circle = auto_locate_fishing_wheel(fh_scan)
                        if found_circle is not None:
                            auto_circle = found_circle
                            auto_circle_frect = get_window_rect(fh_scan)
                            cx, cy, radius = found_circle
                            prev_wheel_rgb = None
                            prev_needle = None
                            cached_arc = None
                            cached_arc_hits = 0

                # Once target arc is confirmed for 2 frames, skip ring scan for 2x faster needle tracking!
                # If wheel has been visible >= 0.40s with < 2 moved frames, static detector is likely stuck
                # on a stationary dock/background patch while a dark needle is spinning -> switch to motion mode!
                need_target = (cached_arc is None) or (cached_arc_hits < 2)
                use_motion_first = (
                    wheel_seen_start > 0.0
                    and (now - wheel_seen_start) >= 0.40
                    and moved_frames < 2
                )
                visible, needle_deg, arc, cur_rgb = detect_fishing_wheel(
                    cx,
                    cy,
                    radius,
                    sat_thresh=sat_thresh,
                    need_target=need_target,
                    debug_out=round_dbg,
                    prev_rgb=prev_wheel_rgb,
                    prev_needle_hint=prev_needle,
                    prefer_motion=use_motion_first,
                )
                now = time.time()

                # If wheel suddenly appeared on fallback BEFORE auto_circle was locked, immediately lock exact center!
                if visible and auto_circle is None:
                    fh_scan = (
                        self.last_fivem_hwnd
                        if (self.last_fivem_hwnd and user32.IsWindow(self.last_fivem_hwnd))
                        else find_fivem_window()
                    )
                    if fh_scan:
                        found_circle = auto_locate_fishing_wheel(fh_scan)
                        if found_circle is not None:
                            auto_circle = found_circle
                            auto_circle_frect = get_window_rect(fh_scan)
                            cx, cy, radius = found_circle
                            visible, needle_deg, arc, cur_rgb = detect_fishing_wheel(
                                cx,
                                cy,
                                radius,
                                sat_thresh=sat_thresh,
                                need_target=True,
                                debug_out=round_dbg,
                                prev_rgb=None,
                                prev_needle_hint=None,
                            )
                            now = time.time()

                prev_wheel_rgb = cur_rgb if visible else None

                if not visible:
                    # 3-frame flicker debounce while a wheel is active so a 1-frame capture hiccup
                    # never aborts tracking mid-wheel!
                    if wheel_seen_start > 0.0 and invisible_streak < 2:
                        invisible_streak += 1
                        self.stop_event.wait(0.015)
                        continue
                    invisible_streak = 0
                    # If a wheel stayed up >= 2.0s and vanished WITHOUT us pressing SPACE,
                    # log the miss + wheel snapshot, then immediately Hold E (no 18s wait)!
                    if (
                        wheel_seen_start > 0.0
                        and not pressed_this_wheel
                        and (now - wheel_seen_start) >= 2.0
                    ):
                        _log_fishing_event(
                            {
                                "status": "miss",
                                "seen_sec": round(now - wheel_seen_start, 2),
                                "moved_frames": moved_frames,
                                "had_arc": cached_arc is not None,
                                "arc": list(cached_arc) if cached_arc else None,
                                "needle_rgb": round_dbg.get("needle_rgb"),
                                "arc_rgb": round_dbg.get("arc_rgb"),
                                "med_ring": round_dbg.get("med_ring"),
                                "med_in": round_dbg.get("med_in"),
                                "p94": round_dbg.get("p94"),
                                "thr": round_dbg.get("thr"),
                                "max_dist": round_dbg.get("max_dist"),
                            },
                            miss_shot=round_dbg.get("shot"),
                        )
                        round_dbg.clear()
                        wheel_seen_start = 0.0
                        cached_arc = None
                        cached_arc_hits = 0
                        prev_needle = None
                        moved_frames = 0
                        total_cw_travel = 0.0
                        omega = 150.0
                        if auto_e and (now - last_e_ts) >= 3.0:
                            self.stop_event.wait(0.8)
                            if not self.stop_event.is_set():
                                fh_m = (
                                    self.last_fivem_hwnd
                                    if (self.last_fivem_hwnd and user32.IsWindow(self.last_fivem_hwnd))
                                    else find_fivem_window()
                                )
                                # Only press E if we actually exited fishing mode (panel vanished)!
                                # If FISHING SYSTEM panel is still up, keep watching immediately so we never miss the next wheel!
                                if not (panel_seen_while_fishing and fh_m and is_fishing_panel_visible(fh_m)):
                                    if _do_hold_e("🎣 พลาดรอบเมื่อกี้ (หลุดโหมดตก) -> สลับกด E ค้างแบบไว!", focus_wait=0.035):
                                        return
                        continue

                    round_dbg.clear()
                    wheel_seen_start = 0.0
                    pressed_this_wheel = False
                    cached_arc = None
                    cached_arc_hits = 0
                    prev_needle = None
                    moved_frames = 0
                    total_cw_travel = 0.0
                    omega = 150.0

                    # Non-blocking post-E panel check (2.4s after _do_hold_e, only while no wheel is active)
                    if post_e_panel_check_ts > 0.0 and now >= post_e_panel_check_ts:
                        post_e_panel_check_ts = 0.0
                        fh_pe = (
                            self.last_fivem_hwnd
                            if (self.last_fivem_hwnd and user32.IsWindow(self.last_fivem_hwnd))
                            else find_fivem_window()
                        )
                        if fh_pe:
                            if is_fishing_panel_visible(fh_pe):
                                panel_seen_while_fishing = True
                                consecutive_e_no_panel = 0
                            else:
                                consecutive_e_no_panel += 1
                                if (
                                    bool(self.fish_stop_enabled_var.get())
                                    and self.fish_bait_count is not None
                                    and self.fish_bait_count <= 1
                                    and consecutive_e_no_panel >= 2
                                ):
                                    self.root.after(
                                        0,
                                        lambda cnt=self.fish_run_count: self.stop_bot(
                                            f"🎉 เหยื่อหมดแล้ว (เหลือ 0) — ตกได้ {cnt} ตัว -> หยุดบอทอัตโนมัติ!",
                                            "#22c55e",
                                        ),
                                    )
                                    return
                                # If 1st E didn't open the fishing panel (e.g. FiveM was waking up),
                                # retry IMMEDIATELY instead of waiting 18 seconds!
                                if auto_e and consecutive_e_no_panel == 1:
                                    if _do_hold_e(
                                        "🎣 กด E รอบแรกยังไม่ติด -> ลองกด E ซ้ำทันที...",
                                        focus_wait=0.06,
                                        restore_after=True,
                                        hold=1.55,
                                        force_reliable_focus=True,
                                    ):
                                        return
                                    continue

                    # Fast post-SPACE miss check (~2.2s after pressing SPACE):
                    # If the 'FISHING SYSTEM' panel was visible while fishing and vanished after SPACE,
                    # we missed SPACE and exited fishing -> Hold E immediately instead of waiting 18s!
                    if (
                        auto_e
                        and post_space_check_ts > 0.0
                        and now >= post_space_check_ts
                        and (now - last_e_ts) >= 3.0
                    ):
                        post_space_check_ts = 0.0
                        fh_chk = (
                            self.last_fivem_hwnd
                            if (self.last_fivem_hwnd and user32.IsWindow(self.last_fivem_hwnd))
                            else find_fivem_window()
                        )
                        if panel_seen_while_fishing and fh_chk and not is_fishing_panel_visible(fh_chk):
                            time.sleep(0.35)
                            if not self.stop_event.is_set() and not is_fishing_panel_visible(fh_chk):
                                if _do_hold_e("🎣 หลุดโหมดตกปลา / เหยื่ออาจหมด -> ลองกด E ค้างเช็กต่อ..."):
                                    return
                                continue

                    # Non-blocking Auto-Eat check between fishing skill-checks:
                    # Runs in a background thread so the 60-100 FPS fishing wheel loop NEVER stops
                    # and STILL presses SPACE immediately if a wheel appears while eating!
                    if (
                        self.auto_eat_var.get()
                        and (now - self.last_hunger_check_ts) >= 8.0
                        and (eat_thread is None or not eat_thread.is_alive())
                    ):
                        self.last_hunger_check_ts = now
                        rx, ry, rw, rh = self.hunger_overlay.get_scan_rect()
                        h_pct = read_hunger_arc_percent(rx, ry, rw, rh)
                        if h_pct is not None:
                            self.root.after(0, lambda v=h_pct: self.hunger_overlay.set_value(v))
                            thresh = int(self.hunger_thresh_var.get())
                            if h_pct <= thresh and (now - self.last_eat_ts) >= 45.0:
                                fivem_hwnd_eat = (
                                    self.last_fivem_hwnd
                                    if (self.last_fivem_hwnd and user32.IsWindow(self.last_fivem_hwnd))
                                    else find_fivem_window()
                                )
                                if fivem_hwnd_eat:
                                    self.last_eat_ts = now
                                    self._set_status(
                                        f"🎣 หิว {h_pct}% (≤{thresh}%) -> กินข้าวแบบไม่หยุดกด SPACE...",
                                        "#f97316",
                                    )

                                    def _bg_eat(fh=fivem_hwnd_eat):
                                        try:
                                            self._auto_eat_food(fh, [], 30, reopen_farm=False)
                                        except Exception:
                                            pass

                                    eat_thread = threading.Thread(target=_bg_eat, daemon=True)
                                    eat_thread.start()

                    # Non-blocking periodic bait OCR ('เหยื่อตกปลา > NNN') in a background thread
                    # so _fishing_loop NEVER stalls for OCR right when a fishing wheel spawns!
                    if (
                        (now - last_bait_read_ts) >= 5.0
                        and (bait_thread is None or not bait_thread.is_alive())
                    ):
                        last_bait_read_ts = now
                        fh_bait = (
                            self.last_fivem_hwnd
                            if (self.last_fivem_hwnd and user32.IsWindow(self.last_fivem_hwnd))
                            else find_fivem_window()
                        )
                        if fh_bait and is_fishing_panel_visible(fh_bait):
                            panel_seen_while_fishing = True

                            def _bg_bait_ocr(fh=fh_bait):
                                nonlocal zero_bait_streak
                                try:
                                    bv = read_fishing_bait_count(fh)
                                    if bv is not None:
                                        _update_bait_badge(bv)
                                        if bv == 0:
                                            zero_bait_streak += 1
                                        else:
                                            zero_bait_streak = 0
                                except Exception:
                                    pass

                            bait_thread = threading.Thread(target=_bg_bait_ocr, daemon=True)
                            bait_thread.start()

                    if (
                        bool(self.fish_stop_enabled_var.get())
                        and zero_bait_streak >= 3
                        and (now - last_wheel_ts) >= 8.0
                    ):
                        self.root.after(
                            0,
                            lambda cnt=self.fish_run_count: self.stop_bot(
                                f"🎉 เหยื่อหมดแล้ว (เหลือ 0) — ตกได้ {cnt} ตัว -> หยุดบอทอัตโนมัติ!",
                                "#22c55e",
                            ),
                        )
                        return

                    # If no wheel appeared for idle_e_sec (e.g. missed SPACE and exited fishing), hold E to re-enter!
                    if auto_e and (now - last_wheel_ts) >= idle_e_sec and (now - last_e_ts) >= idle_e_sec:
                        if bool(self.fish_stop_enabled_var.get()):
                            if self.fish_bait_count == 0 and consecutive_e_no_wheel >= 2:
                                self.root.after(
                                    0,
                                    lambda cnt=self.fish_run_count: self.stop_bot(
                                        f"🎉 เหยื่อหมดแล้ว (เหลือ 0) — ตกได้ {cnt} ตัว -> หยุดบอทอัตโนมัติ!",
                                        "#22c55e",
                                    ),
                                )
                                return
                            max_idle_e = 5 if (self.fish_bait_count is not None and self.fish_bait_count > 1) else 4
                            if consecutive_e_no_wheel >= max_idle_e:
                                if self.fish_bait_count is not None and self.fish_bait_count > 0:
                                    msg = (
                                        f"⚠️ ไม่พบวงตกปลาหลังกด E {consecutive_e_no_wheel} ครั้งติด "
                                        f"(เหยื่อล่าสุดเหลือ {self.fish_bait_count} — กระเป๋าอาจเต็ม/หลุดจุดตก) -> หยุดบอท"
                                    )
                                else:
                                    msg = f"🎉 เหยื่อหมด / กระเป๋าเต็ม (ตกได้ {self.fish_run_count} ตัว) -> หยุดบอทอัตโนมัติ!"
                                self.root.after(0, lambda m=msg: self.stop_bot(m, "#f59e0b" if self.fish_bait_count else "#22c55e"))
                                return
                        if _do_hold_e(f"🎣 ไม่พบวงตกปลาเกิน {idle_e_sec} วิ -> กด E ค้างเข้าตกปลาใหม่..."):
                            return
                    self.stop_event.wait(0.05)
                    continue

                invisible_streak = 0
                consecutive_e_no_wheel = 0
                consecutive_e_no_panel = 0
                post_e_panel_check_ts = 0.0
                last_wheel_ts = now
                if wheel_seen_start == 0.0:
                    wheel_seen_start = now
                    pressed_this_wheel = False
                    post_space_check_ts = 0.0
                    if not (self.last_fivem_hwnd and user32.IsWindow(self.last_fivem_hwnd)):
                        self.last_fivem_hwnd = find_fivem_window()
                    if self.last_fivem_hwnd and is_fishing_panel_visible(self.last_fivem_hwnd):
                        panel_seen_while_fishing = True

                if arc is not None and arc[1] >= 26.0:
                    # A real target arc is STATIONARY while the needle spins — only confirm cached_arc_hits
                    # when two consecutive detections agree within +-8 deg (prevents a moving needle from locking in!)
                    if cached_arc is not None:
                        d_st = abs(((arc[0] - cached_arc[0] + 180.0) % 360.0) - 180.0)
                        if d_st <= 8.0:
                            cached_arc = arc
                            cached_arc_hits += 1
                        else:
                            cached_arc = arc
                            cached_arc_hits = 1
                    else:
                        cached_arc = arc
                        cached_arc_hits = 1
                    cached_arc_ts = now
                elif cached_arc is not None and (now - cached_arc_ts) > 5.5:
                    cached_arc = None
                    cached_arc_hits = 0

                if needle_deg is not None:
                    if prev_needle is not None:
                        dt = now - prev_ts
                        if 0.003 <= dt <= 0.15:
                            # Needle always spins clockwise (require >=1.2 deg step to ignore 0.5 deg jitter while paused!)
                            d_ang = (needle_deg - prev_needle) % 360.0
                            if 1.2 <= d_ang <= 90.0:
                                moved_frames += 1
                                total_cw_travel += d_ang
                                inst_omega = d_ang / dt
                                if 85.0 <= inst_omega <= 360.0:
                                    omega = 0.70 * inst_omega + 0.30 * omega
                    prev_needle = needle_deg
                    prev_ts = now

                    # Fire SPACE ONLY after the wheel is past fade-in (>= 0.22s) AND the needle has
                    # genuinely spun >= 8.0 deg clockwise across >= 3 frames (so it NEVER fires
                    # before the needle actually starts running!) AND target arc is confirmed stationary.
                    if (
                        wheel_seen_start > 0.0
                        and (now - wheel_seen_start) >= 0.22
                        and moved_frames >= 3
                        and total_cw_travel >= 8.0
                        and cached_arc is not None
                        and cached_arc_hits >= 2
                        and (now - last_press_ts) >= 0.45
                    ):
                        arc_start, arc_len = cached_arc
                        prev_hwnd = user32.GetForegroundWindow()
                        was_in_fivem = "fivem" in get_window_title(prev_hwnd).lower()
                        # Calibrated directly from live telemetry (2026-12-28):
                        # - Firing 37..42 deg before arc_start (+195ms lead) missed EARLY 100% of the time!
                        # - Firing 24..32 deg before arc_start hit 100% (8/8) dead-center in the 39-deg arc!
                        # Unfocused +125ms lead (=170ms total) + 9 deg inside margin -> fires ~25 deg (125ms)
                        # before arc_start and lands dead-center with ~19 deg safety margin on both sides!
                        eff_lead_ms = (lead_ms + 15) if was_in_fivem else (lead_ms + 125)
                        margin = min(7.5 if was_in_fivem else 9.0, arc_len * 0.28)
                        pred_omega = max(135.0, min(omega, 210.0))
                        pred_deg = (needle_deg + pred_omega * (eff_lead_ms / 1000.0)) % 360.0
                        # When unfocused (cross-monitor), ONLY fire on pred_deg — never fire on needle_deg
                        # already deep inside the arc (by the time focus switches, needle would be past arc_end!).
                        should_fire = _angle_in_arc(pred_deg, arc_start, arc_len, margin=margin) or (
                            was_in_fivem and _angle_in_arc(needle_deg, arc_start, arc_len, margin=margin)
                        )
                        if should_fire:
                            fivem_hwnd = (
                                self.last_fivem_hwnd
                                if (self.last_fivem_hwnd and user32.IsWindow(self.last_fivem_hwnd))
                                else find_fivem_window()
                            )
                            if not was_in_fivem and fivem_hwnd:
                                fast_focus_space_hop(fivem_hwnd, prev_hwnd)
                            else:
                                send_space_key(hold=0.045, post_delay=0.020)
                                if pending_return_after_space is not None:
                                    ret_hwnd, ret_pos = pending_return_after_space
                                    pending_return_after_space = None
                                    ret_title = get_window_title(ret_hwnd).lower()
                                    if ret_hwnd and ret_hwnd != fivem_hwnd and "moowave" not in ret_title:
                                        focus_window(ret_hwnd)
                                    user32.SetCursorPos(int(ret_pos[0]), int(ret_pos[1]))
                                    time.sleep(0.015)
                                    user32.SetCursorPos(int(ret_pos[0]), int(ret_pos[1]))
                            last_press_ts = time.time()
                            pressed_this_wheel = True
                            post_space_check_ts = last_press_ts + 2.2
                            self.click_count += 1
                            self.fish_run_count += 1
                            _log_fishing_event(
                                {
                                    "status": "hit",
                                    "run_count": self.fish_run_count,
                                    "needle_deg": round(needle_deg, 1),
                                    "pred_deg": round(pred_deg, 1),
                                    "arc_start": round(arc_start, 1),
                                    "arc_len": round(arc_len, 1),
                                    "omega": round(omega, 1),
                                    "lead_ms": lead_ms,
                                    "needle_rgb": round_dbg.get("needle_rgb"),
                                    "arc_rgb": round_dbg.get("arc_rgb"),
                                    "med_ring": round_dbg.get("med_ring"),
                                    "p94": round_dbg.get("p94"),
                                    "thr": round_dbg.get("thr"),
                                    "max_dist": round_dbg.get("max_dist"),
                                }
                            )
                            round_dbg.clear()
                            cached_arc = None
                            cached_arc_hits = 0
                            prev_needle = None
                            moved_frames = 0
                            total_cw_travel = 0.0
                            omega = 150.0
                            self.root.after(0, self.fish_overlay.flash_hit)
                            self._set_status(
                                f"🎣 กด SPACE! (เข็ม {int(needle_deg)}° -> คาด {int(pred_deg)}° | เป้า {int(arc_start)}°..{int((arc_start + arc_len) % 360)}°)",
                                "#22c55e",
                            )
                            self.stop_event.wait(0.25)
                            continue

                # Zero artificial sleep while wheel is active -> maximum FPS & minimum latency!
            except Exception as exc:
                self._set_status(f"Fishing error: {exc}", "#f87171")
                self.stop_event.wait(0.2)

    # -----------------------------------------------------------------------
    # Smart Inventory: Auto-Eat (T) & Cow Manager (A1 Beef / Breeds / Buy)
    # -----------------------------------------------------------------------
    def _is_inventory_open(self, fivem_hwnd, allow_ocr: bool = True) -> bool:
        """
        Check whether WAVEVY INVENTORY is currently open on screen:
        1) Fast ~2ms BitBlt pixel check for the glowing cyan 'ALL' tab pill directly at (slot1_x, search_y)
        2) Optional OCR fallback on top tab bar (skipped during background guard so _bot_loop never stalls!).
        """
        search_pos, slot1_pos, _slot_dx, _use_btn_dy = self._get_inv_coords(fivem_hwnd)
        # 1) Fast cyan-pill check at (slot1_pos[0], search_pos[1]) via single BitBlt (~2ms)
        # Note: Do NOT clamp to 0 because left/top secondary monitors have negative X/Y!
        if HAS_CV2 and ImageGrab is not None and np is not None:
            try:
                x0 = int(slot1_pos[0] - 46)
                y0 = int(search_pos[1] - 14)
                shot = ImageGrab.grab(bbox=(x0, y0, x0 + 93, y0 + 29), all_screens=True)
                arr = np.array(shot)
                cyan_mask = (arr[:, :, 2] > 165) & (arr[:, :, 1] > 125) & (arr[:, :, 0] < 90)
                if int(np.count_nonzero(cyan_mask)) >= 120:
                    return True
            except Exception:
                pass
        else:
            hdc = user32.GetDC(0)
            cyan_hits = 0
            try:
                for dy in range(-12, 13, 3):
                    for dx in range(-45, 46, 4):
                        cref = gdi32.GetPixel(hdc, int(slot1_pos[0] + dx), int(search_pos[1] + dy))
                        if cref == -1 or cref == 0xFFFFFFFF:
                            continue
                        r = cref & 0xFF
                        g = (cref >> 8) & 0xFF
                        b = (cref >> 16) & 0xFF
                        if b > 165 and g > 125 and r < 90:
                            cyan_hits += 1
            finally:
                user32.ReleaseDC(0, hdc)
            if cyan_hits >= 15:
                return True

        if not allow_ocr:
            return False

        # 2) Fallback OCR on top category/header bar (preserve negative X/Y for multi-monitor!)
        rx = int(search_pos[0] - 540)
        ry = int(search_pos[1] - 50)
        txt = read_text_from_screen(rx, ry, 660, 96).lower()
        if not txt:
            return False
        hits = sum(
            1
            for kw in (
                "drug",
                "fashion",
                "weapon",
                "fighting",
                "food",
                "fooo",
                "key",
                "search",
                "inventory",
                "wavevy",
                "all",
            )
            if kw in txt
        )
        return hits >= 1

    def _close_stuck_inventory_if_open(self, fivem_hwnd, force: bool = False) -> bool:
        """If WAVEVY INVENTORY is left open, press ESC to close it and press H to reopen Farm menu."""
        now = time.time()
        if not force and (now - self.last_inv_guard_ts) < 15.0:
            return False
        self.last_inv_guard_ts = now
        if self._is_inventory_open(fivem_hwnd, allow_ocr=force):
            self._set_status("พบกระเป๋าเปิดค้างอยู่ -> ปิดกระเป๋า (ESC) แล้วเปิดเมนู H ให้แล้ว!", "#fbbf24")
            focus_window(fivem_hwnd)
            time.sleep(0.1)
            send_scan_key(SCAN_ESC)
            time.sleep(0.55)
            if self.auto_open_h_var.get():
                press_h_and_restore(target_hwnd=fivem_hwnd)
                time.sleep(1.0)
            if self.auto_ocr_var.get():
                self.next_timer_ts = 0.0
                self.last_ocr_attempt = time.time() - 10.0
            return True
        return False

    def _close_farm_menu_safely(self, fivem_hwnd, centers: list[tuple[int, int]], box_h: int):
        """
        Fast close of WAVEVY FARM UI by clicking its '×' button (calibrated '×' first, then OpenCV
        template match, then proportional fallback). Never presses ESC (never opens GTA Map).
        """
        if not centers:
            return
        samples_now = [sample_button_color(x, y) for (x, y) in centers]
        if is_farm_menu_closed(centers, samples_now, box_h):
            return

        # 1) Use user-calibrated '×' button first (guard: '×' is always on the right side of the Farm panel!)
        cal_close, _hb1, _hb_dy = self._get_eat_coords(fivem_hwnd)
        if cal_close is not None and cal_close[0] >= self.overlay.x + int(self.overlay.w * 0.65):
            # Wake NUI focus inside the Farm header bar to the left of '×' so click is never swallowed
            click_at(int(cal_close[0] - 260), cal_close[1], rest_pos=None, pre=0.012, hold=0.018, post=0.012)
            time.sleep(0.06)
            click_at(cal_close[0], cal_close[1], rest_pos=None, pre=0.012, hold=0.018, post=0.012)
            time.sleep(0.16)
            samples_after = [sample_button_color(x, y) for (x, y) in centers]
            if is_farm_menu_closed(centers, samples_after, box_h):
                return
        elif centers:
            click_at(centers[0][0], int(centers[0][1] - 75), rest_pos=None, pre=0.012, hold=0.018, post=0.012)
            time.sleep(0.06)

        # 2) Fallback: OpenCV exact '×' button search in top-right zone of Farm UI
        w = max(200, int(self.overlay.w))
        btn_top = int(self.overlay.y + self.overlay.HEADER_H)
        search_x = int(self.overlay.x + 0.88 * w)
        search_y = int(btn_top - 0.44 * w)
        search_w = int(0.18 * w)
        search_h = int(0.32 * w)
        m_close = find_template_in_rect("farm_close_x.png", search_x, search_y, search_w, search_h, threshold=0.60)
        if m_close is not None:
            click_at(m_close[0], m_close[1], rest_pos=None, pre=0.012, hold=0.018, post=0.012)
            time.sleep(0.16)
            samples_after = [sample_button_color(x, y) for (x, y) in centers]
            if is_farm_menu_closed(centers, samples_after, box_h):
                return

        # 3) Fallback: proportional '×' button (both normal and shrunk layout)
        ctrl = self.overlay.get_farm_controls(shrunk=False)
        click_at(ctrl["close_btn"][0], ctrl["close_btn"][1], rest_pos=None, pre=0.012, hold=0.018, post=0.012)
        time.sleep(0.16)
        samples_after = [sample_button_color(x, y) for (x, y) in centers]
        if not is_farm_menu_closed(centers, samples_after, box_h):
            alt_ctrl = self.overlay.get_farm_controls(shrunk=True)
            click_at(alt_ctrl["close_btn"][0], alt_ctrl["close_btn"][1], rest_pos=None, pre=0.012, hold=0.018, post=0.012)
            time.sleep(0.16)

    def _open_inventory_clean(self, fivem_hwnd, centers: list[tuple[int, int]], box_h: int) -> bool:
        """
        Focus FiveM, close Farm menu by clicking its '×' button (never opens GTA Map),
        then press T to open WAVEVY INVENTORY. Fast BitBlt-polls (~2ms) instead of slow OCR!
        """
        if user32.GetForegroundWindow() != fivem_hwnd:
            restore_window(fivem_hwnd)
            time.sleep(0.05)
        if self._is_inventory_open(fivem_hwnd, allow_ocr=False):
            return True

        # Close Farm UI via its '×' close button so NUI releases focus cleanly back to GTA V
        self._close_farm_menu_safely(fivem_hwnd, centers, box_h)

        send_scan_key(SCAN_T, hold=0.04)
        for _ in range(7):
            time.sleep(0.05)
            if self._is_inventory_open(fivem_hwnd, allow_ocr=False):
                return True
        if self._is_inventory_open(fivem_hwnd, allow_ocr=True):
            return True

        # Retry once: close Farm '×' again, press T
        self._close_farm_menu_safely(fivem_hwnd, centers, box_h)
        send_scan_key(SCAN_T, hold=0.04)
        for _ in range(7):
            time.sleep(0.05)
            if self._is_inventory_open(fivem_hwnd, allow_ocr=False):
                return True
        return self._is_inventory_open(fivem_hwnd, allow_ocr=True)

    def _close_inventory_and_reopen_farm(self, fivem_hwnd, reopen_farm: bool = True):
        """Close WAVEVY INVENTORY ONLY if it is confirmed open (fast BitBlt poll), then reopen Farm (H)."""
        if self._is_inventory_open(fivem_hwnd, allow_ocr=False):
            send_scan_key(SCAN_ESC, hold=0.04)
            for _ in range(6):
                time.sleep(0.04)
                if not self._is_inventory_open(fivem_hwnd, allow_ocr=False):
                    break
        if self._is_inventory_open(fivem_hwnd, allow_ocr=False):
            send_scan_key(SCAN_ESC, hold=0.04)
            for _ in range(5):
                time.sleep(0.04)
                if not self._is_inventory_open(fivem_hwnd, allow_ocr=False):
                    break
        if reopen_farm:
            centers_now = self.overlay.get_screen_centers()
            box_h_now = max(24, self.overlay.h - self.overlay.HEADER_H - 5)
            samples_now = [sample_button_color(x, y) for (x, y) in centers_now]
            if is_farm_menu_closed(centers_now, samples_now, box_h_now):
                press_h_and_restore(target_hwnd=fivem_hwnd)
                time.sleep(0.15)

    def _auto_eat_food(
        self,
        fivem_hwnd,
        centers: list[tuple[int, int]],
        box_h: int,
        reopen_farm: bool = True,
        manual_test: bool = False,
    ) -> bool:
        """
        Close Farm UI ('×') -> open Inventory (T) -> search food in priority order:
          1) ข้าวขยำ  2) ข้าวหน้าปลาซาบะเทริยากิ  3) ข้าวหน้าเนื้อทะเล
        If found in Slot 1, double-click Slot 1 to eat, verify hunger rose,
        clear search bar, close Inventory safely (never opening GTA Map), then reopen Farm (H).
        """
        prev_hwnd = user32.GetForegroundWindow()
        prev_pos = get_cursor_pos()
        prev_title = get_window_title(prev_hwnd).lower()
        was_in_fivem = "fivem" in prev_title

        def _is_aborted() -> bool:
            return (not manual_test) and self.stop_event.is_set()

        def _wait(sec: float) -> bool:
            if manual_test:
                time.sleep(sec)
                return False
            return self.stop_event.wait(sec)

        if not manual_test and not self._wait_polite_before_steal("กินข้าว"):
            return False
        if user32.GetForegroundWindow() != fivem_hwnd:
            restore_window(fivem_hwnd)
            time.sleep(0.06)
        rx, ry, rw, rh = self.hunger_overlay.get_scan_rect()
        before_hunger = read_hunger_arc_percent(rx, ry, rw, rh)

        self._set_status("กำลังเปิดกระเป๋า (T) ค้นหาข้าวกินแบบเร็ว...", "#f97316")
        if not self._open_inventory_clean(fivem_hwnd, centers, box_h):
            self._set_status("เปิดกระเป๋า (T) ไม่ติด — ตรวจสอบจุดกระเป๋า/ปุ่มปิด (×)", "#f87171")
            if reopen_farm and not _is_aborted():
                _sh, parsed_farm = self._detect_farm_panel_state()
                if parsed_farm is None:
                    press_h_and_restore(target_hwnd=fivem_hwnd)
                    time.sleep(0.25)
            return False

        search_pos, slot1_pos, _slot_dx, _use_btn_dy = self._get_inv_coords(fivem_hwnd)
        # Single fast search "ข้าว" matches ข้าวขยำ / ข้าวหน้าปลาซาบะเทริยากิ / ข้าวหน้าเนื้อทะเล
        # in exact alphabetical priority order right in Slot 1 — 3x faster than 3 separate searches!
        food_queries = ["ข้าว"]

        ate = False
        found_any = False
        cleared_search = False
        for query in food_queries:
            if _is_aborted():
                break
            self._set_status(f"ค้นหา '{query}' ในกระเป๋า...", "#f97316")
            paste_text_at(search_pos[0], search_pos[1], query)
            if _wait(0.08):
                break
            if not has_item_in_slot(slot1_pos[0], slot1_pos[1]):
                if _wait(0.10):
                    break
                if not has_item_in_slot(slot1_pos[0], slot1_pos[1]):
                    continue

            found_any = True
            self._set_status("เจอข้าวแล้ว -> ดับเบิลคลิกกินข้าวทันที!", "#4ade80")
            double_click_at(slot1_pos[0], slot1_pos[1], rest_pos=(slot1_pos[0] + 120, slot1_pos[1]))
            # Immediately clear Search bar once and close inventory — eating finishes in background!
            time.sleep(0.06)
            if self._is_inventory_open(fivem_hwnd, allow_ocr=False):
                paste_text_at(search_pos[0], search_pos[1], "")
                cleared_search = True
                time.sleep(0.03)
            ate = True
            self.last_eat_ts = time.time()
            break

        if not ate:
            self.last_eat_ts = time.time()
            if not found_any:
                self._set_status("ไม่พบ ข้าวขยำ / ข้าวหน้าปลาซาบะเทริยากิ / ข้าวหน้าเนื้อทะเล ในกระเป๋า", "#fbbf24")
            else:
                self._set_status("ดับเบิลคลิกข้าวแล้วแต่ค่าหิวยังไม่เพิ่ม", "#fbbf24")

        # Clear search bar only if not already cleared
        if not cleared_search and self._is_inventory_open(fivem_hwnd, allow_ocr=False):
            paste_text_at(search_pos[0], search_pos[1], "")
            time.sleep(0.03)
        self._close_inventory_and_reopen_farm(fivem_hwnd, reopen_farm=reopen_farm)

        if not was_in_fivem:
            user32.SetCursorPos(int(prev_pos[0]), int(prev_pos[1]))
            if prev_hwnd and prev_hwnd != fivem_hwnd and "moowave" not in prev_title:
                focus_window(prev_hwnd)
        return ate

    def _test_eat_now(self):
        """Manual 1-click test for auto-eat flow."""
        def _worker():
            self._manual_action_active = True
            try:
                fivem_hwnd = self.last_fivem_hwnd if (self.last_fivem_hwnd and user32.IsWindow(self.last_fivem_hwnd)) else find_fivem_window()
                if not fivem_hwnd:
                    self._set_status("ไม่พบหน้าต่าง FiveM สำหรับทดสอบกินข้าว", "#f87171")
                    return
                centers = self.overlay.get_screen_centers()
                box_h = max(24, self.overlay.h - self.overlay.HEADER_H - 5)
                self._auto_eat_food(fivem_hwnd, centers, box_h, reopen_farm=True, manual_test=True)
            finally:
                self._manual_action_active = False

        threading.Thread(target=_worker, daemon=True).start()

    def _check_hunger_and_eat(
        self, fivem_hwnd, centers: list[tuple[int, int]], box_h: int, force: bool = False
    ) -> bool:
        """Read hunger % from the circular blue HUD ring (same fast logic as Fishing Mode)."""
        if not self.auto_eat_var.get():
            return False
        now = time.time()
        if not force and (now - self.last_hunger_check_ts) < 8.0:
            return False
        if (now - self.last_eat_ts) < 45.0:
            return False

        self.last_hunger_check_ts = now
        if is_window_minimized(fivem_hwnd):
            return False
        rx, ry, rw, rh = self.hunger_overlay.get_scan_rect()
        val = read_hunger_arc_percent(rx, ry, rw, rh)
        if val is not None:
            self.root.after(0, lambda v=val: self.hunger_overlay.set_value(v))
            thresh = int(self.hunger_thresh_var.get())
            if val <= thresh:
                self.last_eat_ts = now
                self._set_status(
                    f"🐄 หิว {val}% (≤{thresh}%) -> เปิดกระเป๋ากินข้าวแบบเร็ว...",
                    "#f97316",
                )
                return self._auto_eat_food(fivem_hwnd, centers, box_h, reopen_farm=True)
        return False

    def _scan_inventory_cows(
        self, fivem_hwnd, centers: list[tuple[int, int]], box_h: int
    ) -> tuple[dict[str, int], dict[str, int], int | None]:
        """
        Close Farm menu -> open Inventory (T) -> read A1..A5 Beef, Pet Food & other Cow breeds ->
        close Inventory -> reopen Farm menu.
        Returns (beef_counts {'A1': n, 'A2': n, ...}, {breed_name: count}, pet_food_count_or_None).
        """
        search_pos, slot1_pos, slot_dx, _use_btn_dy = self._get_inv_coords(fivem_hwnd)
        self._set_status("กำลังเปิดกระเป๋าเช็กเนื้อ A1-A5, Pet Food และวัวสายพันธุ์อื่น...", "#22d3ee")

        if not self._open_inventory_clean(fivem_hwnd, centers, box_h):
            self._set_status("เปิดกระเป๋า (T) ไม่ติดสำหรับเช็กวัว", "#f87171")
            return {}, {}, None

        # 1) Check all Beef grades (A1..A5 Beef) — OpenCV locks onto exact A1 icon + per-slot top/bottom strips
        beef_counts: dict[str, int] = {}
        paste_text_at(search_pos[0], search_pos[1], "Beef")
        time.sleep(0.25)
        row_x, row_y, row_w, row_h = slot1_pos[0] - 60, slot1_pos[1] - 70, slot_dx * 5 + 20, 145
        m_a1 = find_template_in_rect("a1_beef.png", row_x, row_y, row_w, row_h, threshold=0.62)
        if m_a1 is not None:
            top_txt = read_text_from_screen(m_a1[0] - 52, m_a1[1] - 66, 104, 38, invert=True)
            cnt = parse_stack_count(top_txt)
            if cnt is not None:
                beef_counts["A1"] = cnt
        for i in range(5):
            if self.stop_event.is_set():
                break
            cx = slot1_pos[0] + i * slot_dx
            cy = slot1_pos[1]
            if not has_item_in_slot(cx, cy):
                break
            top_txt = read_text_from_screen(cx - 52, cy - 66, 104, 38, invert=True)
            bot_txt = read_text_from_screen(cx - 54, cy + 24, 108, 38, invert=True)
            m_grade = re.search(r"A\s*([1-5])", bot_txt, re.IGNORECASE)
            cnt = parse_stack_count(top_txt)
            if m_grade and cnt is not None:
                beef_counts[f"A{m_grade.group(1)}"] = cnt

        # 2) Check Pet Food count — OpenCV locks onto exact Pet Food icon first!
        pet_food_count: int | None = None
        paste_text_at(search_pos[0], search_pos[1], "Pet Food")
        time.sleep(0.22)
        m_pf = find_template_in_rect("pet_food.png", row_x, row_y, 200, row_h, threshold=0.60)
        if m_pf is not None:
            pf_txt = read_text_from_screen(m_pf[0] - 52, m_pf[1] - 66, 104, 38, invert=True)
            parsed_pf = parse_stack_count(pf_txt)
            if parsed_pf is not None:
                pet_food_count = parsed_pf
        elif not has_item_in_slot(slot1_pos[0], slot1_pos[1]):
            pet_food_count = 0
        else:
            pf_txt = read_text_from_screen(slot1_pos[0] - 52, slot1_pos[1] - 66, 104, 38, invert=True)
            parsed_pf = parse_stack_count(pf_txt)
            if parsed_pf is not None:
                pet_food_count = parsed_pf

        # 3) Check all other Cow breeds — OpenCV locks onto exact Angus & Brahman icons + OCR for any others!
        other_cows: dict[str, int] = {}
        paste_text_at(search_pos[0], search_pos[1], "Cow")
        time.sleep(0.25)
        for breed_name, tpl_file in (("Angus", "cow_angus.png"), ("Brahman", "cow_brahman.png")):
            m_cow = find_template_in_rect(tpl_file, row_x, row_y, row_w, row_h, threshold=0.60)
            if m_cow is not None:
                top_txt = read_text_from_screen(m_cow[0] - 52, m_cow[1] - 66, 104, 38, invert=True)
                cnt = parse_stack_count(top_txt)
                if cnt is not None and cnt > 0:
                    other_cows[breed_name] = cnt
        for i in range(5):
            if self.stop_event.is_set():
                break
            cx = slot1_pos[0] + i * slot_dx
            cy = slot1_pos[1]
            if not has_item_in_slot(cx, cy):
                break
            bot_txt = read_text_from_screen(cx - 54, cy + 24, 108, 38, invert=True)
            m_breed = re.search(r"cow\s+([A-Za-z]+)", bot_txt, re.IGNORECASE)
            if m_breed:
                bname = m_breed.group(1).strip().capitalize()
                if bname not in other_cows:
                    top_txt = read_text_from_screen(cx - 52, cy - 66, 104, 38, invert=True)
                    cnt = parse_stack_count(top_txt)
                    if cnt is not None and cnt > 0:
                        other_cows[bname] = cnt

        # Clear search bar before closing inventory
        if self._is_inventory_open(fivem_hwnd):
            paste_text_at(search_pos[0], search_pos[1], "")
            time.sleep(0.10)
        self._close_inventory_and_reopen_farm(fivem_hwnd, reopen_farm=True)
        return beef_counts, other_cows, pet_food_count

    def _detect_farm_panel_state(self) -> tuple[bool, tuple[int, int] | None]:
        """
        Detect whether Wavevy Farm panel is shrunk (0/5 empty) or tall (1..5/5)
        and return (is_shrunk, (cur_animals, max_animals) | None).
        Uses fast cyan 'ซื้อ' button pixel detection first (zero OCR failure on 0/5!),
        then falls back to OCR 'สัตว์ X/5'.
        """
        max_slots = int(self.num_slots_var.get())
        ctrl_shrunk = self.overlay.get_farm_controls(shrunk=True)
        ctrl_tall = self.overlay.get_farm_controls(shrunk=False)

        # 1) Glowing cyan 'ซื้อ' button at shrunk position -> 100% empty 0/5 farm!
        if is_buy_btn_bright(*ctrl_shrunk["buy_btn"]):
            return True, (0, max_slots)

        # 2) Glowing cyan 'ซื้อ' button at tall position -> 1..4/5 (has empty slots!)
        if is_buy_btn_bright(*ctrl_tall["buy_btn"]):
            parsed = parse_animal_count(read_text_from_screen(*ctrl_tall["count_rect"]))
            if parsed is not None and parsed[0] < parsed[1]:
                return False, parsed
            return False, (max(1, max_slots - 1), max_slots)

        # 3) Otherwise try OCR 'สัตว์ X/5' (e.g. when full 5/5 'เต็มแล้ว')
        parsed = parse_animal_count(read_text_from_screen(*ctrl_tall["count_rect"]))
        if parsed is not None:
            return (parsed[0] == 0), parsed

        parsed_s = parse_animal_count(read_text_from_screen(*ctrl_shrunk["count_rect"]))
        if parsed_s is not None:
            return True, parsed_s

        return False, None

    def _select_breed_and_place(
        self, fivem_hwnd, target_breed: str, count_to_place: int, is_shrunk: bool = False
    ) -> int:
        """
        Cycle '>' in Wavevy Farm selector until target_breed is shown, then click Buy/Place.
        Automatically handles panel height expanding from shrunk (0/5) to tall (1/5+) after 1st click.
        """
        if count_to_place <= 0:
            return 0
        focus_window(fivem_hwnd)
        time.sleep(0.1)

        # Auto-verify whether shrunk or tall layout currently shows the breed text
        ctrl = self.overlay.get_farm_controls(shrunk=is_shrunk)
        probe_txt = read_text_from_screen(*ctrl["breed_rect"])
        if not re.search(r"[A-Za-z]{3,}|\$\d+", probe_txt):
            alt_shrunk = not is_shrunk
            alt_ctrl = self.overlay.get_farm_controls(shrunk=alt_shrunk)
            alt_txt = read_text_from_screen(*alt_ctrl["breed_rect"])
            if re.search(r"[A-Za-z]{3,}|\$\d+", alt_txt):
                is_shrunk = alt_shrunk
                ctrl = alt_ctrl

        matched = False
        last_seen = ""
        key_prefix = target_breed[:4].lower()
        for _ in range(8):
            if self.stop_event.is_set():
                return 0
            b_txt = read_text_from_screen(*ctrl["breed_rect"])
            last_seen = b_txt.replace("\n", " ").strip()
            low = last_seen.lower()
            if target_breed.lower() == "charolais":
                is_hit = (
                    ("char" in low)
                    or ("$" in low)
                    or ("500" in low)
                    or is_charolais_icon(self.overlay.x, self.overlay.w, ctrl["buy_btn"][1])
                )
            else:
                tpl_map = {"angus": "cow_angus.png", "brahman": "cow_brahman.png"}
                tpl_hit = False
                if target_breed.lower() in tpl_map:
                    ic_x = int(self.overlay.x + 0.035 * self.overlay.w)
                    ic_y = int(ctrl["buy_btn"][1] - 0.035 * self.overlay.w)
                    ic_w = int(0.075 * self.overlay.w)
                    ic_h = int(0.070 * self.overlay.w)
                    tpl_hit = find_template_in_rect(tpl_map[target_breed.lower()], ic_x, ic_y, ic_w, ic_h, threshold=0.58) is not None
                is_hit = tpl_hit or (target_breed.lower() in low) or (len(key_prefix) >= 4 and key_prefix in low)
            if is_hit:
                matched = True
                break
            click_at(ctrl["next_btn"][0], ctrl["next_btn"][1], rest_pos=None)
            time.sleep(0.40)

        if not matched:
            self._set_status(f"หาสายพันธุ์ '{target_breed}' ไม่เจอ (OCR เห็น: '{last_seen}')", "#fbbf24")
            return 0

        placed = 0
        for idx in range(count_to_place):
            if self.stop_event.is_set():
                break
            if idx > 0 and not is_buy_btn_bright(*ctrl["buy_btn"]):
                # Farm became full ('เต็มแล้ว')
                break
            click_at(ctrl["buy_btn"][0], ctrl["buy_btn"][1], rest_pos=None)
            placed += 1
            if is_shrunk and idx == 0:
                # Buying the 1st cow expands the panel from 0/5 (shrunk) to 1/5 (tall)!
                time.sleep(0.75)
                is_shrunk = False
                ctrl = self.overlay.get_farm_controls(shrunk=False)
            else:
                time.sleep(0.55)
        return placed

    def _manage_cows_if_needed(
        self, fivem_hwnd, centers: list[tuple[int, int]], box_h: int, force: bool = False
    ) -> bool:
        """
        Check 'สัตว์ X/5'. If empty slots exist, inspect inventory and apply rules:
        1) Any other breed > 5 -> raise that breed first.
        2) Else if A1 Beef < 10 -> buy/raise Charolais.
        3) Else (A1 Beef >= 10):
           - If total other cows >= 5 -> raise those other breeds.
           - If total other cows < 5 -> do not buy/raise; if 0 animals in farm, STOP BOT.
        Returns True if bot was stopped or cows were placed.
        """
        if not self.auto_manage_cows_var.get():
            return False
        now = time.time()
        if not force and (now - self.last_cow_check_ts) < 20.0:
            return False
        self.last_cow_check_ts = now

        is_shrunk, parsed_cnt = self._detect_farm_panel_state()
        if not parsed_cnt:
            return False
        cur_animals, max_animals = parsed_cnt
        # Only check inventory & buy/place new cows when farm is completely empty (0/5).
        # While any cows are still growing (1..5/5), never interrupt to buy more!
        if cur_animals > 0:
            return False
        empty_slots = max_animals

        beef_counts, other_cows, pet_food_count = self._scan_inventory_cows(fivem_hwnd, centers, box_h)
        a1_count = beef_counts.get("A1", 0)
        beef_summary = " ".join(f"{k}:{v}" for k, v in sorted(beef_counts.items())) or "A1:0"
        other_summary = ", ".join(f"{k}:{v}" for k, v in other_cows.items()) or "ไม่มี"
        pf_str = f"{pet_food_count}/60" if pet_food_count is not None else "?"
        self._set_status(
            f"กระเป๋า: {beef_summary} | PetFood={pf_str} | วัวอื่น: {other_summary}",
            "#22d3ee",
        )

        # Rule 0: Pet Food safety check (< min_pet_food, default 30) -> do NOT buy/raise, alert & stop!
        min_pf = int(self.min_pet_food_var.get())
        if min_pf > 0 and pet_food_count is not None and pet_food_count < min_pf:
            try:
                winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
            except Exception:
                pass
            msg = (
                f"Pet Food เหลือ {pet_food_count} ถุง (น้อยกว่า {min_pf})\n"
                f"บอทงดซื้อวัวและหยุดทำงานแล้ว (คอกว่าง 0/{max_animals} เดินออกไปซื้ออาหารสัตว์ได้เลย)"
            )
            self._set_status(f"⚠ Pet Food เหลือ {pet_food_count} (<{min_pf}) — หยุดบอทอัตโนมัติ!", "#f87171")
            self.root.after(0, self.stop_bot)
            self.root.after(150, lambda m=msg: messagebox.showwarning(f"{APP_NAME} — แจ้งเตือนอาหารสัตว์", m))
            return True

        # Filter other cow breeds: skip any breed whose Beef grade (A2=Angus, A3=Brahman, A4/A5) is already > 5
        eligible_cows: dict[str, int] = {}
        skipped_breeds: list[str] = []
        for breed, cnt in other_cows.items():
            grade = BREED_TO_BEEF.get(breed)
            if grade and beef_counts.get(grade, 0) > 5:
                skipped_breeds.append(f"{breed}({grade}={beef_counts[grade]}>5)")
                continue
            eligible_cows[breed] = cnt
        eligible_total = sum(eligible_cows.values())

        # Rule 1: If eligible other breeds total >= 5 (can be mixed!), raise them FIRST!
        if eligible_total >= 5:
            remaining = empty_slots
            cur_shrunk = is_shrunk
            for breed, avail in sorted(eligible_cows.items(), key=lambda x: x[1], reverse=True):
                if remaining <= 0 or self.stop_event.is_set():
                    break
                take = min(remaining, avail)
                self._set_status(
                    f"วัวสายพันธุ์อื่นรวม {eligible_total} ตัว (≥5) -> เลี้ยง {breed} ({take} ตัว)",
                    "#22d3ee",
                )
                placed = self._select_breed_and_place(fivem_hwnd, breed, take, is_shrunk=cur_shrunk)
                if placed > 0:
                    cur_shrunk = False
                remaining -= take
            self.next_timer_ts = 0.0
            self.last_ocr_attempt = time.time() - 10.0
            return True

        # Rule 2: Eligible other breeds < 5 -> if A1 Beef >= 10, stash A1 into Red Locker car trunk first!
        if a1_count >= 10 and self.auto_trunk_var.get() and not self.all_trunks_full:
            if self._deposit_a1_to_trunk(fivem_hwnd, centers, box_h, a1_count=a1_count):
                a1_count = 0

        # Rule 3: A1 Beef < 10 -> buy/raise ONLY the exact number of Charolais needed to reach 10 (max empty_slots)
        if a1_count < 10:
            needed_a1 = max(1, 10 - a1_count)
            to_buy = min(empty_slots, needed_a1)
            self._set_status(
                f"A1 Beef มี {a1_count}/10 (ขาด {needed_a1}) -> ซื้อ/เลี้ยง Charolais {to_buy} ตัว",
                "#4ade80",
            )
            self._select_breed_and_place(fivem_hwnd, "Charolais", to_buy, is_shrunk=is_shrunk)
            self.next_timer_ts = 0.0
            self.last_ocr_attempt = time.time() - 10.0
            return True

        # Rule 4: A1 Beef >= 10 (and trunks full/off) AND eligible other cows < 5 -> DONE! Stop & notify to sell!
        try:
            winsound.MessageBeep(winsound.MB_ICONASTERISK)
        except Exception:
            pass
        skip_note = f"\n(ข้ามพันธุ์ที่เนื้อ >5: {', '.join(skipped_breeds)})" if skipped_breeds else ""
        msg = (
            f"เก็บเนื้อครบโควต้าแล้ว!\n"
            f"เนื้อในตัว: {beef_summary}\n"
            f"วัวสายพันธุ์อื่นที่เลี้ยงได้เหลือ {eligible_total} ตัว (<5){skip_note}\n\n"
            f"บอทหยุดทำงานให้แล้ว เอาของไปขายได้เลยครับ!"
        )
        self._set_status(
            f"ครบโควต้า! ({beef_summary} | วัวอื่นที่เลี้ยงได้ {eligible_total} <5) — หยุดบอท เอาไปขายได้เลย!",
            "#4ade80",
        )
        self.root.after(0, self.stop_bot)
        self.root.after(150, lambda m=msg: messagebox.showinfo(f"{APP_NAME} — ครบโควต้าแล้ว!", m))
        return True

    def _wait_polite_before_steal(self, action_label: str = "กดให้อาหาร") -> bool:
        """
        When 'polite_mouse_var' is enabled and user is focused in another window/game:
        1) Play a short warning beep + show 2s countdown heads-up.
        2) Wait until BOTH Left & Right mouse buttons are released (up to 6s extra, 8s max total)
           so we never yank the mouse mid-shot / mid-drag in another game!
        Returns False if aborted by stop_event, else True.
        """
        if not self.polite_mouse_var.get():
            return True
        fg_title = get_foreground_window_title().lower()
        if "fivem" in fg_title or "moowave" in fg_title:
            return True

        try:
            winsound.Beep(880, 120)
        except Exception:
            try:
                winsound.MessageBeep(winsound.MB_OK)
            except Exception:
                pass

        self._set_status(f"🔔 อีก 2 วิจะดึงเมาส์ไป{action_label} (รอปล่อยคลิกเมาส์)...", "#fbbf24")
        if self.stop_event.wait(2.0):
            return False

        # Wait up to 6s more if user is actively holding left or right mouse button
        deadline = time.time() + 6.0
        idle_since = 0.0
        while time.time() < deadline and not self.stop_event.is_set():
            l_down = bool(user32.GetAsyncKeyState(VK_LBUTTON) & 0x8000)
            r_down = bool(user32.GetAsyncKeyState(VK_RBUTTON) & 0x8000)
            if not l_down and not r_down:
                if idle_since == 0.0:
                    idle_since = time.time()
                elif (time.time() - idle_since) >= 0.25:
                    break
            else:
                idle_since = 0.0
            if self.stop_event.wait(0.08):
                return False
        return not self.stop_event.is_set()

    def _check_stop_after_harvest(self, fivem_hwnd) -> bool:
        """
        When 'หยุดบอทหลังเก็บผลผลิตครบ 1 รอบ' is enabled and at least one animal was harvested
        during this run, stop the bot + beep + popup as soon as the farm becomes empty (0/5).
        """
        if not self.stop_after_harvest_var.get() or not self._harvested_this_run:
            return False
        is_shrunk, parsed_cnt = self._detect_farm_panel_state()
        is_empty = is_shrunk or (parsed_cnt is not None and parsed_cnt[0] == 0)
        if not is_empty:
            return False
        max_slots = parsed_cnt[1] if parsed_cnt is not None else int(self.num_slots_var.get())
        try:
            winsound.MessageBeep(winsound.MB_ICONASTERISK)
        except Exception:
            pass
        msg = (
            f"เก็บผลผลิตครบ 1 รอบแล้ว! (คอกว่าง 0/{max_slots})\n\n"
            f"บอทหยุดทำงานให้แล้ว ไปจัดการเก็บของใส่รถ / ซื้ออาหารสัตว์ให้เรียบร้อย\n"
            f"แล้วค่อยกด ▶ เริ่มบอท ใหม่ได้เลยครับ!"
        )
        self._set_status(
            f"เก็บผลผลิตครบ 1 รอบแล้ว (0/{max_slots}) — หยุดบอทให้ไปจัดการของเองได้เลย!",
            "#4ade80",
        )
        self.root.after(0, self.stop_bot)
        self.root.after(150, lambda m=msg: messagebox.showinfo(f"{APP_NAME} — เก็บผลผลิตครบ 1 รอบแล้ว!", m))
        return True

    def _wake_feed_and_minimize(
        self,
        centers: list[tuple[int, int]],
        rest_pos: tuple[int, int],
        box_h: int,
        auto_ocr: bool,
        auto_minimize: bool,
    ):
        """
        Restore FiveM (if minimized or covered), open Farm menu if closed,
        click all slots right-to-left, read the next OCR timer while FiveM is visible,
        then minimize FiveM & bot back and restore the user's previous window/cursor.
        """
        fivem_hwnd = self.last_fivem_hwnd if (self.last_fivem_hwnd and user32.IsWindow(self.last_fivem_hwnd)) else find_fivem_window()
        if not fivem_hwnd:
            self._set_status("ไม่พบหน้าต่าง FiveM — รอเปิดเกม...", "#f87171")
            return

        prev_hwnd = user32.GetForegroundWindow()
        prev_pos = get_cursor_pos()
        prev_title = get_window_title(prev_hwnd).lower()
        was_in_fivem = "fivem" in prev_title
        was_minimized = is_window_minimized(fivem_hwnd)
        was_bot_min = self._bot_minimized

        self._update_timer_badge("⏱ ปลุกเกม...")
        if not self._wait_polite_before_steal("ปลุก FiveM ให้อาหาร"):
            return
        self._set_status("ครบเวลา! กำลังปลุก FiveM ขึ้นมาให้อาหาร...", "#fbbf24")

        restore_window(fivem_hwnd)
        # Give FiveM time to render back after minimizing/switching
        wait_sec = 1.4 if was_minimized else 0.30
        if self.stop_event.wait(wait_sec):
            return

        # If inventory was left open when waking up, close it first
        if self._close_stuck_inventory_if_open(fivem_hwnd, force=True):
            if self.stop_event.wait(0.4):
                return

        # If Farm menu is closed and auto_open_h is enabled, open it first
        if self.auto_open_h_var.get():
            samples_now = [sample_button_color(x, y) for (x, y) in centers]
            if is_farm_menu_closed(centers, samples_now, box_h):
                self._set_status("พบว่าเมนูเลี้ยงสัตว์ปิดอยู่ -> กด H เปิดเมนูให้แล้ว!", "#4ade80")
                press_h_and_restore(target_hwnd=fivem_hwnd)
                if self.stop_event.wait(1.2):
                    return

        # Wake NUI focus on a harmless spot above buttons (2 clicks when un-minimizing so NUI is 100% active)
        focus_window(fivem_hwnd)
        time.sleep(0.10)
        click_at(rest_pos[0], rest_pos[1], rest_pos=None)
        time.sleep(0.20)
        if was_minimized:
            click_at(rest_pos[0], rest_pos[1], rest_pos=None)
            time.sleep(0.20)

        # If we woke up 1-2s early before buttons lit up, wait up to 3.0s for a button to turn ready
        sens = int(self.sensitivity_var.get())
        wait_deadline = time.time() + 3.0
        while time.time() < wait_deadline and not self.stop_event.is_set():
            cur_samples = [sample_button_color(x, y) for (x, y) in centers]
            classified_wake = [
                classify_button(
                    rgb,
                    self.base_colors[i] if i < len(self.base_colors) else (28, 35, 48),
                    sens,
                )
                for i, rgb in enumerate(cur_samples)
            ]
            if any(lb in ("เก็บเกี่ยว", "เก็บซาก") for (lb, _sc, _col) in classified_wake):
                self._harvested_this_run = True
            if any(sc for (_lb, sc, _col) in classified_wake):
                break
            if self.stop_event.wait(0.3):
                return

        for idx, (x, y) in enumerate(reversed(centers)):
            if self.stop_event.is_set():
                return
            click_at(x, y, rest_pos=rest_pos if idx == len(centers) - 1 else None)
            if idx < len(centers) - 1:
                time.sleep(0.35)

        # Verify up to 3 passes: never leave ANY unfed cow behind before minimizing!
        for _retry in range(3):
            if self.stop_event.wait(0.65):
                return
            after_samples = [sample_button_color(x, y) for (x, y) in centers]
            still_ready = [
                centers[i]
                for i, rgb in enumerate(after_samples)
                if classify_button(
                    rgb,
                    self.base_colors[i] if i < len(self.base_colors) else (28, 35, 48),
                    sens,
                )[1]
            ]
            if not still_ready:
                break
            for idx, (x, y) in enumerate(reversed(still_ready)):
                if self.stop_event.is_set():
                    return
                click_at(x, y, rest_pos=rest_pos if idx == len(still_ready) - 1 else None)
                if idx < len(still_ready) - 1:
                    time.sleep(0.35)

        self.click_count += len(centers)
        self.last_click_times = [time.time()] * len(centers)

        # If 'stop after 1 harvest round' is enabled and farm is now empty (0/5), stop immediately (don't re-minimize!)
        if self.stop_after_harvest_var.get() and self._harvested_this_run:
            if not self.stop_event.wait(0.8):
                if self._check_stop_after_harvest(fivem_hwnd):
                    return

        # Check hunger & auto-eat while FiveM is awake
        if self.auto_eat_var.get():
            self._check_hunger_and_eat(fivem_hwnd, centers, box_h, force=True)
            if self.stop_event.is_set():
                return

        # Check empty cow slots / A1 Beef >= 10 / breed switch / auto-buy
        if self.auto_manage_cows_var.get():
            if self.stop_event.wait(0.8):
                return
            self._manage_cows_if_needed(fivem_hwnd, centers, box_h, force=True)
            if self.stop_event.is_set() or not self.running:
                return

        # Read next timer BEFORE minimizing FiveM back
        if auto_ocr:
            self._update_timer_badge("⏱ อ่านเวลา...")
            self._set_status(f"ให้อาหารครบ {len(centers)} ช่องแล้ว — กำลังอ่านเวลารอบถัดไป...", "#38bdf8")
            if self.stop_event.wait(2.0):
                return
            sx, sy, sw, sh = self.overlay.get_timer_scan_rect()
            timers: list[int] = []
            capture_ts = time.time()
            for _attempt in range(3):
                if self.stop_event.is_set():
                    return
                capture_ts = time.time()
                timers = read_timers_from_screen(sx, sy, sw, sh)
                if timers:
                    break
                if self.stop_event.wait(1.5):
                    return
            if timers:
                chosen = pick_smart_timer_seconds(timers)
                lead = 2 if (auto_minimize and chosen > 10) else 0
                self.next_timer_ts = capture_ts + max(3, chosen - lead)
                self.last_ocr_sync_ts = time.time()
                remain_now = max(1, int(self.next_timer_ts - time.time()))
                mm, ss = divmod(remain_now, 60)
                found_str = ", ".join(f"{t // 60}:{t % 60:02d}" for t in timers[:5])
                self._set_status(f"อ่านเวลารอบใหม่ได้ ({found_str}) -> พับจอ รออีก {mm:02d}:{ss:02d}", "#4ade80")
            else:
                self.next_timer_ts = 0.0
                self.last_ocr_attempt = time.time() - 10.0
                self._set_status("กดครบแล้ว แต่อ่านเวลารอบใหม่ไม่เจอ — เปิด FiveM ค้างไว้เพื่ออ่านเวลา", "#fbbf24")
                return
        else:
            period = max(5, int(self.timer_min_var.get()) * 60 + int(self.timer_sec_var.get()))
            self.next_timer_ts = time.time() + period
            self._set_status(f"ครบเวลา! กดครบ {len(centers)} ช่องแล้ว -> พับจอกลับ", "#4ade80")

        # Final safety check: NEVER minimize if any slot is still ready ('ให้อาหาร' / 'เก็บเกี่ยว' / 'เก็บซาก')!
        final_samples = [sample_button_color(x, y) for (x, y) in centers]
        if any(
            classify_button(
                rgb,
                self.base_colors[i] if i < len(self.base_colors) else (28, 35, 48),
                sens,
            )[1]
            for i, rgb in enumerate(final_samples)
        ):
            self._minimized_for_cycle = False
            self._set_status("ยังมีช่องที่ยังไม่ได้กด — เปิดจอค้างไว้กดต่อก่อน ไม่พับจอ!", "#fbbf24")
            return

        # Only minimize FiveM & bot back if next timer is > 30s (if <= 30s, stay open & use button color detection!)
        remain_after = (self.next_timer_ts - time.time()) if self.next_timer_ts > 0 else 0
        if remain_after <= 30 and bool(self.color_mode_var.get()):
            self._minimized_for_cycle = False
            self._set_status(f"เวลาเหลือน้อย ({int(max(0, remain_after))} วิ ≤ 30 วิ) — เปิดจอไว้จับสีปุ่มเป็นหลัก!", "#38bdf8")
            return

        # Minimize FiveM & bot back if auto_minimize is enabled or they were minimized before
        if auto_minimize or was_minimized:
            time.sleep(0.15)
            minimize_window(fivem_hwnd)
            self._minimized_for_cycle = True

        if auto_minimize or was_bot_min:
            self.root.after(0, self._minimize_bot)

        if not was_in_fivem:
            time.sleep(0.08)
            user32.SetCursorPos(int(prev_pos[0]), int(prev_pos[1]))
            if prev_hwnd and prev_hwnd != fivem_hwnd and "moowave" not in prev_title:
                focus_window(prev_hwnd)

    def _bot_loop(self):
        slot_ready_streak: list[int] = []
        while not self.stop_event.is_set():
            try:
                if self._manual_action_active:
                    self.stop_event.wait(0.4)
                    continue
                pause_unfocused = bool(self.pause_unfocused_var.get())
                color_mode = bool(self.color_mode_var.get())
                auto_ocr = bool(self.auto_ocr_var.get())
                timer_mode = bool(self.timer_mode_var.get())
                auto_minimize = bool(self.auto_minimize_var.get())
                sensitivity = int(self.sensitivity_var.get())
                cooldown = float(self.cooldown_var.get())
                centers = self.overlay.get_screen_centers()
                now = time.time()
                rest_pos = (centers[0][0], centers[0][1] - 75)
                box_h = max(24, self.overlay.h - self.overlay.HEADER_H - 5)

                if pause_unfocused and not auto_minimize:
                    title = get_foreground_window_title()
                    if "fivem" not in title.lower():
                        for i in range(len(centers)):
                            self.root.after(
                                0, lambda idx=i: self.overlay.set_slot_visual(idx, "รอ FiveM", "#64748b")
                            )
                        self.stop_event.wait(0.45)
                        continue

                # Check if FiveM is currently visible underneath the overlay
                target_hwnd = get_root_window_at(centers[0][0], centers[0][1])
                fivem_visible = "fivem" in get_window_title(target_hwnd).lower()
                if fivem_visible and target_hwnd:
                    self.last_fivem_hwnd = target_hwnd

                if not fivem_visible:
                    # If we have an active timer, keep counting down even while FiveM is minimized/covered!
                    if (auto_ocr or timer_mode) and self.next_timer_ts > 0:
                        remain = self.next_timer_ts - now
                        # Wake FiveM + bot 30s early so instant 0.15s button-color detection catches every change!
                        if color_mode and remain <= 30:
                            fivem_hwnd = (
                                self.last_fivem_hwnd
                                if (self.last_fivem_hwnd and user32.IsWindow(self.last_fivem_hwnd))
                                else find_fivem_window()
                            )
                            if fivem_hwnd:
                                self._minimized_for_cycle = False
                                self.root.after(0, self._restore_bot)
                                restore_window(fivem_hwnd)
                                self._set_status(
                                    f"เหลือ {max(0, int(remain))} วิ (≤30 วิ) -> ปลุก FiveM ขึ้นมารอจับสีปุ่ม + อ่านเวลาใหม่!",
                                    "#38bdf8",
                                )
                                if auto_ocr:
                                    self.last_ocr_sync_ts = 0.0
                                self.stop_event.wait(1.0)
                                continue
                        if remain <= 0:
                            self._wake_feed_and_minimize(centers, rest_pos, box_h, auto_ocr, auto_minimize)
                            self.stop_event.wait(0.5)
                            continue
                        mm, ss = divmod(int(remain), 60)
                        self._update_timer_badge(f"⏱ {mm:02d}:{ss:02d}")
                        if not self._bot_minimized:
                            for i in range(len(centers)):
                                self.root.after(
                                    0,
                                    lambda idx=i, t=f"{mm:02d}:{ss:02d}": self.overlay.set_slot_visual(
                                        idx, f"พับ {t}", "#a78bfa"
                                    ),
                                )
                        self.stop_event.wait(0.5)
                        continue

                    for i in range(len(centers)):
                        self.root.after(
                            0, lambda idx=i: self.overlay.set_slot_visual(idx, "บังจอเกม", "#64748b")
                        )
                    self.stop_event.wait(0.5)
                    continue

                # On first start, check fast 1ms pixel state FIRST so H opens IMMEDIATELY (no OCR wait!)
                if not self._startup_menu_checked:
                    self._startup_menu_checked = True
                    start_samples = [sample_button_color(x, y) for (x, y) in centers]
                    if self.auto_open_h_var.get() and is_farm_menu_closed(centers, start_samples, box_h):
                        self.last_h_press_ts = now
                        self._set_status("เริ่มบอทแต่เมนูปิดอยู่ -> กด H เปิดเมนูทันที!", "#4ade80")
                        press_h_and_restore(target_hwnd=target_hwnd)
                        if self.auto_ocr_var.get():
                            self.next_timer_ts = 0.0
                            self.last_ocr_attempt = 0.0
                        if self.stop_event.wait(0.85):
                            break
                    _sh, parsed_start = self._detect_farm_panel_state()
                    if parsed_start is None and self.auto_open_h_var.get() and (time.time() - self.last_h_press_ts) >= 2.0:
                        self.last_h_press_ts = time.time()
                        self._set_status("เริ่มบอทแต่ยังไม่พบหน้าต่างเลี้ยงสัตว์ -> กด H เปิดเมนูให้แล้ว!", "#4ade80")
                        press_h_and_restore(target_hwnd=target_hwnd)
                        if self.auto_ocr_var.get():
                            self.next_timer_ts = 0.0
                            self.last_ocr_attempt = 0.0
                        if self.stop_event.wait(0.95):
                            break

                # Sample all 5 buttons + footer in ONE single ~5ms BitBlt grab (200x faster than 70 GDI GetPixel calls!)
                samples, footer_samples = sample_buttons_and_footer_fast(centers, box_h)

                # --- 1) PRIORITY #1: Instant Button Color Detection (เปิดจออยู่ + สีปุ่มเปลี่ยน -> กดทันที!) ---
                any_color_ready = False
                if color_mode:
                    if len(slot_ready_streak) != len(centers):
                        slot_ready_streak = [0] * len(centers)
                    to_click: list[tuple[int, tuple[int, int], str, str]] = []
                    for i, ((cx, cy), rgb) in enumerate(zip(centers, samples)):
                        base = self.base_colors[i] if i < len(self.base_colors) else (28, 35, 48)
                        label, should_click, color = classify_button(rgb, base, sensitivity)

                        if should_click:
                            any_color_ready = True
                            slot_ready_streak[i] += 1
                            elapsed = now - self.last_click_times[i]
                            if elapsed >= cooldown:
                                # Require 2 consecutive frames (~0.30s) to ignore 1-frame snow/UI flickers
                                if slot_ready_streak[i] >= 2:
                                    to_click.append((i, (cx, cy), label, color))
                                    self.root.after(
                                        0,
                                        lambda idx=i, lb=label, col=color: self.overlay.set_slot_visual(
                                            idx, f"{lb}!", col
                                        ),
                                    )
                            else:
                                rem = cooldown - elapsed
                                self.root.after(
                                    0,
                                    lambda idx=i, r=rem: self.overlay.set_slot_visual(
                                        idx, f"{r:.0f}s", "#38bdf8"
                                    ),
                                )
                        else:
                            slot_ready_streak[i] = 0
                            self.root.after(
                                0,
                                lambda idx=i, lb=label, col=color: self.overlay.set_slot_visual(
                                    idx, lb, col
                                ),
                            )

                    if to_click and not self.stop_event.is_set():
                        # Guard: don't click if Farm menu is actually closed (e.g. bright ground/grass)
                        if not is_farm_menu_closed(centers, samples, box_h, footer_samples=footer_samples):
                            self.closed_streak = 0
                            if not self._wait_polite_before_steal(to_click[0][2]):
                                break
                            click_all_and_restore(
                                [pt for (_i, pt, _lb, _col) in to_click],
                                rest_pos=rest_pos,
                                target_hwnd=target_hwnd,
                            )
                            # Verify after 0.30s: if any edge slot (#1 or #5) stayed colored, retry immediately!
                            if not self.stop_event.wait(0.30):
                                recheck_pts = [
                                    pt
                                    for (idx, pt, _lb, _col) in to_click
                                    if classify_button(
                                        sample_button_color(pt[0], pt[1]),
                                        self.base_colors[idx] if idx < len(self.base_colors) else (28, 35, 48),
                                        sensitivity,
                                    )[1]
                                ]
                                if recheck_pts:
                                    click_all_and_restore(
                                        recheck_pts,
                                        rest_pos=rest_pos,
                                        target_hwnd=target_hwnd,
                                    )
                            done_ts = time.time()
                            for idx, _pt, _lb, _col in to_click:
                                self.last_click_times[idx] = done_ts
                                slot_ready_streak[idx] = 0
                            self.click_count += len(to_click)
                            slots_str = ", ".join(f"#{idx + 1}" for (idx, _pt, _lb, _col) in to_click)
                            first_label = to_click[0][2]
                            first_color = to_click[0][3]
                            self._set_status(f"กดช่อง {slots_str} ({first_label}) แล้ว!", first_color)
                            if auto_ocr:
                                self.last_ocr_sync_ts = 0.0
                                self.next_timer_ts = 0.0
                                self.last_ocr_attempt = time.time() - 2.0
                            if any(lb in ("เก็บเกี่ยว", "เก็บซาก") for (_i, _pt, lb, _col) in to_click):
                                self._harvested_this_run = True
                                if self.stop_after_harvest_var.get():
                                    if not self.stop_event.wait(0.85):
                                        if self._check_stop_after_harvest(target_hwnd):
                                            break
                                elif self.auto_manage_cows_var.get():
                                    if not self.stop_event.wait(1.0):
                                        self._manage_cows_if_needed(target_hwnd, centers, box_h, force=True)
                            self.stop_event.wait(0.18)
                            continue

                # Check if inventory was left open or Farm menu closed (only when no buttons were clicked above)
                if self._close_stuck_inventory_if_open(target_hwnd):
                    self.stop_event.wait(0.4)
                    continue

                if is_farm_menu_closed(centers, samples, box_h, footer_samples=footer_samples):
                    self.closed_streak += 1
                    for i in range(len(samples)):
                        self.root.after(
                            0, lambda idx=i: self.overlay.set_slot_visual(idx, "เมนูปิด", "#fbbf24")
                        )
                    if (
                        self.auto_open_h_var.get()
                        and self.closed_streak >= 2
                        and (now - self.last_h_press_ts) >= 5.0
                    ):
                        self.last_h_press_ts = now
                        self.closed_streak = 0
                        self._set_status("พบว่าเมนูเลี้ยงสัตว์ปิดอยู่ -> กด H เปิดเมนูให้แล้ว!", "#4ade80")
                        press_h_and_restore(target_hwnd=target_hwnd)
                        # After opening menu, trigger fresh OCR read
                        if self.auto_ocr_var.get():
                            self.next_timer_ts = 0.0
                            self.last_ocr_attempt = time.time() - 10.0
                        self.stop_event.wait(1.2)
                        continue
                    self.stop_event.wait(0.35)
                    continue
                else:
                    self.closed_streak = 0

                # Auto-minimize FiveM + bot ONLY when NO buttons are ready AND timer > 35s
                # (5s hysteresis above the 30s early-wake threshold so it never ping-pongs)
                if (
                    auto_minimize
                    and not any_color_ready
                    and not self._minimized_for_cycle
                    and (auto_ocr or timer_mode)
                    and self.next_timer_ts > 0
                    and (self.next_timer_ts - now) > 35
                ):
                    self._minimized_for_cycle = True
                    mm, ss = divmod(int(self.next_timer_ts - now), 60)
                    self._set_status(f"อ่านเวลาแล้ว ({mm:02d}:{ss:02d}) -> พับ FiveM + บอท (จะปลุกเมื่อครบเวลา)", "#a78bfa")
                    minimize_window(target_hwnd)
                    self.root.after(0, self._minimize_bot)
                    self.stop_event.wait(0.5)
                    continue

                # --- 2) Smart Auto-Eat, Stop-After-Harvest & Smart Cow Manager checks ---
                if self.stop_after_harvest_var.get() and self._harvested_this_run:
                    if self._check_stop_after_harvest(target_hwnd):
                        break
                if self.auto_eat_var.get():
                    self._check_hunger_and_eat(target_hwnd, centers, box_h)
                    if self.stop_event.is_set():
                        break
                if self.auto_manage_cows_var.get() and not (self.stop_after_harvest_var.get() and self._harvested_this_run):
                    if self._manage_cows_if_needed(target_hwnd, centers, box_h):
                        if self.stop_event.is_set() or not self.running:
                            break
                        self.stop_event.wait(0.8)
                        continue

                # --- 3) Auto-OCR / Manual Timer Sweep Mode ---
                if auto_ocr or timer_mode:
                    if auto_ocr and self.next_timer_ts <= 0:
                        self._update_timer_badge("⏱ อ่านจอ...")
                        if not self.ocr_in_progress and (now - self.last_ocr_attempt) >= 4.0:
                            self._trigger_ocr_async()
                    elif self.next_timer_ts > 0:
                        remain = self.next_timer_ts - now
                        if remain <= 0:
                            # When FiveM is visible and color_mode is ON, NEVER blindly steal the mouse to click gray buttons!
                            # Wait for color_mode to see real button color; if >5s past 0:00 with no button lit, re-sync OCR.
                            if color_mode and not auto_minimize:
                                self._update_timer_badge("🎨 จับสีปุ่ม")
                                if auto_ocr and remain <= -5.0:
                                    self.next_timer_ts = 0.0
                                    self.last_ocr_attempt = time.time() - 2.0
                            elif auto_minimize:
                                self._wake_feed_and_minimize(centers, rest_pos, box_h, auto_ocr, auto_minimize)
                                self.stop_event.wait(0.5)
                                continue
                            else:
                                self._update_timer_badge("⏱ กดทุกช่อง!")
                                for i in range(len(centers)):
                                    self.root.after(
                                        0, lambda idx=i: self.overlay.set_slot_visual(idx, "กดตามเวลา!", "#fbbf24")
                                    )
                                click_all_and_restore(centers, rest_pos=rest_pos, target_hwnd=target_hwnd)
                                self.click_count += len(centers)
                                self.last_click_times = [time.time()] * len(centers)
                                if auto_ocr:
                                    # Re-read the fresh timer from the screen after UI updates (~3s)
                                    self.next_timer_ts = 0.0
                                    self.last_ocr_attempt = time.time() - 9.0
                                    self._set_status(f"ครบเวลา! กดครบ {len(centers)} ช่องแล้ว — กำลังอ่านเวลารอบถัดไป...", "#fbbf24")
                                else:
                                    period = max(5, int(self.timer_min_var.get()) * 60 + int(self.timer_sec_var.get()))
                                    self.next_timer_ts = time.time() + period
                                    self._set_status(f"ครบเวลา! กดครบ {len(centers)} ช่องแล้ว", "#fbbf24")
                                self.stop_event.wait(0.5)
                                continue
                        else:
                            mm, ss = divmod(int(remain), 60)
                            if remain <= 30 and color_mode:
                                self._update_timer_badge(f"🎨 {mm:02d}:{ss:02d}")
                            else:
                                self._update_timer_badge(f"⏱ {mm:02d}:{ss:02d}")
                            # Periodically re-sync OCR timer every 15s while FiveM is visible
                            if (
                                auto_ocr
                                and remain > 10
                                and not self.ocr_in_progress
                                and (now - self.last_ocr_sync_ts) >= 15.0
                            ):
                                self._trigger_ocr_async(silent=True)
                else:
                    self._update_timer_badge("")

                self.stop_event.wait(0.15)
            except Exception as exc:
                self._set_status(f"Error: {exc}", "#f87171")
                self.stop_event.wait(1.0)

    # -----------------------------------------------------------------------
    # Config Persistence
    # -----------------------------------------------------------------------
    def _save_config(self):
        data = {
            "hud_x": self.hud_x,
            "hud_y": self.hud_y,
            "ov_x": self.overlay.x,
            "ov_y": self.overlay.y,
            "ov_w": self.overlay.w,
            "ov_h": self.overlay.h,
            "num_slots": int(self.num_slots_var.get()),
            "sensitivity": int(self.sensitivity_var.get()),
            "cooldown": float(self.cooldown_var.get()),
            "pause_unfocused": bool(self.pause_unfocused_var.get()),
            "color_mode": bool(self.color_mode_var.get()),
            "auto_ocr": bool(self.auto_ocr_var.get()),
            "auto_open_h": bool(self.auto_open_h_var.get()),
            "auto_minimize": bool(self.auto_minimize_var.get()),
            "stop_after_harvest": bool(self.stop_after_harvest_var.get()),
            "polite_mouse": bool(self.polite_mouse_var.get()),
            "auto_eat": bool(self.auto_eat_var.get()),
            "hunger_thresh": int(self.hunger_thresh_var.get()),
            "hunger_x": self.hunger_overlay.x,
            "hunger_y": self.hunger_overlay.y,
            "auto_manage_cows": bool(self.auto_manage_cows_var.get()),
            "min_pet_food": int(self.min_pet_food_var.get()),
            "auto_trunk": bool(self.auto_trunk_var.get()),
            "trunk_cars": int(self.trunk_cars_var.get()),
            "trunk_car1_x": self.trunk_car1_pos[0],
            "trunk_car1_y": self.trunk_car1_pos[1],
            "trunk_left_x": self.trunk_left_pos[0],
            "trunk_left_y": self.trunk_left_pos[1],
            "trunk_right_x": self.trunk_right_pos[0],
            "trunk_right_y": self.trunk_right_pos[1],
            "inv_search_x": self.inv_search_pos[0],
            "inv_search_y": self.inv_search_pos[1],
            "inv_slot1_x": self.inv_slot1_pos[0],
            "inv_slot1_y": self.inv_slot1_pos[1],
            "farm_close_x": self.farm_close_pos[0],
            "farm_close_y": self.farm_close_pos[1],
            "hotbar1_x": self.hotbar1_pos[0],
            "hotbar1_y": self.hotbar1_pos[1],
            "ov_rel": list(self.ov_rel) if self.ov_rel is not None else None,
            "hunger_rel": list(self.hunger_rel) if self.hunger_rel is not None else None,
            "inv_search_rel": list(self.inv_search_rel) if self.inv_search_rel is not None else None,
            "inv_slot1_rel": list(self.inv_slot1_rel) if self.inv_slot1_rel is not None else None,
            "farm_close_rel": list(self.farm_close_rel) if self.farm_close_rel is not None else None,
            "hotbar1_rel": list(self.hotbar1_rel) if self.hotbar1_rel is not None else None,
            "trunk_car1_rel": list(self.trunk_car1_rel) if self.trunk_car1_rel is not None else None,
            "trunk_left_rel": list(self.trunk_left_rel) if self.trunk_left_rel is not None else None,
            "trunk_right_rel": list(self.trunk_right_rel) if self.trunk_right_rel is not None else None,
            "timer_mode": bool(self.timer_mode_var.get()),
            "timer_min": int(self.timer_min_var.get()),
            "timer_sec": int(self.timer_sec_var.get()),
            "mode": str(self.mode_var.get()),
            "fish_x": self.fish_overlay.x,
            "fish_y": self.fish_overlay.y,
            "fish_size": self.fish_overlay.size,
            "fish_rel": list(self.fish_rel) if self.fish_rel is not None else None,
            "fish_level": int(self.fish_level_var.get()),
            "fish_lead_ms": int(self.fish_lead_ms_var.get()),
            "fish_sat": int(self.fish_sat_var.get()),
            "fish_auto_e": bool(self.fish_auto_e_var.get()),
            "fish_bg_space": bool(self.fish_bg_space_var.get()),
            "fish_idle_e_sec": int(self.fish_idle_e_sec_var.get()),
            "fish_stop_enabled": bool(self.fish_stop_enabled_var.get()),
            "fish_stop_limit": int(self.fish_stop_limit_var.get()),
            "base_colors": self.base_colors,
        }
        try:
            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception:
            pass

    def _load_config(self):
        cfg_file = CONFIG_PATH if os.path.exists(CONFIG_PATH) else LEGACY_CONFIG_PATH
        if not os.path.exists(cfg_file):
            return
        try:
            with open(cfg_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            if "hud_x" in data and "hud_y" in data:
                self.hud_x = int(data["hud_x"])
                self.hud_y = int(data["hud_y"])
            if all(k in data for k in ("ov_x", "ov_y", "ov_w", "ov_h")):
                self.overlay.set_geometry(data["ov_x"], data["ov_y"], data["ov_w"], data["ov_h"])
            if "num_slots" in data:
                self.num_slots_var.set(int(data["num_slots"]))
                self.overlay.set_num_slots(int(data["num_slots"]))
            if "sensitivity" in data:
                self.sensitivity_var.set(int(data["sensitivity"]))
            if "cooldown" in data:
                self.cooldown_var.set(float(data["cooldown"]))
            if "pause_unfocused" in data:
                self.pause_unfocused_var.set(bool(data["pause_unfocused"]))
            if "color_mode" in data:
                self.color_mode_var.set(bool(data["color_mode"]))
            if "auto_ocr" in data:
                self.auto_ocr_var.set(bool(data["auto_ocr"]))
            if "auto_open_h" in data:
                self.auto_open_h_var.set(bool(data["auto_open_h"]))
            if "auto_minimize" in data:
                self.auto_minimize_var.set(bool(data["auto_minimize"]))
            if "stop_after_harvest" in data:
                self.stop_after_harvest_var.set(bool(data["stop_after_harvest"]))
            if "polite_mouse" in data:
                self.polite_mouse_var.set(bool(data["polite_mouse"]))
            if "auto_eat" in data:
                self.auto_eat_var.set(bool(data["auto_eat"]))
                self.hunger_overlay.set_visible(False)
            if "hunger_thresh" in data:
                self.hunger_thresh_var.set(int(data["hunger_thresh"]))
            if "hunger_x" in data and "hunger_y" in data:
                self.hunger_overlay.set_geometry(int(data["hunger_x"]), int(data["hunger_y"]))
            # Keep removed advanced features disabled even if present in older config.json
            self.auto_manage_cows_var.set(False)
            self.auto_trunk_var.set(False)
            self.timer_mode_var.set(False)
            if "trunk_car1_x" in data and "trunk_car1_y" in data:
                self.trunk_car1_pos = (int(data["trunk_car1_x"]), int(data["trunk_car1_y"]))
            if "trunk_left_x" in data and "trunk_left_y" in data:
                self.trunk_left_pos = (int(data["trunk_left_x"]), int(data["trunk_left_y"]))
            if "trunk_right_x" in data and "trunk_right_y" in data:
                self.trunk_right_pos = (int(data["trunk_right_x"]), int(data["trunk_right_y"]))
            if "inv_search_x" in data and "inv_search_y" in data:
                self.inv_search_pos = (int(data["inv_search_x"]), int(data["inv_search_y"]))
            if "inv_slot1_x" in data and "inv_slot1_y" in data:
                self.inv_slot1_pos = (int(data["inv_slot1_x"]), int(data["inv_slot1_y"]))
            if "farm_close_x" in data and "farm_close_y" in data:
                self.farm_close_pos = (int(data["farm_close_x"]), int(data["farm_close_y"]))
            if "hotbar1_x" in data and "hotbar1_y" in data:
                self.hotbar1_pos = (int(data["hotbar1_x"]), int(data["hotbar1_y"]))
            if data.get("ov_rel") and len(data["ov_rel"]) == 4:
                self.ov_rel = tuple(float(v) for v in data["ov_rel"])  # type: ignore[assignment]
            if data.get("hunger_rel") and len(data["hunger_rel"]) == 2:
                self.hunger_rel = tuple(float(v) for v in data["hunger_rel"])  # type: ignore[assignment]
            if data.get("inv_search_rel") and len(data["inv_search_rel"]) == 2:
                self.inv_search_rel = tuple(float(v) for v in data["inv_search_rel"])  # type: ignore[assignment]
            if data.get("inv_slot1_rel") and len(data["inv_slot1_rel"]) == 2:
                self.inv_slot1_rel = tuple(float(v) for v in data["inv_slot1_rel"])  # type: ignore[assignment]
            if data.get("farm_close_rel") and len(data["farm_close_rel"]) == 2:
                self.farm_close_rel = tuple(float(v) for v in data["farm_close_rel"])  # type: ignore[assignment]
            if data.get("hotbar1_rel") and len(data["hotbar1_rel"]) == 2:
                self.hotbar1_rel = tuple(float(v) for v in data["hotbar1_rel"])  # type: ignore[assignment]
            if data.get("trunk_car1_rel") and len(data["trunk_car1_rel"]) == 2:
                self.trunk_car1_rel = tuple(float(v) for v in data["trunk_car1_rel"])  # type: ignore[assignment]
            if data.get("trunk_left_rel") and len(data["trunk_left_rel"]) == 2:
                self.trunk_left_rel = tuple(float(v) for v in data["trunk_left_rel"])  # type: ignore[assignment]
            if data.get("trunk_right_rel") and len(data["trunk_right_rel"]) == 2:
                self.trunk_right_rel = tuple(float(v) for v in data["trunk_right_rel"])  # type: ignore[assignment]
            self._update_inv_cal_label()
            self.timer_mode_var.set(False)
            if "base_colors" in data:
                self.base_colors = [tuple(c) for c in data["base_colors"]]
            if all(k in data for k in ("fish_x", "fish_y", "fish_size")):
                self.fish_overlay.set_geometry(data["fish_x"], data["fish_y"], data["fish_size"])
            if data.get("fish_rel") and len(data["fish_rel"]) == 3:
                self.fish_rel = tuple(float(v) for v in data["fish_rel"])  # type: ignore[assignment]
            if "fish_level" in data:
                lv = max(1, min(5, int(data["fish_level"])))
                self.fish_level_var.set(lv)
                self.fish_lv_lbl.config(text=f"({FISH_LEVEL_BASE_SEC.get(lv, 12)}วิ)")
            if "fish_lead_ms" in data:
                self.fish_lead_ms_var.set(int(data["fish_lead_ms"]))
            if "fish_sat" in data:
                self.fish_sat_var.set(int(data["fish_sat"]))
            if "fish_auto_e" in data:
                self.fish_auto_e_var.set(bool(data["fish_auto_e"]))
            if "fish_bg_space" in data:
                self.fish_bg_space_var.set(bool(data["fish_bg_space"]))
            if "fish_idle_e_sec" in data:
                self.fish_idle_e_sec_var.set(int(data["fish_idle_e_sec"]))
            if "fish_stop_enabled" in data:
                self.fish_stop_enabled_var.set(bool(data["fish_stop_enabled"]))
            if "fish_stop_limit" in data:
                self.fish_stop_limit_var.set(max(1, int(data["fish_stop_limit"])))
            if data.get("mode") in ("farm", "fish"):
                self._apply_mode(str(data["mode"]))
        except Exception:
            pass

    def _on_close(self):
        self.stop_event.set()
        _OCR_WORKER.stop()
        self._save_config()
        self.root.destroy()


def main():
    root = tk.Tk()
    FarmBotHUD(root)
    root.mainloop()


if __name__ == "__main__":
    main()
