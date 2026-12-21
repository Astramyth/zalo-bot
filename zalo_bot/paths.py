"""Paths shared by the source checkout and the PyInstaller bundle."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = ROOT / "apps-script" / "Code.gs"
SIDEBAR_PATH = SCRIPT_PATH.with_name("ZaloSidebar.gs")
STYLE_PATH = ROOT / "zalo_bot" / "ui" / "main_window.qss"
EXE_DATA_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "ZaloBot"

if getattr(sys, "frozen", False):
    APP_DIR = Path(sys.executable).resolve().parent
    DATA_DIR = EXE_DATA_DIR
else:
    APP_DIR = ROOT
    DATA_DIR = ROOT / ".zalo-bot"


def lock_bot(directory):
    """Hold this file lock while a desktop or web process controls the sender."""
    from PySide6.QtCore import QLockFile

    directory.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(directory / "bot.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        raise RuntimeError("Không thể khóa dữ liệu bot. Đóng bản web hoặc Windows đang chạy rồi thử lại.")
    return lock
