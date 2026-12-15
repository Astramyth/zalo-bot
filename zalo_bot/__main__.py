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
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    window = NoticeWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
