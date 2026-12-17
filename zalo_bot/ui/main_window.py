import sqlite3
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta, timezone
from html import escape
from tempfile import TemporaryDirectory

from PySide6.QtCore import QSize, QPointF, QSignalBlocker, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QKeySequence, QPainter, QPen, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFileDialog, QFrame, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QMessageBox, QStackedWidget, QProgressBar,
    QSizePolicy, QStyle, QStyleOptionComboBox, QTableWidget, QTableWidgetItem, QTabWidget,
    QTextBrowser, QVBoxLayout, QWidget,
)

from zalo_bot.daily_notice import (
    SHOP_SHEET, TEST_GROUP, TEST_UNIT, assess_notice_units, fetch_source_notice, format_notice,
)
from zalo_bot.integrations.data_sources import scan_source
from zalo_bot.integrations.project_photos import fetch_project_photos, validate_photo
from zalo_bot.integrations.zalo_web import ZaloLoginRequired, run_zalo
from zalo_bot.paths import DATA_DIR, STYLE_PATH
from zalo_bot.activity import Entry, manual_result, snapshot
from zalo_bot.ui.schedule_page import SchedulePage
from zalo_bot.ui.activity_page import ActivityPage
from zalo_bot.ui.dashboard import Dashboard, vn
from zalo_bot.ui.design import MINT, MUTED, action, chip, glyph, icon
from zalo_bot.ui.webhook_dialog import WebhookDialog


FIELDS = ("Mã căn", "Phân khu", "Diện tích", "Loại hình", "Giá trước VAT", "Kiểm tra giỏ", "View")
VIETNAM_TIME = timezone(timedelta(hours=7))
UNCHECKED_GROUP = "Bot sẽ kiểm tra nhóm trước khi gửi."
SOURCE_HISTORY = DATA_DIR / "source-history.sqlite3"


def label(text="", role="", wrap=False):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setProperty("role", role)
    widget.setWordWrap(wrap)
    return widget


def field(layout, title, widget):
    caption = label(title, "field")
    caption.setBuddy(widget)
    widget.setAccessibleName(title)
    layout.addWidget(caption)


class NoticeComboBox(QComboBox):
    opening = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("NoticeCombo")

    def showPopup(self):
        self.opening.emit()
        super().showPopup()

    def paintEvent(self, event):
        super().paintEvent(event)
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        arrow = self.style().subControlRect(QStyle.ComplexControl.CC_ComboBox, option,
                                           QStyle.SubControl.SC_ComboBoxArrow, self)
        x, y = arrow.center().x(), arrow.center().y()
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QPen(QColor("#bdd1eb" if self.isEnabled() else "#778D84"), 1.6))
            painter.drawLine(QPointF(x - 4, y - 2), QPointF(x, y + 2))
            painter.drawLine(QPointF(x, y + 2), QPointF(x + 4, y - 2))


class NoticeWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("NoticeWindow")
        self.setFont(QFont("Segoe UI", 10))
        self.setStyleSheet(STYLE_PATH.read_text(encoding="utf-8-sig"))

        self.executor = ThreadPoolExecutor(max_workers=1)
        self.future = None
        self.report = None
        self.downloads = TemporaryDirectory(prefix="zalo-notice-")
        self.photos = ()
        self.photo_from_drive = False
        self.source_report = None
        self.source_tabs = ()
        self.controls = []

        self.database = DATA_DIR / "webhook.sqlite3"
        self.reader = ThreadPoolExecutor(max_workers=1)
        self.reading = None
        self.session = deque(maxlen=300)
        self.account_state = ("Chưa kiểm tra", "gray")
        self.webhook_mode = "Webhook"
        self.setWindowIcon(icon("send", MINT, 32))
        self.setWindowTitle("Zalo Bot  ·  Giỏ hàng dự án")
        self.setMinimumSize(996, 650)
        screen = self.screen().availableGeometry()
        self.resize(min(1320, screen.width()-50), min(866, screen.height()-66))

        shell = QHBoxLayout(self)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)
        self.pages = QStackedWidget()
        self.titles = ["Tổng quan", "Soạn bài", "Lịch đăng bài", "Nhật ký", "Kết nối"]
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
        self.compose = action("Soạn bài", lambda: self.navigate(1), "primary", "plus")
        header.addWidget(self.reload_button)
        header.addWidget(self.compose)
        content.addLayout(header)
        content.addWidget(self.pages, 1)

        self.dashboard = Dashboard(self)
        self.pages.addWidget(self.dashboard)
        composer = QWidget()
        column = QVBoxLayout(composer)
        column.setSpacing(12)
        column.setContentsMargins(0, 0, 0, 0)
        workspace = QHBoxLayout()
        workspace.setSpacing(16)
        workspace.addWidget(self.build_source(), 5)
        workspace.addWidget(self.build_preview(), 4)
        column.addLayout(workspace, 1)
        column.addWidget(self.build_footer())
        self.pages.addWidget(composer)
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
        self.source_entry.editTextChanged.connect(self.source_changed)
        self.unit.textChanged.connect(self.unit_changed)
        self.group.textChanged.connect(self.target_changed)
        self.description.textChanged.connect(self.render_preview)
        self.view.textChanged.connect(self.render_preview)
        self.refresh_source_history()
        self.source_entry.lineEdit().setCursorPosition(0)
        self.show_report(None)
        QTimer.singleShot(0, self, self.refresh_account)


    def build_sidebar(self):
        rail = QFrame()
        rail.setObjectName("Rail")
        rail.setFixedWidth(202)
        layout = QVBoxLayout(rail)
        layout.setContentsMargins(13, 22, 13, 16)
        layout.setSpacing(6)
        brand = QHBoxLayout()
        brand.setContentsMargins(8, 0, 0, 10)
        brand.addWidget(glyph("send", "mint", 23, 39))
        brand.addWidget(label("Zalo Bot", "brand"), 1)
        layout.addLayout(brand)
        self.nav = []
        for i, symbol in enumerate(("home", "send", "calendar", "history", "plug")):
            if i in (0, 3):
                layout.addSpacing(13)
                layout.addWidget(label("  VẬN HÀNH" if i == 0 else "  HỆ THỐNG", "eyebrow"))
                layout.addSpacing(2)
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
        self.subtitle.setText((vn(time.time(), "%d/%m/%Y  ·  Giờ Việt Nam"), "Đọc thông tin căn và xem trước bài đăng thủ công.",
                               "Quản lý lịch hẹn từ Google Sheets theo giờ Việt Nam.",
                               "Tra cứu kết quả đăng bài và hoạt động trên máy.",
                               "Quản lý nguồn Google Sheets, nhóm nhận và webhook.")[index])
        self.compose.setVisible(index != 1)
        self.reload_button.setVisible(index in (0, 2, 3))
        for i, btn in enumerate(self.nav):
            btn.setChecked(i == index)
            btn.setIcon(icon(btn.property("symbol"), MINT if i == index else MUTED))
        self.refresh_data()

    def open_webhook(self):
        self.navigate(4)

    def view_metric(self, index):
        if index == 3:
            self.schedules.filter.setCurrentIndex(1)
            self.navigate(2)
            return
        self.open_activity()
        self.activity.filter.setCurrentIndex(index + 1)
        self.activity.today.setChecked(True)

    def open_activity(self, entry=None):
        self.activity.today.setChecked(False)
        self.activity.search.clear()
        self.activity.channel.setCurrentIndex(0)
        self.activity.filter.setCurrentIndex(0)
        self.navigate(3)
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
        self.webhook.show_contacts(running)
        if running:
            live = bot.live
            mode, tone = ("Gửi thật", "mint") if live else ("Chạy thử", "blue")
            chip(self.mode, "●  " + ("Mất tunnel" if lost else mode), "red" if lost else tone)
            self.destination.setText(bot.destination if live else "Không gửi Zalo")
            self.dashboard.connection(1, f"Cổng {bot.port}  ·  {len(bot.sources)} tab",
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
        if self.pages.currentIndex() not in (0, 3):
            if self.pages.currentIndex() == 2 and self.sender() == self.reload_button:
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
            elif self.pages.currentIndex() == 3:
                self.subtitle.setText("Tra cứu kết quả đăng bài và hoạt động trên máy.")
        QTimer.singleShot(30, self, poll)
    def build_source(self):
        panel = QFrame()
        panel.setProperty("panel", True)
        column = QVBoxLayout(panel)
        column.setContentsMargins(17, 14, 17, 16)
        column.setSpacing(8)

        heading = QHBoxLayout()
        heading.addWidget(label("Nguồn dữ liệu", "section"), 1)
        self.updated = label("", "muted")
        heading.addWidget(self.updated)
        column.addLayout(heading)

        self.source_entry = NoticeComboBox()
        self.source_entry.setEditable(True)
        self.source_entry.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.source_entry.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.source_entry.setMinimumWidth(0)
        self.source_entry.setCompleter(None)
        self.source_entry.setEditText(SHOP_SHEET)
        self.source_entry.lineEdit().setPlaceholderText("Dán URL hoặc chọn nguồn đã quét")
        self.source_entry.lineEdit().returnPressed.connect(self.inspect_source)
        self.source_entry.activated.connect(lambda: self.source_entry.lineEdit().setCursorPosition(0))
        self.source_entry.setAccessibleName("URL nguồn dữ liệu")
        self.source_entry.opening.connect(self.refresh_source_history)
        scan = action("Quét nguồn", lambda: self.inspect_source())
        source = QHBoxLayout()
        source.addWidget(self.source_entry, 1)
        source.addWidget(scan)
        column.addLayout(source)

        self.source_tab = NoticeComboBox()
        self.source_tab.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.source_tab.setPlaceholderText("Chọn tab")
        self.source_tab.activated.connect(self.select_tab)
        sheets = QHBoxLayout()
        field(sheets, "Tab Sheet", self.source_tab)
        sheets.addWidget(self.source_tab, 1)
        column.addLayout(sheets)
        self.source_status = label("Chưa quét nguồn", "muted", wrap=True)
        column.addWidget(self.source_status)

        self.unit = QLineEdit(TEST_UNIT)
        self.unit.setPlaceholderText("Nhập mã căn")
        self.unit.returnPressed.connect(self.fetch)
        self.read_button = action("Đọc dữ liệu", self.fetch)
        unit_row = QHBoxLayout()
        field(unit_row, "Mã căn", self.unit)
        unit_row.addWidget(self.unit, 1)
        unit_row.addWidget(self.read_button)
        column.addLayout(unit_row)
        column.addSpacing(4)

        self.notebook = QTabWidget()
        self.table = self.build_table("Giá trị")
        self.scan_table = self.build_table("Kết quả")
        self.projects_page = self.build_projects()
        self.notebook.addTab(self.table, "Dữ liệu căn")
        self.notebook.addTab(self.projects_page, "Dự án")
        self.notebook.addTab(self.scan_table, "Kiểm tra nguồn")
        column.addWidget(self.notebook, 1)
        self.controls.extend((self.source_entry, scan, self.unit))
        return panel

    def build_projects(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(8, 8, 8, 8)
        self.projects_status = label("Quét nguồn để xem trạng thái gửi của từng căn.", "muted", wrap=True)
        self.projects_table = self.build_table("Mã căn", "Dự án / phân khu")
        self.projects_table.setColumnCount(3)
        self.projects_table.setHorizontalHeaderItem(2, QTableWidgetItem("Trạng thái / lý do"))
        self.projects_table.setAccessibleName("Trạng thái gửi theo dự án và mã căn")
        self.projects_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.projects_table.setWordWrap(True)
        self.projects_table.verticalHeader().setMinimumSectionSize(31)
        self.projects_table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header = self.projects_table.horizontalHeader()
        header.setMinimumSectionSize(90)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        header.resizeSection(0, 138)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.projects_table.itemSelectionChanged.connect(self.update_controls)
        self.projects_table.cellActivated.connect(self.read_project_unit)
        self.read_project_button = action("Đọc căn đã chọn", self.read_project_unit)
        layout.addWidget(self.projects_status)
        layout.addWidget(self.projects_table, 1)
        layout.addWidget(self.read_project_button, alignment=Qt.AlignmentFlag.AlignRight)
        return page

    def build_preview(self):
        panel = QFrame()
        panel.setProperty("panel", True)
        column = QVBoxLayout(panel)
        column.setContentsMargins(17, 14, 17, 16)
        column.setSpacing(8)
        column.addWidget(label("Xem trước tin nhắn", "section"))

        self.group = QLineEdit(TEST_GROUP)
        self.group.setPlaceholderText("Tên nhóm trên Zalo")
        group_row = QHBoxLayout()
        field(group_row, "Nhóm nhận", self.group)
        group_row.addWidget(self.group, 1)
        check = action("Kiểm tra nhóm", self.check_group)
        group_row.addWidget(check)
        column.addLayout(group_row)
        self.group_status = label(UNCHECKED_GROUP, "muted", wrap=True)
        column.addWidget(self.group_status)

        self.description, self.view = QLineEdit(), QLineEdit()
        form = QHBoxLayout()
        for title, widget in (("Mô tả ngắn", self.description), ("View", self.view)):
            entry = QVBoxLayout()
            entry.setSpacing(4)
            field(entry, title, widget)
            entry.addWidget(widget)
            form.addLayout(entry, 1)
        column.addLayout(form)

        self.preview = QTextBrowser()
        self.preview.setObjectName("MessagePreview")
        self.preview.setAccessibleName("Nội dung tin nhắn")
        self.preview.setOpenLinks(False)
        self.preview.document().setDocumentMargin(14)
        column.addWidget(self.preview, 1)

        self.all_photos = QCheckBox("Tất cả ảnh từ Drive (ngoài VHGP và VHHVB)")
        self.all_photos.setToolTip("VHGP và VHHVB luôn gửi hình căn trước, sau đó là các phiếu có sẵn.")
        self.all_photos.toggled.connect(self.photo_mode_changed)
        column.addWidget(self.all_photos)
        self.slip_info = label("Drive · Hình căn gửi riêng trước, sau đó là Chuẩn, Sớm, 18T và Vay LSCĐ nếu có.", "muted", wrap=True)
        column.addWidget(self.slip_info)
        attachments = QHBoxLayout()
        self.photo_preview_button = action("Xem trước ảnh", self.preview_photos)
        photo = action("Chọn ảnh khác", self.choose_photo)
        attachments.addWidget(self.photo_preview_button)
        attachments.addWidget(photo)
        attachments.addStretch(1)
        column.addLayout(attachments)
        self.controls.extend((self.group, check, self.description, self.view, self.all_photos, photo))
        return panel

    def build_footer(self):
        footer = QFrame()
        footer.setObjectName("Footer")
        row = QHBoxLayout(footer)
        row.setContentsMargins(24, 7, 24, 7)
        self.status = label("Sẵn sàng", "muted", wrap=True)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setFixedSize(52, 4)
        self.progress.hide()
        self.send_hint = label("", "sendHint", wrap=True)
        self.send_hint.setMaximumWidth(250)
        self.send_button = action("Gửi thông báo", self.send, "primary")
        self.send_button.setMinimumWidth(148)
        row.addWidget(self.status, 1)
        row.addWidget(self.progress)
        row.addWidget(self.send_hint)
        row.addSpacing(6)
        row.addWidget(self.send_button)
        return footer

    def build_table(self, value_heading, field_heading="Thông tin"):
        table = QTableWidget(0, 2)
        table.setHorizontalHeaderLabels((field_heading, value_heading))
        table.setAlternatingRowColors(True)
        table.setShowGrid(False)
        table.setWordWrap(False)
        table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.verticalHeader().hide()
        table.verticalHeader().setDefaultSectionSize(31)
        table.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        table.horizontalHeader().setMinimumSectionSize(128)
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        return table

    def set_table_rows(self, table, rows):
        table.setRowCount(len(rows))
        for row, values in enumerate(rows):
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setToolTip(escape(value))
                table.setItem(row, column, item)

    def show_project_units(self, units):
        rows = [(unit.project or "Chưa rõ dự án", unit.unit, unit.reason or "Đọc được dữ liệu") for unit in units]
        self.set_table_rows(self.projects_table, rows)
        if not units:
            self.projects_status.setText("Chưa tìm thấy dòng có mã căn trong nguồn này.")
            return
        projects = {unit.project.casefold() for unit in units if unit.project}
        blocked = sum(not unit.readable for unit in units)
        self.projects_status.setText(
            f"{len(projects)} dự án · {len(units) - blocked} dòng đọc được · {blocked} dòng lỗi"
        )
        for row, unit in enumerate(units):
            self.projects_table.item(row, 2).setForeground(QColor("#56e2bd" if unit.readable else "#ff8896"))

    def target(self):
        return " ".join(self.group.text().split())

    def target_changed(self, *_):
        self.group_status.setText(UNCHECKED_GROUP if self.target() else "Nhập tên nhóm nhận.")
        self.update_controls()

    def send_block_reason(self):
        if self.future is not None:
            return "Chờ thao tác hiện tại hoàn tất."
        if self.report is None:
            if self.source_report and self.source_report.ready:
                return "Nhập mã căn và bấm Đọc dữ liệu."
            return "Quét nguồn và chọn tab có dữ liệu căn."
        if not self.target():
            return "Nhập tên nhóm Zalo nhận thông báo."
        if not self.photos:
            return "Chưa có ảnh. Bấm Đọc dữ liệu hoặc Chọn ảnh khác."
        return ""

    def update_controls(self):
        busy = self.future is not None
        for control in self.controls:
            control.setEnabled(not busy)
        self.source_tab.setEnabled(bool(self.source_tabs) and not busy)
        self.read_button.setEnabled(bool(self.source_report and self.source_report.ready) and not busy)
        selection = self.projects_table.selectionModel().selectedRows()
        self.read_project_button.setEnabled(
            self.read_button.isEnabled() and bool(selection) and self.source_report.notice_units[selection[0].row()].readable
        )
        self.photo_preview_button.setEnabled(bool(self.photos) and not busy)
        slips = bool(self.report and self.report.loan_photos)
        self.all_photos.setVisible(not slips)
        self.slip_info.setVisible(slips)
        reason = self.send_block_reason()
        self.send_hint.setText(reason)
        self.send_hint.setVisible(bool(reason))
        self.send_button.setEnabled(not reason)

    def show_report(self, report):
        self.report = report
        if report:
            rows = [
                ("Mã căn", report.unit),
                ("Phân khu", report.project),
                (report.area_label, f"{report.area} m²"),
                ("Loại hình", report.kind or "Chưa có trong nguồn"),
                ("Giá trước VAT", f"{report.price} VNĐ"),
                ("Kiểm tra giỏ", report.stock_status),
                ("View", report.view or "Chưa có trong nguồn"),
            ]
            if report.promotion:
                rows.insert(5, ("Ưu đãi", report.promotion))
            if report.net_area:
                rows.insert(3, ("Diện tích thông thủy", f"{report.net_area} m²"))
            if report.building_area:
                rows.insert(3, ("Diện tích xây dựng", f"{report.building_area} m²"))
        else:
            rows = [(field_name, "—") for field_name in FIELDS]
        self.set_table_rows(self.table, rows)
        self.updated.setText(datetime.now(VIETNAM_TIME).strftime("Đã đọc lúc %H:%M:%S") if report else "Chưa đọc dữ liệu")
        self.render_preview()
        self.update_controls()

    def render_preview(self, *_):
        # Use a light page for dark Sheet colors, including the navy default in the inventory.
        light = bool(self.report and any(
            run.color and QColor(run.color).lightness() < 100
            for runs in self.report.formatted.values() for run in runs
        ))
        self.preview.setStyleSheet("QTextBrowser#MessagePreview { background: white; color: #172f46; }" if light else "")
        if not self.report:
            self.preview.setHtml('<p style="color:#afbed1">Chọn <b>Đọc dữ liệu</b> để xem nội dung sẽ gửi.</p>')
            return
        template = format_notice(self.report, self.description.text(), self.view.text())
        message = template.html
        if not light:
            message = message.replace("color:#15a85f", "color:#56e2bd").replace("color:#db342e", "color:#ff8896")
        message = message.replace("<p><br></p>", "<p>&nbsp;</p>")
        self.preview.setHtml(f"<style>p {{ margin: 0 0 3px; }}</style>{message}")

    def log(self, detail, state='INFO'):
        self.status.setText(detail)
        self.status.setToolTip(detail)
        self.session.appendleft(Entry(int(time.time()), state, "", "", "Ứng dụng", detail))

    def sent_result(self, unit, group, state, detail):
        try:
            manual_result(self.database, unit, group, state, detail)
        except (OSError, sqlite3.Error):
            self.log("Không lưu được kết quả gửi vào nhật ký.", "ERROR")

    def start(self, status, work, finished, on_failure=None):
        if self.future is not None:
            return
        self.log(status)
        self.future = self.executor.submit(work)
        self.update_controls()
        self.progress.show()

        def poll():
            if not self.future.done():
                QTimer.singleShot(75, self, poll)
                return
            future, self.future = self.future, None
            self.progress.hide()
            self.update_controls()
            try:
                result = future.result()
            except Exception as error:
                if isinstance(error, ZaloLoginRequired):
                    self.account_name.setText("—")
                    self.account_status.setText("Cần đăng nhập bằng QR")
                    self.account_state = ("Cần đăng nhập", "red")
                    self.target_changed()
                if on_failure:
                    on_failure(error)
                detail = str(error).strip().splitlines()
                self.log(f"Có lỗi · {detail[0] if detail else type(error).__name__}", "ERROR")
                self.update_connections()
            else:
                finished(result)

        QTimer.singleShot(75, self, poll)

    def choose_photo(self):
        filenames, _ = QFileDialog.getOpenFileNames(
            self, "Chọn ảnh của căn", filter="Tệp ảnh (*.png *.jpg *.jpeg *.webp)",
        )
        if not filenames:
            return
        try:
            photos = tuple(validate_photo(filename) for filename in filenames)
        except (OSError, ValueError) as error:
            QMessageBox.critical(self, "Chọn ảnh", str(error))
            return
        self.set_photos(photos)

    def set_photos(self, photos=(), from_drive=False):
        self.photos, self.photo_from_drive = photos, from_drive
        self.photo_preview_button.setText(f"Xem trước ảnh ({len(photos)})" if photos else "Xem trước ảnh")
        self.update_controls()

    def preview_photos(self):
        photos = self.photos
        if not photos or self.future is not None:
            return
        try:
            from PIL import Image, ImageOps
            from PIL.ImageQt import ImageQt
        except ImportError:
            QMessageBox.critical(self, "Xem trước ảnh", "Cài Pillow bằng python -m pip install -r requirements.txt.")
            return

        dialog = QDialog(self)
        dialog.setWindowTitle(f"Xem trước ảnh · {self.report.unit}" if self.report else "Xem trước ảnh")
        screen = self.screen().availableGeometry()
        width, height = min(900, screen.width() - 80), min(680, screen.height() - 170)
        layout = QVBoxLayout(dialog)
        picture = label()
        picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
        picture.setStyleSheet("background: #101826; border-radius: 6px;")
        picture.setFixedSize(width, height)
        layout.addWidget(picture)
        caption = label("", "muted", wrap=True)
        caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(caption)

        index = 0

        def show(position):
            nonlocal index
            if not 0 <= position < len(photos):
                return
            index = position
            path = photos[index]
            caption.setText(f"Ảnh {index + 1}/{len(photos)} · {path.name}")
            previous.setEnabled(index > 0)
            following.setEnabled(index + 1 < len(photos))
            try:
                with Image.open(path, formats=("PNG", "JPEG", "WEBP")) as source:
                    ImageOps.exif_transpose(source, in_place=True)
                    source.thumbnail((width, height), Image.Resampling.LANCZOS)
                    picture.setPixmap(QPixmap.fromImage(ImageQt(source)))
            except (OSError, ValueError, Image.DecompressionBombError):
                picture.setText("Không mở được ảnh này.")

        navigation = QHBoxLayout()
        previous = action("Ảnh trước", lambda: show(index - 1))
        following = action("Ảnh tiếp", lambda: show(index + 1))
        navigation.addWidget(previous)
        navigation.addWidget(following)
        navigation.addStretch(1)
        navigation.addWidget(action("Đóng", dialog.reject))
        layout.addLayout(navigation)
        QShortcut(QKeySequence(Qt.Key.Key_Left), dialog).activated.connect(lambda: show(index - 1))
        QShortcut(QKeySequence(Qt.Key.Key_Right), dialog).activated.connect(lambda: show(index + 1))
        show(0)
        dialog.exec()

    def photo_mode_changed(self):
        if self.report:
            self.set_photos()
            self.fetch()

    def unit_changed(self, *_):
        self.set_photos()
        self.show_report(None)
        self.description.clear()
        self.view.clear()

    def refresh_source_history(self):
        urls = ()
        try:
            if SOURCE_HISTORY.is_file():
                with closing(sqlite3.connect(SOURCE_HISTORY)) as history:
                    urls = tuple(url for url, in history.execute("SELECT url FROM scanned_sources ORDER BY id DESC"))
        except (OSError, sqlite3.Error) as error:
            self.log(f"Không đọc được lịch sử nguồn · {error}", "ERROR")
            return
        current = self.source_entry.currentText()
        editor = self.source_entry.lineEdit()
        cursor_position = editor.cursorPosition()
        with QSignalBlocker(self.source_entry):
            self.source_entry.clear()
            self.source_entry.addItems(urls)
            self.source_entry.setCurrentIndex(self.source_entry.findText(current))
            self.source_entry.setEditText(current)
            editor.setCursorPosition(cursor_position)

    def source_changed(self, *_):
        self.source_report = None
        self.source_tabs = ()
        self.source_tab.clear()
        self.source_status.setText("Chưa quét nguồn")
        self.scan_table.setRowCount(0)
        self.projects_table.setRowCount(0)
        self.projects_status.setText("Quét nguồn để xem trạng thái gửi của từng căn.")
        self.unit_changed()

    def select_tab(self, index):
        if 0 <= index < len(self.source_tabs):
            self.inspect_source(self.source_tabs[index].gid)

    def inspect_source(self, gid=None):
        if self.future is not None:
            return
        url = self.source_entry.currentText().strip()
        if not url:
            self.log("Nhập URL nguồn dữ liệu trước khi quét.")
            return
        self.source_entry.lineEdit().setCursorPosition(0)
        self.source_report = None
        self.unit_changed()
        self.scan_table.setRowCount(0)
        self.projects_table.setRowCount(0)
        self.projects_status.setText("Đang kiểm tra các căn trong nguồn…")
        self.source_status.setText("Đang quét, chưa có kết quả…")
        self.notebook.setCurrentWidget(self.scan_table)

        def finished(result):
            self.source_report = result
            self.source_tabs = result.tabs
            self.source_tab.clear()
            self.source_tab.addItems([tab.name for tab in result.tabs])
            self.source_tab.setCurrentIndex(next(
                (index for index, tab in enumerate(result.tabs) if tab.gid == result.selected_gid), -1
            ))
            self.set_table_rows(self.scan_table, result.checks)
            self.show_project_units(result.notice_units)
            if result.notice_units:
                self.notebook.setCurrentWidget(self.projects_page)
            self.source_status.setText(result.summary)
            self.log(f"{result.title} · {result.summary}", "OK" if result.ready else "INFO")
            self.update_controls()
            try:
                SOURCE_HISTORY.parent.mkdir(parents=True, exist_ok=True)
                with closing(sqlite3.connect(SOURCE_HISTORY)) as history, history:
                    history.execute(
                        "CREATE TABLE IF NOT EXISTS scanned_sources (id INTEGER PRIMARY KEY, url TEXT NOT NULL UNIQUE)"
                    )
                    history.execute("INSERT OR REPLACE INTO scanned_sources (url) VALUES (?)", (url,))
            except (OSError, sqlite3.Error) as error:
                self.log(f"Đã quét nguồn nhưng không lưu được lịch sử · {error}", "ERROR")

        def on_failure(error):
            self.source_status.setText(str(error))
            self.projects_status.setText("Chưa đọc được nguồn. Kiểm tra đường dẫn và quét lại.")

        self.start("Đang kiểm tra quyền đọc và cấu trúc nguồn…",
                   lambda: scan_source(url, gid, notice_units=assess_notice_units), finished, on_failure)

    def read_project_unit(self):
        if not self.read_project_button.isEnabled():
            return
        row = self.projects_table.selectionModel().selectedRows()[0].row()
        self.unit.setText(self.projects_table.item(row, 1).text())
        self.fetch()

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
        self.target_changed()
        self.refresh_account(login=True)

    def check_group(self):
        group = self.target()
        if not group:
            self.log("Nhập đúng tên nhóm muốn nhận thông báo.")
            return
        self.target_changed()

        def finished(status):
            self.group_status.setText("Đã xác nhận bằng phiên Zalo trên máy.")
            self.log(status, "OK")
            self.update_controls()

        self.start(f"Đang kiểm tra nhóm “{group}”…", lambda: run_zalo(group=group), finished)

    def fetch(self):
        unit = self.unit.text().strip().upper()
        source = self.source_report
        url = self.source_entry.currentText().strip()
        if self.future is not None:
            return
        if not unit:
            self.log("Nhập mã căn cần đọc từ nguồn đã chọn.")
            return
        if not source or not source.ready:
            self.log("Quét nguồn và chọn tab có mã căn, dự án, diện tích và giá trước VAT.")
            return
        manual = () if self.photo_from_drive else self.photos
        all_photos = self.all_photos.isChecked()
        if not manual:
            self.set_photos()
        self.show_report(None)

        def work():
            report = fetch_source_notice(url, unit, source.selected_gid)
            if manual:
                return report, (), f"Đang dùng {len(manual)} ảnh đã chọn trên máy."
            try:
                photos = fetch_project_photos(report, self.downloads.name, all_photos)
            except (OSError, ValueError) as error:
                return report, (), f"Chưa lấy được ảnh. {error}"
            return report, photos, f"Đã lấy {len(photos)} ảnh từ Drive."

        def finished(result):
            report, photos, photo_status = result
            self.show_report(report)
            self.notebook.setCurrentWidget(self.table)
            if photos:
                self.set_photos(photos, from_drive=True)
            self.log(f"Đã đọc căn {report.unit} · {report.stock_status}. {photo_status}", "OK" if self.photos else "ERROR")

        self.start(f"Đang đọc dữ liệu và ảnh của căn {unit}…", work, finished)

    def send(self):
        group = self.target()
        report = self.report
        photos = self.photos
        if self.send_block_reason():
            return
        source, description, view = self.source_report, self.description.text(), self.view.text()
        url = self.source_entry.currentText().strip()
        confirmation = QMessageBox(QMessageBox.Icon.Question, "Xác nhận gửi", "", parent=self)
        confirmation.setTextFormat(Qt.TextFormat.PlainText)
        confirmation.setText(f"Gửi tin và {len(photos)} ảnh của căn {report.unit} vào nhóm “{group}”?\n"
                             f"Giỏ hàng · {report.stock_status}")
        confirmation.setInformativeText(f"{report.price} VNĐ trước VAT")
        confirmation.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        confirmation.button(QMessageBox.StandardButton.Yes).setText("Gửi")
        confirmation.button(QMessageBox.StandardButton.No).setText("Hủy")
        confirmation.setDefaultButton(QMessageBox.StandardButton.No)
        if confirmation.exec() != QMessageBox.StandardButton.Yes:
            return

        def work():
            fresh = fetch_source_notice(url, report.unit, source.selected_gid)
            if fresh != report:
                return fresh, None
            template = format_notice(fresh, description, view)
            return fresh, run_zalo(group=group, template=template, photos=photos, unit_code=fresh.unit)

        def finished(result):
            fresh, status = result
            self.show_report(fresh)
            if status:
                self.group_status.setText("Đã xác nhận nhóm khi gửi.")
                self.status.setText(status)
                self.sent_result(report.unit, group, "SENT", "Đã gửi chữ và ảnh")
            else:
                self.sent_result(report.unit, group, "ERROR", "Dữ liệu nguồn đã thay đổi.")
                if self.photo_from_drive:
                    self.set_photos()
                self.log("Dữ liệu nguồn vừa thay đổi. Chọn Đọc dữ liệu để cập nhật bản tin và ảnh trước khi gửi.")

        def on_failure(_error):
            self.sent_result(report.unit, group, "REVIEW", "Chưa xác nhận gửi. Kiểm tra nhóm trước khi thử lại.")
            self.target_changed()

        self.start(f"Đang cập nhật dữ liệu và gửi vào “{group}”…", work, finished, on_failure)

    def closeEvent(self, event):
        if self.future is not None:
            self.subtitle.setText("Đang thực hiện thao tác. Chờ kết quả trước khi đóng cửa sổ.")
            event.ignore()
            return
        if self.webhook and not self.webhook.stop():
            self.subtitle.setText("Bot đang xử lý yêu cầu. Chờ kết quả trước khi đóng.")
            event.ignore()
            return
        self.refresh_timer.stop()
        self.reader.shutdown(wait=False)
        self.executor.shutdown(wait=False)
        try:
            self.downloads.cleanup()
        except OSError as error:
            self.log(f"Không dọn được ảnh tạm · {error}")
        event.accept()
