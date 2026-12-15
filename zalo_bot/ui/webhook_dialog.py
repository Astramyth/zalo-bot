import json
import re
import shutil

from PySide6.QtCore import QProcess, QTimer, Qt, Signal
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QWidget, QHBoxLayout, QLineEdit, QMessageBox,
    QPlainTextEdit, QPushButton, QTableWidget, QTableWidgetItem, QHeaderView,
)

from zalo_bot.sheet_webhook import PATH, PORT, Webhook, secret_key, source_tabs
from zalo_bot.paths import APP_DIR, DATA_DIR, SCRIPT_PATH
from zalo_bot.ui.dashboard import vn
from zalo_bot.ui.design import action, caption, panel


class WebhookDialog(QWidget):
    message = Signal(str)
    changed = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.owner = parent
        self.bot = None
        self.process = None
        self.app_dir = APP_DIR
        self.source_path = DATA_DIR / "webhook-tabs.txt"
        page = QHBoxLayout(self)
        page.setContentsMargins(0, 0, 0, 0)
        page.setSpacing(16)
        settings, layout = panel(18, 11)
        page.addWidget(settings, 6)
        layout.addWidget(caption("Google Sheets", "section"))
        self.instruction = caption("Mỗi dòng một đường dẫn tab có gid.")
        layout.addWidget(self.instruction)
        self.contacts = QTableWidget(0, 3)
        self.contacts.setAccessibleName("Lần nhận yêu cầu gần nhất theo tab")
        self.contacts.verticalHeader().hide()
        self.contacts.setShowGrid(False)
        self.contacts.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.contacts.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.contacts.setHorizontalHeaderLabels(["Tệp", "ID tab", "Lần nhận cuối"])
        self.contacts.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.contacts.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.contacts.hide()
        layout.addWidget(self.contacts, 1)
        self.contact_rows = []
        self.url = QPlainTextEdit()
        self.url.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.url.setMinimumHeight(104)
        self.url.setAccessibleName("Các tab được phép đăng")
        self.url.setPlaceholderText("https://docs.google.com/spreadsheets/d/…/edit?gid=…")
        for path in (self.source_path, self.app_dir / "webhook-tabs.txt",
                     DATA_DIR / "webhook-source.txt", self.app_dir / "webhook-source.txt"):
            if path.is_file():
                self.url.setPlainText(path.read_text(encoding="utf-8-sig").strip())
                break
        layout.addWidget(self.url, 1)
        buttons = QHBoxLayout()
        buttons.addWidget(action("Sao chép khóa", self.copy_key, symbol="copy"))
        buttons.addWidget(action("Sao chép Apps Script", self.copy_script, symbol="copy"))
        layout.addLayout(buttons)
        layout.addSpacing(6)
        layout.addWidget(caption("Thiết lập gửi", "section"))
        group = QHBoxLayout()
        group.addWidget(caption("Nhóm nhận", "field"))
        self.group = QLineEdit(parent.target())
        self.group.setAccessibleName("Nhóm nhận webhook")
        self.group.textEdited.connect(parent.group.setText)
        parent.group.textChanged.connect(lambda value: self.group.setText(value) if not self.bot else None)
        group.addWidget(self.group, 1)
        layout.addLayout(group)
        self.live = QCheckBox("Gửi thật vào nhóm đã chọn")
        self.quick = QCheckBox("Mở Cloudflare Quick Tunnel với URL công khai tạm thời")
        self.quick.setChecked(True)
        layout.addWidget(self.live)
        layout.addWidget(self.quick)
        self.toggle = action("Bật webhook", self.toggle_server, "primary", "plug")
        layout.addWidget(self.toggle)
        diagnostics, output = panel()
        page.addWidget(diagnostics, 5)
        output.addWidget(caption("Trạng thái webhook", "section"))
        self.status = caption("Đã tắt · Mặc định chỉ kiểm tra dữ liệu.")
        self.status.setWordWrap(True)
        output.addWidget(self.status)
        route = QHBoxLayout()
        self.address = QLineEdit()
        self.address.setReadOnly(True)
        self.address.setPlaceholderText("URL xuất hiện khi Cloudflare cấp địa chỉ")
        route.addWidget(self.address)
        copy = QPushButton("Sao chép URL")
        copy.clicked.connect(lambda: QApplication.clipboard().setText(self.address.text()) if self.address.text() else None)
        route.addWidget(copy)
        output.addLayout(route)
        output.addSpacing(8)
        output.addWidget(caption("Nhật ký kết nối", "section"))
        self.logs = QPlainTextEdit()
        self.logs.setReadOnly(True)
        self.logs.setMaximumBlockCount(300)
        self.logs.setPlaceholderText("Nhật ký và nội dung chạy thử sẽ hiện ở đây. Chuyển trang vẫn giữ webhook chạy.")
        output.addWidget(self.logs, 1)
        self.message.connect(self.logs.appendPlainText)
        self.message.connect(self.log_summary)
        self.changed.connect(parent.webhook_changed)

    def show_contacts(self, running):
        self.contacts.setVisible(bool(running))
        self.url.setVisible(not running)
        if not running:
            self.instruction.setText("Mỗi dòng một đường dẫn tab có gid.")
            return
        self.instruction.setText("Tín hiệu trong phiên này · Trỏ vào dòng để xem URL.")
        rows = [(src, self.bot.contacts.get(src)) for src in self.bot.sources]
        if rows == self.contact_rows:
            return
        self.contact_rows = rows
        self.contacts.setRowCount(len(rows))
        for i, ((file_id, gid), stamp) in enumerate(rows):
            for j, value in enumerate((file_id[:5] + "…" + file_id[-3:], gid,
                                       vn(stamp, "%d/%m %H:%M") if stamp else "Chưa nhận")):
                cell = QTableWidgetItem(value)
                cell.setToolTip(f"https://docs.google.com/spreadsheets/d/{file_id}/edit#gid={gid}")
                self.contacts.setItem(i, j, cell)

    def log_summary(self, text):
        self.owner.log("Webhook · " + text.splitlines()[0][:100])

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
            tabs = source_tabs(self.url.toPlainText())
            sheet, gid = tabs[0]
            script = SCRIPT_PATH.read_text(encoding="utf-8")
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Apps Script", str(error))
            return
        script = script.replace("YOUR_SPREADSHEET_ID", sheet).replace("YOUR_GID", gid)
        script = script.replace("const OTHER_TABS = [];", f"const OTHER_TABS = {json.dumps(tabs[1:])};")
        QApplication.clipboard().setText(script)
        self.logs.appendPlainText(f"Đã sao chép Code.gs cho {len(tabs)} tab. Dán vào dự án Apps Script riêng tư.")

    def toggle_server(self):
        if self.bot:
            self.stop()
            return
        live = self.live.isChecked()
        group = self.owner.target()
        if live and QMessageBox.question(
            self, "Bật gửi thật?", f"Mỗi yêu cầu hợp lệ sẽ tự gửi chữ và ảnh vào “{group}”. Tiếp tục?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No
        ) != QMessageBox.StandardButton.Yes:
            return
        self.start_server()

    def start_server(self):
        parent = self.owner
        live, group = self.live.isChecked(), parent.target()
        urls = self.url.toPlainText().strip()
        try:
            bot = Webhook(DATA_DIR, urls, group, live, parent.executor, self.message.emit,
                          parent.all_photos.isChecked())
            bot.start()
            try:
                self.source_path.write_text(urls, encoding="utf-8")
            except OSError:
                bot.stop()
                raise
        except Exception as error:
            self.owner.log(f"Không bật được webhook · {error}", "ERROR")
            QMessageBox.warning(self, "Không bật được webhook", str(error))
            return
        self.bot = bot
        for control in (self.url, self.live, self.quick, self.group):
            control.setEnabled(False)
        self.toggle.setText("Dừng webhook")
        self.changed.emit("Webhook · Gửi thật" if live else "Webhook · Thử")
        mode = f"Gửi thật → {group}" if live else "Chạy thử · không gửi Zalo"
        self.status.setText(f"{mode} · {len(bot.sources)} tab · 127.0.0.1:{PORT}")
        self.logs.appendPlainText("Đã bật webhook · " + mode)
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
            self.message.emit(self.tunnel_problem or "Tunnel dừng. Kiểm tra cloudflared và mạng rồi bật lại webhook.")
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
        for control in (self.url, self.live, self.quick, self.group):
            control.setEnabled(True)
        self.group.setText(self.owner.target())
        self.toggle.setText("Bật webhook")
        self.status.setText("Đã tắt")
        self.logs.appendPlainText("Đã dừng webhook.")
        self.changed.emit("Webhook")
        return True
