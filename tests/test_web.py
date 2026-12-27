"""Exercise both loopback ports using throwaway bot data and fake Zalo/Sheets."""
import json
import socket
import sqlite3
import tempfile
import threading
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

import uvicorn

from zalo_bot.integrations.data_sources import SheetTab
from zalo_bot.integrations.zalo_web import ZaloGroupError
from zalo_bot.paths import lock_bot
from zalo_bot.web import __main__ as launcher
from zalo_bot.web.bot import Bot, read_books
from zalo_bot.web.login import LoginView, login_screen
from zalo_bot.web.server import create_app


class Server:
    def __init__(self, root):
        self.bot = Bot(root, root, port=0)
        self.bot.access.set_user("lan", "fake-test-only-1")
        self.bot.access.set_user("minh", "fake-test-only-2")
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        self.origin = f"http://127.0.0.1:{listener.getsockname()[1]}"
        app = create_app(self.bot, self.origin)
        self.server = uvicorn.Server(uvicorn.Config(app, access_log=False, log_config=None, proxy_headers=False))
        self.thread = threading.Thread(target=self.server.run, kwargs={"sockets": [listener]}, daemon=True)
        self.thread.start()
        for _ in range(200):
            if self.server.started:
                return
            time.sleep(.01)
        raise RuntimeError("Cannot start test server")

    def close(self):
        self.server.should_exit = True
        self.thread.join(5)


class WebhookKeyTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.exe = self.root / "exe"
        self.exe.mkdir()
        self.key = self.root / "webhook.key"
        self.previous = self.exe / "webhook.key"
        self.previous.write_bytes(b"a"*64)
        self.urls = ["https://docs.google.com/spreadsheets/d/shop/edit?gid=42",
                     "https://docs.google.com/spreadsheets/d/home/edit?gid=0"]
        (self.root / "webhook-tabs.txt").write_text("\n".join(self.urls))
        self.tabs = self.exe / "webhook-tabs.txt"
        self.tabs.write_text("\n".join(reversed(self.urls)))
        self.bot = Bot(self.root, self.root, port=0)
        self.addCleanup(self.bot.close)

    def offer(self, answer):
        with (patch("sys.stdin.isatty", return_value=True), patch("builtins.print"),
              patch("builtins.input", return_value=answer) as prompt):
            launcher.offer_exe_key(self.bot, self.exe)
            return prompt.called

    def test_local_consent_required_and_existing_key_never_replaced(self):
        self.assertTrue(self.offer("n"))
        self.assertFalse(self.key.exists())
        self.assertTrue(self.offer("y"))
        self.assertEqual(self.key.read_bytes(), b"a"*64)
        self.previous.write_bytes(b"b"*64)
        self.assertFalse(self.offer("y"))
        self.assertEqual(self.key.read_bytes(), b"a"*64)

    def test_mismatched_targets_or_invalid_exe_key_do_not_migrate(self):
        self.tabs.write_text("\n".join(self.urls).replace("/shop/", "/other/"))
        self.assertFalse(self.offer("y"))
        self.tabs.write_text("\n".join(self.urls).replace("gid=42", "gid=41"))
        self.assertFalse(self.offer("y"))
        self.tabs.write_text("\n".join(self.urls))
        self.previous.write_bytes(b"bad")
        self.assertFalse(self.offer("y"))
        self.assertFalse(self.key.exists())


class WebTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.server = Server(self.root)
        self.addCleanup(self.server.close)
        self.bot = self.server.bot
        self.cookie = self.login()
        self.revision = self.bot.revision

    def call(self, path, data=None, code=200, cookie=None, **extra):
        headers = {"Origin": self.server.origin, "Content-Type": "application/json",
                   "Cookie": self.cookie if cookie is None else cookie, **extra}
        body = json.dumps(data).encode() if data is not None else None
        request = Request(self.server.origin + path, data=body, headers=headers)
        try:
            response = build_opener(ProxyHandler({})).open(request, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            raw = response.read()
            self.headers = response.headers
            self.assertEqual(response.status, code, raw[:300])
            self.assertEqual(response.headers["Cache-Control"], "no-store")
            if response.headers.get_content_type() == "application/json":
                return json.loads(raw)
            return raw

    def login(self, other=False):
        name, password = ("minh", "fake-test-only-2") if other else ("lan", "fake-test-only-1")
        self.call("/api/login", dict(name=name, password=password), cookie="")
        value = self.headers["Set-Cookie"]
        self.assertIn("HttpOnly", value)
        self.assertIn("SameSite=strict", value)
        return value.split(";")[0]

    def add(self):
        with patch("zalo_bot.web.bot.workbook_index", return_value=("Giỏ", [SheetTab("0", "Tab 1")])):
            book = self.call("/api/scan", dict(revision=self.revision,
                                                url="https://docs.google.com/spreadsheets/d/example/edit"))
        self.assertEqual(book["sheets"], {"0": "Tab 1"})
        change = dict(key="example", title="Giỏ", revision=self.revision, gids=["7"], group="TEST BOT")
        self.call("/api/workbook", change, 400)
        change["gids"] = ["0"]
        self.call("/api/workbook", change)
        return change

    def test_desktop_and_web_cannot_control_the_same_data_at_once(self):
        lock = lock_bot(self.root)
        try:
            with self.assertRaises(RuntimeError):
                lock_bot(self.root)
        finally:
            lock.unlock()

    def test_reopening_web_keeps_existing_session_and_does_not_start_a_tunnel(self):
        port = int(self.server.origin.rsplit(":", 1)[1])
        with (patch.object(launcher, "MANAGER_PORT", port), patch.object(launcher, "DATA_DIR", self.root),
              patch.object(launcher, "lock_bot") as lock, patch.object(launcher, "quick_tunnel") as tunnel):
            with patch("sys.argv", ["web"]), patch("builtins.print") as output:
                launcher.main()
                self.assertIn(self.server.origin, str(output.call_args_list))
            for args in (["--origin", "https://other.example"], ["--quick"]):
                with patch("sys.argv", ["web", *args]), patch("sys.stderr"), self.assertRaises(SystemExit):
                    launcher.main()
            lock.assert_not_called()
            tunnel.assert_not_called()
        self.assertEqual(self.call("/api/state")["revision"], self.revision)

    def test_authentication_origin_session_and_revocation(self):
        self.assertIn(b"Zalo Bot", self.call("/", cookie=""))
        for path in ("/api/state", "/api/script", "/api/sidebar", "/api/view", "/api/zalo", "/api/webhook"):
            self.call(path, code=401, cookie="")
        self.call("/api/login", dict(name="lan", password="invalid"), code=401, cookie="")
        self.call("/api/login", dict(name="lan", password="sensitive", extra=1), code=422, cookie="")
        self.call("/api/logout", {}, 403, Origin="https://wrong.example")
        self.call("/api/state", code=403, Host="wrong.example")
        self.call("/webhook/post", {}, 404)
        self.assertEqual(self.call("/api/state")["user"], "lan")
        other = self.login(True)
        self.bot.access.remove("minh")
        self.call("/api/state", code=401, cookie=other)
        self.call("/api/logout", {})
        self.call("/api/state", code=401)

    def test_password_reset_invalidates_active_sessions_and_pending_login(self):
        token = self.cookie.split("=", 1)[1]
        view = LoginView(self.bot.access, token)
        pending, marker = self.root / "pending", self.root / "active-chrome"
        pending.write_text("new")
        marker.write_text("old")
        self.bot.access.set_user("lan", "changed-test-only")
        self.call("/api/state", code=401)
        from fastapi import HTTPException
        with self.assertRaises(HTTPException):
            view.activate(pending, marker)
        self.assertEqual(marker.read_text(), "old")

    def test_shared_settings_permissions_conflicts_and_webhook(self):
        other = self.login(True)
        self.call("/api/scan", dict(revision=self.revision, url="https://wrong.example/test"), 400)
        change = self.add()
        self.call("/api/workbook", change, 409, cookie=other)
        state = self.call("/api/state", cookie=other)
        self.assertEqual(state["books"], read_books(self.root, self.root))
        self.assertEqual(state["books"]["example"]["group"], "TEST BOT")
        self.assertIn(b"const FILE_ID = 'example'", self.call("/api/script"))
        sidebar = self.call("/api/sidebar")
        self.assertIn(b"openZaloSidebar", sidebar)
        self.assertNotIn(b"WEBHOOK_SECRET", sidebar)
        self.assertIn("ZaloSidebar.gs", self.headers["Content-Disposition"])
        start = dict(revision=state["revision"], mode="live")
        self.call("/api/webhook", start, 400)
        start["mode"] = "test"
        self.call("/api/webhook", start)
        state = self.call("/api/state", cookie=other)
        self.assertEqual(state["mode"], "test")
        self.assertNotIn(self.bot.hook.key.decode(), json.dumps(state))
        self.call("/api/workbook", {**change, "revision":state["revision"]}, 409)
        self.call("/api/zalo", dict(kind="login", revision=state["revision"]), 409)
        self.bot.hook.pending["test"] = threading.Event()
        stop = dict(mode="off", revision=state["revision"])
        self.call("/api/webhook", stop, 409)
        self.bot.hook.pending.clear()
        self.call("/api/webhook", stop, cookie=other)
        self.assertEqual(self.call("/api/state")["history"][0]["manager"], "minh")
        self.call("/api/workbook", dict(revision=self.bot.revision, key="example", remove=True))
        self.assertEqual(read_books(self.root, self.root), {})

    def test_check_group_and_confirmed_live_route_without_sending(self):
        self.add()
        revision = self.bot.revision
        with patch("zalo_bot.web.bot.run_zalo", return_value="Zalo chung") as sender:
            self.call("/api/zalo", dict(revision=revision, kind="account"))
            self.bot.executor.submit(lambda: None).result(3)
            self.assertTrue(self.call("/api/state")["verified"])
            self.call("/api/zalo", dict(revision=revision, kind="group", group="TEST BOT"))
            self.bot.executor.submit(lambda: None).result(3)
            sender.assert_called_with(group="TEST BOT")
            start = dict(revision=revision, mode="live")
            self.call("/api/webhook", {**start, "confirm":{"example":"Khác"}}, 400)
            self.call("/api/webhook", {**start, "confirm":{"example":"TEST BOT"}})
            self.assertEqual(self.call("/api/state")["mode"], "live")
            self.call("/api/zalo", dict(revision=self.bot.revision, kind="login"), 409)
            self.assertEqual(sender.call_count, 2)

    def test_multiple_groups_are_validated_saved_and_confirmed_together(self):
        change = self.add()
        change["revision"] = self.bot.revision
        for names in (["Nội bộ", "  nội   bộ"], ["Nội bộ", " "], ["x" * 201, "Đối tác"]):
            self.call("/api/workbook", dict(change, group=names), 400)
            self.assertEqual(read_books(self.root, self.root)["example"]["group"], "TEST BOT")
        self.call("/api/workbook", dict(change, group=["  Nội   bộ", "Đối tác, F1"]))
        state = self.call("/api/state")
        names = ["Nội bộ", "Đối tác, F1"]
        self.assertEqual(state["books"]["example"]["group"], names)
        self.assertEqual(state["books"], read_books(self.root, self.root))
        self.bot.verified = int(time.time())
        start = dict(revision=state["revision"], mode="live")
        for wrong in ("Nội bộ", ["Nội bộ", "Khác"], names[::-1]):
            self.call("/api/webhook", dict(start, confirm={"example": wrong}), 400)
        self.call("/api/webhook", dict(start, confirm={"example": names}))
        self.assertEqual(self.bot.hook.destination, "2 nhóm Zalo")

    def test_workbook_editor_add_check_rescan_and_remove_group(self):
        from playwright.sync_api import expect, sync_playwright

        self.add()
        with (sync_playwright() as pw, patch("zalo_bot.web.bot.run_zalo", return_value="Đã xác nhận nhóm F1") as check,
              patch("zalo_bot.web.bot.workbook_index", return_value=("Giỏ", [SheetTab("0", "Tab 1")]))):
            browser = pw.chromium.launch(channel="chrome", headless=True)
            page = browser.new_page(viewport={"width": 390, "height": 844})
            page.set_default_timeout(3000)
            key, value = self.cookie.split("=", 1)
            page.context.add_cookies([dict(name=key, value=value, url=self.server.origin)])
            page.goto(self.server.origin + "/#ket-noi")
            edit = page.get_by_role("button", name="Chỉnh sửa", exact=True)
            save = page.get_by_role("button", name="Lưu giỏ hàng")
            edit.click()
            add = page.get_by_role("button", name="Thêm nhóm nhận")
            expect(add).to_be_visible(timeout=2000)
            add.click()
            second = page.get_by_role("textbox", name="Nhóm Zalo 2")
            second.fill("Nhóm F1")
            page.get_by_role("button", name="Quét sheet").click()
            expect(page.get_by_text("Đã quét.", exact=False)).to_be_visible()
            expect(second).to_have_value("Nhóm F1")
            page.get_by_role("button", name="Kiểm tra nhóm 2").click()
            expect(page.locator("dialog")).to_contain_text("Đã xác nhận nhóm F1")
            check.assert_called_once_with(group="Nhóm F1")
            # A different manager can start a check before this browser polls for the result.
            check.side_effect = lambda group: f"Đã xác nhận {group}"
            with page.expect_response("**/api/zalo"):
                page.get_by_role("button", name="Kiểm tra nhóm 1").click()
            self.bot.executor.submit(lambda: None).result(3)
            self.call("/api/zalo", dict(revision=self.bot.revision, kind="group", group="Nhóm khác"))
            expect(save).to_be_enabled()
            expect(page.locator("dialog")).to_contain_text("Hãy kiểm tra lại nhóm này.")
            expect(page.locator("dialog")).not_to_contain_text("Đã xác nhận Nhóm khác")
            save.click()
            expect(page.locator(".route")).to_contain_text("Nhóm F1")
            edit.click()
            expect(second).to_have_value("Nhóm F1")
            page.get_by_role("button", name="Xóa nhóm 1").click()
            save.click()
            expect(page.locator(".route")).not_to_contain_text("TEST BOT")
            self.assertEqual(read_books(self.root, self.root)["example"]["group"], "Nhóm F1")
            browser.close()

    def test_group_check_reports_duplicate_names_without_leaking_browser_errors(self):
        duplicate = 'Tìm thấy nhiều nhóm tên “TEST BOT VHGP” trên Zalo Web.'
        with patch("zalo_bot.web.bot.run_zalo", side_effect=[ZaloGroupError(duplicate), RuntimeError("private")]):
            for expected in (duplicate, "Chưa xác nhận"):
                self.call("/api/zalo", dict(revision=self.bot.revision, kind="group", group="TEST BOT  VHGP"))
                self.bot.executor.submit(lambda: None).result(3)
                result = self.call("/api/state")["result"]
                self.assertIn(expected, result)
                self.assertNotIn("private", result)

    def test_schedule_edit_and_cancel_conflict(self):
        self.add()
        self.call("/api/webhook", dict(mode="test", revision=self.bot.revision))
        due = int(time.time() // 60 + 10) * 60
        with closing(sqlite3.connect(self.bot.database)) as db, db:
            db.execute("""INSERT INTO schedules VALUES
              ('id','example/0','Tab 1',5,'AB-123','TEST BOT',0,?,NULL,'PLANNED','',?)""", (due, due))
        item = dict(id="id", due=due, wanted=due+600)
        self.call("/api/schedule", item)
        self.call("/api/schedule", {**item, "wanted":0}, 400)
        self.assertEqual(self.call("/api/state")["plans"][0]["wanted"], due+600)

    def test_manager_start_and_stop_preserves_signed_sheets_endpoint(self):
        import hmac
        self.add()
        self.call("/api/webhook", dict(mode="test", revision=self.bot.revision))
        hook = self.bot.hook
        base = f"http://127.0.0.1:{hook.port}"
        body = json.dumps(dict(action="PING", spreadsheetId="example", gid="0",
                               live=False, timestamp=int(time.time()))).encode()
        headers = {"Content-Type":"application/json", "X-Bot-Signature":hmac.digest(hook.key, body, "sha256").hex()}
        with build_opener(ProxyHandler({})).open(Request(base+"/webhook/post", data=body, headers=headers)) as response:
            self.assertEqual(json.load(response), {"state":"OK","live":False})
        self.assertIn("example/0", self.call("/api/state")["contacts"])
        with self.assertRaises(HTTPError) as result:
            build_opener(ProxyHandler({})).open(base+"/api/state")
        self.assertEqual(result.exception.code, 404)
        result.exception.close()
        self.call("/api/webhook", dict(mode="off", revision=self.bot.revision))

    def test_login_window_exclusive_and_cancelled(self):
        other = self.login(True)
        release = threading.Event()

        def fake(login_view, **kwargs):
            login_view.image = b"test screen"
            release.wait(5)
            login_view.check()
            return "Shared"

        with patch("zalo_bot.web.bot.run_zalo", side_effect=fake):
            try:
                command = dict(kind="login", revision=self.revision)
                self.call("/api/zalo", command)
                self.call("/api/zalo", command, 409, cookie=other)
                self.call("/api/view", {}, 403, cookie=other)
                self.assertEqual(self.call("/api/view", {}), b"test screen")
                self.assertNotIn("test screen", json.dumps(self.call("/api/state")))
                self.call("/api/cancel", {})
            finally:
                release.set()
            self.bot.executor.submit(lambda: None).result(3)
            self.assertIsNone(self.bot.verified)
            self.call("/api/view", {}, 204)

    def test_no_frame_after_navigation_or_inactive_viewer(self):
        page = MagicMock()
        page.url = "https://chat.zalo.me/"
        self.assertFalse(login_screen(page))
        page.url = "https://id.zalo.me/"
        page.get_by_text.return_value.first.is_visible.return_value = True
        page.locator.return_value.count.return_value = 0
        self.assertTrue(login_screen(page))
        page.locator.return_value.count.return_value = 1
        self.assertFalse(login_screen(page))
        view = LoginView(self.bot.access, self.cookie)
        view.last_seen -= 18
        with self.assertRaises(RuntimeError):
            view.wait_for_login(page)
        page.screenshot.assert_not_called()
