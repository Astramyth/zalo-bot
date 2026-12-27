"""Choose a configured workbook and manage its Zalo destination."""
import json

from PySide6.QtCore import QSignalBlocker, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QHeaderView, QMessageBox, QScrollArea, QTabBar, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

from zalo_bot.daily_notice import TEST_GROUP
from zalo_bot.integrations.data_sources import clean_text
from zalo_bot.integrations.zalo_web import run_zalo
from zalo_bot.sheet_webhook import group_names, normalize_groups, source_tabs
from zalo_bot.ui.dashboard import vn
from zalo_bot.ui.design import MINT, MUTED, ComboBox, action, caption, icon
from zalo_bot.ui.workbook_dialog import WorkbookDialog
from zalo_bot.workbooks import project, saved_urls, workbook_urls, write_settings


class SourcePanel(QFrame):
    routes_changed = Signal()

    def __init__(self, webhook, directory, app_dir):
        super().__init__()
        self.webhook = webhook
        self.source_path = directory / "webhook-tabs.txt"
        self.names_path = directory / "webhook-sheet-names.json"
        self.names = {}
        self.groups_path = directory / "webhook-groups.json"
        self.saved = {}
        self.groups = {}
        self.files = {}
        self.urls = ""
        self.separate = False
        self.setProperty("panel", True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 18)
        layout.setSpacing(10)
        heading = QHBoxLayout()
        heading.addWidget(caption("Giỏ hàng", "section"), 1)
        self.edit = action("Chọn sheet", lambda: self.open_workbook(self.current_file()), "link")
        self.add = action("Thêm giỏ hàng", lambda: self.open_workbook(), "link", "plus")
        heading.addWidget(self.edit)
        heading.addWidget(self.add)
        layout.addLayout(heading)

        self.tabs = QTabBar()
        self.tabs.setAccessibleName("Nguồn Google Sheets")
        self.tabs.setExpanding(False)
        self.tabs.setUsesScrollButtons(True)
        self.tabs.setElideMode(Qt.TextElideMode.ElideNone)
        self.tabs.setDrawBase(False)
        self.tabs.currentChanged.connect(self.select_source)
        layout.addWidget(self.tabs)

        self.sheets = QTableWidget(0, 3)
        self.sheets.setAccessibleName("Sheet được phép đăng của nguồn đã chọn")
        self.sheets.setHorizontalHeaderLabels(["Sheet được phép đăng", "Lần nhận cuối", ""])
        self.sheets.verticalHeader().hide()
        self.sheets.verticalHeader().setDefaultSectionSize(44)
        self.sheets.setShowGrid(False)
        self.sheets.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.sheets.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.sheets.setWordWrap(False)
        header = self.sheets.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.sheets.setColumnWidth(1, 122)
        self.sheets.setColumnWidth(2, 62)
        self.sheets.setMinimumHeight(170)
        layout.addWidget(self.sheets, 1)
        self.empty = caption("Chọn “Thêm giỏ hàng” và dán một liên kết Google Sheets để bắt đầu.")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setWordWrap(True)
        layout.addWidget(self.empty, 1)

        row = QHBoxLayout()
        self.group_label = caption("Nhóm nhận", "field")
        self.add_group = action("Thêm nhóm nhận", self.append_group, "link", "plus")
        self.save = action("Lưu nhóm", self.save_groups)
        self.save.setToolTip("Lưu nhóm của tất cả nguồn trên máy này")
        row.addWidget(self.group_label, 1)
        row.addWidget(self.add_group)
        row.addWidget(self.save)
        layout.addLayout(row)
        self.group_rows = []
        self.group_area = QScrollArea()
        self.group_area.setStyleSheet("QScrollArea { background: white; }")
        self.group_area.setFrameShape(QFrame.Shape.NoFrame)
        self.group_area.setWidgetResizable(True)
        layout.addWidget(self.group_area)
        self.hint = caption("", "small")
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)

        self.load_groups()
        self.load_names()
        try:
            self.set_urls(saved_urls(directory, app_dir))
            self.saved = {key: name for key, name in self.saved.items() if key in self.files}
        except (OSError, ValueError) as exc:
            self.empty.setText(f"{exc}\nChọn “Thêm giỏ hàng” để cấu hình lại.")
            self.select_source()

    def load_names(self):
        if not self.names_path.is_file():
            return
        try:
            data = json.loads(self.names_path.read_text(encoding="utf-8-sig"))
            for key, info in data.items():
                title, names = info["title"], info["sheets"]
                if isinstance(title, str) and isinstance(names, dict) and all(isinstance(n, str) for n in names.values()):
                    self.names[key] = info
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            self.webhook.logs.appendPlainText("Không đọc được tên giỏ hàng. Chọn sheet để quét lại tên.")

    def source_info(self, key):
        if key in self.names:
            info = self.names[key]
            return info["title"], info["sheets"]
        return project(key)

    def load_groups(self):
        if not self.groups_path.is_file():
            return
        try:
            settings = json.loads(self.groups_path.read_text(encoding="utf-8-sig"))
            groups = settings["groups"]
            if type(settings["separate"]) is not bool or not isinstance(groups, dict):
                raise ValueError
            self.separate = settings["separate"]
            if self.separate:
                self.saved = {key: normalize_groups(value) for key, value in groups.items()}
        except (OSError, ValueError, KeyError, TypeError):
            self.separate = True
            self.webhook.logs.appendPlainText("Không đọc được webhook-groups.json. Nhập lại nhóm cho từng nguồn.")

    def set_urls(self, urls, current=None):
        files = {}
        if urls:
            for key, gid in source_tabs(urls):
                files.setdefault(key, []).append(gid)
        current = current or self.current_file()
        self.urls = urls
        self.files = files
        self.groups = {key: self.groups.get(key, self.saved.get(key, "")) for key in files}
        with QSignalBlocker(self.tabs):
            while self.tabs.count():
                self.tabs.removeTab(0)
            for key, gids in files.items():
                title, _ = self.source_info(key)
                label = title[:24] + "…" if len(title) > 25 else title
                index = self.tabs.addTab(f"{label.replace('&', '&&')}  ({len(gids)})")
                self.tabs.setTabData(index, key)
                self.tabs.setTabToolTip(index, f"{title} · {len(gids)} sheet\n{key}")
                if key == current:
                    self.tabs.setCurrentIndex(index)
        self.select_source()
        self.routes_changed.emit()

    def current_file(self):
        return self.tabs.tabData(self.tabs.currentIndex())

    def select_source(self):
        key = self.current_file()
        self.empty.setVisible(not key)
        for widget in (self.edit, self.tabs, self.sheets, self.group_label, self.group_area,
                       self.add_group, self.save, self.hint):
            widget.setVisible(bool(key))
        if not key:
            return
        _, names = self.source_info(key)
        self.show_groups(group_names(self.groups[key]))
        for row in range(len(self.files[key]), self.sheets.rowCount()):
            self.sheets.cellWidget(row, 2).hide()
        self.sheets.setRowCount(len(self.files[key]))
        for row, gid in enumerate(self.files[key]):
            name = names.get(gid, f"Sheet {gid}")
            url = f"https://docs.google.com/spreadsheets/d/{key}/edit#gid={gid}"
            item = QTableWidgetItem(icon("sheet", MINT), name)
            item.setToolTip(f"{name}\n{url}")
            self.sheets.setItem(row, 0, item)
            stamp = QTableWidgetItem()
            stamp.setForeground(QColor(MUTED))
            self.sheets.setItem(row, 1, stamp)
            button = self.sheets.cellWidget(row, 2)
            if button is None:
                button = action("Mở", self.open_sheet, "link", "external")
                self.sheets.setCellWidget(row, 2, button)
            button.setProperty("url", url)
            button.setAccessibleName(f"Mở {name} trong Google Sheets")
            button.setToolTip(url)
        self.refresh_contacts()
        self.update_controls()
        self.show_hint()

    def open_sheet(self):
        url = QUrl(self.sender().property("url"))
        if not QDesktopServices.openUrl(url):
            self.webhook.logs.appendPlainText("Không mở được liên kết. Kiểm tra trình duyệt mặc định.")

    def refresh_contacts(self):
        key = self.current_file()
        bot = self.webhook.bot
        for row, gid in enumerate(self.files.get(key, ())):
            stamp = bot.contacts.get((key, gid)) if bot else None
            self.sheets.item(row, 1).setText(vn(stamp, "%d/%m %H:%M") if stamp else "Chưa nhận" if bot else "—")

    def show_groups(self, names):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.group_rows = []
        options = dict.fromkeys(name for value in (*self.saved.values(), *self.groups.values(), TEST_GROUP)
                                for name in group_names(value) if name)
        for index, name in enumerate(names):
            row = QHBoxLayout()
            field = ComboBox()
            field.setEditable(True)
            field.setInsertPolicy(ComboBox.InsertPolicy.NoInsert)
            field.setCompleter(None)
            field.lineEdit().setPlaceholderText("Nhập hoặc chọn tên nhóm Zalo")
            field.lineEdit().setMaxLength(200)
            field.setSizeAdjustPolicy(ComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            field.setAccessibleName(f"Nhóm Zalo {index + 1}")
            field.addItems(list(options))
            field.setCurrentIndex(-1)
            field.setEditText(name)
            field.setToolTip(name)
            field.editTextChanged.connect(field.setToolTip)
            field.editTextChanged.connect(self.change_group)
            check = action("Kiểm tra", lambda _, f=field: self.check_group(clean_text(f.currentText())))
            check.setAccessibleName(f"Kiểm tra nhóm {index + 1}")
            check.setToolTip("Tìm đúng nhóm trên Zalo Web, không gửi tin")
            remove = action("Xóa", lambda _, i=index: self.remove_group(i), "link")
            remove.setAccessibleName(f"Xóa nhóm {index + 1}")
            row.addWidget(field, 1)
            row.addWidget(check)
            row.addWidget(remove)
            layout.addLayout(row)
            self.group_rows.append((field, check, remove))
        self.group, self.check, _ = self.group_rows[0]
        self.group_label.setBuddy(self.group)
        self.group_area.setWidget(widget)
        widget.setAutoFillBackground(False)
        self.group_area.setFixedHeight(min(2, len(names)) * 44)

    def append_group(self):
        self.show_groups([*group_names(self.groups[self.current_file()]), ""])
        self.change_group()
        field = self.group_rows[-1][0]
        field.setFocus()
        self.group_area.ensureWidgetVisible(field)

    def remove_group(self, index):
        names = list(group_names(self.groups[self.current_file()]))
        names.pop(index)
        self.show_groups(names or [""])
        self.change_group()
        self.group_rows[min(index, len(self.group_rows)-1)][0].setFocus()

    def change_group(self):
        names = [clean_text(field.currentText()) for field, _, _ in self.group_rows]
        self.groups[self.current_file()] = names[0] if len(names) == 1 else names
        self.update_controls()
        self.show_hint()
        self.routes_changed.emit()

    def show_hint(self):
        key = self.current_file()
        if self.webhook.bot:
            text = "Dừng webhook để đổi nhóm nhận."
        elif self.groups.get(key) != self.saved.get(key, ""):
            text = "Nhóm của nguồn này chưa được lưu."
        else:
            text = "Dùng đúng tên nhóm trên Zalo. Kiểm tra nhóm sẽ không gửi tin."
        self.hint.setText(text)

    def update_controls(self):
        editable = not self.webhook.bot
        if self.group_rows:
            self.group_area.widget().setEnabled(editable)
        self.edit.setEnabled(editable)
        self.add.setEnabled(editable)
        self.add_group.setEnabled(editable and all(field.currentText().strip() for field, _, _ in self.group_rows))
        for field, check, _ in self.group_rows:
            check.setEnabled(self.webhook.owner.future is None and bool(field.currentText().strip()))
        self.save.setEnabled(editable and self.has_changes())

    def has_changes(self):
        return any(name != self.saved.get(key, "") for key, name in self.groups.items())

    def check_group(self, group):
        key = self.current_file()
        self.hint.setText("Đang tìm nhóm trên Zalo Web…")

        def result(text):
            self.webhook.logs.appendPlainText(f"{self.source_info(key)[0]} · {text}")
            if self.current_file() == key and group in group_names(self.groups[key]) and not self.webhook.bot:
                self.hint.setText(str(text))

        self.webhook.owner.start(f"Đang kiểm tra nhóm “{group}”…", lambda: run_zalo(group=group),
                                 result, lambda error: result(str(error).splitlines()[0] if str(error) else "Lỗi Zalo"))

    def persist_groups(self):
        data = {"separate": True, "groups": {key: normalize_groups(value) for key, value in self.groups.items()}}
        write_settings(self.groups_path, json.dumps(data, ensure_ascii=False, indent=2))
        self.separate = True
        self.saved = self.groups.copy()
        self.update_controls()

    def save_groups(self):
        try:
            self.persist_groups()
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Không lưu được nhóm", str(error))
            return
        self.hint.setText("Đã lưu nhóm nhận cho các nguồn trên máy này.")
        self.webhook.logs.appendPlainText("Đã lưu nhóm nhận.\n" + "\n".join(self.routes()))

    def routes(self):
        routes = []
        for key, group in self.groups.items():
            names = group_names(group)
            title = self.source_info(key)[0]
            if len(names) == 1:
                routes.append(f"{title} → {names[0] or 'Chưa chọn nhóm'}")
            else:
                routes.append(f"{title} → {len(names)} nhóm" + "".join(f"\n    • {name}" for name in names))
        return routes

    def open_workbook(self, key=None):
        dialog = WorkbookDialog(self, key)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.open()

    def save_workbook(self, key, title, selected):
        files = self.files.copy()
        names = self.names.copy()
        if selected:
            files[key] = list(selected)
            names[key] = {"title": title, "sheets": selected}
        else:
            del files[key]
            names.pop(key, None)
        # Preserve the per-tab allowlist used by the webhook and older installations.
        urls = workbook_urls(files)
        if urls:
            source_tabs(urls)
        write_settings(self.source_path, urls)
        self.names = names
        try:
            write_settings(self.names_path, json.dumps(names, ensure_ascii=False, indent=2))
        except OSError:
            self.webhook.logs.appendPlainText("Đã lưu quyền đăng nhưng không lưu được tên giỏ hàng và sheet.")
        if not selected:
            self.saved.pop(key, None)
        changed = files != self.files
        self.webhook.live.setChecked(False)
        self.set_urls(urls, key)
        if changed:
            self.webhook.logs.appendPlainText("Đã thay đổi sheet được phép đăng. Kiểm tra lịch chờ và cập nhật Apps Script.")
