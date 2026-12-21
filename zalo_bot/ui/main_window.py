import sqlite3
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QMessageBox, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget,
)

from zalo_bot.integrations.zalo_web import ZaloLoginRequired, run_zalo
from zalo_bot.paths import DATA_DIR, STYLE_PATH
from zalo_bot.activity import Entry, snapshot
from zalo_bot.ui.schedule_page import SchedulePage
from zalo_bot.ui.activity_page import ActivityPage
from zalo_bot.ui.dashboard import Dashboard, vn
from zalo_bot.ui.design import BLUE, MUTED, action, chip, glyph, icon
from zalo_bot.ui.webhook_dialog import WebhookDialog


VIETNAM_TIME = timezone(timedelta(hours=7))


def label(text="", role="", wrap=False):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setProperty("role", role)
    widget.setWordWrap(wrap)
    return widget


class NoticeWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("NoticeWindow")
        self.setFont(QFont("Segoe UI", 10))
        self.setStyleSheet(STYLE_PATH.read_text(encoding="utf-8-sig"))

        self.executor = ThreadPoolExecutor(max_workers=1)
        self.future = None
        self.controls = []

        self.database = DATA_DIR / "webhook.sqlite3"
        self.reader = ThreadPoolExecutor(max_workers=1)
        self.reading = None
        self.session = deque(maxlen=300)
        self.account_state = ("Chưa kiểm tra", "gray")
        self.webhook_mode = "Webhook"
        self.setWindowIcon(icon("send", BLUE, 32))
        self.setWindowTitle("Zalo Bot  ·  Giỏ hàng dự án")
        self.setMinimumSize(996, 650)
        screen = self.screen().availableGeometry()
        self.resize(min(1320, screen.width()-50), min(866, screen.height()-66))

        shell = QHBoxLayout(self)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)
        self.pages = QStackedWidget()
        self.titles = ["Tổng quan", "Lịch đăng bài", "Nhật ký", "Kết nối"]
        shell.addWidget(self.build_sidebar())
        content = QVBoxLayout()
        content.setContentsMargins(22, 18, 22, 18)
        content.setSpacing(16)
        shell.addLayout(content, 1)
        header = QHBoxLayout()
        heading = QVBoxLayout()
        heading.setSpacing(2)
        self.title = label("", "title")
        self.subtitle = label("", "muted")
        heading.addWidget(self.title)
        heading.addWidget(self.subtitle)
        header.addLayout(heading, 1)
        self.reload_button = action("Làm mới", self.refresh_data, symbol="refresh")
        header.addWidget(self.reload_button)
        content.addLayout(header)
        content.addWidget(self.pages, 1)

        self.dashboard = Dashboard(self)
        self.pages.addWidget(self.dashboard)
        self.schedules = SchedulePage(self.database)
        self.pages.addWidget(self.schedules)
        self.activity = ActivityPage()
        self.pages.addWidget(self.activity)
        self.webhook = WebhookDialog(self)
        self.pages.addWidget(self.webhook)
        self.refresh_timer = QTimer(self, interval=3000)
        self.refresh_timer.timeout.connect(self.refresh_data)
        self.refresh_timer.start()
        self.navigate(0)
        QTimer.singleShot(0, self, self.refresh_account)

    def build_sidebar(self):
        rail = QFrame()
        rail.setObjectName("Rail")
        rail.setFixedWidth(194)
        layout = QVBoxLayout(rail)
        layout.setContentsMargins(13, 22, 13, 16)
        layout.setSpacing(6)
        brand = QHBoxLayout()
        brand.setContentsMargins(8, 0, 0, 10)
        brand.addWidget(glyph("send", "blue", 24, 36))
        brand.addWidget(label("Zalo Bot", "brand"), 1)
        layout.addLayout(brand)
        self.nav = []
        layout.addSpacing(14)
        for i, symbol in enumerate(("home", "calendar", "history", "plug")):
            item = action("  " + self.titles[i], lambda _, n=i: self.navigate(n), "nav")
            item.setIconSize(QSize(19, 19))
            item.setCheckable(True)
            item.setProperty("symbol", symbol)
            item.setToolTip(self.titles[i] + f"  ·  Ctrl+{i+1}")
            QShortcut(QKeySequence(f"Ctrl+{i+1}"), self).activated.connect(lambda n=i: self.navigate(n))
            self.nav.append(item)
            layout.addWidget(item)
        layout.addStretch()
        self.mode = label("")
        layout.addWidget(self.mode, alignment=Qt.AlignmentFlag.AlignLeft)
        self.destination = label("", "field")
        self.destination.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        layout.addWidget(self.destination)
        layout.addSpacing(10)
        rule = QFrame()
        rule.setObjectName("Rule")
        rule.setFixedHeight(1)
        layout.addWidget(rule)
        layout.addSpacing(8)
        user = QHBoxLayout()
        user.addWidget(glyph("user", "blue", 18, 34))
        self.account_name = label("Tài khoản Zalo", "field")
        self.account_name.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        user.addWidget(self.account_name, 1)
        layout.addLayout(user)
        self.account_status = label("Chưa kiểm tra phiên", "small", wrap=True)
        layout.addWidget(self.account_status)
        layout.addSpacing(5)
        refresh = action("Kiểm tra phiên", lambda: self.refresh_account(), symbol="refresh")
        login = action("Đăng nhập QR", self.login)
        layout.addWidget(refresh)
        layout.addWidget(login)
        self.controls.extend((refresh, login))
        return rail

    def navigate(self, index):
        self.pages.setCurrentIndex(index)
        self.title.setText(self.titles[index])
        self.nav[index].setFocus()
        self.subtitle.setText((vn(time.time(), "%d/%m/%Y  ·  Giờ Việt Nam"),
                               "Quản lý lịch hẹn từ Google Sheets theo giờ Việt Nam.",
                               "Tra cứu kết quả đăng bài và hoạt động trên máy.",
                               "Thêm giỏ hàng từ Google Sheets, chọn sheet được phép đăng và nhóm Zalo nhận bài.")[index])
        self.reload_button.setVisible(self.pages.currentWidget() != self.webhook)
        for i, btn in enumerate(self.nav):
            btn.setChecked(i == index)
            btn.setIcon(icon(btn.property("symbol"), BLUE if i == index else MUTED))
        self.refresh_data()

    def open_webhook(self):
        self.navigate(3)

    def view_metric(self, index):
        if index == 3:
            self.schedules.filter.setCurrentIndex(1)
            self.navigate(1)
            return
        self.open_activity()
        self.activity.filter.setCurrentIndex(index + 1)
        self.activity.today.setChecked(True)

    def open_activity(self, entry=None):
        self.activity.today.setChecked(False)
        self.activity.search.clear()
        self.activity.channel.setCurrentIndex(0)
        self.activity.filter.setCurrentIndex(0)
        self.navigate(2)
        table = self.activity.table
        if entry in table.model.rows:
            table.view.selectRow(table.model.rows.index(entry))

    def webhook_changed(self, mode):
        self.webhook_mode = mode
        self.log(mode if mode != "Webhook" else "Đã dừng webhook", "ERROR" if "Mất" in mode else "INFO")
        self.refresh_data()

    def update_connections(self):
        bot = self.webhook.bot
        running = bot and bot.accepting and bot.thread.is_alive()
        lost = "Mất" in self.webhook_mode
        self.dashboard.connection(0, self.account_name.text(), *self.account_state)
        self.webhook.show_contacts(running, lost)
        if running:
            live = bot.live
            mode, tone = ("Gửi thật", "mint") if live else ("Chạy thử", "blue")
            chip(self.mode, "Mất tunnel" if lost else mode, "red" if lost else tone)
            self.destination.setText(bot.destination if live else "Không gửi Zalo")
            self.dashboard.connection(1, f"Cổng {bot.port}  ·  {len(bot.sources)} sheet",
                                      "Mất tunnel" if lost else mode, "red" if lost else tone)
            stamp = bot.last_contact
            if stamp:
                self.dashboard.connection(2, "Lần nhận cuối", vn(stamp, "%d/%m  %H:%M"), "blue")
            else:
                self.dashboard.connection(2, "Chưa nhận yêu cầu", "Đang chờ", "amber")
        else:
            state, tone = ("Mất kết nối", "red") if bot else ("Đã tắt", "gray")
            chip(self.mode, "Webhook  ·  " + state, tone)
            self.destination.setText("Chưa nhận bài")
            self.dashboard.connection(1, "Máy chủ cục bộ", state, tone)
            self.dashboard.connection(2, "Qua Apps Script", "Chưa kết nối", "gray")
        self.destination.setToolTip(self.destination.text())
        self.account_name.setToolTip(self.account_name.text())
        self.dashboard.connections[0][1].setToolTip(self.account_status.text())

    def refresh_data(self):
        self.update_connections()
        if self.pages.currentWidget() not in (self.dashboard, self.activity):
            if self.pages.currentWidget() == self.schedules and self.sender() == self.reload_button:
                self.schedules.refresh()
            return
        if self.reading is not None or not self.refresh_timer.isActive():
            return
        spec = self.dashboard.period_spec()
        self.reading = self.reader.submit(snapshot, self.database, int(time.time()), *spec)
        self.reload_button.setEnabled(False)

        def poll():
            if not self.reading.done():
                QTimer.singleShot(50, self, poll)
                return
            done, self.reading = self.reading, None
            self.reload_button.setEnabled(True)
            if spec != self.dashboard.period_spec():
                self.refresh_data()
                return
            try:
                result = done.result()
            except (OSError, sqlite3.Error):
                self.subtitle.setText("Chưa đọc được lịch sử. Đang thử lại…")
                return
            self.dashboard.display(result)
            self.activity.set_entries(sorted([*self.session, *result.recent], key=lambda e: -e.created))
            if self.pages.currentIndex() == 0:
                self.subtitle.setText(vn(time.time(), "%d/%m/%Y  ·  Cập nhật lúc %H:%M:%S  ·  Giờ Việt Nam"))
            elif self.pages.currentWidget() == self.activity:
                self.subtitle.setText("Tra cứu kết quả đăng bài và hoạt động trên máy.")
        QTimer.singleShot(30, self, poll)

    def log(self, detail, state="INFO"):
        self.session.appendleft(Entry(int(time.time()), state, "", "", "Ứng dụng", detail))

    def update_controls(self):
        for control in self.controls:
            control.setEnabled(self.future is None)
        self.webhook.sources.update_controls()

    def start(self, status, work, finished, on_failure=None):
        if self.future is not None:
            return
        self.log(status)
        self.future = self.executor.submit(work)
        self.update_controls()

        def poll():
            if not self.future.done():
                QTimer.singleShot(75, self, poll)
                return
            future, self.future = self.future, None
            self.update_controls()
            try:
                result = future.result()
            except Exception as error:
                if isinstance(error, ZaloLoginRequired):
                    self.account_name.setText("—")
                    self.account_status.setText("Cần đăng nhập bằng QR")
                    self.account_state = ("Cần đăng nhập", "red")
                if on_failure:
                    on_failure(error)
                detail = str(error).strip().splitlines()
                self.log(f"Có lỗi · {detail[0] if detail else type(error).__name__}", "ERROR")
                self.update_connections()
            else:
                finished(result)

        QTimer.singleShot(75, self, poll)

    def refresh_account(self, login=False):
        if self.future is not None:
            return
        previous_status = self.account_status.text()
        previous_state = self.account_state
        self.account_state = ("Đang kiểm tra", "blue")
        self.update_connections()
        self.account_status.setText("Đang chờ quét mã QR…" if login else "Đang kiểm tra phiên…")

        def finished(name):
            self.account_name.setText(name or "Chưa đọc được tên")
            timestamp = datetime.now(VIETNAM_TIME).strftime("%H:%M")
            self.account_status.setText(f"Đã đăng nhập · Kiểm tra lúc {timestamp}")
            self.account_state = ("Đã xác minh", "mint")
            self.update_connections()
            self.log("Đã xác nhận phiên Zalo đang đăng nhập.", "OK")

        def on_failure(error):
            if isinstance(error, ZaloLoginRequired):
                return
            if login:
                self.account_state = previous_state
                self.account_status.setText(previous_status)
                return
            self.account_name.setText("—")
            if not isinstance(error, ZaloLoginRequired):
                self.account_status.setText("Chưa xác minh được phiên")
                self.account_state = ("Chưa xác minh", "amber")

        status = "Quét mã QR trong Chrome bằng tài khoản Zalo bạn muốn dùng." if login else "Đang kiểm tra phiên Zalo đã lưu…"
        self.start(status, lambda: run_zalo(login=login, account_info=True), finished, on_failure)

    def login(self):
        if self.webhook and self.webhook.bot and self.webhook.bot.live:
            QMessageBox.information(self, "Đăng nhập QR", "Dừng webhook gửi thật trong Kết nối trước khi đổi tài khoản.")
            return
        self.refresh_account(login=True)

    def closeEvent(self, event):
        if self.future is not None:
            self.subtitle.setText("Đang thực hiện thao tác. Chờ kết quả trước khi đóng cửa sổ.")
            event.ignore()
            return
        if self.webhook and not self.webhook.stop():
            self.subtitle.setText("Bot đang xử lý yêu cầu. Chờ kết quả trước khi đóng.")
            event.ignore()
            return
        if self.webhook.sources.has_changes():
            answer = QMessageBox.question(
                self, "Nhóm chưa lưu", "Đóng ứng dụng và bỏ các thay đổi nhóm nhận chưa lưu?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                self.open_webhook()
                event.ignore()
                return
        self.refresh_timer.stop()
        self.reader.shutdown(wait=False)
        self.executor.shutdown(wait=False)
        event.accept()
