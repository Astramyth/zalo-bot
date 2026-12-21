"""Short-lived, read-only view of the shared bot's official sign-in window."""
import threading
import time
from urllib.parse import urlsplit

from fastapi import HTTPException


def login_screen(page):
    url = urlsplit(page.url)
    return (url.scheme == "https" and url.netloc == "id.zalo.me"
            and page.get_by_text("Đăng nhập qua mã QR", exact=True).first.is_visible()
            and not page.locator("input:visible").count())


class LoginView:
    def __init__(self, access, owner):
        self.access, self.owner = access, owner
        self.lock = threading.Lock()
        self.image = None
        self.cancelled = False
        self.last_seen = time.monotonic()
        self.deadline = self.last_seen + 180

    def check(self):
        now = time.monotonic()
        if self.cancelled or now > self.deadline or now - self.last_seen > 15:
            raise RuntimeError("Đã đóng cửa sổ hoặc hết thời gian đăng nhập.")

    def read(self, token):
        if token != self.owner:
            raise HTTPException(403, "Một quản lý khác đang kết nối Zalo.")
        with self.lock:
            self.check()
            self.last_seen = time.monotonic()
            return self.image

    def cancel(self):
        with self.lock:
            self.cancelled = True
            self.image = None

    def wait_for_login(self, page):
        from playwright.sync_api import Error

        while True:
            with self.lock:
                self.check()
            frame = None
            try:
                if page.locator("#contact-search-input").is_visible():
                    break
                # No keyboard, clicks, URL parameters or control of Chrome are exposed.
                # Drop a frame if the page navigates during capture.
                if login_screen(page):
                    image = page.screenshot(timeout=2500)
                    if login_screen(page):
                        frame = image
            except Error:
                if page.is_closed():
                    raise
            with self.lock:
                self.check()
                self.image = frame
            page.wait_for_timeout(900)
        with self.lock:
            self.image = None

    def activate(self, pending, marker):
        with self.lock:
            self.check()
            self.access.identify(self.owner)
            pending.replace(marker)
