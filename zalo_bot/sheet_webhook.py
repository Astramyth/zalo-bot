"""One signed Google Sheets endpoint. Jobs share the desktop's single Zalo executor."""
import hashlib
import hmac
import json
import re
import secrets
import socket
import sqlite3
import threading
import time
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import ProxyHandler, Request as LocalRequest, build_opener
from uuid import UUID

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from zalo_bot.daily_notice import ShopNotice, format_notice
from zalo_bot.integrations.data_sources import clean_text, spreadsheet_link
from zalo_bot.integrations.project_photos import drive_item, fetch_project_photos
from zalo_bot.integrations.zalo_web import run_zalo
from zalo_bot.paths import SCRIPT_PATH, STYLE_PATH

PORT = 8765
PATH = "/webhook/post"


def check_local_webhook():
    """Smoke test the packaged app without opening Chrome or a public tunnel."""
    from concurrent.futures import ThreadPoolExecutor
    from zalo_bot.ui import webhook_dialog  # Check that the dialog is bundled.

    SCRIPT_PATH.read_text("utf-8")
    STYLE_PATH.read_text("utf-8")
    with TemporaryDirectory() as directory, ThreadPoolExecutor(max_workers=1) as executor:
        hook = Webhook(Path(directory), "https://docs.google.com/spreadsheets/d/check/edit?gid=0",
                       "", False, executor, lambda _: None)
        hook.start(0)
        try:
            body = json.dumps(dict(action="PING", spreadsheetId="check", gid="0", live=False,
                                   timestamp=int(time.time()))).encode()
            request = LocalRequest(f"http://127.0.0.1:{hook.port}{PATH}", data=body, headers={
                "Content-Type": "application/json", "X-Bot-Signature": hmac.digest(hook.key, body, "sha256").hex()
            })
            with build_opener(ProxyHandler({})).open(request, timeout=5) as response:
                if json.load(response) != {"state": "OK", "live": False}:
                    raise RuntimeError("Webhook PING failed")
        finally:
            hook.stop()


def secret_key(directory):
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "webhook.key"
    if not path.exists():
        with path.open("x", encoding="ascii") as file:
            file.write(secrets.token_hex(32))
    key = path.read_text(encoding="ascii").strip()
    if not re.fullmatch("[0-9a-f]{64}", key):
        raise ValueError("Khóa webhook trên máy không hợp lệ.")
    return key


def source_ids(url):
    link = spreadsheet_link(url.strip())
    if not link or link[1] is None:
        raise ValueError("Dán URL tab Google Sheets có gid.")
    return link[0].split("/")[-1], link[1]


def report_from_row(row):
    if not isinstance(row, dict) or any(not isinstance(v, str) or len(v) > 1000 for v in row.values()):
        raise ValueError("Dòng dữ liệu không hợp lệ.")

    def field(name):
        return clean_text(row.get(name, ""))

    unit = field("unit").upper()
    if not re.fullmatch(r"[\w][\w./-]{1,69}", unit) or not any(c.isdigit() for c in unit):
        raise ValueError("Kiểm tra mã căn cột C.")
    if field("stock").casefold() not in {"", "còn hàng", "còn trống", "đang bán"}:
        raise ValueError("Trạng thái giỏ không cho phép đăng.")
    if field("blocked") != "no":
        raise ValueError("Căn đã bán hoặc đang book.")
    if not field("project") or not re.fullmatch(r"[1-9]\d{0,15}", field("price")):
        raise ValueError("Kiểm tra phân khu và giá trước VAT ở cột M.")
    for area in (field("area"), field("building") or "1"):
        if not re.fullmatch(r"\d{1,8}(?:\.\d{1,10})?", area) or float(area) <= 0:
            raise ValueError("Kiểm tra diện tích đất và diện tích xây dựng.")
    photo = drive_item(field("photo"))
    if not photo:
        raise ValueError("Thiếu link ảnh Drive hợp lệ ở cột W.")
    return ShopNotice(unit, field("project"), field("area").replace(".", ","), field("kind"),
                      format(int(field("price")), ",").replace(",", "."), photo, "Diện tích đất",
                      stock_status=field("stock"), building_area=field("building").replace(".", ","))


