import ctypes
from ctypes import wintypes
import datetime
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import threading
import time
import winreg
import zipfile
import webview

# Installed copies run as a PyInstaller exe (no Python on the machine).
FROZEN = getattr(sys, "frozen", False)
ROOT_DIR = os.path.dirname(sys.executable if FROZEN else os.path.abspath(__file__))
# Release history, newest first; the build script adds an entry and bumps the version.
WHATS_NEW_PATH = os.path.join(ROOT_DIR, "whats_new.json")


def py_cmd(script, *args):
    """Command line that runs a helper .pyw: through this exe when installed, else pythonw."""
    if FROZEN:
        return [sys.executable, "--run", script, *map(str, args)]
    return ["pythonw", script, *map(str, args)]


def load_whats_new():
    try:
        with open(WHATS_NEW_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


# Updates: each GitHub release carries CDS_2026_Update.zip (launcher + tools, never game files),
# built by build_installer.ps1 -Publish.
UPDATE_REPO = "jaafer12/CDS-2026-Remaster"
UPDATE_ASSET = "CDS_2026_Update.zip"


def _ver_tuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v))[:3])


def _http_get(url, accept="application/vnd.github+json"):
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "CDS-2026-Launcher", "Accept": accept})
    return urllib.request.urlopen(req, timeout=20)
ASSETS_DIR = os.path.join(ROOT_DIR, "launcher_assets")
BACKUPS_DIR = os.path.join(ASSETS_DIR, "save_backups")
MUSIC_DIR = os.path.join(ASSETS_DIR, "music")
SCREENSHOTS_DIR = os.path.join(ASSETS_DIR, "screenshots")
CONFIG_PATH = os.path.join(ASSETS_DIR, "launcher_config.json")
GAMES_BASE = os.path.join(ROOT_DIR, "Conflict.Desert.Storm.the two part.(1+2).pc")

CDS1_DIR = os.path.join(GAMES_BASE, "Conflict Desert Storm 1")
CDS2_DIR = os.path.join(GAMES_BASE, "Conflict Desert Storm II Back to Baghdad")

CDS1_EXE = os.path.join(CDS1_DIR, "DesertStorm.exe")
CDS2_EXE = os.path.join(CDS2_DIR, "CDS II.exe")
SUBTITLES_SCRIPT = os.path.join(ROOT_DIR, "CDS_Live_Subtitles.pyw")
REMAKE_SCRIPT = os.path.join(ROOT_DIR, "remake_3d", "run_remake.pyw")

for _d in (
    os.path.join(BACKUPS_DIR, "cds1"),
    os.path.join(BACKUPS_DIR, "cds2"),
    MUSIC_DIR,
    SCREENSHOTS_DIR,
):
    os.makedirs(_d, exist_ok=True)

REG_PATHS = {
    "cds1": r"SOFTWARE\Classes\VirtualStore\MACHINE\SOFTWARE\Wow6432Node\Pivotal Games\Conflict Desert Storm\Device Settings",
    "cds1_fix": r"SOFTWARE\Pivotal Games\Conflict Desert Storm\Enhancements",
    "cds2": r"SOFTWARE\Classes\VirtualStore\MACHINE\SOFTWARE\WOW6432Node\SCi Games\CDS II\Device Settings",
}

RESOLUTIONS = {
    "2560x1440": {"cds1": 16, "cds2": 73, "dg": "2560x1440"},
    "1920x1080": {"cds1": 37, "cds2": 73, "dg": "1920x1080"},
    "1600x900": {"cds1": 34, "cds2": 64, "dg": "1600x900"},
    "1280x720": {"cds1": 26, "cds2": 37, "dg": "1280x720"},
}

MXAO_BLOCK = """
[qUINT_mxao.fx]
MXAO_BLEND_TYPE=0
MXAO_DEBUG_VIEW_ENABLE=0
MXAO_FADE_DEPTH_END=0.350000
MXAO_FADE_DEPTH_START=0.040000
MXAO_GLOBAL_RENDER_SCALE=1.000000
MXAO_GLOBAL_SAMPLE_QUALITY_PRESET=2
MXAO_SAMPLE_NORMAL_BIAS=0.220000
MXAO_SAMPLE_RADIUS=1.850000
MXAO_SSAO_AMOUNT=0.950000
"""

DEPTH_DEFS = "RESHADE_DEPTH_LINEARIZATION_FAR_PLANE=1000.0,RESHADE_DEPTH_INPUT_IS_UPSIDE_DOWN=0,RESHADE_DEPTH_INPUT_IS_REVERSED=0,RESHADE_DEPTH_INPUT_IS_LOGARITHMIC=0"


