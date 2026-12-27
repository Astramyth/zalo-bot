import re
import shutil

from PySide6.QtCore import QProcess, QTimer, Qt, Signal
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QHBoxLayout, QLineEdit, QListWidget, QMessageBox,
    QPlainTextEdit, QVBoxLayout, QWidget,
)

from zalo_bot.sheet_webhook import PATH, PORT, Webhook, secret_key
from zalo_bot.paths import APP_DIR, DATA_DIR, SIDEBAR_PATH
from zalo_bot.schedules import list_schedules
from zalo_bot.ui.design import action, caption, chip, panel
from zalo_bot.ui.source_panel import SourcePanel
from zalo_bot.workbooks import configured_script, write_settings


class WebhookDialog(QWidget):
    message = Signal(str)
    changed = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.owner = parent
        self.bot = None
        self.process = None
        self.app_dir = APP_DIR
        page = QVBoxLayout(self)
        page.setContentsMargins(0, 0, 0, 0)
        page.setSpacing(16)
        top = QHBoxLayout()
        top.setSpacing(16)
        page.addLayout(top)

        diagnostics, output = panel(18, 8)
        output.addWidget(caption("Nhật ký kết nối", "section"))
        self.logs = QPlainTextEdit()
        self.logs.setObjectName("ConnectionLog")
        self.logs.setReadOnly(True)
        self.logs.setAccessibleName("Nhật ký kết nối")
        self.logs.setMaximumBlockCount(300)
        self.logs.setPlaceholderText("Kết quả kiểm tra nhóm và yêu cầu từ Google Sheets sẽ hiện ở đây.")
        output.addWidget(self.logs, 1)
        page.addWidget(diagnostics, 1)
        self.message.connect(self.logs.appendPlainText)
        self.message.connect(self.log_summary)
        self.changed.connect(parent.webhook_changed)
        self.sources = SourcePanel(self, DATA_DIR, APP_DIR)
        top.addWidget(self.sources, 3)

        controls, layout = panel(20, 10)
        top.addWidget(controls, 2)
        heading = QHBoxLayout()
        heading.addWidget(caption("Webhook", "section"), 1)
        self.status = caption("")
        chip(self.status, "Đã tắt", "gray")
        heading.addWidget(self.status, alignment=Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(heading)
        self.routes = QListWidget()
        self.routes.setAccessibleName("Nhóm nhận theo nguồn")
        self.routes.setSelectionMode(QListWidget.SelectionMode.NoSelection)
        self.routes.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.routes.setTextElideMode(Qt.TextElideMode.ElideRight)
        layout.addWidget(self.routes)
        self.sources.routes_changed.connect(self.show_routes)
        self.sources.tabs.currentChanged.connect(self.reveal_route)
        self.live = QCheckBox("Gửi thật vào nhóm Zalo")
        self.live.toggled.connect(self.show_mode)
        layout.addWidget(self.live)
        self.mode = caption("", "small")
        self.mode.setWordWrap(True)
        self.show_mode()
        layout.addWidget(self.mode)
        self.quick = QCheckBox("Dùng Cloudflare Quick Tunnel")
        self.quick.setToolTip("Tạo URL công khai tạm thời. Bỏ chọn khi dùng tên miền cố định.")
        self.quick.setChecked(True)
        layout.addWidget(self.quick)
        self.toggle = action("Bật webhook", self.toggle_server, "primary", "plug")
        layout.addWidget(self.toggle)
        layout.addStretch(1)
        layout.addWidget(caption("Địa chỉ webhook", "field"))
        route = QHBoxLayout()
        self.address = QLineEdit()
        self.address.setReadOnly(True)
        self.address.setAccessibleName("Địa chỉ webhook")
        self.address.setPlaceholderText("Chưa có URL")
        route.addWidget(self.address, 1)
        copy = action("Sao chép URL", lambda: QApplication.clipboard().setText(self.address.text()))
        copy.setAccessibleName("Sao chép URL")
        copy.setEnabled(False)
        self.address.textChanged.connect(lambda text: copy.setEnabled(bool(text)))
        self.address.textChanged.connect(self.address.setToolTip)
        route.addWidget(copy)
        layout.addLayout(route)
        buttons = QHBoxLayout()
        buttons.addWidget(action("Sao chép khóa", self.copy_key, "link"))
        self.script_button = action("Sao chép Apps Script", self.copy_script, "link")
        buttons.addWidget(self.script_button)
        buttons.addWidget(action("Sao chép bảng bên", self.copy_sidebar, "link"))
        layout.addLayout(buttons)
        self.show_routes()

    def show_routes(self):
        self.routes.clear()
        for route in self.sources.routes():
            self.routes.addItem(route.partition("\n")[0])
            self.routes.item(self.routes.count() - 1).setToolTip(route)
        self.routes.setVisible(bool(self.routes.count()))
        self.routes.setFixedHeight(25 * min(4, max(2, self.routes.count())) + 2)
        self.reveal_route(self.sources.tabs.currentIndex())
        self.toggle.setEnabled(bool(self.sources.files))
        self.script_button.setEnabled(bool(self.sources.files))
        self.live.setEnabled(bool(self.sources.files) and not self.bot)

    def reveal_route(self, index):
        if index >= 0:
            self.routes.scrollToItem(self.routes.item(index))

    def show_mode(self):
        self.mode.setText("Gửi cả bài đăng ngay và bài hẹn giờ." if self.live.isChecked()
                          else "Chạy thử chỉ kiểm tra dữ liệu, không gửi tin.")

    def show_contacts(self, running, lost):
        self.sources.refresh_contacts()
        if lost:
            chip(self.status, "Mất tunnel", "red")
        elif running:
            chip(self.status, "Gửi thật" if self.bot.live else "Chạy thử", "mint" if self.bot.live else "blue")
        elif self.bot:
            chip(self.status, "Mất kết nối", "red")
        else:
            chip(self.status, "Đã tắt", "gray")

    def set_running(self, running):
        self.live.setEnabled(not running)
        self.quick.setEnabled(not running)
        self.sources.update_controls()
        self.sources.show_hint()
        self.toggle.setText("Dừng webhook" if running else "Bật webhook")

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
            script = configured_script(self.sources.urls)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Apps Script", str(error))
            return
        QApplication.clipboard().setText(script)
        count = sum(map(len, self.sources.files.values()))
        self.logs.appendPlainText(f"Đã sao chép Code.gs cho {count} tab. Dán vào dự án Apps Script riêng tư.")

    def copy_sidebar(self):
        try:
            QApplication.clipboard().setText(SIDEBAR_PATH.read_text("utf-8"))
        except OSError as error:
            QMessageBox.warning(self, "ZaloSidebar.gs", str(error))
            return
        self.logs.appendPlainText("Dán ZaloSidebar.gs vào Tiện ích mở rộng → Apps Script của giỏ. Điền URL /exec của dự án riêng.")

    def toggle_server(self):
        if self.bot:
            self.stop()
            return
        self.start_server()

    def confirm_live(self, bot, summary):
        destinations = {("/".join(pair), bot.groups[pair[0]]) for pair in bot.sources}
        skipped = sum(1 for plan in list_schedules(bot.database)
                      if plan["live"] and plan["status"] in ("PLANNED", "DUE")
                      and (plan["source"], plan["target"]) not in destinations)
        warning = (f"\n\nCó {skipped} lịch chờ dùng nguồn hoặc nhóm khác. Các lịch này sẽ không gửi "
                   "với cấu hình mới. Kiểm tra mục Lịch đăng bài trước khi tiếp tục." if skipped else "")
        answer = QMessageBox.question(
            self, "Bật gửi thật?", f"Bot sẽ tự gửi chữ và ảnh theo cấu hình sau.\n\n{summary}{warning}\n\nTiếp tục?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No
        )
        return answer == QMessageBox.StandardButton.Yes

    def start_server(self, *, confirm=True):
        parent = self.owner
        live = self.live.isChecked()
        urls = self.sources.urls
        try:
            if live:
                for index, (key, group) in enumerate(self.sources.groups.items()):
                    if not group:
                        self.sources.tabs.setCurrentIndex(index)
                        self.sources.group.setFocus()
                        raise ValueError(f"Chọn nhóm nhận cho {self.sources.source_info(key)[0]} trước khi bật gửi thật.")
            bot = Webhook(DATA_DIR, urls, self.sources.groups, live, parent.executor, self.message.emit)
            summary = "\n".join(self.sources.routes())
            if live and confirm and not self.confirm_live(bot, summary):
                return
            bot.start()
            try:
                write_settings(self.sources.source_path, urls)
                if confirm:
                    self.sources.persist_groups()
            except OSError:
                bot.stop()
                raise
        except Exception as error:
            self.owner.log(f"Không bật được webhook · {error}", "ERROR")
            QMessageBox.warning(self, "Không bật được webhook", str(error))
            return
        self.bot = bot
        self.set_running(True)
        self.changed.emit("Webhook · Gửi thật" if live else "Webhook · Thử")
        mode = "Gửi thật" if live else "Chạy thử · không gửi Zalo"
        self.logs.appendPlainText(f"Đã bật webhook · {mode} · {len(bot.sources)} sheet\n{summary}")
        self.address.setText(f"http://127.0.0.1:{bot.port}{PATH}")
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
        self.set_running(False)
        self.logs.appendPlainText("Đã dừng webhook.")
        self.changed.emit("Webhook")
        return True
