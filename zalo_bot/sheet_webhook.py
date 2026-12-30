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
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import closing
from dataclasses import dataclass, field
from itertools import islice
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import ProxyHandler, Request as LocalRequest, build_opener
from uuid import UUID

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from zalo_bot.activity import rejected
from zalo_bot.daily_notice import ShopNotice, format_notice
from zalo_bot.integrations.data_sources import clean_text, promotion_text, spreadsheet_link
from zalo_bot.integrations.project_photos import ProjectPhotoError, drive_item, fetch_project_photos
from zalo_bot.integrations.zalo_web import ZaloComposeError, ZaloGroupError, ZaloLoginRequired, run_zalo
from zalo_bot.paths import SCRIPT_PATH, SIDEBAR_PATH, STYLE_PATH
from zalo_bot.post_fields import webhook_fields
from zalo_bot.schedules import check_plan, init_schedules, plan_action

PORT = 8765
PATH = "/webhook/post"


def check_local_webhook():
    """Smoke test the packaged app without opening Chrome or a public tunnel."""
    from zalo_bot.ui import webhook_dialog  # Check that the dialog is bundled.

    SCRIPT_PATH.read_text("utf-8")
    SIDEBAR_PATH.read_text("utf-8")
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


def source_tabs(urls):
    tabs = tuple(dict.fromkeys(source_ids(line) for line in urls.splitlines() if line.strip()))
    if not tabs:
        raise ValueError("Nhập ít nhất một đường dẫn Google Sheets có gid.")
    return tabs


def group_names(value):
    return [value] if isinstance(value, str) else value


def normalize_groups(value):
    names = group_names(value)
    if not isinstance(names, list) or not all(isinstance(name, str) for name in names):
        raise ValueError("Danh sách nhóm Zalo không hợp lệ.")
    names = [clean_text(name) for name in names]
    if any(len(name) > 200 for name in names):
        raise ValueError("Tên nhóm Zalo không được quá 200 ký tự.")
    if len(names) <= 1:
        return names[0] if names else ""
    if not all(names):
        raise ValueError("Nhập tên hoặc xóa dòng nhóm còn trống.")
    if len(set(map(str.casefold, names))) != len(names):
        raise ValueError("Các nhóm nhận trong cùng một giỏ không được trùng tên.")
    return names


def report_from_row(row):
    if not isinstance(row, dict) or any(not isinstance(v, str) or len(v) > 1000
                                       for k, v in row.items() if k != "styles"):
        raise ValueError("Dòng dữ liệu không hợp lệ.")

    def field(name):
        return clean_text(row.get(name, ""))

    unit = field("unit").upper()
    if not re.fullmatch(r"[\w][\w./-]{1,69}", unit) or not any(c.isdigit() for c in unit):
        raise ValueError("Kiểm tra mã căn cột C.")
    if field("blocked") != "no":
        raise ValueError("Căn đã bán hoặc đang book.")
    if field("stock").casefold() == "check admin":
        raise ValueError("Check Admin · Xác nhận tình trạng căn với quản lý.")
    if field("stock").casefold() not in {"", "còn hàng", "còn trống", "đang bán"}:
        raise ValueError("Trạng thái giỏ không cho phép đăng.")
    if not field("project") or not re.fullmatch(r"[1-9]\d{0,15}", field("price")):
        raise ValueError("Kiểm tra phân khu và giá bán chưa VAT.")
    tim = field("areaType") == "tim"
    for area in (field("area"), field("net" if tim else "building")):
        if not re.fullmatch(r"\d{1,8}(?:\.\d{1,10})?", area) or float(area) <= 0:
            raise ValueError("Kiểm tra diện tích căn.")
    photo = drive_item(field("photo"))
    if not photo:
        raise ValueError("Thiếu link ảnh Drive hợp lệ ở cột Hình căn.")
    kind = field("kind")
    if not promotion_text(kind):
        raise ValueError("Thiếu loại căn.")
    area_label = "Diện tích tim tường" if tim else "Diện tích đất"
    return ShopNotice(unit, field("project"), field("area").replace(".", ","), kind,
                      format(int(field("price")), ",").replace(",", "."), photo, area_label,
                      stock_status=field("stock"), building_area=field("building").replace(".", ","),
                      net_area=field("net").replace(".", ","), **webhook_fields(row),
                      # Older Apps Script versions only set loans=yes for HVB.
                      loan_photos=tim or field("loans") == "yes")