def build_reshade_preset(preset_key, mxao_enabled):
    if preset_key == "ultra":
        techs = [
            "Bloom@qUINT_bloom.fx",
            "Lightroom@qUINT_lightroom.fx",
            "ContrastAdaptiveSharpen@CAS.fx",
            "Debanding@qUINT_deband.fx",
            "SMAA@SMAA.fx",
        ]
        body = """
[qUINT_bloom.fx]
BLOOM_ADAPT_EXPOSURE=0.000000
BLOOM_ADAPT_MODE=0
BLOOM_ADAPT_SPEED=2.000000
BLOOM_ADAPT_STRENGTH=0.500000
BLOOM_CURVE=2.600000
BLOOM_INTENSITY=0.240000
BLOOM_LAYER_MULT_1=0.040000
BLOOM_LAYER_MULT_2=0.050000
BLOOM_LAYER_MULT_3=0.080000
BLOOM_LAYER_MULT_4=0.180000
BLOOM_LAYER_MULT_5=0.350000
BLOOM_LAYER_MULT_6=0.550000
BLOOM_LAYER_MULT_7=0.800000
BLOOM_SAT=1.250000

[qUINT_lightroom.fx]
LIGHTROOM_GLOBAL_BLACKS_CURVE=0.050000
LIGHTROOM_GLOBAL_CONTRAST=0.100000
LIGHTROOM_GLOBAL_EXPOSURE=0.020000
LIGHTROOM_GLOBAL_GAMMA=0.000000
LIGHTROOM_GLOBAL_HIGHLIGHTS_CURVE=-0.060000
LIGHTROOM_GLOBAL_SATURATION=0.060000
LIGHTROOM_GLOBAL_SHADOWS_CURVE=0.030000
LIGHTROOM_GLOBAL_TEMPERATURE=0.020000
LIGHTROOM_GLOBAL_TINT=0.000000
LIGHTROOM_GLOBAL_VIBRANCE=0.140000
LIGHTROOM_GLOBAL_WHITES_CURVE=0.030000

[CAS.fx]
Contrast=0.450000
Sharpening=0.650000

[qUINT_deband.fx]
DEBAND_RADIUS=16.000000
DEBAND_THRESHOLD=0.004000

[SMAA.fx]
CornerRounding=25
EdgeDetectionThreshold=0.080000
EdgeDetectionType=1
MaxSearchSteps=32
MaxSearchStepsDiagonal=16
"""
    elif preset_key == "cinematic":
        techs = ["SMAA@SMAA.fx", "ContrastAdaptiveSharpen@CAS.fx", "HDR@FakeHDR.fx", "Curves@Curves.fx", "Vibrance@Vibrance.fx", "Vignette@Vignette.fx"]
        body = """
[CAS.fx]
Contrast=0.550000
Sharpening=0.750000

[Curves.fx]
Contrast=0.350000
Formula=4
Mode=0

[FakeHDR.fx]
HDRPower=1.280000
radius1=0.793000
radius2=0.870000

[SMAA.fx]
CornerRounding=25
EdgeDetectionThreshold=0.080000
EdgeDetectionType=1
MaxSearchSteps=32
MaxSearchStepsDiagonal=16

[Vibrance.fx]
Vibrance=0.240000
VibranceRGBBalance=1.050000,1.000000,0.920000

[Vignette.fx]
Amount=-0.420000
Center=0.500000,0.500000
Radius=1.450000
Ratio=1.000000
Slope=2
Type=0
"""
    elif preset_key == "crisp":
        techs = ["SMAA@SMAA.fx", "ContrastAdaptiveSharpen@CAS.fx"]
        body = """
[CAS.fx]
Contrast=0.350000
Sharpening=0.700000

[SMAA.fx]
CornerRounding=25
EdgeDetectionThreshold=0.080000
EdgeDetectionType=1
MaxSearchSteps=32
MaxSearchStepsDiagonal=16
"""
    else:  # balanced
        techs = ["SMAA@SMAA.fx", "ContrastAdaptiveSharpen@CAS.fx", "HDR@FakeHDR.fx", "Curves@Curves.fx", "Vibrance@Vibrance.fx"]
        body = """
[CAS.fx]
Contrast=0.450000
Sharpening=0.650000

[Curves.fx]
Contrast=0.220000
Formula=4
Mode=0

[FakeHDR.fx]
HDRPower=1.180000
radius1=0.793000
radius2=0.850000

[SMAA.fx]
CornerRounding=25
DebugOutput=0
DepthEdgeDetectionThreshold=0.010000
EdgeDetectionThreshold=0.080000
EdgeDetectionType=1
MaxSearchSteps=32
MaxSearchStepsDiagonal=16
PredicationEnabled=0
PredicationScale=2.000000
PredicationStrength=0.400000
PredicationThreshold=0.010000

[Vibrance.fx]
Vibrance=0.180000
VibranceRGBBalance=1.000000,1.000000,1.000000
"""

    if mxao_enabled:
        techs.insert(0, "MXAO@qUINT_mxao.fx")
        body += MXAO_BLOCK

    tech_str = ",".join(techs)
    return f"PreprocessorDefinitions={DEPTH_DEFS}\nTechniques={tech_str}\nTechniqueSorting={tech_str}\n{body}"


def ensure_reshade_ini(game_dir):
    ini_path = os.path.join(game_dir, "ReShade.ini")
    content = f"""[DEPTH]
DisableINTZ=0
UseAspectRatioHeuristics=1

[GENERAL]
EffectSearchPaths=.\\reshade-shaders\\Shaders\\**
TextureSearchPaths=.\\reshade-shaders\\Textures\\**
PerformanceMode=1
PresetPath=.\\DesertStorm2026.ini
PresetTransitionDelay=1000
ScreenshotPath={SCREENSHOTS_DIR}
ScreenshotFormat=1
ShowClock=0
ShowFPS=0
ShowFrameTime=0
TutorialProgress=4

[INPUT]
KeyOverlay=36,0,0,0
KeyEffects=145,0,0,0
KeyScreenshot=44,0,0,0
"""
    with open(ini_path, "wb") as f:
        f.write(content.encode("ascii", errors="ignore"))


def set_reg_dword(subkey, name, value):
    key = winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, subkey, 0, winreg.KEY_SET_VALUE)
    winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, int(value))
    winreg.CloseKey(key)


def set_high_dpi_aware(exe_path):
    subkey = r"Software\Microsoft\Windows NT\CurrentVersion\AppCompatFlags\Layers"
    key = winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, subkey, 0, winreg.KEY_SET_VALUE)
    winreg.SetValueEx(key, exe_path, 0, winreg.REG_SZ, "~ HIGHDPIAWARE")
    winreg.CloseKey(key)


# CDS1 in-mission saves: the "saves remaining" getter (VA 0x459190, file offset 0x58790) becomes
# "mov al,99; ret", so every difficulty (Hard has none) can save anywhere in a mission.
# Only patched when the original bytes are there, so other exe builds are left alone.
CDS1_SAVES_OFF = 0x58790
CDS1_SAVES_ORIG = bytes.fromhex("a178f56000")
CDS1_SAVES_NEW = bytes.fromhex("b063c39090")


def ensure_cds1_unlimited_saves():
    try:
        with open(CDS1_EXE, "r+b") as f:
            f.seek(CDS1_SAVES_OFF)
            if f.read(5) == CDS1_SAVES_ORIG:
                f.seek(CDS1_SAVES_OFF)
                f.write(CDS1_SAVES_NEW)
    except OSError:
        pass  # read-only install or exe in use: play with the original save limit


# CDS1 squad strength: the health of the four heroes (US_Infantryman00-03, first number in
# HSTAT.TXT inside catalog.dat; the game's own value is 150). Values keep three digits so the
# file is edited in place and catalog.dat's size never changes (works on the Arabic build too).
CDS1_SQUAD_HP = {"normal": 150, "strong": 200, "tough": 250}


def _cds_hash(name):
    """File name hash of the CDS1 .dat archive index (DesertStorm.exe 0x4b9ab0)."""
    h = 1
    for ch in name.upper().encode("latin-1"):
        for bit in range(8):
            fb = ((ch >> bit) & 1) ^ (h & 1) ^ ((h >> 1) & 1) ^ ((h >> 21) & 1) ^ ((h >> 31) & 1)
            h = ((h << 1) | fb) & 0xFFFFFFFF
    return h


