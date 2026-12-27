import tempfile
import time
import unittest
from contextlib import ExitStack
from pathlib import Path
from threading import Event
from unittest.mock import patch

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QPushButton

from zalo_bot.sheet_webhook import source_tabs
from zalo_bot.ui.main_window import NoticeWindow
from zalo_bot.ui.webhook_dialog import WebhookDialog
from zalo_bot.web.bot import read_books


BASE = "https://docs.google.com/spreadsheets/d/"
INDEX = r"""<title>Bảng tính - Google Drive</title>
<meta property="og:title" content="Giỏ A &amp; B">
<script>
items.push({name: "Căn hộ", url: "link", gid: "0"});
items.push({name: "Shop \x26 Office", gid: "27"});
items.push({name: "Tổng hợp", gid: "44"});
</script>"""
CHECKED = Qt.CheckState.Checked
UNCHECKED = Qt.CheckState.Unchecked


class WorkbookTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        contexts = ExitStack()
        self.addCleanup(contexts.close)
        for name in ("zalo_bot.ui.webhook_dialog.DATA_DIR", "zalo_bot.ui.main_window.DATA_DIR",
                     "zalo_bot.ui.webhook_dialog.APP_DIR"):
            contexts.enter_context(patch(name, self.root))
        contexts.enter_context(patch.object(NoticeWindow, "refresh_account"))
        self.read = contexts.enter_context(patch("zalo_bot.integrations.data_sources.read_html", return_value=INDEX))
        self.window = NoticeWindow()
        self.page = self.window.webhook
        self.panel = self.page.sources
        self.addCleanup(self.close_window)

    def close_window(self):
        for editor in self.panel.findChildren(QDialog):
            editor.reject()
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            self.window.close()
        self.app.processEvents()

    def wait_for(self, predicate):
        until = time.monotonic() + 3
        while not predicate() and time.monotonic() < until:
            QTest.qWait(10)
        self.assertTrue(predicate())

    def editor(self, link=None):
        self.assertTrue(any("Thêm giỏ hàng" in b.text() for b in self.panel.findChildren(QPushButton)))
        (self.panel.edit if link is None else self.panel.add).click()
        dialog = next(d for d in self.panel.findChildren(QDialog) if d.isVisible())
        if link is not None:
            dialog.url.setText(link)
        return dialog

    def test_empty_setup_only_enables_webhook_after_explicit_selection(self):
        self.assertFalse(self.page.toggle.isEnabled())
        self.assertFalse(self.page.live.isEnabled())
        self.assertFalse(self.page.script_button.isEnabled())
        dialog = self.editor("https://example.com/invalid")
        dialog.scan.click()
        self.assertFalse(dialog.save.isEnabled())
        self.assertFalse(self.panel.source_path.exists())
        dialog.url.setText(BASE + "alpha/edit?usp=sharing")
        self.wait_for(lambda: dialog.sheets.count() == 3)
        self.assertEqual(dialog.name.text(), "Giỏ A & B")
        self.assertEqual(dialog.sheets.item(1).text(), "Shop & Office")
        self.assertFalse(dialog.save.isEnabled())
        self.assertFalse(self.panel.files)
        dialog.sheets.item(0).setCheckState(CHECKED)
        dialog.sheets.item(1).setCheckState(CHECKED)
        dialog.save.click()
        self.assertTrue(self.page.toggle.isEnabled())
        self.assertTrue(self.page.live.isEnabled())
        self.assertFalse(self.page.live.isChecked())
        self.assertTrue(self.page.script_button.isEnabled())
        self.assertEqual(source_tabs(self.panel.source_path.read_text("utf-8")), (("alpha", "0"), ("alpha", "27")))
        restored = WebhookDialog(self.window).sources
        self.assertIn("Giỏ A & B", restored.tabs.tabText(0).replace("&&", "&"))
        self.assertIn("Giỏ A & B", restored.routes()[0])
        self.assertEqual(restored.sheets.item(1, 0).text(), "Shop & Office")
        self.assertEqual(restored.files, {"alpha": ["0", "27"]})

    def test_clicking_a_sheet_name_selects_it_and_shows_its_new_route(self):
        self.panel.set_urls(BASE + "alpha/edit?gid=0\n" + BASE + "beta/edit?gid=0")
        self.window.open_webhook()
        self.window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        self.window.show()
        dialog = self.editor("https://docs.google.com/spreadsheets/u/1/d/gamma/edit?gid=27")
        self.wait_for(lambda: dialog.sheets.count() == 3)
        sheets = dialog.sheets
        center = sheets.visualItemRect(sheets.item(1)).center()
        for state in (CHECKED, UNCHECKED, CHECKED):
            QTest.mouseClick(sheets.viewport(), Qt.MouseButton.LeftButton, pos=center)
            self.assertEqual(sheets.item(1).checkState(), state)
            self.assertEqual(dialog.save.isEnabled(), state == CHECKED)
        dialog.save.click()
        self.app.processEvents()
        self.assertEqual(self.panel.files["gamma"], ["27"])
        self.assertEqual(self.panel.current_file(), "gamma")
        routes = self.page.routes
        self.assertTrue(routes.viewport().rect().contains(routes.visualItemRect(routes.item(2)).center()))

    def test_retry_keeps_draft_checks_and_discloses_missing_saved_sheets(self):
        self.panel.set_urls(BASE + "alpha/edit?gid=27\n" + BASE + "alpha/edit?gid=89")
        dialog = self.editor()
        self.wait_for(lambda: dialog.sheets.count() == 4)
        self.assertIn("Không thấy", dialog.sheets.item(3).text())
        self.assertEqual(dialog.sheets.item(3).checkState(), CHECKED)
        dialog.sheets.item(0).setCheckState(CHECKED)
        dialog.sheets.item(1).setCheckState(UNCHECKED)
        self.read.return_value = INDEX.replace("Tổng hợp", "Đổi tên")
        dialog.scan.click()
        self.wait_for(lambda: dialog.scan.isEnabled())
        self.assertEqual(dialog.sheets.item(2).text(), "Đổi tên")
        dialog.save.click()
        self.assertEqual(self.panel.files, {"alpha": ["0", "89"]})
        self.assertEqual(self.panel.sheets.item(1, 0).text(), "Sheet 89")

    def test_failed_rescan_never_offers_previously_unchecked_sheets_as_saved(self):
        self.panel.set_urls(BASE + "alpha/edit?gid=27")
        dialog = self.editor()
        self.wait_for(lambda: dialog.sheets.count() == 3)
        self.read.return_value = "<html><title>Sign in</title></html>"
        dialog.scan.click()
        self.wait_for(lambda: dialog.scan.isEnabled())
        self.assertEqual(dialog.sheets.count(), 1)
        self.assertEqual(dialog.sheets.item(0).checkState(), CHECKED)
        self.assertEqual(dialog.sheets.item(0).text(), "Shop & Office")

    def test_duplicate_workbook_edits_only_its_tabs_and_keeps_groups_by_file_id(self):
        self.panel.set_urls(BASE + "alpha/edit?gid=0\n" + BASE + "beta/edit?gid=0")
        self.panel.group.setEditText("Nhóm A")
        self.panel.tabs.setCurrentIndex(1)
        self.panel.group.setEditText("Nhóm B")
        self.panel.save.click()
        self.page.live.setChecked(True)
        dialog = self.editor(BASE + "alpha/edit#gid=44")
        self.wait_for(lambda: dialog.sheets.count() == 3)
        self.assertEqual([dialog.sheets.item(i).checkState() for i in range(3)], [CHECKED, UNCHECKED, UNCHECKED])
        dialog.sheets.item(0).setCheckState(UNCHECKED)
        dialog.sheets.item(1).setCheckState(CHECKED)
        dialog.name.setText("Giỏ mới")
        dialog.save.click()
        self.assertFalse(self.page.live.isChecked())
        self.assertEqual(self.panel.current_file(), "alpha")
        self.assertEqual(self.panel.files, {"alpha": ["27"], "beta": ["0"]})
        self.assertIn("Giỏ mới → Nhóm A", self.panel.routes())
        restored = WebhookDialog(self.window).sources
        self.assertEqual(restored.groups, {"alpha": "Nhóm A", "beta": "Nhóm B"})
        with patch.object(QApplication, "clipboard") as clipboard:
            self.page.copy_script()
            script = clipboard.return_value.setText.call_args.args[0]
            self.assertIn("const TAB_ID = '27';", script)
            self.assertIn('const OTHER_TABS = [["beta", "0"]];', script)

    def test_multiple_groups_can_be_checked_removed_and_shared_with_web(self):
        urls = BASE + "alpha/edit?gid=0\n" + BASE + "beta/edit?gid=0"
        self.panel.source_path.write_text(urls, encoding="utf-8")
        self.panel.set_urls(urls)
        self.panel.group.setEditText("Nội bộ")
        self.assertTrue(any("Thêm nhóm nhận" in b.text() for b in self.panel.findChildren(QPushButton)))
        self.panel.add_group.click()
        second, check, _ = self.panel.group_rows[1]
        second.setEditText("nội   bộ")
        with patch.object(QMessageBox, "warning") as warning:
            self.panel.save.click()
            warning.assert_called_once()
        self.assertFalse(self.panel.groups_path.exists())
        second.setEditText("  Đối tác F1 ")
        with (patch.object(NoticeWindow, "start") as start,
              patch("zalo_bot.ui.source_panel.run_zalo", return_value="Đã xác nhận") as lookup):
            check.click()
            _, work, done, _ = start.call_args.args
            done(work())
            lookup.assert_called_once_with(group="Đối tác F1")
        self.panel.tabs.setCurrentIndex(1)
        self.panel.group.setEditText("Khác")
        self.panel.save.click()
        self.assertEqual(read_books(self.root, self.root)["alpha"]["group"], ["Nội bộ", "Đối tác F1"])
        restored = WebhookDialog(self.window).sources
        self.assertEqual([r[0].currentText() for r in restored.group_rows], ["Nội bộ", "Đối tác F1"])
        self.assertIn("Đối tác F1", restored.routes()[0])
        restored.group_rows[0][2].click()
        restored.save.click()
        self.assertEqual(read_books(self.root, self.root)["alpha"]["group"], "Đối tác F1")
        self.assertEqual(restored.groups["beta"], "Khác")

    def test_scan_failure_does_not_replace_existing_permissions(self):
        self.panel.set_urls(BASE + "alpha/edit?gid=27")
        self.read.side_effect = ValueError("Thiếu quyền xem")
        dialog = self.editor()
        self.wait_for(lambda: "quyền xem" in dialog.status.text())
        self.assertEqual(dialog.sheets.count(), 1)
        self.assertEqual(dialog.sheets.item(0).checkState(), CHECKED)
        self.read.side_effect = None
        dialog.scan.click()
        self.wait_for(lambda: dialog.sheets.count() == 3)
        self.assertEqual(dialog.sheets.item(1).checkState(), CHECKED)
        dialog.sheets.item(2).setCheckState(CHECKED)
        dialog.reject()
        self.assertEqual(self.panel.files, {"alpha": ["27"]})
        self.assertFalse(self.panel.source_path.exists())

    def test_outdated_scan_cannot_authorize_tabs_in_another_workbook(self):
        started, release = Event(), Event()

        def index(url):
            if url == BASE + "alpha/htmlview":
                started.set()
                release.wait(3)
                return INDEX
            if url == BASE + "beta/htmlview":
                return '<title>Giỏ B - Google Drive</title><script>items.push({name: "B", gid: "7"});</script>'
            raise ValueError("Sai đường dẫn")

        self.read.side_effect = index
        dialog = self.editor(BASE + "alpha/edit#gid=27")
        self.wait_for(started.is_set)
        dialog.url.setText(BASE + "beta/edit")
        release.set()
        self.wait_for(lambda: dialog.sheets.count() == 1)
        self.assertEqual(dialog.name.text(), "Giỏ B")
        self.assertFalse(dialog.save.isEnabled())
        dialog.sheets.item(0).setCheckState(CHECKED)
        dialog.save.click()
        self.assertEqual(self.panel.files, {"beta": ["7"]})

    def test_removing_last_workbook_does_not_restore_bundled_defaults(self):
        app_dir = self.root / "bundle"
        app_dir.mkdir()
        (app_dir / "webhook-tabs.txt").write_text(BASE + "alpha/edit?gid=0", encoding="utf-8")
        self.panel.set_urls(BASE + "alpha/edit?gid=0")
        dialog = self.editor()
        self.wait_for(lambda: dialog.sheets.count() == 3)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            dialog.remove.click()
        self.assertFalse(self.page.toggle.isEnabled())
        with patch("zalo_bot.ui.webhook_dialog.APP_DIR", app_dir):
            restored = WebhookDialog(self.window)
            self.assertFalse(restored.sources.files)
            self.assertFalse(restored.live.isEnabled())
