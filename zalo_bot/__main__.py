"""Desktop entry point for python -m zalo_bot and PyInstaller."""
import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from zalo_bot.ui.main_window import NoticeWindow


def main():
    if sys.argv[1:] == ["--check-webhook"]:
        from zalo_bot.sheet_webhook import check_local_webhook

        check_local_webhook()
        return 0

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.styleHints().setColorScheme(Qt.ColorScheme.Dark)
    window = NoticeWindow()
    window.show()
    if len(sys.argv) == 3 and sys.argv[1] == "--live-group" and sys.argv[2].strip():
        window.group.setText(sys.argv[2])
        window.webhook.quick.setChecked(False)
        window.webhook.live.setChecked(True)
        window.webhook.start_server()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
