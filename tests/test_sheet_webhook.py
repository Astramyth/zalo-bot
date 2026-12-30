import hmac
import json
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, ProxyHandler, build_opener
from uuid import uuid4

from zalo_bot.activity import snapshot
from zalo_bot.integrations.zalo_web import ZaloGroupError
from zalo_bot.paths import SCRIPT_PATH
from zalo_bot.schedules import change_schedule, list_schedules, local_time
from zalo_bot.sheet_webhook import PATH, Webhook, report_from_row, secret_key


ROW = dict(unit="VK4-83", project="Bạch Vân", kind="BTSL", area="120.5", building="215",
           price="9350590123", photo="https://drive.google.com/drive/folders/example",
           stock="", blocked="no")
URL = "https://docs.google.com/spreadsheets/d/example/edit?gid=123"
TWO_FILES = "\n".join((URL, URL.replace("123", "456"), URL.replace("example", "other")))


class WebhookTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(self.executor.shutdown)
        self.sender = self.enter_patch("zalo_bot.sheet_webhook.run_zalo")
        self.photos = self.enter_patch("zalo_bot.sheet_webhook.fetch_project_photos")
        self.sample = self.root / "sample.jpg"
        self.sample.write_bytes(b"sample")
        self.photos.return_value = (self.sample,)
        self.logs = []
        self.start_hook(URL, "Test only", False)
        self.job = str(uuid4())

    def start_hook(self, urls, groups, live):
        if hasattr(self, "hook"):
            self.hook.stop()
        self.hook = Webhook(self.root, urls, groups, live, self.executor, self.logs.append)
        self.hook.start(0)
        self.addCleanup(self.hook.stop)
        self.endpoint = f"http://127.0.0.1:{self.hook.port}{PATH}"

    def enter_patch(self, name):
        p = patch(name)
        self.addCleanup(p.stop)
        return p.start()

    def request(self, action="POST_UNIT", **changes):
        data = dict(action=action, timestamp=int(time.time()), requestId=self.job, live=self.hook.live,
                    spreadsheetId="example", gid="123", row=ROW)
        key = changes.pop("key", self.hook.key)
        data.update(changes)
        raw = json.dumps(data, ensure_ascii=False).encode()
        return self.send(raw, hmac.digest(key, raw, "sha256").hex())

    def send(self, body, signature):
        req = Request(self.endpoint, data=body, headers={"Content-Type": "application/json",
                                                       "X-Bot-Signature": signature})
        try:
            with build_opener(ProxyHandler({})).open(req, timeout=4) as result:
                return result.status, json.load(result)
        except HTTPError as exc:
            exc.close()
            return exc.code, {}

    def wait_for(self, expected, **source):
        for _ in range(100):
            state = self.request("STATUS", **source)[1].get("state")
            if state == expected:
                return
            time.sleep(.02)
        self.fail(f"{state} != {expected}")

    def test_hmac_source_timestamp_and_mode(self):
        self.assertEqual(secret_key(self.root).encode(), self.hook.key)
        self.assertEqual(self.request("PING", gid="124")[0], 403)
        self.assertIsNone(self.hook.last_contact)
        self.assertEqual(self.request("PING")[1], {"state": "OK", "live": False})
        self.assertEqual(self.hook.contacts, {("example", "123"): self.hook.last_contact})
        self.assertIsNotNone(self.hook.last_contact)
        for changes, code in [({"key": b"wrong"}, 401), ({"gid": "124"}, 403), ({"live": True}, 403),
                              ({"spreadsheetId": "original"}, 403), ({"timestamp": 1}, 401)]:
            self.assertEqual(self.request(**changes)[0], code)
        self.assertEqual(self.request("STATUS")[0], 404)
        self.assertEqual(self.send(b"x"*8200, "0"*64)[0], 413)

    def test_dry_run_idempotent(self):
        self.assertEqual(self.request()[0], 202)
        self.wait_for("TESTED")
        self.assertEqual(self.request()[1]["state"], "TESTED")
        self.assertEqual(self.request(row=dict(ROW, unit="VK4-88"))[0], 409)
        self.assertIn("9,351 tỷ", self.logs[0])
        self.photos.assert_not_called()
        self.sender.assert_not_called()

    def test_schedule_restart_change_and_cancel_from_desktop(self):
        due = int(time.time()//60 + 10) * 60
        plan = dict(unit=ROW["unit"], due=due, tab="GHC", index=5)
        self.assertEqual(self.request("PLAN", row=plan)[1]["state"], "PLANNED")
        self.assertEqual(self.request("PLAN", row=plan, requestId=str(uuid4()))[1]["state"], "ERROR")
        self.assertEqual(self.request(planDue=due)[0], 409)
        self.hook.stop()
        self.hook.start(0)
        self.endpoint = f"http://127.0.0.1:{self.hook.port}{PATH}"
        self.assertEqual(self.request("POLL")[1], {"active": 1, "plans": []})
        database = self.hook.database
        item, = list_schedules(database)
        self.assertEqual(item["status"], "PLANNED")
        change_schedule(database, item, due+600)
        self.assertEqual(self.request("POLL")[1]["plans"][0]["wanted"], due+600)
        self.request("PLAN", row=dict(plan, due=due+600))
        with self.assertRaises(ValueError):
            change_schedule(database, item, 0)
        change_schedule(database, list_schedules(database)[0], 0)
        self.assertEqual(self.request("POLL")[1]["plans"][0]["wanted"], 0)
        self.request("CLOSE_PLAN", row={"state":"CANCELLED", "detail":"Đã hủy"})
        self.assertEqual(self.request("POLL")[1]["active"], 0)
        self.assertEqual(self.request(planDue=due+600)[0], 409)
        self.sender.assert_not_called()

    def test_schedule_due_batch_rechecks_current_data(self):
        due = int(time.time()//60 + 2) * 60
        first, second = self.job, str(uuid4())
        for key, code in [(first, ROW["unit"]), (second, "SV6-33")]:
            self.request("PLAN", requestId=key, row=dict(unit=code, due=due, tab="GHC", index=5))
        with patch("time.time", return_value=due+10):
            self.assertEqual({p["id"] for p in self.request("POLL")[1]["plans"]}, {first, second})
            self.assertEqual(self.request(planDue=due, row=dict(ROW, blocked="yes"))[1]["state"], "ERROR")
            self.request("CLOSE_PLAN", row=dict(state="ERROR", detail="Đã bán"))
            self.job = second
            updated = dict(ROW, unit="SV6-33", promotion="Ưu đãi mới", price="1000000")
            self.assertEqual(self.request(row=updated, planDue=due)[0], 202)
            self.wait_for("TESTED")
            self.assertIn("Ưu đãi mới", self.logs[0])
            self.assertIn("0,001 tỷ", self.logs[0])
            self.assertEqual(self.request("POLL", requestId=str(uuid4()))[1]["active"], 0)
            self.assertEqual(self.request(row=updated, planDue=due)[1]["state"], "TESTED")
        self.sender.assert_not_called()

    def test_missed_schedule_is_not_replayed(self):
        due = int(time.time()//60 + 3) * 60
        self.request("PLAN", row=dict(unit=ROW["unit"], due=due, tab="GHC", index=5))
        self.hook.started_at = due+5
        with patch("time.time", return_value=due+15):
            self.assertEqual(self.request("POLL")[1]["plans"][0]["state"], "EXPIRED")
            self.assertEqual(self.request(planDue=due)[0], 409)
            self.assertEqual(self.request()[0], 409)
        self.sender.assert_not_called()

    def test_schedule_page_display(self):
        from PySide6.QtWidgets import QApplication
        from zalo_bot.ui.schedule_page import SchedulePage
        app = QApplication.instance() or QApplication([])
        page = SchedulePage(self.hook.database)
        due = int(time.time()//60 + 2) * 60
        self.request("PLAN", row=dict(unit=ROW["unit"], due=due, tab="GHC", index=5))
        page.refresh()
        page.table.selectRow(0)
        self.assertEqual(page.table.item(0,0).text(), local_time(due))
        self.assertTrue(page.edit_button.isEnabled())
        page.change(page.selected(), 0)
        self.assertFalse(page.edit_button.isEnabled())
        self.assertEqual(page.table.item(0,3).text(), "Chờ hủy")
        page.close()
        app.processEvents()

    def test_allowlisted_file_and_gid_pairs_keep_independent_requests(self):
        second = "https://docs.google.com/spreadsheets/d/other/edit?gid=456"
        self.start_hook(URL + "\n" + second + "\n" + URL, "TEST BOT", False)
        self.assertEqual(self.hook.sources, (("example", "123"), ("other", "456")))
        self.assertEqual(self.request("PING", gid="456")[0], 403)
        self.assertEqual(self.request("PING", spreadsheetId="other")[0], 403)
        args = dict(spreadsheetId="other", gid="456")
        self.assertEqual(self.request(**args)[0], 202)
        self.assertEqual(self.request("STATUS")[0], 409)
        self.assertEqual(self.request("CONFIRM")[0], 409)
        self.executor.submit(lambda: None).result(timeout=5)
        self.assertEqual(self.request("STATUS", **args)[1]["state"], "TESTED")
        self.sender.assert_not_called()

    def test_group_per_file_is_required_for_live(self):
        for groups in ({"example": "A"}, {"example": "A", "other": "  "},
                       {"example": "A", "other": []}, {"example": ["A", " "], "other": "B"},
                       {"example": ["A B", "  a   B "], "other": "B"}):
            with self.assertRaises(ValueError):
                Webhook(self.root, TWO_FILES, groups, True, self.executor, self.logs.append)

    def test_one_post_sends_the_same_content_to_each_group_once(self):
        names = ["Nội bộ", "Đối tác, F1", "Nhóm khác"]
        self.start_hook(TWO_FILES, {"example": names, "other": "Đối tác, F1"}, True)
        self.assertEqual(self.hook.destination, "3 nhóm Zalo")
        self.assertEqual(self.request(group="Không được phép")[0], 202)
        self.wait_for("READY")
        self.assertEqual(self.request(requestId=str(uuid4()), spreadsheetId="other")[0], 409)
        self.assertEqual(self.request("CONFIRM", row=dict(ROW, price="999"))[0], 409)
        self.sender.assert_not_called()
        self.request("CONFIRM")
        self.wait_for("SENT")
        for action in ("POST_UNIT", "CONFIRM", "STATUS"):
            result = self.request(action)[1]
            self.assertIn("3/3 nhóm", result["detail"])
            self.assertNotIn("Nội bộ", result["detail"])
        self.photos.assert_called_once()
        self.assertEqual(self.photos.call_args.kwargs["gid"], "123")
        calls = [call.kwargs for call in self.sender.call_args_list]
        self.assertEqual([c["group"] for c in calls], names)
        for call in calls:
            self.assertEqual(call["template"].text, calls[0]["template"].text)
            self.assertEqual(call["photos"], (self.sample,))

    def test_partial_post_keeps_group_results_private_and_does_not_replay(self):
        self.start_hook(URL, {"example": ["Nội bộ", "Đối tác", "Miền Nam"]}, True)
        self.sender.side_effect = [ZaloGroupError("private"), None, RuntimeError("private")]
        self.request()
        self.wait_for("READY")
        self.request("CONFIRM")
        self.wait_for("REVIEW")
        for action in ("POST_UNIT", "CONFIRM", "STATUS"):
            result = self.request(action)[1]
            self.assertIn("1/3 nhóm", result["detail"])
            for private in ("Nội bộ", "Đối tác", "Miền Nam", "private"):
                self.assertNotIn(private, result["detail"])
        entry, = snapshot(self.hook.database, int(time.time()), 3600, 24).recent
        self.assertIn("Nội bộ · Chưa gửi", entry.detail)
        self.assertIn("Đối tác · Đã gửi", entry.detail)
        self.assertIn("Miền Nam · Chưa xác nhận", entry.detail)
        self.assertEqual(self.sender.call_count, 3)

    def test_repeat_after_partial_failure_skips_confirmed_groups_even_after_restart(self):
        groups = {"example": ["Nội bộ", "Đối tác"]}
        self.start_hook(URL, groups, True)
        self.sender.side_effect = [None, ZaloGroupError(), ZaloGroupError(), None, None, None]
        for attempt, state in enumerate(("REVIEW", "REVIEW", "SENT", "SENT")):
            if attempt == 1:
                self.start_hook(URL, groups, True)
            self.job = str(uuid4())
            self.assertEqual(self.request()[0], 202)
            self.wait_for("READY")
            self.request("CONFIRM")
            self.wait_for(state)
            if attempt == 1:
                self.assertEqual([c.kwargs["group"] for c in self.sender.call_args_list],
                                 ["Nội bộ", "Đối tác", "Đối tác"])
        self.assertEqual([c.kwargs["group"] for c in self.sender.call_args_list],
                         ["Nội bộ", "Đối tác", "Đối tác", "Đối tác", "Nội bộ", "Đối tác"])

    def test_retry_checks_the_downloaded_album_before_reusing_a_group_receipt(self):
        groups = {"example": ["Nội bộ", "F1"]}
        images = [self.root / f"{n}.jpg" for n in range(5)]
        for n, image in enumerate(images):
            image.write_bytes(bytes([n]))
        for attempt, count in enumerate((3, 5, 5, 5, 5)):
            self.start_hook(URL, groups, True)
            if attempt == 2:
                images[-1].write_bytes(b"updated")
            if attempt == 3:
                images[1], images[2] = images[2], images[1]
            self.photos.return_value = tuple(images[:count])
            self.sender.reset_mock()
            self.sender.side_effect = [ZaloGroupError(), None] if attempt < 4 else [None]
            self.job = str(uuid4())
            self.request()
            self.wait_for("READY")
            self.request("CONFIRM")
            self.wait_for("REVIEW" if attempt < 4 else "SENT")
            self.assertEqual([c.kwargs["group"] for c in self.sender.call_args_list],
                             ["Nội bộ", "F1"] if attempt < 4 else ["Nội bộ"])
        self.assertIn("5 ảnh vào 2/2 nhóm", self.request("STATUS")[1]["detail"])

    def test_a_changed_row_is_a_new_post_after_partial_failure(self):
        self.start_hook(URL, {"example": ["Nội bộ", "Đối tác"]}, True)
        self.sender.side_effect = [None, ZaloGroupError(), None, None]
        for row, state in [(ROW, "REVIEW"), (dict(ROW, price="9876543210"), "SENT")]:
            self.job = str(uuid4())
            self.request(row=row)
            self.wait_for("READY")
            self.request("CONFIRM", row=row)
            self.wait_for(state)
        self.assertEqual([c.kwargs["group"] for c in self.sender.call_args_list],
                         ["Nội bộ", "Đối tác", "Nội bộ", "Đối tác"])

    def test_legacy_group_receipt_without_an_album_cannot_confirm_five_new_photos(self):
        self.start_hook(URL, {"example": ["Nội bộ", "F1"]}, True)
        self.sender.side_effect = [ZaloGroupError(), None, None, None]
        self.request()
        self.wait_for("READY")
        self.request("CONFIRM")
        self.wait_for("REVIEW")
        db = self.hook.connect()
        try:
            db.execute("DELETE FROM job_albums WHERE job_id=?", (self.job,))
        finally:
            db.close()
        self.job = str(uuid4())
        self.photos.return_value = (self.sample,) * 5
        self.request()
        self.wait_for("READY")
        self.request("CONFIRM")
        self.wait_for("SENT")
        self.assertEqual([(c.kwargs["group"], len(c.kwargs["photos"])) for c in self.sender.call_args_list[-2:]],
                         [("Nội bộ", 5), ("F1", 5)])

    def test_all_groups_fail_before_sending(self):
        self.start_hook(URL, {"example": ["Nội bộ", "Đối tác"]}, True)
        self.sender.side_effect = ZaloGroupError("private")
        self.request()
        self.wait_for("READY")
        self.request("CONFIRM")
        self.wait_for("ERROR")
        self.assertIn("0/2 nhóm", self.request("STATUS")[1]["detail"])
        self.assertEqual(self.sender.call_count, 2)

    def test_shutdown_does_not_start_another_group(self):
        self.start_hook(URL, {"example": ["Nội bộ", "Đối tác"]}, True)
        self.sender.side_effect = lambda **kwargs: setattr(self.hook, "accepting", False)
        self.request()
        self.wait_for("READY")
        self.request("CONFIRM")
        self.executor.submit(lambda: None).result(3)
        entry, = snapshot(self.hook.database, int(time.time()), 3600, 24).recent
        self.assertEqual(entry.state, "REVIEW")
        self.assertIn("Đối tác · Chưa gửi", entry.detail)
        self.sender.assert_called_once()

    def test_schedule_keeps_original_group_list_and_dispatches_once(self):
        groups = {"example": ["Nội bộ", "Đối tác"]}
        self.start_hook(URL, groups, True)
        self.sender.side_effect = [None, ZaloGroupError(), None, None]
        self.request()
        self.wait_for("READY")
        self.request("CONFIRM")
        self.wait_for("REVIEW")
        self.job = str(uuid4())
        due = int(time.time()//60 + 3) * 60
        plan = dict(unit=ROW["unit"], due=due, tab="GHC", index=5)
        self.assertEqual(self.request("PLAN", row=plan)[1]["state"], "PLANNED")
        self.start_hook(URL, {"example": "Nội bộ"}, True)
        with patch("time.time", return_value=due+1):
            self.assertEqual(self.request("POLL")[1]["plans"], [])
            self.assertEqual(self.request(planDue=due)[0], 409)
        self.start_hook(URL, groups, True)
        with patch("time.time", return_value=due+2):
            item, = self.request("POLL")[1]["plans"]
            self.assertNotIn("target", item)
            self.assertEqual(self.request(planDue=due)[0], 202)
            self.wait_for("READY")
            self.request("CONFIRM")
            self.wait_for("SENT")
        self.assertEqual([c.kwargs["group"] for c in self.sender.call_args_list],
                         ["Nội bộ", "Đối tác", "Nội bộ", "Đối tác"])
        self.assertEqual(list_schedules(self.hook.database)[0]["status"], "SENT")

    def test_multi_group_preview_does_not_download_or_post(self):
        self.start_hook(URL, {"example": ["Nội bộ", "Đối tác"]}, False)
        self.request()
        self.wait_for("TESTED")
        self.assertIn("Nội bộ", self.logs[0])
        self.assertIn("Đối tác", self.logs[0])
        self.photos.assert_not_called()
        self.sender.assert_not_called()

    def test_same_unit_in_two_groups_keeps_queued_destinations(self):
        self.start_hook(TWO_FILES, {"example": " A ", "other": "B"}, True)
        first = dict(gid="456")
        second = dict(requestId=str(uuid4()), spreadsheetId="other")
        self.assertEqual(self.request(**first, group="B")[0], 202)
        self.wait_for("READY", **first)
        self.assertEqual(self.request(requestId=str(uuid4()))[0], 409)
        self.assertEqual(self.request(**second, group="A")[0], 202)
        for args in (first, second):
            self.wait_for("READY", **args)
            self.request("CONFIRM", **args)
            self.wait_for("SENT", **args)
        self.assertEqual([call.kwargs["group"] for call in self.sender.call_args_list], ["A", "B"])

    def test_prefetches_only_the_next_post_and_confirms_each_in_turn(self):
        self.start_hook(TWO_FILES, {"example": ["A", "B"], "other": ["C", "D"]}, True)
        first_sending, release, second_loaded = threading.Event(), threading.Event(), threading.Event()
        rows = [dict(ROW, unit=f"VK4-{n}") for n in range(3)]
        requests = [dict(requestId=str(uuid4()), row=row, spreadsheetId="other" if i == 1 else "example")
                    for i, row in enumerate(rows)]
        downloads = []

        def load(report, directory, *args, **kwargs):
            photo = Path(directory) / "photo.jpg"
            photo.write_bytes(report.unit.encode())
            downloads.append(photo)
            if report.unit == "VK4-1":
                second_loaded.set()
            return (photo,)

        def send(group, unit_code, photos, **kwargs):
            if group == "A" and unit_code == "VK4-0":
                first_sending.set()
                release.wait(5)
            self.assertEqual(photos[0].read_bytes(), unit_code.encode())

        self.photos.side_effect, self.sender.side_effect = load, send
        self.request(**requests[0])
        self.wait_for("READY", **requests[0])
        self.request("CONFIRM", **requests[0])
        try:
            self.assertTrue(first_sending.wait(2))
            for args in requests[1:]:
                self.assertEqual(self.request(**args)[0], 202)
            self.assertTrue(second_loaded.wait(2))
            self.assertEqual(self.request("STATUS", **requests[1])[1]["state"], "QUEUED")
            self.assertEqual(len(downloads), 2)
            self.sender.assert_called_once()
        finally:
            release.set()
        for args in requests[1:]:
            self.wait_for("READY", **args)
            self.request("CONFIRM", **args)
        self.executor.submit(lambda: None).result(5)
        self.assertEqual([c.kwargs["group"] for c in self.sender.call_args_list], ["A", "B", "C", "D", "A", "B"])
        for args in requests:
            self.assertEqual(self.request("STATUS", **args)[1]["state"], "SENT")
        self.assertEqual(len(downloads), 3)
        self.assertFalse(any(p.parent.exists() for p in downloads))

    def test_one_poll_for_all_groups_and_no_rerouting_old_plans(self):
        self.start_hook(TWO_FILES, {"example": "A", "other": "B"}, False)
        due = int(time.time()//60 + 3) * 60
        second = dict(requestId=str(uuid4()), spreadsheetId="other")
        for args in ({}, second):
            plan = dict(unit=ROW["unit"], due=due, tab="GHC", index=5)
            self.assertEqual(self.request("PLAN", row=plan, **args)[1]["state"], "PLANNED")
        self.assertEqual({r["target"] for r in list_schedules(self.hook.database)}, {"A", "B"})
        with patch("time.time", return_value=due+1):
            plans = self.request("POLL")[1]["plans"]
            self.assertEqual({p["source"] for p in plans}, {"example/123", "other/123"})
            self.assertTrue(all("target" not in p for p in plans))
            self.assertEqual(self.request(planDue=due, **second)[0], 202)
            self.wait_for("TESTED", **second)
            self.assertIn("Chạy thử → B", self.logs[0])
        self.start_hook(TWO_FILES, {"example": "B", "other": "A"}, False)
        with patch("time.time", return_value=due+2):
            self.assertEqual(self.request("POLL")[1]["plans"], [])
            self.assertEqual(self.request(planDue=due)[0], 409)
        self.sender.assert_not_called()

    def test_data_guards(self):
        for change in ({"blocked": "yes"}, {"stock": "Đang book"}, {"stock": "ĐÃ BÁN"},
                       {"photo": ""}, {"photo": "https://example.com/x"}, {"price": "0"}, {"area": "N/A"}, {"kind": ""}, {"building": ""},
                        {"areaType": "tim", "net": "0"}):
            self.assertEqual(self.request(row=dict(ROW, **change))[1]["state"], "ERROR")
        self.assertEqual(report_from_row(ROW).area, "120,5")
        self.sender.assert_not_called()

    def test_rejected_row_visible_once_without_sending(self):
        self.hook.live = True
        for _ in range(2):
            self.assertEqual(self.request(row=dict(ROW, blocked="yes"))[1]["state"], "ERROR")
        ledger = snapshot(self.hook.database, int(time.time()), 3600, 24)
        self.assertEqual(ledger.totals, {"ERROR": 1})
        entry, = ledger.recent
        self.assertEqual(entry.unit, ROW["unit"])
        self.assertIn("đã bán", entry.detail)
        self.sender.assert_not_called()

    def test_promotion_optional_and_vhgp_area(self):
        for empty in ("", " - ", "—", "0"):
            self.assertEqual(report_from_row(dict(ROW, promotion=empty)), report_from_row(ROW))
        report = report_from_row(dict(ROW, areaType="tim", kind="Shop", net="99.2", building="", promotion="  CK  5% "))
        self.assertTrue(report.message.endswith("\n\n  CK  5% "))
        self.assertIn("Diện tích: 120,5 m²", report.message)
        self.assertNotIn("Diện tích đất", report.message)
        self.assertIn("Loại căn: Shop", report.message)
        self.assertIn("99,2 m² thông thủy", report.message)

    def test_vhhvb_webhook_includes_main_before_slips_in_photo_count(self):
        self.hook.live = True
        self.photos.return_value = ("VK4-83.png", "standard.jpg", "early.jpg", "18T.jpg", "fixed.jpg")
        row = dict(ROW, loans="yes")
        with patch("zalo_bot.sheet_webhook.time", wraps=time) as clock:
            clock.monotonic.side_effect = [10, 11, 15.5, 18, 26]
            self.assertEqual(self.request(row=row)[0], 202)
            self.wait_for("READY")
            self.request("CONFIRM", row=row)
            self.wait_for("SENT")
        self.assertEqual(self.sender.call_args.kwargs["photos"], self.photos.return_value)
        summary = "Đã gửi chữ và 5 ảnh"
        self.assertEqual(self.request("STATUS")[1]["detail"], summary)
        self.assertEqual(self.request(row=row)[1]["detail"], summary)
        ledger = snapshot(self.hook.database, int(time.time()), 3600, 24)
        self.assertEqual(ledger.recent[0].detail, summary +
                         "\nTổng 16.0s · Chờ lượt 1.0s · Drive 4.5s · Chờ Sheet 2.5s · Zalo 8.0s")

    def test_rich_post_escapes_html_and_rechecks_styles(self):
        self.hook.live = True
        row = dict(ROW, title="💎 A", styles={"title": [[2, False, ""], [1, True, "#ff0000"]]},
                   description="📍 <b>biển</b>\n\n🏡  2PN", contact="☎️ 0123")
        self.assertEqual(self.request(row=row)[0], 202)
        self.wait_for("READY")
        changed = dict(row, styles={"title": [[3, False, ""]]})
        self.assertEqual(self.request("CONFIRM", row=changed)[0], 409)
        self.sender.assert_not_called()
        self.request("CONFIRM", row=row)
        self.wait_for("SENT")
        template = self.sender.call_args.kwargs["template"]
        self.assertTrue(template.text.startswith("💎 A\n\n🏢 Mã căn"))
        self.assertTrue(template.text.endswith("📍 <b>biển</b>\n\n🏡  2PN\n☎️ 0123"))
        self.assertIn('💎 <strong><span style="color:#db342e">A</span></strong>', template.html)
        self.assertIn("📍 &lt;b&gt;biển&lt;/b&gt;</p><p><br></p>", template.html)

    def test_optional_fields_share_one_block_in_zalo_text_and_html(self):
        from zalo_bot.daily_notice import format_notice

        row = dict(ROW, promotion="Test uu dai", description="Ok", contact="0234092342")
        template = format_notice(report_from_row(row))
        self.assertTrue(template.text.endswith("tỷ\n\nTest uu dai\nOk\n0234092342"))
        self.assertTrue(template.html.endswith("<p>Test uu dai</p><p>Ok</p><p>0234092342</p>"))
        row["description"] = " "
        self.assertTrue(report_from_row(row).message.endswith("tỷ\n\nTest uu dai\n0234092342"))
        row["promotion"] = ""
        self.assertTrue(report_from_row(row).message.endswith("tỷ\n\n0234092342"))

    def test_invalid_rich_text_cannot_change_or_inject_markup(self):
        for styles in ([1], {"unit": [[1, True, ""]]}, {"title": [[2, False, ""]]},
                       {"title": [[1, False, '#ff0000"><img>']]}, {"title": [[1, "yes", ""]]}):
            with self.assertRaisesRegex(ValueError, "Định dạng chữ"):
                report_from_row(dict(ROW, title="X", styles=styles))

    def test_payment_slip_error_prevents_text_and_photo_delivery(self):
        from zalo_bot.integrations.project_photos import ProjectPhotoError
        self.hook.live = True
        self.photos.side_effect = ProjectPhotoError("Không tải được phiếu 18T.")
        self.request(row=dict(ROW, loans="yes"))
        self.wait_for("ERROR")
        self.assertIn("18T", self.request("STATUS")[1]["detail"])
        self.sender.assert_not_called()

    def test_vhgp_loan_photos_with_existing_and_new_scripts(self):
        tim = dict(ROW, areaType="tim", net="87", building="")
        for flag in ("no", "yes"):
            self.assertTrue(report_from_row(dict(tim, loans=flag)).loan_photos)
        self.assertFalse(report_from_row(dict(ROW, loans="no")).loan_photos)

    def test_duplicate_pending_and_changed_snapshot(self):
        self.hook.live = True
        self.request()
        self.wait_for("READY")
        self.assertEqual(self.request(requestId=str(uuid4()))[0], 409)
        self.assertEqual(self.request("CONFIRM", row=dict(ROW, price="999"))[0], 409)
        self.assertEqual(self.request("CONFIRM", row=dict(ROW, promotion="CK 5%"))[0], 409)
        self.sender.assert_not_called()
        self.request("CONFIRM")
        self.wait_for("SENT")
        self.request("CONFIRM")
        self.sender.assert_called_once()
        self.assertEqual(self.sender.call_args.kwargs["group"], "Test only")

    def test_failures_before_send_report_the_stage_without_exposing_the_group(self):
        from zalo_bot.integrations.zalo_web import ZaloComposeError, ZaloLoginRequired
        self.hook.live = True
        for error, stage in [(ZaloGroupError("Private group name"), "nhóm"),
                             (ZaloLoginRequired("Private account"), "đăng nhập"),
                             (ZaloComposeError("Nhóm đang có bản nháp."), "bản nháp")]:
            with self.subTest(stage=stage):
                self.job = str(uuid4())
                self.sender.side_effect = error
                self.request()
                self.wait_for("READY")
                self.request("CONFIRM")
                self.wait_for("ERROR")
                detail = self.request("STATUS")[1]["detail"]
                self.assertIn("Chưa gửi", detail)
                self.assertIn(stage, detail)
                self.assertNotIn("Private", detail)

    def test_ambiguous_delivery_does_not_retry(self):
        self.hook.live = True
        self.sender.side_effect = RuntimeError("Đã gửi chữ. Ảnh lỗi.")
        self.request()
        self.wait_for("READY")
        self.request("CONFIRM")
        self.wait_for("REVIEW")
        self.assertEqual(self.request()[1]["state"], "REVIEW")
        self.sender.assert_called_once()

    def test_dialog_group_settings_follow_file_ids_and_persist(self):
        from PySide6.QtWidgets import QApplication, QMessageBox
        from zalo_bot.ui.main_window import NoticeWindow
        from zalo_bot.ui.webhook_dialog import WebhookDialog
        app = QApplication.instance() or QApplication([])
        with (patch.object(NoticeWindow, "refresh_account"), patch("zalo_bot.ui.webhook_dialog.APP_DIR", self.root),
              patch("zalo_bot.ui.main_window.DATA_DIR", self.root),
              patch("zalo_bot.ui.webhook_dialog.DATA_DIR", self.root),
              patch.object(QMessageBox, "warning") as warning,
              patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No) as confirm):
            window = NoticeWindow()
            try:
                dialog = window.webhook
                dialog.quick.setChecked(False)
                dialog.sources.set_urls(TWO_FILES)
                sources = dialog.sources
                self.assertEqual(sources.tabs.count(), 2)
                sources.group.setEditText("Nhóm HVB")
                dialog.live.setChecked(True)
                dialog.toggle_server()
                warning.assert_called_once()
                confirm.assert_not_called()
                self.assertEqual(sources.current_file(), "other")
                self.assertIn("other", warning.call_args.args[2])
                sources.group.setEditText("Nhóm VHGP")
                dialog.sources.set_urls("\n".join(reversed(TWO_FILES.splitlines())))
                plans = [dict(source="other/123", target=group, status="PLANNED", live=live)
                         for group, live in [("Old", True), ("Nhóm VHGP", True), ("Old", False)]]
                with patch("zalo_bot.ui.webhook_dialog.list_schedules", return_value=plans):
                    dialog.toggle_server()
                self.assertIn("Nguồn other → Nhóm VHGP", confirm.call_args.args[2])
                self.assertIn("Có 1 lịch chờ", confirm.call_args.args[2])
                self.assertIsNone(dialog.bot)
                dialog.live.setChecked(False)
                start = Webhook.start
                with patch.object(Webhook, "start", lambda bot: start(bot, 0)):
                    dialog.toggle_server()
                self.assertFalse(sources.group.isEnabled())
                self.assertFalse(sources.edit.isEnabled())
                self.assertFalse(sources.add.isEnabled())
                self.assertTrue(sources.tabs.isEnabled())
                sources.tabs.setCurrentIndex(1)
                self.assertEqual(sources.current_file(), "example")
                self.assertEqual(sources.group.currentText(), "Nhóm HVB")
                dialog.bot.contacts["other", "123"] = time.time()
                sources.refresh_contacts()
                self.assertEqual(sources.sheets.item(0, 1).text(), "Chưa nhận")
                sources.tabs.setCurrentIndex(0)
                self.assertNotEqual(sources.sheets.item(0, 1).text(), "Chưa nhận")
                self.assertEqual(dialog.bot.groups, {"example": "Nhóm HVB", "other": "Nhóm VHGP"})
                dialog.stop()
                restored = WebhookDialog(window)
                self.assertTrue(restored.sources.separate)
                self.assertFalse(restored.live.isChecked())
                self.assertEqual(restored.sources.groups, {"example": "Nhóm HVB", "other": "Nhóm VHGP"})
                restored.sources.set_urls(TWO_FILES.replace("other", "new"))
                self.assertEqual(restored.sources.groups["new"], "")
                app.processEvents()
            finally:
                window.close()

    def test_named_sources_show_only_allowed_tabs_and_save_without_starting(self):
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtWidgets import QApplication
        from zalo_bot.ui.main_window import NoticeWindow
        from zalo_bot.ui.webhook_dialog import WebhookDialog

        app = QApplication.instance() or QApplication([])
        hvb = "1IvObV-demo-iN5c"
        vhgp = "1QYleZ-demo-zWFg"
        tabs = [(hvb, "648542232"), (vhgp, "1813487535"), (hvb, "2114237994"),
                (vhgp, "1470131364"), (vhgp, "806700383")]
        urls = [f"https://docs.google.com/spreadsheets/d/{key}/edit?gid={gid}" for key, gid in tabs]
        (self.root / "webhook-tabs.txt").write_text("\n".join(urls), encoding="utf-8")
        with (patch.object(NoticeWindow, "refresh_account"),
              patch("zalo_bot.ui.main_window.DATA_DIR", self.root),
              patch("zalo_bot.ui.webhook_dialog.DATA_DIR", self.root),
              patch.object(QDesktopServices, "openUrl", return_value=True) as opened):
            window = NoticeWindow()
            try:
                window.open_webhook()
                sources = window.webhook.sources

                def names():
                    return [sources.sheets.item(i, 0).text() for i in range(sources.sheets.rowCount())]

                self.assertIn("Hải Vân Bay", sources.tabs.tabText(0))
                self.assertEqual(names(), ["Độc quyền GH HVB", "GHC"])
                self.assertEqual(sources.group.currentText(), "")
                sources.group.setEditText("  Bán   hàng HVB  ")
                self.assertIn("VHGP", sources.tabs.tabText(1))
                sources.tabs.setCurrentIndex(1)
                self.assertEqual(names(), ["GHC_07.11.26_CĐT", "Shop_10.11.26_CĐT", "Shop_10.11.26_ĐQ"])
                self.assertEqual(sources.group.currentText(), "")
                sources.sheets.cellWidget(0, 2).click()
                self.assertIn(vhgp + "/edit#gid=1813487535", opened.call_args.args[0].toString())
                sources.group.setCurrentText("VHGP")
                sources.save.click()
                self.assertIsNone(window.webhook.bot)
                restored = WebhookDialog(window).sources
                self.assertEqual(restored.groups, {hvb: "Bán hàng HVB", vhgp: "VHGP"})
                restored.set_urls(urls[2])
                self.assertEqual(restored.tabs.count(), 1)
                self.assertEqual(restored.sheets.rowCount(), 1)
                self.assertEqual(restored.sheets.item(0, 0).text(), "GHC")
                restored.sheets.cellWidget(0, 2).click()
                self.assertIn(hvb + "/edit#gid=2114237994", opened.call_args.args[0].toString())
                self.sender.assert_not_called()
            finally:
                window.close()
                app.processEvents()

    def test_group_check_does_not_send_or_mark_a_different_source_as_checked(self):
        from PySide6.QtWidgets import QApplication
        from zalo_bot.ui.main_window import NoticeWindow
        app = QApplication.instance() or QApplication([])
        (self.root / "webhook-tabs.txt").write_text(TWO_FILES, encoding="utf-8")
        (self.root / "webhook-groups.json").write_text(
            json.dumps({"separate": False, "groups": {"other": "Old"}}), encoding="utf-8")
        with (patch.object(NoticeWindow, "refresh_account"),
              patch("zalo_bot.ui.main_window.DATA_DIR", self.root),
              patch("zalo_bot.ui.webhook_dialog.DATA_DIR", self.root),
              patch("zalo_bot.ui.source_panel.run_zalo", return_value="Đã xác nhận") as check,
              patch.object(NoticeWindow, "start") as start):
            window = NoticeWindow()
            try:
                sources = window.webhook.sources
                self.assertEqual(sources.groups, {"example": "", "other": ""})
                sources.group.setCurrentText("Nhóm A")
                sources.check.click()
                _, work, done, _ = start.call_args.args
                sources.tabs.setCurrentIndex(1)
                done(work())
                check.assert_called_once_with(group="Nhóm A")
                self.assertNotIn("Đã xác nhận", sources.hint.text())
                self.assertIn("Đã xác nhận", window.webhook.logs.toPlainText())
                sources.save.click()
            finally:
                window.close()
                app.processEvents()

    def test_dialog_scopes_copied_script_and_leaves_live_off(self):
        from PySide6.QtWidgets import QApplication
        from zalo_bot.ui.main_window import NoticeWindow
        from zalo_bot.ui.webhook_dialog import WebhookDialog
        app = QApplication.instance() or QApplication([])
        with (patch.object(NoticeWindow, "refresh_account"), patch("zalo_bot.ui.webhook_dialog.APP_DIR", self.root),
              patch("zalo_bot.ui.webhook_dialog.DATA_DIR", self.root), patch.object(QApplication, "clipboard") as clipboard):
            window = NoticeWindow()
            try:
                dialog = WebhookDialog(window)
                dialog.sources.set_urls(URL + "\nhttps://docs.google.com/spreadsheets/d/other/edit?gid=456")
                dialog.copy_script()
                script = clipboard.return_value.setText.call_args.args[0]
                self.assertIn("const FILE_ID = 'example';", script)
                self.assertIn("const TAB_ID = '123';", script)
                self.assertIn('const OTHER_TABS = [["other", "456"]];', script)
                self.assertNotIn(self.hook.key.decode(), script)
                dialog.copy_sidebar()
                sidebar = clipboard.return_value.setText.call_args.args[0]
                self.assertIn("openZaloSidebar", sidebar)
                self.assertNotIn("WEBHOOK_SECRET", sidebar)
                self.assertFalse(dialog.live.isChecked())
                self.assertTrue(dialog.quick.isChecked())
                app.processEvents()
            finally:
                window.close()

    @unittest.skipUnless(shutil.which("node"), "Cần Node để chạy mã Apps Script giả lập")
    def test_vhgp_layouts_and_stock_legend(self):
        harness = r"""
const assert = require('node:assert/strict');
for (const [header, stock, photo] of [[8,22,24],[9,21,22],[9,19,20]]) {
  const rows = Array.from({length:10},()=>Array(29).fill(''));
  const names = rows[header-1], data = Array(32).fill(''), colors = Array(27).fill('#fce5cd');
  names.splice(1,2,'Phân khu','Mã căn');
  names.splice(6,5,'Loại căn','DT Tim','DT TT','Giá bán chưa VAT. KPBT','Giá bán gồm VAT');
  names[11]='Quà tặng vàng'; names[stock-1]='GIỎ'; names[photo-1]='HÌNH CĂN PTG';
  data[1]='Beverly'; data[2]='BE501.S04'; data[6]='Shop'; data[7]=117.2; data[8]=109.4;
  data[9]=31752133033; data[11]=1000; data[stock-1]=new Date();
  const sheet = {getParent:()=>({getId:()=>FILE_ID}),getSheetId:()=>TAB_ID,getMaxColumns:()=>35,getRange(r,c){
    if (r===header && c===28) return {getDisplayValues:()=>[POST_FIELDS]};
    if (r==='A1:AA10') return {getDisplayValues:()=>rows};
    if (r==='C'+(header+1)+':C') return {createTextFinder:()=>({matchEntireCell:()=>({findAll:()=>[1]})})};
    assert.equal(r,header+1);
    if (c===1) return {getValues:()=>[data],getDisplayValues:()=>[data.map(String)],getBackgrounds:()=>[colors]};
    assert.equal(c,photo);
    return {getRichTextValue:()=>({getLinkUrl:()=>'https://drive.google.com/drive/folders/example'})};
  }};
  const read = ()=>snapshot_(sheet,header+1);
  assert.deepEqual(read(),{unit:'BE501.S04',project:'Beverly',areaType:'tim',kind:'Shop',area:'117.2',
    building:'',net:'109.4',title:'',policy:'',description:'',contact:'',price:'31752133033',photo:'https://drive.google.com/drive/folders/example',
    stock:'',blocked:'no',promotion:'',loans:'yes'});
  colors[2]='#ffffff';
  assert.equal(read().stock,'Check Admin');
  colors[stock-1]='#ff0000';
  assert.equal(read().blocked,'yes');
  names[photo-1]='';
  assert.throws(read,/tiêu đề/);
}
"""
        result = subprocess.run(["node", "-"], input=SCRIPT_PATH.read_text("utf-8") + harness,
                                capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(shutil.which("node"), "Cần Node để chạy mã Apps Script giả lập")
    def test_scheduled_apps_script(self):
        harness = Path(__file__).with_name("schedule_harness.js").read_text("utf-8")
        result = subprocess.run(["node", "-"], input=SCRIPT_PATH.read_text("utf-8") + harness,
                                capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(shutil.which("node"), "Cần Node để chạy mã Apps Script giả lập")
    def test_apps_script_wire_format(self):
        # Exercise the real trigger handler and HMAC serialization with fake Sheets APIs.
        harness = r"""
const crypto = require('node:crypto');
const cfg = {WEBHOOK_SECRET:'a'.repeat(64), WEBHOOK_URL:'https://example.com/webhook/post'};
const PropertiesService = {getScriptProperties:()=>({getProperties:()=>cfg})};
const Utilities = {getUuid:crypto.randomUUID, sleep:()=>{}, formatDate:()=>'', Charset:{UTF_8:'utf8'},
  computeHmacSha256Signature:(body,key)=>Array.from(crypto.createHmac('sha256',key).update(body).digest())};
const LockService = {getScriptLock:()=>({waitLock(){},releaseLock(){}})};
const SpreadsheetApp = {flush(){}};
const Sheets = {Spreadsheets:{get:()=>({sheets:[{data:[{rowData:[{values:[{chipRuns:[
  {chip:{richLinkProperties:{uri:'https://drive.google.com/drive/folders/example'}}}
]}]}]}]}]})}};
let checked = true, note = '', status = '', wire;
const data = Array(32).fill('');
[ [2,'Bạch Vân'], [3,'VK4-83'], [9,'Liền kề'], [10,120.5], [11,215], [12,'Bỏ qua'], [28,'Tin mới'], [29,'CS 1'], [30,'CK 5%'], [31,'Gần biển'], [32,'01234'], [13,9350590123] ].forEach(([i,v])=>data[i-1]=v);
const headers = Array.from({length:10},()=>Array(29).fill(''));
data[27]='🔥 SIÊU HOT VỊNH MÂY';
data[29]='💎 CK 5%';
data[30]='Gần biển\n🌊 Có hồ';
const run = (text,hex)=>({getText:()=>text,getTextStyle:()=>({isBold:()=>true,
 getForegroundColorObject:()=>({getColorType:()=>'RGB',asRgbColor:()=>({asHexString:()=>hex})})})});
const styles=Array(32).fill(null);
styles[27]={getText:()=>data[27],getRuns:()=>[run('🔥 SIÊU HOT ','#000000'),run('VỊNH MÂY','#FF0000')]};
headers[3][1]='Phân khu';headers[3][2]='Mã căn';
headers[3].splice(8,5,'Loại căn','DT đất ','DT XD','Chương\ntrình ưu đãi','Giá bán chưa VAT. KPBT');
headers[3].splice(22,2,'HÌNH CĂN PTG','GIỎ');
const cell = {getColumn:()=>33, getRow:()=>5, getNumRows:()=>1, getNumColumns:()=>1,
 getValues:()=>[data], getDisplayValues:()=>[data.map(String)], getDisplayValue:()=>data[2],
 getA1Notation:()=>'W5',
 getRichTextValues:()=>[styles],
 getTextStyles:()=>[data.map((_,i)=>({isBold:()=>i===31,getForegroundColorObject:()=>null}))],
 getRichTextValue:()=>null, getBackgrounds:()=>[Array(24).fill('#ffffff')],
 createTextFinder:()=>({matchEntireCell:()=>({findAll:()=>[1]})}),
 isChecked:()=>checked, uncheck:()=>{checked=false}, getSheet:()=>sheet,
 setValue(v){status=v;return this}, getNote:()=>note, setNote(v){note=v;return this}, clearNote(){note=''}};
const sheet = {getMaxColumns:()=>35, getSheetId:()=>456, getParent:()=>({getId:()=>'other',getName:()=>'Copy of VHHVB_Giỏ hàng'}), getName:()=>'GHC',
 getRange:(r,c)=>r==='A1:AA10'?{getDisplayValues:()=>headers}:r===4&&c===28?{getDisplayValues:()=>[POST_FIELDS]}:r===4&&c===33?{getDisplayValues:()=>[[...TITLE,WHEN_TITLE]]}
 :c===35?{isBlank:()=>true}:cell};
const UrlFetchApp = {fetch:(url,p)=>{
 if(!wire)wire=p;
 return {getResponseCode:()=>200, getContentText:()=>JSON.stringify(
 JSON.parse(p.payload).action==='STATUS'?{state:'TESTED',detail:'Test OK'}:{state:'QUEUED'})}}};
postOnEdit({source:{getId:()=>FILE_ID}, range:cell, value:'TRUE'});
if(wire || !checked)throw Error('wrong file accepted');
postOnEdit({source:{getId:()=>'other'}, range:cell, value:'TRUE'});
if(checked || note || !status.startsWith('Test OK'))throw Error('checkbox or status');
console.log(JSON.stringify(wire));
"""
        script = SCRIPT_PATH.read_text("utf-8")
        script = script.replace("YOUR_SPREADSHEET_ID", "example").replace("YOUR_GID", "123")
        script = script.replace("const OTHER_TABS = [];", 'const OTHER_TABS = [["other", "456"]];')
        result = subprocess.run(["node", "-"], input=script + harness, capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
        wire = json.loads(result.stdout)
        self.start_hook(URL + "\n" + URL.replace("example", "other").replace("123", "456"), "TEST BOT", False)
        self.hook.key = b"a" * 64
        self.assertEqual(json.loads(wire["payload"])["spreadsheetId"], "other")
        self.assertEqual(json.loads(wire["payload"])["gid"], "456")
        self.assertTrue(report_from_row(json.loads(wire["payload"])["row"]).loan_photos)
        self.job = json.loads(wire["payload"])["requestId"]
        self.assertEqual(self.send(wire["payload"].encode(), wire["headers"]["X-Bot-Signature"])[0], 202)
        self.executor.submit(lambda: None).result(timeout=5)
        self.assertEqual(self.request("STATUS", spreadsheetId="other", gid="456")[1]["state"], "TESTED")
        from zalo_bot.daily_notice import format_notice
        template = format_notice(report_from_row(json.loads(wire["payload"])["row"]))
        self.assertIn('<strong><span style="color:#db342e">VỊNH MÂY</span></strong>', template.html)
        self.assertIn('<strong>01234</strong>', template.html)
        self.assertIn("🔥 SIÊU HOT VỊNH MÂY\n\n🏢 Mã căn: VK4-83", self.logs[0])
        self.assertIn("120,5 m² đất - 215 m² xây dựng", self.logs[0])
        self.assertIn("CS 1\n💎 CK 5%\nGần biển\n🌊 Có hồ\n01234", self.logs[0])
        self.assertNotIn("Bỏ qua", self.logs[0])
        self.sender.assert_not_called()