def set_cds1_squad(level):
    hp = CDS1_SQUAD_HP.get(level, 150)
    path = os.path.join(CDS1_DIR, "catalog.dat")
    try:
        with open(path, "r+b") as f:
            head = f.read(12)
            first = struct.unpack_from("<III", head)[1]   # directory ends where the first file starts
            f.seek(0)
            directory = f.read(first)
            want = _cds_hash("HSTAT.TXT")
            for p in range(0, first - 11, 12):
                h, off, size = struct.unpack_from("<III", directory, p)
                if h == want:
                    break
            else:
                return
            f.seek(off)
            text = f.read(size)
            new = re.sub(rb"(?m)^(US_Infantryman0[0-3],)\d{3},", lambda m: m.group(1) + b"%03d," % hp, text)
            if new != text and len(new) == len(text):
                f.seek(off)
                f.write(new)
    except (OSError, struct.error):
        pass  # game running or read-only install: keep what is there


def auto_accept_startup_dialog(pid, timeout_sec=8.0):
    user32 = ctypes.windll.user32
    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    WM_COMMAND = 0x0111
    IDOK = 1
    deadline = time.time() + timeout_sec

    while time.time() < deadline:
        clicked = []

        def cb(hwnd, _lparam):
            if not user32.IsWindowVisible(hwnd):
                return True
            win_pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(win_pid))
            if win_pid.value != pid:
                return True
            cls_buf = ctypes.create_unicode_buffer(64)
            user32.GetClassNameW(hwnd, cls_buf, 64)
            # #32770 is standard Win32 DialogBox (DesertStorm.exe Dialog 106 / CDS II launcher dialog)
            if cls_buf.value == "#32770":
                ok_btn = user32.GetDlgItem(hwnd, IDOK)
                if ok_btn:
                    user32.PostMessageW(hwnd, WM_COMMAND, IDOK, ok_btn)
                    clicked.append(hwnd)
                    return False
            return True

        user32.EnumWindows(WNDENUMPROC(cb), 0)
        if clicked:
            return
        time.sleep(0.08)


def update_dgvoodoo_conf(game_dir, fps_limit, msaa, dg_res_mode, borderless_for_overlay=False, passive_for_dsfix=False):
    conf_path = os.path.join(game_dir, "dgVoodoo.conf")
    if not os.path.exists(conf_path):
        return
    raw = open(conf_path, "rb").read()
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    text = raw.decode("ascii", errors="ignore")

    text = re.sub(r"(?m)^VRAM\s*=.*$", "VRAM                                 = 512", text)
    text = re.sub(r"(?m)^Filtering\s*=.*$", "Filtering                            = 16", text)
    text = re.sub(r"(?m)^Antialiasing\s*=.*$", f"Antialiasing                         = {msaa}", text)
    text = re.sub(r"(?m)^ScalingMode\s*=.*$", "ScalingMode                          = stretched_ar", text)
    text = re.sub(r"(?m)^Bilinear2DOperations\s*=.*$", "Bilinear2DOperations                 = false", text)
    text = re.sub(r"(?m)^PhongShadingWhenPossible\s*=.*$", "PhongShadingWhenPossible             = true", text)
    text = re.sub(r"(?m)^DitheringEffect\s*=.*$", "DitheringEffect                      = pure32bit", text)
    text = re.sub(r"(?m)^dgVoodooWatermark\s*=.*$", "dgVoodooWatermark                    = false", text)

    if passive_for_dsfix:
        # DesertStormFix 3.0 owns Window/Borderless, FrameCap, and VSync; FullScreenMode=true lets dgVoodoo enumerate ExtraEnumeratedResolutions!
        text = re.sub(r"(?m)^FullScreenMode\s*=.*$", "FullScreenMode                       = true", text)
        text = re.sub(r"(?m)^AppControlledScreenMode\s*=.*$", "AppControlledScreenMode              = true", text)
        text = re.sub(r"(?m)^FullscreenAttributes\s*=.*$", "FullscreenAttributes                 = ", text)
        text = re.sub(r"(?m)^FPSLimit\s*=.*$", "FPSLimit                             = 0", text)
        text = re.sub(r"(?m)^ForceVerticalSync\s*=.*$", "ForceVerticalSync                    = false", text)
        text = re.sub(r"(?m)^Resolution\s*=.*$", "Resolution                           = unforced", text)
        text = re.sub(r"(?m)^DefaultEnumeratedResolutions\s*=.*$", "DefaultEnumeratedResolutions        = none", text)
        text = re.sub(r"(?m)^ExtraEnumeratedResolutions\s*=.*$", f"ExtraEnumeratedResolutions          = {dg_res_mode}@{fps_limit}", text)
        text = re.sub(r"(?m)^EnumeratedResolutionBitdepths\s*=.*$", "EnumeratedResolutionBitdepths       = 32", text)
    else:
        fs_attr = "fake" if borderless_for_overlay else ""
        app_ctrl = "false" if borderless_for_overlay else "true"
        text = re.sub(r"(?m)^FullScreenMode\s*=.*$", "FullScreenMode                       = true", text)
        text = re.sub(r"(?m)^AppControlledScreenMode\s*=.*$", f"AppControlledScreenMode              = {app_ctrl}", text)
        text = re.sub(r"(?m)^FullscreenAttributes\s*=.*$", f"FullscreenAttributes                 = {fs_attr}", text)
        text = re.sub(r"(?m)^FPSLimit\s*=.*$", f"FPSLimit                             = {fps_limit}", text)
        text = re.sub(r"(?m)^ForceVerticalSync\s*=.*$", "ForceVerticalSync                    = true", text)
        text = re.sub(r"(?m)^Resolution\s*=.*$", f"Resolution                           = {dg_res_mode}", text)
        text = re.sub(r"(?m)^DefaultEnumeratedResolutions\s*=.*$", "DefaultEnumeratedResolutions        = all", text)
        text = re.sub(r"(?m)^ExtraEnumeratedResolutions\s*=.*$", f"ExtraEnumeratedResolutions          = {dg_res_mode}@{fps_limit}, 1920x1080@{fps_limit}", text)
        text = re.sub(r"(?m)^EnumeratedResolutionBitdepths\s*=.*$", "EnumeratedResolutionBitdepths       = 32", text)

    with open(conf_path, "wb") as f:
        f.write(text.encode("ascii", errors="ignore"))


