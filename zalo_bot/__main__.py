"""Desktop entry point for python -m zalo_bot and PyInstaller."""
import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMessageBox

from zalo_bot.ui.main_window import NoticeWindow
from zalo_bot.paths import DATA_DIR, lock_bot


def main():
    if sys.argv[1:] == ["--check-webhook"]:
        from zalo_bot.sheet_webhook import check_local_webhook

        check_local_webhook()
        return 0

    app = QApplication(sys.argv)
    try:
        app.bot_lock = lock_bot(DATA_DIR)
    except (RuntimeError, OSError) as error:
        QMessageBox.warning(None, "Zalo Bot", str(error))
        return 1
    app.setStyle("Fusion")
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    window = NoticeWindow()
    window.show()
    if len(sys.argv) == 3 and sys.argv[1] == "--live-group" and sys.argv[2].strip():
        sources = window.webhook.sources
        window.webhook.quick.setChecked(False)
        if sources.separate or not sources.files:
            window.open_webhook()
            window.webhook.logs.appendPlainText("Kiểm tra nguồn và nhóm nhận rồi bật webhook.")
        else:
            sources.groups = dict.fromkeys(sources.files, " ".join(sys.argv[2].split()))
            sources.saved = sources.groups.copy()
            sources.select_source()
            window.webhook.show_routes()
            window.webhook.live.setChecked(True)
            window.webhook.start_server(confirm=False)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
