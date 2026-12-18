import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from zalo_bot.activity import Entry, manual_result, snapshot
from zalo_bot.schedules import VIETNAM, init_schedules


class DashboardTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "ledger.sqlite3"
        self.now = int(datetime(2026, 12, 15, 0, 2, tzinfo=VIETNAM).timestamp())

    def test_empty_does_not_create_database(self):
        data = snapshot(self.path, self.now, 300, 12)
        self.assertFalse(self.path.exists())
        self.assertEqual(data.pending, 0)
        self.assertFalse(data.recent)
        self.assertEqual(len(data.series), 12)

    def test_periods_midnight_and_scheduled_join(self):
        now = self.now
        with closing(sqlite3.connect(self.path)) as db, db:
            init_schedules(db)
            db.execute("CREATE TABLE jobs(id, unit, target, created, state, detail, live)")
            db.executemany("INSERT INTO jobs VALUES (?, 'A1', 'Group', ?, ?, '', ?)", [
                ("yesterday", now-121, "SENT", 1),
                ("today", now-120, "SENT", 1),
                ("uncertain", now-112, "REVIEW", 1),
                ("trial", now-110, "TESTED", 0),
                ("trial-error", now-100, "ERROR", 0),
            ])
            db.executemany("""INSERT INTO schedules VALUES
                            (?, 'a/1','Tab',1,?,'Group',1,0,?,?,'',?)""", [
                ("today", "A1", None, "DISPATCHED", now),
                ("later", "A2", None, "PLANNED", now),
                ("cancel", "A3", 0, "PLANNED", now),
                ("late", "A4", None, "MISSED", now),
            ])
        with patch("time.time", return_value=now):
            manual_result(self.path, "A5", "Group", "SENT", "Sent")
        data = snapshot(self.path, now, 86400, 7)
        self.assertEqual(data.pending, 1)
        self.assertEqual(data.totals, {"SENT": 2, "REVIEW": 1, "ERROR": 1})
        self.assertEqual(data.series[-1], (now-120, data.totals))
        self.assertEqual(data.series[-2][1], {"SENT": 1})
        self.assertEqual([e.channel for e in data.recent if e.created == now-120], ["Hẹn giờ"])
        self.assertEqual(len(data.recent), 9)

    def test_history_limit_does_not_truncate_counts(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE jobs(id, unit, target, created, state, detail, live)")
            db.executemany("INSERT INTO jobs VALUES (?, 'A', 'G', ?, 'SENT', '', 1)",
                           [(i, self.now) for i in range(501)])
        data = snapshot(self.path, self.now, 3600, 24)
        self.assertEqual(len(data.recent), 500)
        self.assertEqual(data.totals["SENT"], 501)

    def test_navigation_filters_and_detail(self):
        from PySide6.QtWidgets import QApplication
        from zalo_bot.ui.main_window import NoticeWindow
        app = QApplication.instance() or QApplication([])
        with (patch.object(NoticeWindow, "refresh_account"),
              patch("zalo_bot.ui.main_window.DATA_DIR", self.path.parent),
              patch("zalo_bot.ui.webhook_dialog.DATA_DIR", self.path.parent)):
            window = NoticeWindow()
            try:
                self.assertIs(window.pages.currentWidget(), window.dashboard)
                window.open_webhook()
                self.assertIs(window.pages.currentWidget(), window.webhook)
                self.assertFalse(window.webhook.live.isChecked())
                self.assertEqual(window.titles, ["Tổng quan", "Lịch đăng bài", "Nhật ký", "Kết nối"])
                self.assertEqual(window.pages.count(), 4)
                window.view_metric(3)
                self.assertIs(window.pages.currentWidget(), window.schedules)
                self.assertEqual(window.schedules.filter.currentIndex(), 1)
                page = window.activity
                events = [Entry(self.now, state, code, "Team", "Hẹn giờ", "reason", True)
                          for code, state in [("A1", "SENT"), ("B2", "REVIEW"), ("B3", "ERROR")]]
                page.set_entries(events)
                window.open_activity(events[1])
                self.assertIn("Cần kiểm tra", page.detail.text())
                page.search.setText("b")
                self.assertEqual(page.table.model.rows, events[1:])
                page.filter.setCurrentText("Lỗi")
                self.assertEqual(page.table.model.rows, events[2:])
                page.channel.setCurrentText("Thủ công")
                self.assertFalse(page.table.model.rows)
            finally:
                window.close()
                app.processEvents()