def set_reshade(game_dir, enabled, preset_key, mxao_enabled):
    # Both games now run on native Direct3D (dgVoodoo is off), so ReShade must be d3d9.dll;
    # as dxgi.dll it was only ever loaded through dgVoodoo's D3D11 output.
    active = os.path.join(game_dir, "d3d9.dll")
    disabled = active + ".disabled"
    for old in (os.path.join(game_dir, "dxgi.dll"), os.path.join(game_dir, "dxgi.dll.disabled")):
        if os.path.exists(old) and not os.path.exists(active) and not os.path.exists(disabled):
            os.rename(old, disabled)
    # CDS1 is Direct3D 8: crosire's d3d8to9 (github.com/crosire/d3d8to9), stored as
    # d3d8.dll.d3d8to9, turns its D3D8 calls into D3D9 so ReShade can hook them.
    bridge_on = os.path.join(game_dir, "d3d8.dll")
    bridge_off = bridge_on + ".d3d8to9"
    if enabled and os.path.exists(bridge_off) and not os.path.exists(bridge_on):
        os.rename(bridge_off, bridge_on)
    elif not enabled and os.path.exists(bridge_on) and not os.path.exists(bridge_off):
        os.rename(bridge_on, bridge_off)
    if enabled:
        if not os.path.exists(active) and os.path.exists(disabled):
            os.rename(disabled, active)
    else:
        if os.path.exists(active):
            if os.path.exists(disabled):
                os.remove(disabled)
            os.rename(active, disabled)

    ensure_reshade_ini(game_dir)
    preset_content = build_reshade_preset(preset_key, mxao_enabled)
    with open(os.path.join(game_dir, "DesertStorm2026.ini"), "w", encoding="ascii") as f:
        f.write(preset_content)


def set_skip_intro(skip_enabled):
    # Toggle Logo1PAL..Logo5PAL.bik in CDS 2 safely
    logo_names = {f"logo{i}pal.bik" for i in range(1, 6)}
    for root, _, files in os.walk(CDS2_DIR):
        for f in files:
            low = f.lower()
            full = os.path.join(root, f)
            if skip_enabled and low in logo_names:
                dst = full + ".disabled"
                if not os.path.exists(dst):
                    os.rename(full, dst)
            elif not skip_enabled and low.endswith(".bik.disabled"):
                orig_low = low[:-9]
                if orig_low in logo_names:
                    dst = full[:-9]
                    if not os.path.exists(dst):
                        os.rename(full, dst)


CDS2_FMV = os.path.join(CDS2_DIR, "Data", "FMV")
# Each video exists twice: the copy in FMV is the one the game plays; the other version waits in
# FMV_HD (2x AI upscale + Arabic subtitles) or FMV_Original. Switching moves files, so it is instant.
CDS2_FMV_HD = os.path.join(CDS2_DIR, "Data", "FMV_HD")
CDS2_FMV_ORIG = os.path.join(CDS2_DIR, "Data", "FMV_Original")


def _biks(d):
    return {f for f in os.listdir(d) if f.lower().endswith(".bik")} if os.path.isdir(d) else set()


def set_hd_fmv(enabled):
    """Swap CDS2's briefing/cutscene videos between the HD Arabic-subtitled set and the originals."""
    store_in, store_out = (CDS2_FMV_HD, CDS2_FMV_ORIG) if enabled else (CDS2_FMV_ORIG, CDS2_FMV_HD)
    names = _biks(store_in)
    if names:
        os.makedirs(store_out, exist_ok=True)
    for name in names:
        live, incoming, parked = (os.path.join(d, name) for d in (CDS2_FMV, store_in, store_out))
        if os.path.exists(live):
            if os.path.exists(parked):
                continue  # both versions already stored; leave the live one alone
            os.replace(live, parked)
        os.replace(incoming, live)


def modernize_keys_text(text, extra_slots=()):
    lines = text.splitlines()
    out = []
    replacements = {
        "FIRE,0=": "FIRE,0=MOUSE_BUTTON_0",
        "FIRE,1=": "FIRE,1=JOY_BUTTON_7",
        "FIRE,2=": None,
        "NEXT_GRUNT,0=": "NEXT_GRUNT,0=KEY_X",
        "PREV_GRUNT,0=": "PREV_GRUNT,0=KEY_Z",
        "STANCE,0=": "STANCE,0=KEY_C",
        "OBJECTIVES,0=": "OBJECTIVES,0=KEY_M",
        "HEAD_TOGGLE,0=": "HEAD_TOGGLE,0=MOUSE_BUTTON_1",
        "HEAD_TOGGLE,1=": "HEAD_TOGGLE,1=JOY_BUTTON_10",
        "HEAD_ZOOM_IN,0=": "HEAD_ZOOM_IN,0=KEY_EQUALS",
        "HEAD_ZOOM_OUT,0=": "HEAD_ZOOM_OUT,0=KEY_MINUS",
    }
    for line in lines:
        matched = False
        for prefix, repl in replacements.items():
            if line.startswith(prefix):
                matched = True
                if repl is not None:
                    out.append(repl)
                break
        if not matched:
            out.append(line)
        if line.startswith("STANCE,1="):
            out.append("STANCE,2=KEY_SPACE")
        elif line.startswith("OBJECTIVES,1="):
            out.append("OBJECTIVES,2=KEY_F1")
        elif line.startswith("HEAD_ZOOM_IN,0="):
            out.append("HEAD_ZOOM_IN,1=KEY_KP_PLUS")
        elif line.startswith("HEAD_ZOOM_OUT,0="):
            out.append("HEAD_ZOOM_OUT,1=KEY_KP_MINUS")
    # Both games have actions their original key files never bind (quick save, team orders, lean).
    for slot in extra_slots:
        if not any(l.startswith(slot.split("=")[0] + "=") for l in out):
            out.append(slot)
    return "\r\n".join(out) + "\r\n"


CDS2_EXTRA_KEYS = (
    "QUICK_SAVE,0=KEY_F5",
    "ORDER_ALL_FOLLOW,0=KEY_V",
    "ORDER_ALL_HOLD,0=KEY_B",
    # TARGET_NEXT is only on Left Alt, which is also the ORDER key; add middle mouse.
    "TARGET_NEXT,1=MOUSE_BUTTON_2",
)

# CDS1's original key file has no lean binds either; same extras plus Q/E lean.
CDS1_EXTRA_KEYS = ("PEEK_LEFT,0=KEY_Q", "PEEK_RIGHT,0=KEY_E") + CDS2_EXTRA_KEYS


def documents_dir():
    # Real Documents folder (may be redirected, e.g. to OneDrive); CSIDL_PERSONAL = 5.
    buf = ctypes.create_unicode_buffer(260)
    if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0 and buf.value:
        return buf.value
    return os.path.join(os.path.expanduser("~"), "Documents")


