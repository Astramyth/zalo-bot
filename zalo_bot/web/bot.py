"""One sender, shared routing and serialized changes by multiple managers."""
import json
import secrets
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict

from fastapi import HTTPException

from zalo_bot.activity import snapshot
from zalo_bot.integrations.data_sources import clean_text, spreadsheet_link, workbook_index
from zalo_bot.integrations.zalo_web import ZaloGroupError, ZaloLoginRequired, run_zalo
from zalo_bot.schedules import change_schedule, list_schedules, local_time
from zalo_bot.sheet_webhook import PORT, Webhook, group_names, normalize_groups, source_tabs
from zalo_bot.workbooks import configured_script, project, saved_urls, workbook_urls, write_settings
from .access import Access
from .login import LoginView


def read_json(path, default):
    return json.loads(path.read_text("utf-8-sig")) if path.is_file() else default


def read_books(directory, app_dir):
    urls = saved_urls(directory, app_dir)
    groups = read_json(directory / "webhook-groups.json", {})
    saved = groups["groups"] if groups.get("separate") is True else {}
    names = read_json(directory / "webhook-sheet-names.json", {})
    books = {}
    for key, gid in source_tabs(urls) if urls else ():
        title, tabs = project(key)
        info = names.get(key, {})
        book = books.setdefault(key, dict(title=info.get("title", title), sheets={},
                                          group=normalize_groups(saved.get(key, ""))))
        book["sheets"][gid] = info.get("sheets", tabs).get(gid, f"Sheet {gid}")
    return books


def book_urls(books):
    return workbook_urls({key: book["sheets"] for key, book in books.items()})


def destinations(books):
    return {key: book["group"] for key, book in books.items()}


