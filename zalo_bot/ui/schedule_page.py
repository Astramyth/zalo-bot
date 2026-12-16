import sqlite3

from PySide6.QtCore import QDateTime, QTimer, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox, QDateTimeEdit, QDialog, QDialogButtonBox, QHBoxLayout, QHeaderView, QLabel, QMessageBox,
    QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from zalo_bot.ui.design import STATUS, caption
from zalo_bot.ui.activity_page import StatusDelegate
from zalo_bot.schedules import VIETNAM, change_schedule, list_schedules, local_time


class SchedulePage(QWidget):
    def __init__(self, path):
        super().__init__()
        self.path = path
        self.setObjectName("SchedulePage")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.rows = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)
        top = QHBoxLayout()
        self.filter = QComboBox()
        self.filter.setAccessibleName("Lọc lịch theo trạng thái")
        self.filter.addItems(["Tất cả lịch", "Đang chờ", "Đã gửi", "Lỗi và quá hạn", "Đã hủy"])
        self.filter.currentIndexChanged.connect(self.refresh)
        self.summary = QLabel()
        self.summary.setProperty("role", "muted")
        self.summary.setWordWrap(True)
        top.addWidget(self.summary, 1)
        top.addWidget(self.filter)
        layout.addLayout(top)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Giờ Việt Nam", "Mã căn", "Tab nguồn", "Trạng thái", "Nhóm nhận"])
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(44)
        self.table.setAccessibleName("Lịch hẹn từ Google Sheets")
        self.table.setShowGrid(False)
        self.table.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setWordWrap(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setMinimumSectionSize(70)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(3, 138)
        self.table.setItemDelegateForColumn(3, StatusDelegate(self.table))
        self.table.itemSelectionChanged.connect(self.controls)
        layout.addWidget(self.table, 1)
        self.empty = caption("Chưa có lịch phù hợp.")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.empty, 1)
        self.empty.hide()
        self.info = QLabel("Chọn một lịch để xem chi tiết.")
        self.info.setTextFormat(Qt.TextFormat.PlainText)
        self.info.setWordWrap(True)
        layout.addWidget(self.info)
        bar = QHBoxLayout()
        self.open_button = QPushButton("Mở Sheet")
        self.open_button.clicked.connect(self.open_sheet)
        self.edit_button = QPushButton("Đổi giờ")
        self.edit_button.setProperty("variant", "primary")
        self.edit_button.clicked.connect(self.reschedule)
        self.cancel_button = QPushButton("Hủy lịch")
        self.cancel_button.clicked.connect(self.cancel)
        bar.addWidget(self.open_button)
        bar.addStretch()
        bar.addWidget(self.edit_button)
        bar.addWidget(self.cancel_button)
        layout.addLayout(bar)
        self.controls()
        self.timer = QTimer(self, interval=2500)
        self.timer.timeout.connect(self.refresh)

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()
        self.timer.start()

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def selected(self):
        indexes = self.table.selectionModel().selectedRows()
        return self.rows[indexes[0].row()] if indexes else None

    def refresh(self):
        try:
            rows = list_schedules(self.path)
        except sqlite3.Error:
            self.summary.setText("Chưa đọc được lịch. Đang thử lại…")
            return
        count = sum(r["status"] in ("PLANNED", "DUE") for r in rows)
        self.summary.setText(f"{count} lịch chờ · Giờ Việt Nam · Lịch sử 7 ngày" if rows else
                             "Nhập ngày giờ tại AI rồi tích AG trên Sheet để tạo lịch.")
        states = ((), ("PLANNED", "DUE"), ("SENT",), ("MISSED", "EXPIRED", "REVIEW", "ERROR"), ("CANCELLED",))
        allowed = states[self.filter.currentIndex()]
        if allowed:
            rows = [row for row in rows if row["status"] in allowed]
        self.empty.setVisible(not rows)
        self.table.setVisible(bool(rows))
        if rows == self.rows:
            return
        previous = self.selected()
        self.table.clearSelection()
        self.rows = rows
        self.table.setRowCount(len(rows))
        for i, row in enumerate(rows):
            state = STATUS.get(row["status"], row["status"])
            if row["wanted"] is not None:
                state = "Chờ đổi giờ" if row["wanted"] else "Chờ hủy"
            values = [local_time(row["due"]), row["unit"], row["tab"], state, row["target"] if row["live"] else "Chạy thử"]
            for j, value in enumerate(values):
                cell = QTableWidgetItem(value)
                cell.setToolTip(value)
                if j == 3:
                    cell.setData(Qt.ItemDataRole.UserRole, row["status"])
                self.table.setItem(i, j, cell)
            if previous and previous["id"] == row["id"]:
                self.table.selectRow(i)
        self.controls()

    def controls(self):
        row = self.selected()
        editable = bool(row and row["status"] in ("PLANNED", "DUE") and row["wanted"] is None)
        self.open_button.setEnabled(bool(row))
        self.edit_button.setEnabled(editable)
        self.cancel_button.setEnabled(editable)
        if not row:
            self.info.setText("Chọn một lịch để xem chi tiết.")
            return
        mode = row["target"] if row["live"] else "Chạy thử"
        detail = row["message"] or "Giữ bot và webhook hoạt động khi đến giờ."
        if row["wanted"] is not None:
            request = "Đổi sang " + local_time(row["wanted"]) if row["wanted"] else "Hủy lịch"
            detail = request + " · Chờ đồng bộ với Sheet."
        self.info.setText(f"{mode} · {row['tab']} · {detail}")

    def open_sheet(self):
        row = self.selected()
        file_id, gid = row["source"].split("/")
        url = f"https://docs.google.com/spreadsheets/d/{file_id}/edit#gid={gid}&range=AI{row['row_number']}"
        QDesktopServices.openUrl(QUrl(url))

    def change(self, row, wanted):
        try:
            change_schedule(self.path, row, wanted)
        except (ValueError, sqlite3.Error) as exc:
            QMessageBox.warning(self, "Lịch đăng bài", str(exc))
        self.refresh()

    def cancel(self):
        row = self.selected()
        if QMessageBox.question(self, "Hủy lịch", f"Hủy lịch đăng căn {row['unit']} lúc {local_time(row['due'])}?") == QMessageBox.StandardButton.Yes:
            self.change(row, 0)

    def reschedule(self):
        row = self.selected()
        dialog = QDialog(self)
        dialog.setWindowTitle("Đổi giờ đăng · " + row["unit"])
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel("Ngày và giờ Việt Nam"))
        edit = QDateTimeEdit()
        edit.setCalendarPopup(True)
        edit.setDisplayFormat("dd/MM/yyyy HH:mm")
        edit.setDateTime(QDateTime.fromString(local_time(row["due"]), edit.displayFormat()))
        layout.addWidget(edit)
        buttons = QDialogButtonBox()
        buttons.addButton("Lưu", QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton("Bỏ qua", QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec():
            value = edit.dateTime().toPython().replace(tzinfo=VIETNAM, second=0, microsecond=0)
            self.change(row, int(value.timestamp()))
