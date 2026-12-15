import hmac
import json
import shutil
import subprocess
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, ProxyHandler, build_opener
from uuid import uuid4

from zalo_bot.paths import SCRIPT_PATH
from zalo_bot.sheet_webhook import PATH, Webhook, report_from_row, secret_key


ROW = dict(unit="VK4-83", project="Bạch Vân", kind="BTSL", area="120.5", building="215",
           price="9350590123", photo="https://drive.google.com/drive/folders/example",
           stock="", blocked="no")
URL = "https://docs.google.com/spreadsheets/d/example/edit?gid=123"


class WebhookTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(self.executor.shutdown)
        self.sender = self.enter_patch("zalo_bot.sheet_webhook.run_zalo")
        self.photos = self.enter_patch("zalo_bot.sheet_webhook.fetch_project_photos")
        self.photos.return_value = ("sample.jpg",)
        self.logs = []
        self.hook = Webhook(self.root, URL, "Test only", False, self.executor, self.logs.append)
        self.hook.start(0)
        self.addCleanup(self.hook.stop)
        self.endpoint = f"http://127.0.0.1:{self.hook.port}{PATH}"
        self.job = str(uuid4())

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

    def wait_for(self, expected):
        for _ in range(100):
            state = self.request("STATUS")[1].get("state")
            if state == expected:
                return
            time.sleep(.02)
        self.fail(f"{state} != {expected}")

    def test_hmac_source_timestamp_and_mode(self):
        self.assertEqual(secret_key(self.root).encode(), self.hook.key)
        self.assertEqual(self.request("PING")[1], {"state": "OK", "live": False})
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
        self.assertIn("9.350.590.123", self.logs[0])
        self.photos.assert_not_called()
        self.sender.assert_not_called()

    def test_data_guards(self):
        for change in ({"blocked": "yes"}, {"stock": "Đang book"}, {"stock": "ĐÃ BÁN"},
                       {"photo": ""}, {"photo": "https://example.com/x"}, {"price": "0"}, {"area": "N/A"}):
            self.assertEqual(self.request(row=dict(ROW, **change))[1]["state"], "ERROR")
        self.assertEqual(report_from_row(ROW).area, "120,5")
        self.sender.assert_not_called()

    def test_duplicate_pending_and_changed_snapshot(self):
        self.hook.live = True
        self.request()
        self.wait_for("READY")
        self.assertEqual(self.request(requestId=str(uuid4()))[0], 409)
        self.assertEqual(self.request("CONFIRM", row=dict(ROW, price="999"))[0], 409)
        self.sender.assert_not_called()
        self.request("CONFIRM")
        self.wait_for("SENT")
        self.request("CONFIRM")
        self.sender.assert_called_once()
        self.assertEqual(self.sender.call_args.kwargs["group"], "Test only")

    def test_ambiguous_delivery_does_not_retry(self):
        self.hook.live = True
        self.sender.side_effect = RuntimeError("Đã gửi chữ. Ảnh lỗi.")
        self.request()
        self.wait_for("READY")
        self.request("CONFIRM")
        self.wait_for("REVIEW")
        self.assertEqual(self.request()[1]["state"], "REVIEW")
        self.sender.assert_called_once()

    def test_dialog_scopes_copied_script_and_leaves_live_off(self):
        from PySide6.QtWidgets import QApplication
        from zalo_bot.ui.main_window import NoticeWindow
        from zalo_bot.ui.webhook_dialog import WebhookDialog
        app = QApplication.instance() or QApplication([])
        with (patch.object(NoticeWindow, "refresh_account"), patch.object(NoticeWindow, "refresh_source_history"),
              patch("zalo_bot.ui.webhook_dialog.DATA_DIR", self.root), patch.object(QApplication, "clipboard") as clipboard):
            window = NoticeWindow()
            try:
                dialog = WebhookDialog(window)
                dialog.url.setText(URL)
                dialog.copy_script()
                script = clipboard.return_value.setText.call_args.args[0]
                self.assertIn("const FILE_ID = 'example';", script)
                self.assertIn("const TAB_ID = '123';", script)
                self.assertNotIn(self.hook.key.decode(), script)
                self.assertFalse(dialog.live.isChecked())
                self.assertTrue(dialog.quick.isChecked())
                app.processEvents()
            finally:
                window.close()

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
const data = Array(24).fill('');
[ [2,'Bạch Vân'], [3,'VK4-83'], [10,120.5], [13,9350590123] ].forEach(([i,v])=>data[i-1]=v);
const cell = {getColumn:()=>28, getRow:()=>5, getNumRows:()=>1, getNumColumns:()=>1,
 getValues:()=>[data], getDisplayValues:()=>[TITLE], getDisplayValue:()=>data[2],
 getRichTextValue:()=>null, getBackgrounds:()=>[Array(24).fill('#ffffff')],
 createTextFinder:()=>({matchEntireCell:()=>({findAll:()=>[1]})}),
 isChecked:()=>checked, uncheck:()=>{checked=false}, getSheet:()=>sheet,
 setValue(v){status=v;return this}, getNote:()=>note, setNote(v){note=v;return this}, clearNote(){note=''}};
const sheet = {getSheetId:()=>123, getRange:()=>cell, getName:()=>'Độc quyền GH HVB'};
const UrlFetchApp = {fetch:(url,p)=>{
 if(!wire)wire=p;
 return {getResponseCode:()=>200, getContentText:()=>JSON.stringify(
 JSON.parse(p.payload).action==='STATUS'?{state:'TESTED',detail:'Test OK'}:{state:'QUEUED'})}}};
postOnEdit({source:{getId:()=>FILE_ID}, range:cell, value:'TRUE'});
if(checked || note || !status.startsWith('Test OK'))throw Error('checkbox or status');
console.log(JSON.stringify(wire));
"""
        script = SCRIPT_PATH.read_text("utf-8")
        script = script.replace("YOUR_SPREADSHEET_ID", "example").replace("YOUR_GID", "123")
        result = subprocess.run(["node", "-"], input=script + harness, capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
        wire = json.loads(result.stdout)
        self.hook.key = b"a" * 64
        self.job = json.loads(wire["payload"])["requestId"]
        self.assertEqual(self.send(wire["payload"].encode(), wire["headers"]["X-Bot-Signature"])[0], 202)
        self.wait_for("TESTED")
        self.sender.assert_not_called()