@dataclass
class PendingPost:
    report: ShopNotice
    gid: str
    confirmed: threading.Event = field(default_factory=threading.Event)
    download: Future | None = None

    def load(self, all_photos):
        directory = TemporaryDirectory(prefix="zalo-hook-")
        try:
            return directory, fetch_project_photos(self.report, directory.name, all_photos, gid=self.gid)
        except Exception:
            directory.cleanup()
            raise


class Webhook:
    def __init__(self, directory, url, group: str | dict[str, str | list[str]], live, executor, log, all_photos=False):
        self.sources = source_tabs(url)
        self.groups = {}
        for file_id, _ in self.sources:
            value = group if isinstance(group, str) else group.get(file_id, "")
            # Normalized names contain no newlines. Single-group rows keep their original SQLite target.
            self.groups[file_id] = "\n".join(group_names(normalize_groups(value)))
        if live and not all(self.groups.values()):
            raise ValueError("Nhập đủ nhóm nhận cho từng giỏ trước khi bật gửi thật.")
        names = {name for target in self.groups.values() for name in target.splitlines()}
        self.destination = next(iter(names)) if len(names) == 1 else f"{len(names)} nhóm Zalo"
        self.live, self.all_photos = live, all_photos
        self.executor, self.log = executor, log
        self.key = secret_key(directory).encode("ascii")
        self.database = directory / "webhook.sqlite3"
        self.loader = ThreadPoolExecutor(max_workers=1)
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
        self.started_at = int(time.time())
        self.last_contact = None
        self.contacts = {}
        # Bind before recovery so another running instance cannot lose its queue.
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", port))
            self.port = listener.getsockname()[1]
            with closing(self.connect()) as db:
                db.execute("""CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY, fingerprint TEXT, source TEXT, unit TEXT, target TEXT,
                    live INTEGER, state TEXT, detail TEXT, created INTEGER)""")
                db.execute("""CREATE TABLE IF NOT EXISTS group_receipts (
                    job_id TEXT NOT NULL, target TEXT NOT NULL, PRIMARY KEY(job_id, target))""")
                db.execute("CREATE TABLE IF NOT EXISTS job_albums (job_id TEXT PRIMARY KEY, photos BLOB NOT NULL)")
                init_schedules(db)
                db.execute("""UPDATE jobs SET state='REVIEW', detail='Bot đã khởi động lại. Kiểm tra nhóm.'
                              || CASE WHEN state='SENDING' THEN char(10) || detail ELSE '' END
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

    def stop(self, *, only_if_idle=False):
        with self.lock:
            if only_if_idle and self.pending:
                raise RuntimeError("Chờ xử lý xong bài đang gửi trước khi dừng webhook.")
            self.accepting = False
            for post in self.pending.values():
                post.confirmed.set()
            self.loader.shutdown(wait=False, cancel_futures=True)
        self.server.should_exit = True
        self.thread.join(timeout=3)

    def busy(self):
        with self.lock:
            return bool(self.pending)

    def contact(self, data):
        self.last_contact = int(time.time())
        self.contacts[data["spreadsheetId"], data["gid"]] = self.last_contact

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
            if (data["spreadsheetId"], data["gid"]) not in self.sources or data["live"] is not self.live:
                raise HTTPException(403)
            if data["action"] == "PING":
                self.contact(data)
                return {"state": "OK", "live": self.live}
            request_id = str(UUID(data["requestId"]))
            if data["action"] not in ("POST_UNIT", "STATUS", "CONFIRM", "PLAN", "CLOSE_PLAN", "POLL"):
                raise HTTPException(400)
            with self.lock:
                if not self.accepting:
                    raise HTTPException(503)
                response = self.dispatch(request_id, data)
                self.contact(data)
                return response
        except (KeyError, TypeError, ValueError, AttributeError, RecursionError):
            raise HTTPException(400) from None

    def dispatch(self, request_id, data):
        action = data["action"]
        source = (data["spreadsheetId"], data["gid"])
        group = self.groups[source[0]]
        with closing(self.connect()) as db:
            if action in ("PLAN", "CLOSE_PLAN", "POLL"):
                db.execute("BEGIN IMMEDIATE")
                if db.execute("SELECT 1 FROM jobs WHERE id=?", (request_id,)).fetchone():
                    raise HTTPException(409)
                result = plan_action(db, data, request_id, self.groups, self.live, self.started_at, self.sources)
                db.commit()
                return result
            existing = db.execute("SELECT * FROM jobs WHERE id=?", (request_id,)).fetchone()
            if existing:
                if existing["source"] != "/".join(source):
                    raise HTTPException(409)
                # Only the summary is public. Group names and timings stay in the local ledger.
                detail = existing["detail"].partition("\n")[0]
                result = {"state": existing["state"], "detail": detail}
                if action == "STATUS":
                    return result
            elif action == "STATUS":
                raise HTTPException(404)
            row = data["row"]
            fingerprint = hashlib.sha256(json.dumps([source, group, self.live, row],
                                                     sort_keys=True).encode()).hexdigest()
            if existing:
                if existing["fingerprint"] != fingerprint:
                    raise HTTPException(409)
                if action == "CONFIRM" and existing["state"] == "READY" and request_id in self.pending:
                    self.pending[request_id].confirmed.set()
                return result
            if action != "POST_UNIT":
                raise HTTPException(404)
            db.execute("BEGIN IMMEDIATE")
            check_plan(db, data, request_id, group, self.live)
            try:
                report = report_from_row(row)
            except ValueError as error:
                # Scheduled errors already appear in the ledger through CLOSE_PLAN.
                if data.get("planDue") is None:
                    rejected(db, request_id, row, group, self.live, str(error))
                    db.commit()
                return {"state": "ERROR", "detail": str(error)}
            pending = db.execute("SELECT target FROM jobs WHERE unit=? AND state IN ('QUEUED','READY','SENDING')",
                                 (report.unit,))
            names = set(group.casefold().split("\n"))
            if any(names.intersection(target.casefold().split("\n")) for target, in pending):
                raise HTTPException(409)
            # A fresh tick gets a new ID. Resume only the last identical partial post, never a new appointment.
            previous_id = None
            if self.live and len(names) > 1 and data.get("planDue") is None:
                previous = db.execute("""SELECT id, fingerprint, state FROM jobs
                    WHERE source=? AND unit=? AND live=1 AND state IN ('SENT','REVIEW')
                    ORDER BY rowid DESC LIMIT 1""", ("/".join(source), report.unit)).fetchone()
                if previous and previous["state"] == "REVIEW" and previous["fingerprint"] == fingerprint:
                    previous_id = previous["id"]
            db.execute("INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?,?)",
                       (request_id, fingerprint, "/".join(source), report.unit, group,
                        self.live, "QUEUED", "Đang chờ", int(time.time())))
            db.execute("UPDATE schedules SET state='DISPATCHED',updated=? WHERE id=?",
                       (int(time.time()), request_id))
            db.commit()
            self.pending[request_id] = PendingPost(report, source[1])
            try:
                self.executor.submit(self.process, request_id, group, time.monotonic(), previous_id)
            except RuntimeError:
                self.pending.pop(request_id, None)
                db.execute("DELETE FROM jobs WHERE id=?", (request_id,))
                db.execute("UPDATE schedules SET state='ERROR',detail='Không tạo được lệnh gửi.' WHERE id=?",
                           (request_id,))
                raise HTTPException(503) from None
            self.prefetch()
            return JSONResponse({"state": "QUEUED"}, status_code=202)

    def prefetch(self):
        # Under self.lock, keep only the current and next album ready for the single Zalo sender.
        if self.live and self.accepting:
            for post in islice(self.pending.values(), 2):
                if post.download is None:
                    post.download = self.loader.submit(post.load, self.all_photos)

    def update(self, request_id, state, detail):
        with closing(self.connect()) as db:
            db.execute("UPDATE jobs SET state=?, detail=? WHERE id=?", (state, detail, request_id))

    def send_group(self, group, unit, template, photos):
        try:
            run_zalo(group=group, template=template, photos=photos, unit_code=unit)
        except ZaloLoginRequired:
            return "ERROR", "Chưa gửi. Kiểm tra phiên đăng nhập Zalo."
        except ZaloGroupError:
            return "ERROR", "Chưa gửi. Không xác nhận được nhóm nhận trên Zalo."
        except ZaloComposeError as error:
            return "ERROR", f"Chưa gửi. {error}"
        except Exception as error:
            self.log(f"{unit} · {group} · {str(error).splitlines()[0][:180] if str(error) else type(error).__name__}")
            return "REVIEW", "Chưa xác nhận đủ chữ và ảnh. Kiểm tra nhóm trước khi thử lại."
        return "SENT", f"Đã gửi chữ và {len(photos)} ảnh"

    def send_groups(self, request_id, target, unit, template, photos, previous_id=None):
        if "\n" not in target:
            self.update(request_id, "SENDING", "Đang gửi")
            return self.send_group(target, unit, template, photos)

        names = target.split("\n")
        details = []
        # The same Drive link can yield different files. Compare ordered digests, never temporary paths.
        album = b"".join(hashlib.sha256(photo.read_bytes()).digest() for photo in photos)
        with closing(self.connect()) as db:
            db.execute("INSERT INTO job_albums VALUES (?,?)", (request_id, album))
            if previous_id:
                db.execute("""INSERT INTO group_receipts SELECT ?,target FROM group_receipts
                    JOIN job_albums USING (job_id) WHERE job_id=? AND photos=?""", (request_id, previous_id, album))
            sent = {name for name, in db.execute("SELECT target FROM group_receipts WHERE job_id=?", (request_id,))}
            uncertain = False
            for name in names:
                if name in sent:
                    message = "Đã gửi ở lượt trước, không gửi lại."
                elif not self.accepting:
                    message = "Chưa gửi. Bot đang dừng."
                else:
                    progress = "\n".join(["Đang gửi", *details, f"{name} · Chưa xác nhận"])
                    self.update(request_id, "SENDING", progress)
                    status, message = self.send_group(name, unit, template, photos)
                    if status == "SENT":
                        db.execute("INSERT INTO group_receipts VALUES (?,?)", (request_id, name))
                        sent.add(name)
                    elif status == "REVIEW":
                        uncertain = True
                details.append(f"{name} · {message}")

        count = f"{len(sent)}/{len(names)} nhóm"
        if len(sent) == len(names):
            state, summary = "SENT", f"Đã gửi chữ và {len(photos)} ảnh vào {count}"
        elif sent or uncertain:
            state, summary = "REVIEW", f"Đã xác nhận {count}. Xem Nhật ký trước khi đăng lại."
        else:
            state, summary = "ERROR", f"Chưa gửi được nhóm nào ({count}). Xem Nhật ký."
        return state, "\n".join([summary, *details])

    def process(self, request_id, group, started, previous_id):
        with self.lock:
            post = self.pending[request_id]
        report = post.report
        state, detail = "ERROR", "Không xử lý được yêu cầu."
        try:
            if not self.live:
                self.log(f"Chạy thử → {group or 'Chưa chọn nhóm'} · {format_notice(report).text}")
                state, detail = "TESTED", "Thử OK · chưa tải ảnh, chưa gửi Zalo"
                return
            downloading = time.monotonic()
            if post.download is None or post.download.cancelled():
                detail = "Bot đang dừng. Chưa gửi."
                return
            directory, photos = post.download.result()
            with directory:
                if not self.accepting or downloading - started > 120:
                    detail = "Quá hạn chờ. Hãy tick lại."
                    return
                template = format_notice(report)
                if not photos:
                    raise ValueError("Không có ảnh.")
                # A second signed snapshot protects against edits while queued/downloading.
                ready = time.monotonic()
                self.update(request_id, "READY", "Chờ kiểm tra lại dòng")
                confirmed = post.confirmed.wait(30)
                sending = time.monotonic()
                if not confirmed or not self.accepting or sending - started > 150:
                    detail = "Chưa xác nhận lại dữ liệu. Không gửi."
                    return
                state, detail = "REVIEW", "Chưa xác nhận đủ chữ và ảnh. Kiểm tra nhóm trước khi thử lại."
                state, detail = self.send_groups(request_id, group, report.unit, template, photos, previous_id)
                if state == "SENT":
                    sent = time.monotonic()
                    detail += (f"\nTổng {sent - started:.1f}s · Chờ lượt {downloading - started:.1f}s"
                               f" · Drive {ready - downloading:.1f}s · Chờ Sheet {sending - ready:.1f}s"
                               f" · Zalo {sent - sending:.1f}s")
        except ProjectPhotoError as error:
            detail = str(error)
        except Exception as error:
            if state == "ERROR":
                detail = "Không tải được ảnh. Kiểm tra link và quyền Drive."
            self.log(f"{report.unit} · {str(error).splitlines()[0][:180] if str(error) else type(error).__name__}")
        finally:
            try:
                self.update(request_id, state, detail)
                self.log(f"{report.unit} → {group or 'Chưa chọn nhóm'} · {detail}")
            finally:
                with self.lock:
                    self.pending.pop(request_id, None)
                    self.prefetch()