class Webhook:
    def __init__(self, directory, url, group, live, executor, log, all_photos=False):
        self.source = source_ids(url)
        self.group = " ".join(group.split())
        if live and not self.group:
            raise ValueError("Nhập nhóm nhận trước khi bật gửi thật.")
        self.live, self.all_photos = live, all_photos
        self.executor, self.log = executor, log
        self.key = secret_key(directory).encode("ascii")
        self.database = directory / "webhook.sqlite3"
        self.pending = {}
        self.lock = threading.Lock()
        self.accepting = False
        self.app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, redirect_slashes=False)
        self.app.post(PATH)(self.handle)

    def connect(self):
        db = sqlite3.connect(self.database, isolation_level=None)
        db.row_factory = sqlite3.Row
        return db

    def start(self, port=PORT):
        # Bind before recovery so another running instance cannot lose its queue.
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", port))
            self.port = listener.getsockname()[1]
            with closing(self.connect()) as db:
                db.execute("""CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY, fingerprint TEXT, source TEXT, unit TEXT, target TEXT,
                    live INTEGER, state TEXT, detail TEXT, created INTEGER)""")
                db.execute("""UPDATE jobs SET state='REVIEW', detail='Bot đã khởi động lại. Kiểm tra nhóm.'
                              WHERE state IN ('QUEUED','READY','SENDING')""")
            config = uvicorn.Config(self.app, log_config=None, access_log=False, proxy_headers=False,
                                    loop="asyncio", http="h11", ws="none", lifespan="off",
                                    timeout_keep_alive=3, timeout_graceful_shutdown=2)
            self.server = uvicorn.Server(config)
            self.thread = threading.Thread(target=self.server.run, kwargs={"sockets": [listener.dup()]}, daemon=True)
            self.accepting = True
            self.thread.start()
            for _ in range(200):
                if self.server.started:
                    return
                if not self.thread.is_alive():
                    break
                time.sleep(.01)
            self.stop()
            raise RuntimeError("Không khởi động được máy chủ webhook.")

    def stop(self):
        with self.lock:
            self.accepting = False
            for event in self.pending.values():
                event.set()
        self.server.should_exit = True
        self.thread.join(timeout=3)

    def busy(self):
        with self.lock:
            return bool(self.pending)

    async def handle(self, request: Request):
        if not request.headers.get("content-type", "").lower().startswith("application/json"):
            raise HTTPException(415)
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > 8192:
                raise HTTPException(413)
            body.extend(chunk)
        signature = request.headers.get("x-bot-signature", "")
        if not re.fullmatch("[a-f0-9]{64}", signature) or not hmac.compare_digest(
                signature, hmac.digest(self.key, body, "sha256").hex()):
            raise HTTPException(401)
        try:
            data = json.loads(body.decode("utf-8"))
            if type(data.get("timestamp")) is not int or abs(time.time() - data["timestamp"]) > 120:
                raise HTTPException(401)
            if (data["spreadsheetId"], data["gid"]) != self.source or data["live"] is not self.live:
                raise HTTPException(403)
            if data["action"] == "PING":
                return {"state": "OK", "live": self.live}
            request_id = str(UUID(data["requestId"]))
            if data["action"] not in ("POST_UNIT", "STATUS", "CONFIRM"):
                raise HTTPException(400)
            with self.lock:
                if not self.accepting:
                    raise HTTPException(503)
                return self.dispatch(request_id, data)
        except (KeyError, TypeError, ValueError, AttributeError, RecursionError):
            raise HTTPException(400) from None

    def dispatch(self, request_id, data):
        action = data["action"]
        with closing(self.connect()) as db:
            existing = db.execute("SELECT * FROM jobs WHERE id=?", (request_id,)).fetchone()
            if action == "STATUS":
                if not existing:
                    raise HTTPException(404)
                return {"state": existing["state"], "detail": existing["detail"]}
            row = data["row"]
            fingerprint = hashlib.sha256(json.dumps([self.source, self.group, self.live, row],
                                                     sort_keys=True).encode()).hexdigest()
            if existing:
                if existing["fingerprint"] != fingerprint:
                    raise HTTPException(409)
                if action == "CONFIRM" and existing["state"] == "READY" and request_id in self.pending:
                    self.pending[request_id].set()
                return {"state": existing["state"], "detail": existing["detail"]}
            if action != "POST_UNIT":
                raise HTTPException(404)
            try:
                report = report_from_row(row)
            except ValueError as error:
                return {"state": "ERROR", "detail": str(error)}
            if db.execute("SELECT 1 FROM jobs WHERE unit=? AND state IN ('QUEUED','READY','SENDING')",
                          (report.unit,)).fetchone():
                raise HTTPException(409)
            db.execute("INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?,?)",
                       (request_id, fingerprint, "/".join(self.source), report.unit, self.group,
                        self.live, "QUEUED", "Đang chờ", int(time.time())))
            self.pending[request_id] = threading.Event()
            try:
                self.executor.submit(self.process, request_id, report, time.monotonic())
            except RuntimeError:
                self.pending.pop(request_id, None)
                db.execute("DELETE FROM jobs WHERE id=?", (request_id,))
                raise HTTPException(503) from None
            return JSONResponse({"state": "QUEUED"}, status_code=202)

    def update(self, request_id, state, detail):
        with closing(self.connect()) as db:
            db.execute("UPDATE jobs SET state=?, detail=? WHERE id=?", (state, detail, request_id))

    def process(self, request_id, report, started):
        state, detail = "ERROR", "Không xử lý được yêu cầu."
        try:
            template = format_notice(report)
            if not self.live:
                self.log(f"Chạy thử · {template.text}")
                state, detail = "TESTED", "Thử OK · chưa tải ảnh, chưa gửi Zalo"
                return
            if not self.accepting or time.monotonic() - started > 120:
                detail = "Quá hạn chờ. Hãy tick lại."
                return
            with TemporaryDirectory(prefix="zalo-hook-") as directory:
                photos = fetch_project_photos(report, directory, self.all_photos)
                if not photos:
                    raise ValueError("Không có ảnh.")
                # A second signed snapshot protects against edits while queued/downloading.
                self.update(request_id, "READY", "Chờ kiểm tra lại dòng")
                if not self.pending[request_id].wait(30) or not self.accepting or time.monotonic() - started > 150:
                    detail = "Chưa xác nhận lại dữ liệu. Không gửi."
                    return
                self.update(request_id, "SENDING", "Đang gửi")
                state, detail = "REVIEW", "Chưa xác nhận đủ chữ và ảnh. Kiểm tra nhóm trước khi thử lại."
                run_zalo(group=self.group, template=template, photos=photos, unit_code=report.unit)
                state, detail = "SENT", "Đã gửi chữ và ảnh"
        except Exception as error:
            if state == "ERROR":
                detail = "Không tải được ảnh. Kiểm tra link và quyền Drive."
            self.log(f"{report.unit} · {str(error).splitlines()[0][:180] if str(error) else type(error).__name__}")
        finally:
            try:
                self.update(request_id, state, detail)
                self.log(f"{report.unit} · {detail}")
            finally:
                with self.lock:
                    self.pending.pop(request_id, None)
