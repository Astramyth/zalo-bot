import sqlite3
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QPointF, QSignalBlocker, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QKeySequence, QPainter, QPen, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QFrame, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QProgressBar,
    QPushButton, QSizePolicy, QStyle, QStyleOptionComboBox, QTableWidget, QTableWidgetItem, QTabWidget,
    QTextBrowser, QVBoxLayout, QWidget,
)

from daily_notice import (
    SHOP_SHEET, TEST_GROUP, TEST_UNIT, assess_notice_units, fetch_source_notice, format_notice,
)
from data_sources import scan_source
from project_photos import fetch_project_photos, validate_photo
from zalo_web import DATA_DIR, ZaloLoginRequired, run_zalo


FIELDS = ("Mã căn", "Phân khu", "Diện tích", "Loại hình", "Giá trước VAT", "Kiểm tra giỏ", "View")
VIETNAM_TIME = timezone(timedelta(hours=7))
UNCHECKED_GROUP = "Tool sẽ xác nhận nhóm khi gửi."
SOURCE_HISTORY = DATA_DIR / "source-history.sqlite3"


def label(text="", role="", wrap=False):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setProperty("role", role)
    widget.setWordWrap(wrap)
    return widget


def button(text, action, variant=""):
    widget = QPushButton(text)
    widget.setProperty("variant", variant)
    widget.clicked.connect(action)
    return widget


def field(layout, title, widget):
    caption = label(title, "field")
    caption.setBuddy(widget)
    widget.setAccessibleName(title)
    layout.addWidget(caption)


class NoticeComboBox(QComboBox):
    opening = Signal()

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
            painter.setPen(QPen(QColor("#35685B" if self.isEnabled() else "#778D84"), 1.6))
            painter.drawLine(QPointF(x - 4, y - 2), QPointF(x, y + 2))
            painter.drawLine(QPointF(x, y + 2), QPointF(x + 4, y - 2))


class NoticeWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("NoticeWindow")
        self.setWindowTitle("Thông báo Zalo · Giỏ hàng dự án")
        self.setMinimumSize(890, 655)
        self.resize(1200, 790)
        self.setFont(QFont("Segoe UI", 10))
        self.setStyleSheet(Path(__file__).with_suffix(".qss").read_text(encoding="utf-8"))

        self.executor = ThreadPoolExecutor(max_workers=1)
        self.future = None
        self.report = None
        self.downloads = TemporaryDirectory(prefix="zalo-notice-")
        self.photos = ()
        self.photo_from_drive = False
        self.source_report = None
        self.source_tabs = ()
        self.controls = []
        self.webhook = None

        shell = QVBoxLayout(self)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)
        shell.addWidget(self.build_header())

        workspace = QHBoxLayout()
        workspace.setContentsMargins(24, 20, 24, 20)
        workspace.setSpacing(16)
        workspace.addWidget(self.build_source(), 5)
        workspace.addWidget(self.build_preview(), 4)
        shell.addLayout(workspace, 1)
        shell.addWidget(self.build_footer())

        self.source_entry.editTextChanged.connect(self.source_changed)
        self.unit.textChanged.connect(self.unit_changed)
        self.group.textChanged.connect(self.target_changed)
        self.description.textChanged.connect(self.render_preview)
        self.view.textChanged.connect(self.render_preview)
        self.refresh_source_history()
        self.source_entry.lineEdit().setCursorPosition(0)
        self.show_report(None)
        QTimer.singleShot(0, self, self.refresh_account)

    def build_header(self):
        header = QFrame()
        header.setObjectName("Masthead")
        row = QHBoxLayout(header)
        row.setContentsMargins(24, 14, 24, 14)
        row.setSpacing(10)
        title = QVBoxLayout()
        title.setSpacing(0)
        title.addWidget(label("Thông báo Zalo", "title"))
        title.addWidget(label("Giỏ hàng dự án", "headerNote"))
        row.addLayout(title, 1)

        account = QVBoxLayout()
        account.setSpacing(2)
        self.account_name = label("Tài khoản Zalo", "accountName")
        self.account_status = label("Chưa kiểm tra phiên", "headerNote")
        account.addWidget(self.account_name)
        account.addWidget(self.account_status)
        row.addLayout(account)
        row.addSpacing(10)
        refresh = button("Kiểm tra phiên", lambda: self.refresh_account(), "header")
        self.webhook_button = button("Webhook", self.open_webhook, "header")
        row.addWidget(self.webhook_button)
        login = button("Đăng nhập QR", self.login, "header")
        login.setToolTip("Mở mã QR để đăng nhập hoặc đổi tài khoản Zalo.")
        row.addWidget(refresh)
        row.addWidget(login)
        self.controls.extend((refresh, login))
        return header

    def open_webhook(self):
        if self.webhook is None:
            from webhook_dialog import WebhookDialog
            self.webhook = WebhookDialog(self)
        self.webhook.show()
        self.webhook.raise_()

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
        scan = button("Quét nguồn", lambda: self.inspect_source())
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
        self.read_button = button("Đọc dữ liệu", self.fetch)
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
        self.history = QPlainTextEdit()
        self.history.setObjectName("Activity")
        self.history.setReadOnly(True)
        self.history.setAccessibleName("Nhật ký hoạt động")
        self.notebook.addTab(self.table, "Dữ liệu căn")
        self.notebook.addTab(self.projects_page, "Dự án")
        self.notebook.addTab(self.scan_table, "Kiểm tra nguồn")
        self.notebook.addTab(self.history, "Hoạt động")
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
        self.read_project_button = button("Đọc căn đã chọn", self.read_project_unit)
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
        check = button("Kiểm tra nhóm", self.check_group)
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

        self.all_photos = QCheckBox("Tất cả ảnh từ Drive")
        self.all_photos.toggled.connect(self.photo_mode_changed)
        column.addWidget(self.all_photos)
        attachments = QHBoxLayout()
        self.photo_preview_button = button("Xem trước ảnh", self.preview_photos)
        photo = button("Chọn ảnh khác", self.choose_photo)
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
        self.send_button = button("Gửi thông báo", self.send, "primary")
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
            self.projects_table.item(row, 2).setForeground(QColor("#07594B" if unit.readable else "#8C3D2A"))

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
            if report.building_area:
                rows.insert(3, ("Diện tích xây dựng", f"{report.building_area} m²"))
        else:
            rows = [(field_name, "—") for field_name in FIELDS]
        self.set_table_rows(self.table, rows)
        self.updated.setText(datetime.now(VIETNAM_TIME).strftime("Đã đọc lúc %H:%M:%S") if report else "Chưa đọc dữ liệu")
        self.render_preview()
        self.update_controls()

    def render_preview(self, *_):
        if not self.report:
            self.preview.setHtml('<p style="color:#4B645B">Chọn <b>Đọc dữ liệu</b> để xem nội dung sẽ gửi.</p>')
            return
        template = format_notice(self.report, self.description.text(), self.view.text())
        message = template.html.replace("#15a85f", "#14733E").replace("#db342e", "#AA2924")
        message = message.replace("<p><br></p>", "<p>&nbsp;</p>")
        self.preview.setHtml(f"<style>p {{ margin: 0 0 3px; }}</style>{message}")

    def log(self, detail):
        self.status.setText(detail)
        timestamp = datetime.now(VIETNAM_TIME).strftime("%H:%M:%S")
        self.history.appendPlainText(f"{timestamp}  {detail}")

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
                    self.target_changed()
                if on_failure:
                    on_failure(error)
                detail = str(error).strip().splitlines()
                self.log(f"Có lỗi · {detail[0] if detail else type(error).__name__}")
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
        picture.setStyleSheet("background: #EEF3F0; border-radius: 6px;")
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
        previous = button("Ảnh trước", lambda: show(index - 1))
        following = button("Ảnh tiếp", lambda: show(index + 1))
        navigation.addWidget(previous)
        navigation.addWidget(following)
        navigation.addStretch(1)
        navigation.addWidget(button("Đóng", dialog.reject))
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
            self.log(f"Không đọc được lịch sử nguồn · {error}")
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
            self.log(f"{result.title} · {result.summary}")
            self.update_controls()
            try:
                SOURCE_HISTORY.parent.mkdir(parents=True, exist_ok=True)
                with closing(sqlite3.connect(SOURCE_HISTORY)) as history, history:
                    history.execute(
                        "CREATE TABLE IF NOT EXISTS scanned_sources (id INTEGER PRIMARY KEY, url TEXT NOT NULL UNIQUE)"
                    )
                    history.execute("INSERT OR REPLACE INTO scanned_sources (url) VALUES (?)", (url,))
            except (OSError, sqlite3.Error) as error:
                self.log(f"Đã quét nguồn nhưng không lưu được lịch sử · {error}")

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
        self.account_status.setText("Đang chờ quét mã QR…" if login else "Đang kiểm tra phiên…")

        def finished(name):
            self.account_name.setText(name or "Chưa đọc được tên")
            timestamp = datetime.now(VIETNAM_TIME).strftime("%H:%M")
            self.account_status.setText(f"Đã đăng nhập · Kiểm tra lúc {timestamp}")
            self.log("Đã xác nhận phiên Zalo đang đăng nhập.")

        def on_failure(error):
            if login:
                self.account_status.setText(previous_status)
                return
            self.account_name.setText("—")
            if not isinstance(error, ZaloLoginRequired):
                self.account_status.setText("Chưa xác minh được phiên")

        status = "Quét mã QR trong Chrome bằng tài khoản Zalo bạn muốn dùng." if login else "Đang kiểm tra phiên Zalo đã lưu…"
        self.start(status, lambda: run_zalo(login=login, account_info=True), finished, on_failure)

    def login(self):
        if self.webhook and self.webhook.bot and self.webhook.bot.live:
            self.log("Dừng webhook gửi thật trước khi đổi tài khoản.")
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
            self.log(status)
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
            self.log(f"Đã đọc căn {report.unit} · {report.stock_status}. {photo_status}")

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
                self.log(status)
            else:
                if self.photo_from_drive:
                    self.set_photos()
                self.log("Dữ liệu nguồn vừa thay đổi. Chọn Đọc dữ liệu để cập nhật bản tin và ảnh trước khi gửi.")

        def on_failure(_error):
            self.target_changed()

        self.start(f"Đang cập nhật dữ liệu và gửi vào “{group}”…", work, finished, on_failure)

    def closeEvent(self, event):
        if self.future is not None:
            self.status.setText("Đang thực hiện thao tác. Chờ kết quả trước khi đóng cửa sổ.")
            event.ignore()
            return
        if self.webhook and not self.webhook.stop():
            self.log("Đang xử lý yêu cầu webhook. Chờ kết quả trước khi đóng.")
            event.ignore()
            return
        self.executor.shutdown(wait=False)
        try:
            self.downloads.cleanup()
        except OSError as error:
            self.log(f"Không dọn được ảnh tạm · {error}")
        event.accept()



if __name__ == "__main__":
    if sys.argv[1:] == ["--check-webhook"]:
        from sheet_webhook import check_local_webhook
        check_local_webhook()
        sys.exit(0)
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    window = NoticeWindow()
    window.show()
    sys.exit(app.exec())