def save_dir_for(which):
    # Both games save under Documents\SCi (the path is in their exes), not in the game folder.
    return os.path.join(documents_dir(), "SCi", "DesertStorm" if which == "cds1" else "CDSII")


def running_game_pids(exe):
    """PIDs of processes whose image is exe (the game may have been started outside the launcher)."""
    name = os.path.basename(exe)
    try:
        out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {name}", "/FO", "CSV", "/NH"],
                             capture_output=True, text=True, creationflags=0x08000000).stdout
    except OSError:
        return []
    pids = []
    for line in out.splitlines():
        parts = [x.strip('"') for x in line.split('","')]
        if len(parts) > 1 and parts[0].lower() == name.lower() and parts[1].isdigit():
            pids.append(int(parts[1]))
    return pids


def bring_game_back(pid):
    """Restore the game's (minimized) window and give it the foreground. True if a window was found."""
    user32 = ctypes.windll.user32
    found = []
    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(hwnd) and not user32.GetWindow(hwnd, 4):
            found.append(hwnd)
        return True

    user32.EnumWindows(proto(cb), 0)
    for hwnd in found:
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        user32.SetForegroundWindow(hwnd)
    return bool(found)


class LauncherAPI:
    def _load_cfg(self):
        default_state = {
            "game": "cds1",
            "res": "2560x1440",
            "fps": "60",
            "msaa": "appdriven",
            "reshade": False,
            "mxao": False,
            "preset": "crisp",
            "auto_backup": True,
            "skip_intro": True,
            "subtitles": False,
            "sub_mode": "both",
            "hd_fmv": True,
            "squad": "normal",
            "playtime": {"cds1": 0, "cds2": 0},
        }
        if os.path.exists(CONFIG_PATH):
            try:
                with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                    pt = loaded.get("playtime", default_state["playtime"])
                    default_state.update(loaded)
                    default_state["playtime"] = {
                        "cds1": int(pt.get("cds1", 0)),
                        "cds2": int(pt.get("cds2", 0)),
                    }
            except Exception:
                pass
        return default_state

    def _save_cfg(self, st):
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(st, f, ensure_ascii=False, indent=2)

    def get_state(self):
        return {"ok": True, "state": self._load_cfg()}

    def get_whats_new(self):
        entries = load_whats_new()
        if not entries:
            return {"ok": False}
        version = entries[0]["version"]
        # Shown once after each install/update; the version label reopens it.
        return {"ok": True, "version": version, "entries": entries[:6],
                "show": self._load_cfg().get("seen_version") != version}

    def mark_whats_new_seen(self):
        entries = load_whats_new()
        if entries:
            cur = self._load_cfg()
            cur["seen_version"] = entries[0]["version"]
            self._save_cfg(cur)
        return {"ok": True}

    # ---- updates from GitHub releases ----
    _update = None
    _progress = {"stage": "idle", "done": 0, "total": 0, "msg": ""}

    def check_update(self):
        entries = load_whats_new()
        local = entries[0]["version"] if entries else "0.0.0"
        try:
            with _http_get(f"https://api.github.com/repos/{UPDATE_REPO}/releases/latest") as r:
                rel = json.load(r)
        except Exception as e:
            return {"ok": False, "msg": "تعذّر الاتصال بخادم التحديثات. تأكد من الإنترنت ثم حاول مجددًا.", "error": str(e)}
        remote = rel.get("tag_name", "").lstrip("v")
        asset = next((a for a in rel.get("assets", []) if a.get("name") == UPDATE_ASSET), None)
        if not remote or _ver_tuple(remote) <= _ver_tuple(local) or not asset:
            return {"ok": True, "available": False, "local": local, "msg": f"أنت على آخر إصدار (v{local})."}
        self._update = {"version": remote, "url": asset["browser_download_url"], "size": asset.get("size", 0)}
        notes = [l.strip(" -•*\t") for l in (rel.get("body") or "").splitlines() if l.strip(" -•*\t")]
        return {"ok": True, "available": True, "local": local, "version": remote, "notes": notes,
                "size_mb": round(asset.get("size", 0) / 1048576, 1)}

    def get_update_progress(self):
        return dict(self._progress)

    def install_update(self):
        if not self._update:
            return {"ok": False, "msg": "اضغط «التحقق من التحديثات» أولًا."}
        if not FROZEN:
            return {"ok": False, "msg": "هذه نسخة المطوّر (Python): حدّثها بـ git pull بدل زر التحديث."}
        import tempfile, urllib.request
        p = self._progress
        try:
            work = os.path.join(tempfile.gettempdir(), "CDS_2026_update")
            shutil.rmtree(work, ignore_errors=True)
            os.makedirs(work)
            zpath = os.path.join(work, UPDATE_ASSET)
            p.update(stage="download", done=0, total=self._update["size"], msg="")
            with _http_get(self._update["url"], "application/octet-stream") as r, open(zpath, "wb") as f:
                while True:
                    chunk = r.read(1 << 16)
                    if not chunk:
                        break
                    f.write(chunk)
                    p["done"] += len(chunk)
            p["stage"] = "extract"
            staging = os.path.join(work, "files")
            with zipfile.ZipFile(zpath) as z:
                bad = [n for n in z.namelist() if n.startswith(("/", "\\")) or ".." in n.replace("\\", "/").split("/")]
                if bad or "CDS_Launcher.exe" not in z.namelist():
                    raise ValueError("ملف التحديث غير صالح")
                z.extractall(staging)
            # The running exe cannot overwrite itself: a small script waits for it to close,
            # copies the new files over the install folder and starts the launcher again.
            script = os.path.join(work, "apply_update.ps1")
            with open(script, "w", encoding="utf-8-sig") as f:
                f.write(
                    "param($Pid0, $Src, $Dst)\n"
                    "try { Wait-Process -Id $Pid0 -Timeout 30 -ErrorAction SilentlyContinue } catch {}\n"
                    "Start-Sleep -Milliseconds 500\n"
                    "robocopy $Src $Dst /E /R:5 /W:1 /NFL /NDL /NJH /NJS | Out-Null\n"
                    "Start-Process (Join-Path $Dst 'CDS_Launcher.exe') -WorkingDirectory $Dst\n")
            args = ["-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-File", script,
                    str(os.getpid()), staging, ROOT_DIR]
            if self._can_write(ROOT_DIR):
                subprocess.Popen(["powershell.exe", *args], creationflags=0x08000000)
            else:
                # Install folder needs admin rights: Windows asks the player for permission.
                params = subprocess.list2cmdline(args)
                if ctypes.windll.shell32.ShellExecuteW(None, "runas", "powershell.exe", params, None, 0) <= 32:
                    raise PermissionError("لم تتم الموافقة على صلاحيات المسؤول")
            p.update(stage="restart")
            threading.Timer(0.8, lambda: [w.destroy() for w in list(webview.windows)]).start()
            return {"ok": True, "msg": f"جارٍ تثبيت الإصدار {self._update['version']}... ستُعاد الأداة تلقائيًا."}
        except Exception as e:
            p.update(stage="error", msg=str(e))
            return {"ok": False, "msg": f"فشل التحديث: {e}"}

    @staticmethod
    def _can_write(folder):
        test = os.path.join(folder, ".write_test")
        try:
            with open(test, "w") as f:
                f.write("x")
            os.remove(test)
            return True
        except OSError:
            return False

    def apply_settings(self, st):
        try:
            cur = self._load_cfg()
            cur.update({
                "game": st.get("game", cur["game"]),
                "res": st.get("res", cur["res"]),
                "fps": str(st.get("fps", cur["fps"])),
                "msaa": str(st.get("msaa", cur["msaa"])),
                "reshade": bool(st.get("reshade", cur["reshade"])),
                "mxao": bool(st.get("mxao", cur["mxao"])),
                "preset": str(st.get("preset", cur["preset"])),
                "auto_backup": bool(st.get("auto_backup", cur["auto_backup"])),
                "skip_intro": bool(st.get("skip_intro", cur["skip_intro"])),
                "subtitles": bool(st.get("subtitles", cur.get("subtitles", True))),
                "sub_mode": str(st.get("sub_mode", cur.get("sub_mode", "both"))),
                "hd_fmv": bool(st.get("hd_fmv", cur.get("hd_fmv", True))),
                "squad": str(st.get("squad", cur.get("squad", "normal"))),
            })

            res_info = RESOLUTIONS.get(cur["res"], RESOLUTIONS["2560x1440"])
            # CDS1 now runs on native Direct3D 8 (dgVoodoo broke world/model rendering).
            # The game only lists 4:3 modes; index 5 = 1600x1200. DesertStormFix borderless renders at desktop resolution anyway.
            set_reg_dword(REG_PATHS["cds1"], "ResolutionIndex", 5)
            # CDS2 now runs on native Direct3D 9 (dgVoodoo corrupted its rendering). Tested Dec 2026: the game
            # renders at 800x600 whatever ResolutionIndex holds (0..160 tried) and even when 1280x1024 is
            # picked in its own startup dialog, so this value has no visible effect; kept for compatibility.
            set_reg_dword(REG_PATHS["cds2"], "ResolutionIndex", 43)
            # Sync DesertStormFix 3.0 (dinput8.dll) settings in HKCU
            for k_name, k_val in [
                ("HudScaling", 1),
                ("HudScalePercent", 100),
                ("Controller", 1),
                ("PadDeadzone", 15),
                ("FpsCap", int(cur["fps"])),
                ("FpsCapToRefresh", 0),
                ("DiscordPresence", 0),
                ("DisplayMode", 2),  # borderless at desktop resolution
                ("Widescreen", 1),
                ("SkipIntro", 1 if cur["skip_intro"] else 0),
                ("SkipCutscenes", 0),
                ("Antialiasing", 2),  # 2x MSAA – 4x costs ~25% FPS at 120 FPS on this laptop
                ("Anisotropy", 16),
                ("MouseAcceleration", 0),
                ("VSync", 1),
                ("PerfOverlay", 0),
            ]:
                set_reg_dword(REG_PATHS["cds1_fix"], k_name, k_val)
            set_high_dpi_aware(CDS1_EXE)
            set_high_dpi_aware(CDS2_EXE)
            ensure_cds1_unlimited_saves()

            # Force crisp target resolution in dgVoodoo2 for both CDS1 & CDS2, and enforce appdriven MSAA if MXAO is ON
            effective_msaa = "appdriven" if (cur["reshade"] and cur["mxao"]) else cur["msaa"]
            has_dsfix = os.path.exists(os.path.join(CDS1_DIR, "dinput8.dll"))
            # CDS1: dgVoodoo DLLs are disabled (renamed *.dgvoodoo) – its config is no longer used.
            # Both games: dgVoodoo DLLs are disabled (renamed *.dgvoodoo) – their dgVoodoo.conf is no longer used.

            set_reshade(CDS1_DIR, cur["reshade"], cur["preset"], cur["mxao"])
            set_reshade(CDS2_DIR, cur["reshade"], cur["preset"], cur["mxao"])
            set_skip_intro(cur["skip_intro"])
            set_hd_fmv(cur["hd_fmv"])
            set_cds1_squad(cur["squad"])

            self._save_cfg(cur)
            mxao_txt = " + MXAO" if (cur["reshade"] and cur["mxao"]) else ""
            sub_txt = f" • Subtitles ({cur['sub_mode'].upper()})" if cur["subtitles"] else ""
            return {"ok": True, "msg": f"تم حفظ الإعدادات ({cur['res']} • {cur['fps']} FPS • ReShade {'ON' + mxao_txt if cur['reshade'] else 'OFF'}{sub_txt})"}
        except Exception as e:
            return {"ok": False, "msg": str(e)}

    def _monitor_session(self, proc, which, auto_backup, sub_proc=None):
        start_ts = time.time()
        proc.wait()
        if sub_proc is not None:
            try:
                sub_proc.terminate()
            except Exception:
                pass
        elapsed_sec = max(1, int(time.time() - start_ts))
        try:
            cur = self._load_cfg()
            cur["playtime"][which] = int(cur["playtime"].get(which, 0)) + elapsed_sec
            self._save_cfg(cur)
            if auto_backup:
                self.backup_saves(which, "auto_backup")
        except Exception:
            pass

    def test_subtitles(self, mode="both"):
        if not os.path.exists(SUBTITLES_SCRIPT):
            return {"ok": False, "msg": "ملف الترجمة الفورية غير موجود."}
        subprocess.Popen(py_cmd(SUBTITLES_SCRIPT, "--mode", mode, "--test"), cwd=ROOT_DIR)
        return {"ok": True, "msg": "تم عرض نموذج الترجمة الفورية أسفل الشاشة!"}

    def is_running(self, which):
        exe = CDS1_EXE if which == "cds1" else CDS2_EXE if which == "cds2" else None
        return {"running": bool(exe and running_game_pids(exe))}

    def get_continue_info(self, which):
        """Newest save of a game, for the main page's "Continue" button (part 1 only: the
        helper knows its menus)."""
        if which != "cds1":
            return {"ok": False}
        save_dir = save_dir_for(which)
        try:
            saves = [os.path.join(save_dir, f) for f in os.listdir(save_dir) if f.lower().endswith(".sav")]
        except OSError:
            saves = []
        if not saves:
            return {"ok": False}
        newest = max(saves, key=os.path.getmtime)
        return {"ok": True, "name": os.path.splitext(os.path.basename(newest))[0],
                "age": int(time.time() - os.path.getmtime(newest))}

    def launch_game(self, st):
        which = st.get("game", "cds1")
        if which == "remake3d":
            if not os.path.exists(REMAKE_SCRIPT):
                return {"ok": False, "msg": "ملف نسخة 3D Remake غير موجود."}
            subprocess.Popen(py_cmd(REMAKE_SCRIPT), cwd=os.path.dirname(REMAKE_SCRIPT))
            return {"ok": True, "msg": "تم تشغيل نسخة 2026 3D Remake (المهمة 1)!"}

        exe, cwd = (CDS1_EXE, CDS1_DIR) if which == "cds1" else (CDS2_EXE, CDS2_DIR)
        # Already running (e.g. after a temporary exit to the desktop): bring it back instead of
        # starting a second copy, and don't touch its files while it runs.
        for pid in running_game_pids(exe):
            if bring_game_back(pid):
                return {"ok": True, "msg": "اللعبة تعمل بالفعل — أعدتها إلى الشاشة."}
        res = self.apply_settings(st)
        if not res["ok"]:
            return res
        if not os.path.exists(exe):
            return {"ok": False, "msg": f"الملف التنفيذي غير موجود: {exe}"}
        sub_proc = None
        if bool(st.get("subtitles", True)) and os.path.exists(SUBTITLES_SCRIPT):
            sub_mode = str(st.get("sub_mode", "both"))
            sub_proc = subprocess.Popen(py_cmd(SUBTITLES_SCRIPT, "--mode", sub_mode), cwd=ROOT_DIR)
        proc = subprocess.Popen([exe], cwd=cwd)
        if which == "cds2":
            threading.Thread(target=auto_accept_startup_dialog, args=(proc.pid,), daemon=True).start()
        helper = os.path.join(ASSETS_DIR, "cds_input_helper.pyw")
        if os.path.exists(helper):
            # Smart weapon wheel: browse with the wheel, click to equip, right click to cancel,
            # side button / ` for the previous weapon (neither game has a next-weapon action).
            # "Continue": the helper also opens Load Game from the main menu and loads the newest save.
            extra = ["--continue"] if st.get("continue") and which == "cds1" else []
            subprocess.Popen(py_cmd(helper, proc.pid, *extra), cwd=ASSETS_DIR)
        t = threading.Thread(
            target=self._monitor_session,
            args=(proc, which, bool(st.get("auto_backup", True)), sub_proc),
            daemon=True,
        )
        t.start()
        return {"ok": True, "msg": "تم تشغيل اللعبة مع الترجمة الفورية وتتبع وقت اللعب!"}

    def set_controls(self, mode):
        try:
            for d in (CDS1_DIR, CDS2_DIR):
                bak = os.path.join(d, "default.key.bak")
                dst = os.path.join(d, "default.key")
                if not os.path.exists(bak):
                    continue
                if mode == "classic":
                    shutil.copy2(bak, dst)
                else:
                    with open(bak, "r", encoding="utf-8") as f:
                        raw = f.read()
                    with open(dst, "w", encoding="utf-8", newline="") as f:
                        f.write(modernize_keys_text(raw, CDS2_EXTRA_KEYS if d == CDS2_DIR else CDS1_EXTRA_KEYS))
            label = "تخطيط 2026 العصري" if mode == "modern" else "تخطيط 2002 الأصلي"
            return {"ok": True, "msg": f"تم تفعيل {label} لكلا الجزأين!"}
        except Exception as e:
            return {"ok": False, "msg": str(e)}

    # ---------- LAN co-op (part 1, DirectPlay 8) ----------
    # The game reads HKLM\...\Wow6432Node; as a non-admin process Windows redirects it here
    MP_KEY = r"SOFTWARE\Classes\VirtualStore\MACHINE\SOFTWARE\Wow6432Node\Pivotal Games\Conflict Desert Storm\Multiplayer"
    FW_SCRIPT = os.path.join(ASSETS_DIR, "cds1_lan_firewall.ps1")
    FW_DONE = os.path.join(ASSETS_DIR, "cds1_lan_firewall.done")

    def _local_ips(self):
        ips = []
        try:
            out = subprocess.run(["ipconfig"], capture_output=True, text=True, errors="ignore",
                                 creationflags=0x08000000).stdout
            for m in re.finditer(r"IPv4[^:]*:\s*([\d.]+)", out):
                ip = m.group(1)
                if not ip.startswith(("127.", "169.254.")) and ip not in ips:
                    ips.append(ip)
        except Exception:
            pass
        # Home routers usually hand out 192.168.x.x / 10.x.x.x – show those first
        ips.sort(key=lambda ip: (not ip.startswith(("192.168.0.", "192.168.1.", "10.")), ip.endswith(".137.1")))
        return ips

    def _mp_get(self, name, default=""):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.MP_KEY) as k:
                return str(winreg.QueryValueEx(k, name)[0])
        except OSError:
            return default

    def get_lan_info(self):
        return {
            "ips": self._local_ips(),
            "name": self._mp_get("PlayerName", os.environ.get("USERNAME", "Player")),
            "host_ip": self._mp_get("HostIPAddr", ""),
            "firewall": os.path.exists(self.FW_DONE),
        }

    def setup_lan(self, name, host_ip=""):
        try:
            name = (name or "Player").strip()[:15]
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, self.MP_KEY, 0, winreg.KEY_ALL_ACCESS) as k:
                winreg.SetValueEx(k, "PlayerName", 0, winreg.REG_SZ, name)
                winreg.SetValueEx(k, "SessionName", 0, winreg.REG_SZ, f"{name} Co-op")
                if host_ip:
                    if not re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", host_ip.strip()):
                        return {"ok": False, "msg": "عنوان IP غير صحيح. مثال: 192.168.0.179"}
                    winreg.SetValueEx(k, "HostIPAddr", 0, winreg.REG_SZ, host_ip.strip())
            if not os.path.exists(self.FW_DONE) and os.path.exists(self.FW_SCRIPT):
                # One-time UAC prompt: allow the game on the local network only
                ctypes.windll.shell32.ShellExecuteW(
                    None, "runas", "powershell.exe",
                    f'-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "{self.FW_SCRIPT}"',
                    None, 0)
                return {"ok": True, "msg": "تم الحفظ. وافق على نافذة Windows لفتح الجدار الناري للشبكة المحلية."}
            return {"ok": True, "msg": "تم حفظ إعدادات اللعب الجماعي على الشبكة المحلية!"}
        except Exception as e:
            return {"ok": False, "msg": str(e)}

    # ---------- Story co-op over LAN via Sunshine streaming ----------
    def get_stream_info(self):
        sun = r"C:\Program Files\Sunshine\sunshine.exe"
        vigem = os.path.exists(r"C:\Windows\System32\drivers\ViGEmBus.sys")
        running = False
        try:
            out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq sunshine.exe"], capture_output=True,
                                 text=True, errors="ignore", creationflags=0x08000000).stdout
            running = "sunshine.exe" in out.lower()
        except Exception:
            pass
        return {"installed": os.path.exists(sun), "running": running, "vigem": vigem,
                "ips": self._local_ips()}

    def open_sunshine(self):
        os.startfile("https://localhost:47990")
        return {"ok": True}

    def open_dgvoodoo(self):
        cpl = os.path.join(CDS1_DIR, "dgVoodooCpl.exe")
        if os.path.exists(cpl):
            subprocess.Popen([cpl], cwd=CDS1_DIR)
            return {"ok": True}
        return {"ok": False, "msg": "dgVoodooCpl.exe غير موجود"}

    def open_folder(self, which):
        target = CDS1_DIR if which == "cds1" else CDS2_DIR
        os.startfile(target)
        return {"ok": True}

    def open_music_folder(self):
        os.makedirs(MUSIC_DIR, exist_ok=True)
        os.startfile(MUSIC_DIR)
        return {"ok": True}

    def open_screenshots_folder(self):
        os.makedirs(SCREENSHOTS_DIR, exist_ok=True)
        os.startfile(SCREENSHOTS_DIR)
        return {"ok": True}

    def get_custom_music(self):
        os.makedirs(MUSIC_DIR, exist_ok=True)
        tracks = []
        for f in sorted(os.listdir(MUSIC_DIR)):
            if f.lower().endswith((".mp3", ".wav", ".ogg")):
                tracks.append({"name": f, "url": f"music/{f}"})
        return {"ok": True, "tracks": tracks}

    def list_screenshots(self):
        os.makedirs(SCREENSHOTS_DIR, exist_ok=True)
        items = []
        for f in sorted(os.listdir(SCREENSHOTS_DIR), reverse=True):
            if f.lower().endswith((".png", ".jpg", ".jpeg", ".bmp")):
                full = os.path.join(SCREENSHOTS_DIR, f)
                dt = datetime.datetime.fromtimestamp(os.path.getmtime(full)).strftime("%Y-%m-%d %H:%M")
                items.append({"file": f, "url": f"screenshots/{f}", "date": dt})
        return {"ok": True, "items": items}

    def delete_screenshot(self, filename):
        target = os.path.join(SCREENSHOTS_DIR, os.path.basename(filename))
        if os.path.exists(target):
            os.remove(target)
            return {"ok": True, "msg": "تم حذف لقطة الشاشة."}
        return {"ok": False, "msg": "الملف غير موجود."}

    def _collect_save_files(self, save_dir):
        # Everything in the game's Documents\SCi folder: profiles, .sav slots, current.key.
        found = []
        for root, _, files in os.walk(save_dir):
            for f in files:
                full = os.path.join(root, f)
                found.append((full, os.path.relpath(full, save_dir)))
        return found

    def list_backups(self, which):
        bdir = os.path.join(BACKUPS_DIR, which)
        os.makedirs(bdir, exist_ok=True)
        live_count = len(self._collect_save_files(save_dir_for(which)))
        items = []
        for f in sorted(os.listdir(bdir), reverse=True):
            if not f.endswith(".zip"):
                continue
            full = os.path.join(bdir, f)
            st = os.stat(full)
            dt = datetime.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M")
            items.append({
                "file": f,
                "label": f[:-4],
                "date": dt,
                "size_kb": round(st.st_size / 1024, 1),
            })
        return {"ok": True, "live_count": live_count, "backups": items}

    def backup_saves(self, which, label=""):
        files = self._collect_save_files(save_dir_for(which))
        if not files:
            return {"ok": False, "msg": "لا توجد ملفات حفظ حالية بعد — ابدأ اللعب واحفظ تقدمك داخل اللعبة أولًا."}
        bdir = os.path.join(BACKUPS_DIR, which)
        os.makedirs(bdir, exist_ok=True)
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_label = re.sub(r"[^\w\-\u0600-\u06FF ]+", "", (label or "").strip()).replace(" ", "_")
        fname = f"{ts}_{safe_label}.zip" if safe_label else f"save_{ts}.zip"
        zpath = os.path.join(bdir, fname)
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as zf:
            for full, rel in files:
                zf.write(full, rel)
        return {"ok": True, "msg": f"تم حفظ نسخة احتياطية ({len(files)} ملف) بنجاح!"}

    def restore_backup(self, which, filename):
        save_dir = save_dir_for(which)
        zpath = os.path.join(BACKUPS_DIR, which, os.path.basename(filename))
        if not os.path.exists(zpath):
            return {"ok": False, "msg": "ملف النسخة الاحتياطية غير موجود."}
        with zipfile.ZipFile(zpath, "r") as zf:
            os.makedirs(save_dir, exist_ok=True)
            zf.extractall(save_dir)
        return {"ok": True, "msg": f"تمت استعادة النسخة الاحتياطية ({filename}) بنجاح!"}

    def delete_backup(self, which, filename):
        zpath = os.path.join(BACKUPS_DIR, which, os.path.basename(filename))
        if os.path.exists(zpath):
            os.remove(zpath)
            return {"ok": True, "msg": "تم حذف النسخة الاحتياطية."}
        return {"ok": False, "msg": "الملف غير موجود."}


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--run":
        # Installed exe: run a bundled helper script (see py_cmd).
        import runpy
        sys.argv = sys.argv[2:]
        runpy.run_path(sys.argv[0], run_name="__main__")
        sys.exit(0)
    api = LauncherAPI()
    html_file = os.path.join(ASSETS_DIR, "index.html")
    window = webview.create_window(
        "Conflict: Desert Storm 1 & 2 — 2026 Remaster Hub",
        url=html_file,
        js_api=api,
        width=1160,
        height=720,
        min_size=(1000, 640),
        background_color="#0a0c10",
    )
    webview.start(debug=False)
