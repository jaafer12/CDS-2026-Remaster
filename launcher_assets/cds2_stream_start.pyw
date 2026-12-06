"""Starts Conflict: Desert Storm II for Sunshine streaming.
Clicks OK on the game's startup settings window, then stays alive until the
game exits so Sunshine knows when the session is over."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

src = open(os.path.join(ROOT, "CDS_2026_Launcher.pyw"), encoding="utf-8").read().split("if __name__")[0]
g = {"__file__": os.path.join(ROOT, "CDS_2026_Launcher.pyw")}
exec(compile(src, "CDS_2026_Launcher", "exec"), g)

proc = subprocess.Popen([g["CDS2_EXE"]], cwd=g["CDS2_DIR"])
g["auto_accept_startup_dialog"](proc.pid, 15.0)
# Mouse wheel -> weapon switching; exits with the game.
subprocess.Popen([sys.executable, os.path.join(ROOT, "launcher_assets", "cds_input_helper.pyw"), str(proc.pid)])
proc.wait()
