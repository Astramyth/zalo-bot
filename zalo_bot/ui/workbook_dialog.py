"""Select posting permissions for one Google Sheets workbook."""
from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton,
    QStyledItemDelegate, QVBoxLayout,
)

from zalo_bot.integrations.data_sources import clean_text, spreadsheet_link, workbook_index
from zalo_bot.ui.design import AMBER, BLUE, CORAL, MUTED, action, caption


class SheetDelegate(QStyledItemDelegate):
    """Let the whole row toggle the checkbox, including when using a touch screen."""
    def editorEvent(self, event, model, option, index):
        if event.type() == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
            role = Qt.ItemDataRole.CheckStateRole
            checked = Qt.CheckState(index.data(role)) == Qt.CheckState.Checked
            state = Qt.CheckState.Unchecked if checked else Qt.CheckState.Checked
            return model.setData(index, state.value, role)
        return super().editorEvent(event, model, option, index)

    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        if option.checkState == Qt.CheckState.Checked:
            option.backgroundBrush = QColor("#EAF2FF")
            option.palette.setColor(option.palette.ColorRole.Text, QColor(BLUE))


class WorkbookDialog(QDialog):
    def __init__(self, panel, key=None):
        super().__init__(panel)
        self.panel = panel
        self.key = None
        self.future = None
        self.setWindowTitle("Chọn sheet" if key else "Thêm giỏ hàng")
        self.resize(590, 535)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(10)
        layout.addWidget(caption("Liên kết Google Sheets", "field"))
        row = QHBoxLayout()
        self.url = QLineEdit()
        self.url.setAccessibleName("Liên kết Google Sheets")
        self.url.setPlaceholderText("Dán một liên kết Google Sheets để tự động quét")
        self.url.setReadOnly(bool(key))
        row.addWidget(self.url, 1)
        self.scan = action("Quét", self.start_scan, symbol="refresh")
        row.addWidget(self.scan)
        layout.addLayout(row)
        self.status = caption("")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        layout.addWidget(caption("Tên giỏ hàng", "field"))
        self.name = QLineEdit()
        self.name.setAccessibleName("Tên giỏ hàng")
        self.name.setPlaceholderText("Bot sẽ điền tên sau khi quét")
        layout.addWidget(self.name)
        heading = QHBoxLayout()
        heading.addWidget(caption("Sheet được phép đăng", "field"), 1)
        self.count = caption("")
        heading.addWidget(self.count)
        layout.addLayout(heading)
        self.sheets = QListWidget()
        self.sheets.setObjectName("WorkbookSheets")
        self.sheets.setAccessibleName("Chọn sheet được phép đăng")
        self.sheets.setItemDelegate(SheetDelegate(self.sheets))
        self.sheets.setSelectionMode(QListWidget.SelectionMode.NoSelection)
        layout.addWidget(self.sheets, 1)
        note = caption("Khi đổi danh sách sheet, hãy kiểm tra lịch chờ và cập nhật Apps Script.", "small")
        note.setWordWrap(True)
        layout.addWidget(note)
        buttons = QHBoxLayout()
        if key:
            self.remove = action("Gỡ giỏ hàng", self.remove_workbook, "link")
            buttons.addWidget(self.remove)
        buttons.addStretch()
        buttons.addWidget(action("Hủy", self.reject))
        self.save = action("Lưu giỏ hàng", self.apply, "primary")
        buttons.addWidget(self.save)
        layout.addLayout(buttons)
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)

        self.delay = QTimer(self, singleShot=True, interval=300)
        self.delay.timeout.connect(self.start_scan)
        self.url.textChanged.connect(self.url_changed)
        self.url.returnPressed.connect(self.start_scan)
        self.sheets.itemChanged.connect(self.update_count)
        self.name.textChanged.connect(self.update_count)
        if key:
            self.url.setText(f"https://docs.google.com/spreadsheets/d/{key}/edit")
            self.url.setCursorPosition(0)
            self.start_scan()
        else:
            self.url_changed()

    def message(self, text, color=MUTED):
        self.status.setText(text)
        self.status.setStyleSheet(f"color:{color};")

    def url_changed(self):
        self.delay.stop()
        if self.future:
            self.future.cancel()
            self.future = None
        self.key = None
        self.sheets.clear()
        self.name.clear()
        self.name.setEnabled(False)
        self.scan.setText("Quét")
        self.scan.setEnabled(bool(self.url.text().strip()))
        self.update_count()
        self.message("Mỗi giỏ hàng chỉ cần một liên kết, kể cả khi có nhiều sheet.")
        if self.scan.isEnabled():
            self.delay.start()

    def start_scan(self):
        self.delay.stop()
        if self.future:
            return
        url = self.url.text().strip()
        try:
            link = spreadsheet_link(url) if len(url.split()) == 1 else None
        except ValueError:
            link = None
        if not link:
            self.message("Dán một liên kết dạng https://docs.google.com/spreadsheets/d/…", CORAL)
            return
        base, _ = link
        self.key = base.split("/")[-1]
        self.message("Đang quét danh sách sheet…")
        self.scan.setEnabled(False)
        self.sheets.setEnabled(False)
        self.save.setEnabled(False)
        self.future = self.panel.webhook.owner.reader.submit(workbook_index, base)
        self.poll(self.future)

    def poll(self, future):
        if future is not self.future:
            return
        if not future.done():
            QTimer.singleShot(50, self, lambda: self.poll(future))
            return
        self.future = None
        self.scan.setEnabled(True)
        self.scan.setText("Quét lại")
        self.sheets.setEnabled(True)
        self.show_results(future)

    def show_results(self, future):
        title, known = self.panel.source_info(self.key)
        allowed = self.panel.files.get(self.key, [])
        checked = self.selected() if self.sheets.count() else allowed
        try:
            scanned_title, tabs = future.result()
        except Exception as error:
            self.message(str(error) + (" Chỉ hiển thị các sheet đã lưu." if allowed else ""), CORAL)
            known = {**known, **self.sheet_names()}
            self.sheets.clear()
            if not allowed:
                self.name.clear()
                self.name.setEnabled(False)
                self.update_count()
                return
            names = {}
            checked = allowed
        else:
            names = {tab.gid: tab.name for tab in tabs}
            if not known and scanned_title:
                title = scanned_title
            if set(allowed) - names.keys():
                self.message("Một số sheet đã lưu không có trong lần quét này. Kiểm tra trước khi bỏ chọn.", AMBER)
            elif allowed:
                self.message("Giỏ hàng đã có trong danh sách. Chỉ những sheet đã lưu được tích sẵn.")
            else:
                self.message("Đã quét xong. Tích chọn các sheet được phép đăng.")

        if not self.name.isModified():
            self.name.setText(title)
            self.name.setCursorPosition(0)
        self.name.setEnabled(True)
        self.sheets.clear()
        for gid in dict.fromkeys([*names, *allowed]):
            name = names.get(gid) or known.get(gid) or f"Sheet {gid}"
            item = QListWidgetItem(name)
            item.setData(Qt.ItemDataRole.UserRole, (gid, name))
            item.setToolTip(f"{name} · gid={gid}")
            item.setCheckState(Qt.CheckState.Checked if gid in checked else Qt.CheckState.Unchecked)
            if names and gid not in names:
                item.setText(f"{name}  ·  Không thấy khi quét")
            self.sheets.addItem(item)
        self.update_count()

    def sheet_names(self, checked_only=False):
        result = {}
        for row in range(self.sheets.count()):
            item = self.sheets.item(row)
            if not checked_only or item.checkState() == Qt.CheckState.Checked:
                gid, name = item.data(Qt.ItemDataRole.UserRole)
                result[gid] = name
        return result

    def selected(self):
        return self.sheet_names(checked_only=True)

    def update_count(self):
        count = len(self.selected())
        self.count.setText(f"Đã chọn {count}/{self.sheets.count()}")
        self.save.setEnabled(bool(count and self.name.text().strip() and not self.future))

    def remove_workbook(self):
        title, _ = self.panel.source_info(self.key)
        answer = QMessageBox.question(
            self, "Gỡ giỏ hàng?", f"Gỡ “{title}” khỏi bot? Các lịch đang chờ của giỏ này sẽ không gửi. "
            "Dữ liệu trên Google Sheets vẫn được giữ.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.commit("", {})

    def apply(self):
        if self.save.isEnabled():
            self.commit(clean_text(self.name.text()), self.selected())

    def commit(self, title, selected):
        try:
            self.panel.save_workbook(self.key, title, selected)
        except (OSError, ValueError) as error:
            self.message(f"Không lưu được giỏ hàng. {error}", CORAL)
            return
        self.accept()
