"""Local manager accounts. Session identifiers never leave the HttpOnly cookie."""
import hashlib
import hmac
import re
import secrets
import sqlite3
import threading
import time
from collections import deque
from contextlib import closing

from fastapi import HTTPException

LIFETIME = 8 * 3600


def derive(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600_000)


class Access:
    def __init__(self, directory):
        directory.mkdir(parents=True, exist_ok=True)
        self.path = directory / "web-admin.sqlite3"
        self.sessions = {}
        self.attempts = deque()
        self.lock = threading.Lock()
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("CREATE TABLE IF NOT EXISTS managers(name TEXT PRIMARY KEY, salt BLOB, digest BLOB)")
            db.execute("""CREATE TABLE IF NOT EXISTS audit(
                created INTEGER, manager TEXT, action TEXT)""")

    def users(self):
        with closing(sqlite3.connect(self.path)) as db:
            return [row[0] for row in db.execute("SELECT name FROM managers ORDER BY name")]

    def set_user(self, name, password):
        if not re.fullmatch(r"[a-z0-9][a-z0-9_.@-]{0,79}", name):
            raise ValueError("Tên tài khoản cần viết thường, không dấu và không có khoảng trắng.")
        if not 12 <= len(password) <= 256 or not password.strip():
            raise ValueError("Dùng mật khẩu riêng dài từ 12 đến 256 ký tự.")
        salt = secrets.token_bytes(16)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT OR REPLACE INTO managers VALUES (?,?,?)", (name, salt, derive(password, salt)))

    def remove(self, name):
        with closing(sqlite3.connect(self.path)) as db, db:
            if not db.execute("DELETE FROM managers WHERE name=?", (name,)).rowcount:
                raise ValueError("Không tìm thấy tài khoản.")

    def login(self, name, password):
        now = time.monotonic()
        with self.lock:
            while self.attempts and self.attempts[0] < now - 60:
                self.attempts.popleft()
            if len(self.attempts) >= 12:
                raise HTTPException(429, "Quá nhiều lần đăng nhập. Thử lại sau một phút.")
            self.attempts.append(now)
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute("SELECT salt, digest FROM managers WHERE name=?", (name,)).fetchone()
        salt, digest = row or (bytes(16), bytes(32))
        if not hmac.compare_digest(derive(password, salt), digest) or not row:
            raise HTTPException(401, "Tên đăng nhập hoặc mật khẩu không đúng.")
        token = secrets.token_urlsafe(32)
        with self.lock:
            if now in self.attempts:
                self.attempts.remove(now)
            self.sessions = {k: v for k, v in self.sessions.items() if v[2] > now}
            self.sessions[token] = (name, salt, now + LIFETIME)
        return token

    def identify(self, token):
        with self.lock:
            session = self.sessions.get(token)
        if session:
            name, salt, expires = session
            with closing(sqlite3.connect(self.path)) as db:
                if time.monotonic() < expires and db.execute(
                    "SELECT 1 FROM managers WHERE name=? AND salt=?", (name, salt)
                ).fetchone():
                    return name
            self.logout(token)
        raise HTTPException(401, "Vui lòng đăng nhập lại.")

    def logout(self, token):
        with self.lock:
            self.sessions.pop(token, None)

    def record(self, manager, action):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT INTO audit VALUES (?,?,?)", (int(time.time()), manager, action))

    def history(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.row_factory = sqlite3.Row
            return [dict(row) for row in db.execute("SELECT * FROM audit ORDER BY rowid DESC LIMIT 100")]
