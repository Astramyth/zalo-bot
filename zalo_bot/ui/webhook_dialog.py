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


def file_label(file_id):
    return file_id if len(file_id) <= 12 else file_id[:6] + "…" + file_id[-4:]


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
        self.groups_path = DATA_DIR / "webhook-groups.json"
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
        heading = QHBoxLayout()
        heading.addWidget(caption("Nhóm nhận", "section"), 1)
        self.separate = QCheckBox("Mỗi giỏ một nhóm")
        heading.addWidget(self.separate)
        layout.addLayout(heading)
        group = QHBoxLayout()
        self.common_label = caption("Nhóm chung", "field")
        group.addWidget(self.common_label)
        self.group = QLineEdit(parent.target())
        self.group.setAccessibleName("Nhóm nhận webhook")
        self.group.textEdited.connect(parent.group.setText)
        parent.group.textChanged.connect(lambda value: self.group.setText(value) if not self.bot else None)
        group.addWidget(self.group, 1)
        layout.addLayout(group)
        self.routes = QTableWidget(0, 2)
        self.routes.setAccessibleName("Nhóm Zalo theo giỏ hàng")
        self.routes.setShowGrid(False)
        self.routes.verticalHeader().hide()
        self.routes.horizontalHeader().hide()
        self.routes.verticalHeader().setDefaultSectionSize(46)
        self.routes.horizontalHeader().setStretchLastSection(True)
        self.routes.setColumnWidth(0, 145)
        self.routes.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.routes)
        self.route_error = caption("", "sendHint")
        self.route_error.setWordWrap(True)
        layout.addWidget(self.route_error)
        self.group_inputs = {}
        self.group_names = {}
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
        if self.groups_path.exists():
            try:
                saved = json.loads(self.groups_path.read_text(encoding="utf-8"))
                if (not isinstance(saved["groups"], dict) or type(saved["separate"]) is not bool
                        or not all(isinstance(v, str) for v in saved["groups"].values())):
                    raise ValueError
                self.group_names = saved["groups"]
                self.separate.setChecked(saved["separate"])
            except (OSError, ValueError, KeyError, TypeError):
                self.separate.setChecked(True)
                self.logs.appendPlainText("Không đọc được webhook-groups.json. Nhập lại nhóm cho từng giỏ.")
        self.separate.toggled.connect(self.refresh_groups)
        self.url.textChanged.connect(self.refresh_groups)
        self.refresh_groups()

    def refresh_groups(self):
        separate = self.separate.isChecked()
        self.common_label.setVisible(not separate)
        self.group.setVisible(not separate)
        self.route_error.hide()
        self.routes.hide()
        if not separate:
            return
        try:
            tabs = source_tabs(self.url.toPlainText())
        except ValueError as error:
            self.route_error.setText(str(error))
            self.route_error.show()
            return
        files = {}
        for file_id, gid in tabs:
            files.setdefault(file_id, []).append(gid)
        self.group_inputs.clear()
        self.routes.setRowCount(0)
        self.routes.setRowCount(len(files))
        self.routes.setFixedHeight(46 * min(len(files), 3) + 2)
        for index, (file_id, gids) in enumerate(files.items()):
            title = f"Giỏ {index + 1} · {len(gids)} tab"
            item = QTableWidgetItem(f"{title}\n{file_label(file_id)}")
            item.setToolTip("\n".join(f"https://docs.google.com/spreadsheets/d/{file_id}/edit#gid={gid}"
                                      for gid in gids))
            self.routes.setItem(index, 0, item)
            edit = QLineEdit(self.group_names.get(file_id, ""))
            edit.textChanged.connect(lambda name, key=file_id: self.group_names.update({key: name}))
            edit.setPlaceholderText("Tên nhóm Zalo")
            edit.setAccessibleName(f"Nhóm nhận {title}")
            self.routes.setCellWidget(index, 1, edit)
            self.group_inputs[file_id] = edit
        self.routes.show()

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
            for j, value in enumerate((file_label(file_id), gid,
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
        self.start_server()

    def start_server(self, *, confirm=True):
        parent = self.owner
        live = self.live.isChecked()
        separate = self.separate.isChecked()
        group = self.group_names if separate else parent.target()
        urls = self.url.toPlainText().strip()
        try:
            bot = Webhook(DATA_DIR, urls, group, live, parent.executor, self.message.emit,
                          parent.all_photos.isChecked())
            summary = "\n".join(f"Giỏ {i} ({file_label(key)}) → {value or 'Chưa chọn nhóm'}"
                                for i, (key, value) in enumerate(bot.groups.items(), 1))
            if live and confirm and QMessageBox.question(
                self, "Bật gửi thật?", f"Bot sẽ tự gửi chữ và ảnh theo cấu hình sau.\n\n{summary}\n\nTiếp tục?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No
            ) != QMessageBox.StandardButton.Yes:
                return
            bot.start()
            try:
                self.source_path.write_text(urls, encoding="utf-8")
                settings = {"separate": separate, "groups": {key: self.group_names.get(key, "") for key in bot.groups}}
                temp = self.groups_path.with_suffix(".tmp")
                temp.write_text(json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8")
                temp.replace(self.groups_path)
            except OSError:
                bot.stop()
                raise
        except Exception as error:
            self.owner.log(f"Không bật được webhook · {error}", "ERROR")
            QMessageBox.warning(self, "Không bật được webhook", str(error))
            return
        self.bot = bot
        for control in (self.url, self.live, self.quick, self.group, self.separate, self.routes):
            control.setEnabled(False)
        self.toggle.setText("Dừng webhook")
        self.changed.emit("Webhook · Gửi thật" if live else "Webhook · Thử")
        mode = f"Gửi thật → {bot.destination}" if live else "Chạy thử · không gửi Zalo"
        self.status.setText(f"{mode} · {len(bot.sources)} tab · 127.0.0.1:{PORT}")
        self.logs.appendPlainText("Đã bật webhook · " + mode + "\n" + summary)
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
        for control in (self.url, self.live, self.quick, self.group, self.separate, self.routes):
            control.setEnabled(True)
        self.group.setText(self.owner.target())
        self.toggle.setText("Bật webhook")
        self.status.setText("Đã tắt")
        self.logs.appendPlainText("Đã dừng webhook.")
        self.changed.emit("Webhook")
        return True
