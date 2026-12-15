import re
import shutil
import sys
from pathlib import Path

from PySide6.QtCore import QProcess, QTimer, Qt, Signal
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
    QPlainTextEdit, QPushButton, QVBoxLayout,
)

from sheet_webhook import PATH, PORT, Webhook, secret_key, source_ids
from zalo_web import DATA_DIR


class WebhookDialog(QDialog):
    message = Signal(str)
    changed = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Đăng từ Google Sheets")
        self.setMinimumWidth(625)
        self.bot = None
        self.process = None
        self.app_dir = Path(sys.executable if getattr(sys, "frozen", False) else __file__).parent
        self.source_path = DATA_DIR / "webhook-source.txt"
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.addWidget(QLabel("Tab được phép đăng · Dán đường dẫn Google Sheets có gid"))
        self.url = QLineEdit()
        self.url.setPlaceholderText("https://docs.google.com/spreadsheets/d/…/edit?gid=…")
        for path in (self.source_path, self.app_dir / "webhook-source.txt"):
            if path.is_file():
                self.url.setText(path.read_text(encoding="utf-8-sig").strip())
                break
        layout.addWidget(self.url)
        self.live = QCheckBox("Gửi thật vào nhóm đang chọn khi bật webhook")
        self.quick = QCheckBox("Mở Cloudflare Quick Tunnel · URL công khai tạm thời")
        self.quick.setChecked(True)
        layout.addWidget(self.live)
        layout.addWidget(self.quick)
        buttons = QHBoxLayout()
        self.toggle = QPushButton("Bật webhook")
        self.toggle.setProperty("variant", "primary")
        self.toggle.clicked.connect(self.toggle_server)
        buttons.addWidget(self.toggle)
        for title, slot in (("Sao chép khóa", self.copy_key), ("Sao chép Apps Script", self.copy_script)):
            button = QPushButton(title)
            button.clicked.connect(slot)
            buttons.addWidget(button)
        layout.addLayout(buttons)
        self.status = QLabel("Đã tắt · Mặc định chỉ kiểm tra dữ liệu, không gửi tin.")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        route = QHBoxLayout()
        self.address = QLineEdit()
        self.address.setReadOnly(True)
        self.address.setPlaceholderText("URL xuất hiện khi Cloudflare cấp địa chỉ")
        route.addWidget(self.address)
        copy = QPushButton("Sao chép URL")
        copy.clicked.connect(lambda: QApplication.clipboard().setText(self.address.text()) if self.address.text() else None)
        route.addWidget(copy)
        layout.addLayout(route)
        self.logs = QPlainTextEdit()
        self.logs.setReadOnly(True)
        self.logs.setMaximumBlockCount(300)
        self.logs.setPlaceholderText("Nhật ký và nội dung chạy thử sẽ hiện ở đây. Đóng hộp thoại vẫn giữ webhook chạy.")
        layout.addWidget(self.logs)
        self.message.connect(self.logs.appendPlainText)
        self.message.connect(self.log_summary)
        self.changed.connect(parent.webhook_button.setText)

    def log_summary(self, text):
        self.parent().log("Webhook · " + text.splitlines()[0][:100])

    def copy_key(self):
        try:
            key = secret_key(DATA_DIR)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Khóa webhook", str(error))
            return
        clipboard = QApplication.clipboard()
        clipboard.setText(key)
        QTimer.singleShot(60000, self, lambda: clipboard.clear() if clipboard.text() == key else None)
        self.logs.appendPlainText("Dán khóa vào Script Properties → WEBHOOK_SECRET trong 60 giây. Giữ kín khóa.")

    def copy_script(self):
        try:
            sheet, gid = source_ids(self.url.text())
            script = Path(__file__).with_name("Code.gs").read_text(encoding="utf-8")
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Apps Script", str(error))
            return
        QApplication.clipboard().setText(script.replace("YOUR_SPREADSHEET_ID", sheet).replace("YOUR_GID", gid))
        self.logs.appendPlainText("Đã sao chép Code.gs cho đúng tab. Dán vào dự án Apps Script riêng tư.")

    def toggle_server(self):
        if self.bot:
            self.stop()
            return
        parent = self.parent()
        live = self.live.isChecked()
        group = parent.target()
        if live and QMessageBox.question(
            self, "Bật gửi thật?", f"Mỗi yêu cầu hợp lệ sẽ tự gửi chữ và ảnh vào “{group}”. Tiếp tục?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No
        ) != QMessageBox.StandardButton.Yes:
            return
        try:
            bot = Webhook(DATA_DIR, self.url.text(), group, live, parent.executor, self.message.emit,
                          parent.all_photos.isChecked())
            self.source_path.write_text(self.url.text().strip(), encoding="utf-8")
            bot.start()
        except Exception as error:
            QMessageBox.warning(self, "Không bật được webhook", str(error))
            return
        self.bot = bot
        for control in (self.url, self.live, self.quick):
            control.setEnabled(False)
        self.toggle.setText("Dừng webhook")
        self.changed.emit("Webhook · Gửi thật" if live else "Webhook · Thử")
        mode = f"Gửi thật → {group}" if live else "Chạy thử · không gửi Zalo"
        self.status.setText(f"{mode} · gid {bot.source[1]} · 127.0.0.1:{PORT}")
        self.address.setText(f"http://127.0.0.1:{PORT}{PATH}")
        if self.quick.isChecked():
            self.start_tunnel()

    def start_tunnel(self):
        bundled = self.app_dir / "cloudflared.exe"
        program = str(bundled) if bundled.is_file() else shutil.which("cloudflared")
        if not program:
            program = str(self.app_dir / ".zalo-bot" / "bin" / "cloudflared-2026.12.0.exe")
        process = QProcess(self)
        self.process = process
        self.tunnel_problem = ""
        process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        process.readyReadStandardOutput.connect(self.read_tunnel)
        process.errorOccurred.connect(self.tunnel_error)
        process.finished.connect(self.tunnel_error)
        self.address.clear()
        self.logs.appendPlainText("Đang mở Quick Tunnel…")
        process.start(program, ["tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{PORT}"])

    def read_tunnel(self):
        if not self.process or self.sender() != self.process:
            return
        while self.process.canReadLine():
            line = bytes(self.process.readLine()).decode(errors="replace")
            if "status 429" in line or "429 Too Many Requests" in line:
                self.tunnel_problem = "Cloudflare giới hạn lượt cấp URL (429). Chờ rồi thử lại hoặc dùng tunnel cố định."
            elif "failed" in line.lower() or " ERR " in line:
                self.tunnel_problem = line.strip()[:200]
            url = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com\b", line)
            if url:
                self.address.setText(url[0] + PATH)
                self.logs.appendPlainText("Đã có địa chỉ. Cập nhật WEBHOOK_URL rồi chạy testWebhook trên Google.")

    def tunnel_error(self, *_):
        if self.process and self.sender() == self.process:
            self.address.clear()
            if self.process.error() == QProcess.ProcessError.FailedToStart:
                self.tunnel_problem = "Không mở được cloudflared.exe. Đặt tệp cạnh ứng dụng hoặc thêm vào PATH."
            self.logs.appendPlainText(self.tunnel_problem or "Tunnel dừng. Kiểm tra cloudflared và mạng rồi bật lại webhook.")
            self.changed.emit("Webhook · Mất tunnel")

    def stop(self):
        if not self.bot:
            return True
        if self.bot.busy():
            self.logs.appendPlainText("Chờ xử lý xong các yêu cầu trước khi dừng.")
            return False
        self.bot.stop()
        self.bot = None
        if self.process:
            process, self.process = self.process, None
            process.terminate()
            if not process.waitForFinished(1000):
                process.kill()
                process.waitForFinished(1000)
            process.deleteLater()
        self.address.clear()
        self.live.setChecked(False)
        for control in (self.url, self.live, self.quick):
            control.setEnabled(True)
        self.toggle.setText("Bật webhook")
        self.status.setText("Đã tắt")
        self.changed.emit("Webhook")
        return True
