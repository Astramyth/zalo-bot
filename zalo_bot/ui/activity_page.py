from datetime import datetime

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QRect, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QHBoxLayout, QHeaderView, QLineEdit, QStackedWidget,
    QStyledItemDelegate, QStyle, QTableView, QVBoxLayout, QWidget,
)

from zalo_bot.schedules import VIETNAM
from zalo_bot.ui.design import TONES, action, caption, panel
from zalo_bot.ui.design import STATUS

TONES_BY_STATE = {
    "SENT": "mint", "OK": "mint", "ERROR": "red", "REVIEW": "amber", "MISSED": "red",
    "EXPIRED": "red", "TESTED": "blue", "PLANNED": "purple", "SENDING": "blue",
    "QUEUED": "blue", "READY": "blue", "DUE": "purple",
}
LABELS = {**STATUS, "OK": "Thành công", "INFO": "Thông tin"}
FILTERS = {
    "Mọi trạng thái": (), "Đã gửi": ("SENT",), "Lỗi": ("ERROR", "MISSED", "EXPIRED"),
    "Cần kiểm tra": ("REVIEW",), "Chạy thử": ("TESTED",), "Đang xử lý": ("QUEUED", "READY", "SENDING"),
    "Đã lên lịch": ("PLANNED", "DUE"), "Đã hủy": ("CANCELLED",),
}


def format_event(entry):
    time = datetime.fromtimestamp(entry.created, VIETNAM).strftime("%d/%m  %H:%M:%S")
    channel = entry.channel
    if not entry.live and channel != "Ứng dụng":
        channel += " · Thử"
    return (time, entry.unit or "—", channel, entry.target if entry.live else "—",
            LABELS.get(entry.state, entry.state), entry.detail or LABELS.get(entry.state, entry.state))


class Entries(QAbstractTableModel):
    titles = ("Thời gian", "Mã căn", "Nguồn", "Nhóm nhận", "Trạng thái", "Chi tiết")

    def __init__(self, parent):
        super().__init__(parent)
        self.rows = []
        self.values = []

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return len(self.titles)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return self.titles[section]

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            return self.values[index.row()][index.column()]
        if role == Qt.ItemDataRole.ForegroundRole and index.column() in (0, 2, 5):
            return QColor("#afbed1")
        if role == Qt.ItemDataRole.UserRole:
            return self.rows[index.row()].state


class StatusDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index):
        self.initStyleOption(option, index)
        text, option.text = option.text, ""
        option.widget.style().drawControl(QStyle.ControlElement.CE_ItemViewItem, option, painter, option.widget)
        color, bg = TONES[TONES_BY_STATE.get(index.data(Qt.ItemDataRole.UserRole), "gray")]
        painter.save()
        painter.setRenderHint(painter.RenderHint.Antialiasing)
        font = option.font
        font.setPixelSize(12)
        font.setBold(True)
        painter.setFont(font)
        width = min(option.rect.width()-12, painter.fontMetrics().horizontalAdvance(text)+18)
        rect = QRect(option.rect.x()+8, option.rect.center().y()-12, width, 24)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(bg))
        painter.drawRoundedRect(rect, 6, 6)
        painter.setPen(QColor(color))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
        painter.restore()