class Bot:
    def __init__(self, directory, app_dir, port=PORT):
        self.directory = directory
        self.app_dir = app_dir
        self.database = directory / "webhook.sqlite3"
        self.access = Access(directory)
        self.port = port
        self.books = read_books(directory, app_dir)
        self.scans = {}
        self.lock = threading.Lock()
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.revision = secrets.token_hex(16)
        self.hook = self.view = None
        self.busy = self.result = self.account = ""
        self.check_id = 0
        self.verified = None
        self.preview = ""

    def close(self):
        with self.lock:
            if self.view:
                self.view.cancel()
            if self.hook:
                self.hook.stop()
        self.executor.shutdown()

    def state(self, user):
        with self.lock:
            hook = self.hook
            mode = "off"
            if hook:
                mode = ("live" if hook.live else "test") if hook.thread.is_alive() else "lost"
            state = dict(user=user, revision=self.revision, mode=mode, books=self.books,
                         account=self.account, verified=self.verified, busy=self.busy,
                         checkId=self.check_id, result=self.result, preview=self.preview, sending=bool(hook and hook.busy()),
                         contacts={"/".join(k): t for k, t in hook.contacts.copy().items()} if hook else {},
                         last=hook.last_contact if hook else None)
        now = int(time.time())
        data = snapshot(self.database, now, 3600, 24)
        plans = list_schedules(self.database)
        state.update(now=now, totals=dict(data.totals), pending=data.pending, plans=plans,
                     recent=[asdict(row) for row in data.recent], history=self.access.history())
        return state

    def guard(self, revision, *, stopped=True):
        if revision != self.revision:
            raise HTTPException(409, "Cấu hình vừa thay đổi. Hãy mở lại và kiểm tra trước khi tiếp tục.")
        if stopped and self.hook:
            raise HTTPException(409, "Dừng webhook trước khi đổi cấu hình hoặc tài khoản.")
        if self.busy:
            raise HTTPException(409, "Bot đang thao tác trên Zalo. Vui lòng đợi.")

    def changed(self, user, action):
        self.revision = secrets.token_hex(16)
        self.access.record(user, action)

    def scan(self, revision, url):
        with self.lock:
            self.guard(revision)
        link = spreadsheet_link(url.strip()) if len(url.split()) == 1 else None
        if not link:
            raise ValueError("Dán một liên kết Google Sheets hợp lệ.")
        base = link[0]
        key = base.split("/")[-1]
        title, tabs = workbook_index(base)
        names = {tab.gid: tab.name for tab in tabs}
        with self.lock:
            self.guard(revision)
            if len(self.scans) >= 50:
                self.scans.clear()
            self.scans[key] = names
        return dict(key=key, title=title or project(key)[0], sheets=names)

    def save(self, user, change):
        with self.lock:
            self.guard(change.revision)
            key = change.key
            books = self.books.copy()
            if change.remove:
                if key not in books:
                    raise ValueError("Không tìm thấy giỏ hàng.")
                action = f"Gỡ giỏ hàng {books.pop(key)['title']}"
            else:
                title, group = clean_text(change.title), normalize_groups(change.group)
                names = {**books.get(key, {}).get("sheets", {}), **self.scans.get(key, {})}
                if not title or not change.gids or not set(change.gids) <= names.keys():
                    raise ValueError("Kiểm tra tên giỏ hàng và quét lại các sheet được phép đăng.")
                sheets = {gid: names[gid] for gid in change.gids}
                books[key] = dict(title=title, sheets=sheets, group=group)
                recipients = " · ".join(group_names(group)) or "Chưa chọn nhóm"
                action = f"Lưu {title} · {len(sheets)} sheet → {recipients}"
            urls = book_urls(books)
            names = {k: dict(title=b["title"], sheets=b["sheets"]) for k, b in books.items()}
            groups = dict(separate=True, groups=destinations(books))
            try:
                write_settings(self.directory / "webhook-sheet-names.json", json.dumps(names, ensure_ascii=False))
                write_settings(self.directory / "webhook-groups.json", json.dumps(groups, ensure_ascii=False))
                write_settings(self.directory / "webhook-tabs.txt", urls)
            except OSError:
                self.books = read_books(self.directory, self.app_dir)
                self.revision = secrets.token_hex(16)
                raise
            self.books = books
            self.scans.pop(key, None)
            self.changed(user, action)

    def script(self):
        with self.lock:
            return configured_script(book_urls(self.books))

    def schedule(self, user, edit):
        with self.lock:
            item = next((p for p in list_schedules(self.database) if p["id"] == edit.id), None)
            if not item or item["due"] != edit.due:
                raise ValueError("Lịch đã thay đổi. Kiểm tra lại.")
            change_schedule(self.database, item, edit.wanted)
            action = f"Đổi giờ sang {local_time(edit.wanted)}" if edit.wanted else "Hủy lịch"
            self.access.record(user, f"{action} · {item['unit']} · {item['tab']}")

    def message(self, text):
        if text.startswith("Chạy thử →"):
            self.preview = text

    def webhook(self, user, request):
        with self.lock:
            if request.mode == "off":
                self.guard(request.revision, stopped=False)
                if not self.hook:
                    raise HTTPException(409, "Webhook đã dừng.")
                self.hook.stop(only_if_idle=True)
                self.hook = None
                self.preview = ""
                self.changed(user, "Dừng webhook")
                return
            self.guard(request.revision)
            live = request.mode == "live"
            if live and (not self.verified or request.confirm != destinations(self.books)):
                raise ValueError("Kiểm tra phiên Zalo và xác nhận đúng nhóm nhận của từng giỏ trước khi gửi thật.")
            hook = Webhook(self.directory, book_urls(self.books), destinations(self.books),
                           live, self.executor, self.message)
            try:
                hook.start(self.port)
            except OSError as error:
                raise ValueError("Không mở được cổng webhook. Kiểm tra bot Windows có đang chạy không.") from error
            self.hook = hook
            self.changed(user, "Bật gửi thật" if live else "Bật chạy thử")

    def connect(self, user, token, command):
        with self.lock:
            kind = command.kind
            self.guard(command.revision, stopped=kind != "account")
            if self.hook and self.hook.busy():
                raise HTTPException(409, "Chờ bot xử lý xong bài đăng.")
            group = clean_text(command.group)
            if kind == "group" and not group:
                raise ValueError("Nhập tên nhóm Zalo cần kiểm tra.")
            if kind == "login":
                self.view = LoginView(self.access, token)
                self.access.record(user, "Mở đăng nhập Zalo dùng chung")
            self.busy = kind
            self.result = ""
            self.check_id += 1
            self.executor.submit(self._check, user, kind, group, self.view)
            return self.check_id

    def _check(self, user, kind, group, view):
        try:
            if kind == "group":
                message = run_zalo(group=group)
            else:
                name = run_zalo(login=bool(view), account_info=True, login_view=view)
                message = "Đã xác nhận phiên Zalo."
        except Exception as exc:
            with self.lock:
                if kind == "account":
                    self.verified, self.account = None, ""
                if kind == "group" and isinstance(exc, (ZaloGroupError, ZaloLoginRequired)):
                    self.result = str(exc)
                elif kind == "group":
                    self.result = f"Chưa xác nhận được nhóm “{group}”. Kiểm tra tên và phiên Zalo."
                elif view:
                    self.result = "Đã dừng đăng nhập. Phiên đã lưu được giữ nguyên."
                else:
                    self.result = "Cần đăng nhập Zalo." if isinstance(exc, ZaloLoginRequired) else "Không kiểm tra được Chrome."
        else:
            with self.lock:
                self.result = message
                if kind != "group":
                    self.account, self.verified = name, int(time.time())
                if view:
                    self.changed(user, f"Kết nối Zalo · {name or 'Chưa đọc được tên'}")
        finally:
            with self.lock:
                if view:
                    view.cancel()
                self.view = None
                self.busy = ""
