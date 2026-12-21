"""Paths shared by the source checkout and the PyInstaller bundle."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = ROOT / "apps-script" / "Code.gs"
SIDEBAR_PATH = SCRIPT_PATH.with_name("ZaloSidebar.gs")
STYLE_PATH = ROOT / "zalo_bot" / "ui" / "main_window.qss"

if getattr(sys, "frozen", False):
    APP_DIR = Path(sys.executable).resolve().parent
    DATA_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "ZaloBot"
else:
    APP_DIR = ROOT
    DATA_DIR = ROOT / ".zalo-bot"