class EventTable(QStackedWidget):
    def __init__(self):
        super().__init__()
        self.view = QTableView()
        self.model = Entries(self)
        self.view.setModel(self.model)
        self.view.setAccessibleName("Nhật ký hoạt động")
        self.view.setShowGrid(False)
        self.view.setAlternatingRowColors(False)
        self.view.setWordWrap(False)
        self.view.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.view.setSelectionMode(QTableView.SelectionMode.SingleSelection)
        self.view.verticalHeader().hide()
        self.view.verticalHeader().setDefaultSectionSize(43)
        header = self.view.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        for i, w in enumerate((139, 119, 144, 122, 128)):
            header.resizeSection(i, w)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        self.view.setItemDelegateForColumn(4, StatusDelegate(self.view))
        self.addWidget(self.view)
        self.empty = caption("Chưa có lượt đăng.")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.addWidget(self.empty)
        self.setCurrentIndex(1)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        small = self.width() < 855
        if self.view.isColumnHidden(3) != small:
            self.view.setColumnHidden(3, small)

    def selected(self):
        items = self.view.selectionModel().selectedRows()
        return self.model.rows[items[0].row()] if items else None

    def update_rows(self, rows):
        if rows == self.model.rows:
            return
        previous = self.selected()
        self.model.beginResetModel()
        self.model.rows = rows
        self.model.values = [format_event(entry) for entry in rows]
        self.model.endResetModel()
        self.setCurrentIndex(0 if rows else 1)
        if previous in rows:
            self.view.selectRow(rows.index(previous))


class ActivityPage(QWidget):
    def __init__(self):
        super().__init__()
        self.entries = []
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        card, layout = panel()
        root.addWidget(card)
        bar = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Tìm mã căn, nhóm hoặc nội dung…")
        self.search.setAccessibleName("Tìm hoạt động")
        self.search.setClearButtonEnabled(True)
        self.filter = QComboBox()
        self.filter.addItems(FILTERS.keys())
        self.filter.setAccessibleName("Lọc theo trạng thái")
        self.channel = QComboBox()
        self.channel.addItems(["Mọi nguồn", "Google Sheets", "Hẹn giờ", "Thủ công", "Ứng dụng"])
        self.channel.setAccessibleName("Lọc theo nguồn")
        self.today = QCheckBox("Gửi thật hôm nay")
        self.today.toggled.connect(self.apply_filter)
        bar.addWidget(self.search, 1)
        bar.addWidget(self.filter)
        bar.addWidget(self.channel)
        bar.addWidget(self.today)
        layout.addLayout(bar)
        self.summary = caption("")
        layout.addWidget(self.summary)
        self.table = EventTable()
        self.table.empty.setText("Không có hoạt động phù hợp.")
        layout.addWidget(self.table, 1)
        self.detail = caption("", "body")
        self.detail.setWordWrap(True)
        self.detail.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.detail.setMinimumHeight(48)
        bottom = QHBoxLayout()
        bottom.addWidget(self.detail, 1)
        self.copy = action("Sao chép", self.copy_entry, symbol="copy")
        bottom.addWidget(self.copy)
        layout.addLayout(bottom)
        self.table.view.selectionModel().selectionChanged.connect(self.select)
        self.search.textChanged.connect(self.apply_filter)
        self.filter.currentIndexChanged.connect(self.apply_filter)
        self.channel.currentIndexChanged.connect(self.apply_filter)
        self.apply_filter()

    def set_entries(self, rows):
        if rows != self.entries or self.today.isChecked():
            self.entries = rows
            self.apply_filter()

    def apply_filter(self):
        states = FILTERS[self.filter.currentText()]
        query = self.search.text().casefold().strip()
        today = datetime.now(VIETNAM).date()
        rows = [e for e in self.entries if (not states or e.state in states)
                and (not self.today.isChecked() or (e.live and datetime.fromtimestamp(e.created, VIETNAM).date() == today))
                and (not self.channel.currentIndex() or e.channel == self.channel.currentText())
                and (not query or query in " ".join(format_event(e)).casefold())]
        self.table.update_rows(rows)
        self.summary.setText(f"{len(rows)} kết quả  ·  500 lượt gần nhất trên máy và hoạt động phiên này  ·  Giờ Việt Nam")
        self.select()

    def select(self):
        entry = self.table.selected()
        self.copy.setText("Sao chép")
        self.copy.setEnabled(bool(entry))
        self.detail.setText("  ·  ".join(format_event(entry)) if entry else "Chọn một dòng để xem nội dung đầy đủ.")

    def copy_entry(self):
        if self.table.selected():
            QApplication.clipboard().setText(self.detail.text())
            self.copy.setText("Đã sao chép")
