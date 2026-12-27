"""Run a single manager server on loopback, optionally behind cloudflared."""
import argparse
import errno
import re
import shutil
import socket
import subprocess
import sys
import threading
from contextlib import closing, contextmanager, nullcontext
from getpass import getpass
from http.client import HTTPConnection, HTTPException
from urllib.parse import urlsplit

import uvicorn

from zalo_bot.paths import APP_DIR, DATA_DIR, EXE_DATA_DIR, lock_bot
from zalo_bot.sheet_webhook import source_tabs
from zalo_bot.workbooks import saved_urls
from .access import Access
from .bot import Bot
from .server import STATIC, create_app

MANAGER_PORT = 8766


def offer_exe_key(bot, exe_directory):
    """Only the local operator may opt into sharing the EXE's Sheets configuration."""
    target = bot.directory / "webhook.key"
    source = exe_directory / "webhook.key"
    if target.exists() or not bot.books or not source.is_file():
        return
    enabled = {(key, gid) for key, book in bot.books.items() for gid in book["sheets"]}
    try:
        if set(source_tabs(saved_urls(exe_directory, exe_directory))) != enabled:
            return
        key = source.read_bytes().strip()
    except (OSError, ValueError):
        return
    if not re.fullmatch(b"[0-9a-f]{64}", key):
        return
    print(f"Bản EXE đã cấu hình đúng {len(enabled)} sheet này. Nếu dùng lại Apps Script, hãy chọn dùng khóa EXE.")
    if not sys.stdin.isatty() or input("Dùng khóa webhook của bản EXE? [y/N] ").strip().lower() != "y":
        print("Web sẽ tạo khóa riêng. Cần cập nhật WEBHOOK_SECRET trong Apps Script.")
        return
    with target.open("xb") as output:
        output.write(key)
    print("Đã dùng lại khóa webhook. Nhóm nhận và phiên Zalo vẫn theo cấu hình web.")


@contextmanager
def quick_tunnel(port):
    local = APP_DIR / "cloudflared.exe"
    program = str(local) if local.is_file() else shutil.which("cloudflared")
    if not program:
        program = str(DATA_DIR / "bin" / "cloudflared-2026.12.0.exe")
    command = [program, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}"]
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, encoding="utf-8", errors="replace") as process:
        try:
            for line in process.stdout:
                match = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com\b", line)
                if match:
                    threading.Thread(target=watch_tunnel, args=(process,), daemon=True).start()
                    yield match[0]
                    return
                if "429" in line and "status" in line:
                    raise RuntimeError("Cloudflare đang giới hạn cấp URL. Hãy thử lại sau.")
            raise RuntimeError("Không tạo được Quick Tunnel. Kiểm tra cloudflared và mạng.")
        finally:
            if process.poll() is None:
                process.terminate()


def watch_tunnel(process):
    for _ in process.stdout:
        pass
    if process.poll() is not None:
        print("Tunnel quản trị đã đóng.", flush=True)


def run(bot, origin, listener):
    print(f"Trang quản trị · {origin}", flush=True)
    print("Webhook khởi động ở trạng thái tắt. Giữ cửa sổ này mở để quản lý bot.", flush=True)
    config = uvicorn.Config(create_app(bot, origin), access_log=False, proxy_headers=False,
                            ws="none", http="h11", server_header=False)
    uvicorn.Server(config).run(sockets=[listener])


def manager_running(port, origin):
    url = urlsplit(origin)
    try:
        # Check the local server with the same host and scheme the tunnel forwards.
        with closing(HTTPConnection("127.0.0.1", port, timeout=2)) as conn:
            conn.request("GET", "/", headers={"Host": url.netloc, "X-Forwarded-Proto": url.scheme})
            with conn.getresponse() as response:
                home = (STATIC / "index.html").read_bytes()
                return response.status == 200 and response.read(len(home) + 1) == home
    except (OSError, HTTPException):
        return False


def main():
    parser = argparse.ArgumentParser(description="Quản lý chung một Zalo Bot trên web.")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--user", metavar="TEN", help="Tạo tài khoản hoặc đặt lại mật khẩu")
    action.add_argument("--remove", metavar="TEN", help="Thu hồi tài khoản")
    action.add_argument("--users", action="store_true", help="Liệt kê người quản lý")
    action.add_argument("--quick", action="store_true", help="Tạo Quick Tunnel cho trang quản trị")
    action.add_argument("--origin", help="Địa chỉ HTTPS của tunnel quản trị cố định")
    args = parser.parse_args()
    access = Access(DATA_DIR)
    try:
        if args.users:
            print("\n".join(access.users()) or "Chưa có tài khoản.")
            return
        if args.remove:
            access.remove(args.remove.lower())
            print("Đã thu hồi tài khoản.")
            return
        if args.user or not access.users():
            name = args.user or input("Tạo tài khoản quản trị đầu tiên. Tên đăng nhập: ").strip()
            password = getpass("Mật khẩu riêng cho web (tối thiểu 12 ký tự): ")
            if password != getpass("Nhập lại mật khẩu: "):
                raise ValueError("Hai mật khẩu khác nhau.")
            access.set_user(name.lower(), password)
            print("Đã lưu tài khoản quản trị.")
            if args.user:
                return
        port = MANAGER_PORT
        origin = f"http://127.0.0.1:{port}"
        if args.origin:
            origin = args.origin.lower().rstrip("/")
            if not re.fullmatch(r"https://[a-z0-9.-]+", origin):
                raise ValueError("Nhập địa chỉ dạng https://quanly.example.com.")
        # Never publish another service if the manager port is already occupied.
        with socket.socket() as listener:
            try:
                listener.bind(("127.0.0.1", port))
            except OSError as error:
                if error.errno != errno.EADDRINUSE:
                    raise
                if not args.quick and manager_running(port, origin):
                    print(f"Web quản trị đang chạy. Mở {origin} trong trình duyệt.")
                    print("Bạn có thể đóng cửa sổ này. Bot vẫn tiếp tục chạy.")
                    return
                raise RuntimeError(f"Cổng {port} đang bận. Kiểm tra ứng dụng đang dùng cổng này.") from error
            lock = lock_bot(DATA_DIR)
            try:
                bot = Bot(DATA_DIR, APP_DIR)
                offer_exe_key(bot, EXE_DATA_DIR)
                with quick_tunnel(port) if args.quick else nullcontext(origin) as address:
                    run(bot, address, listener)
            finally:
                lock.unlock()
    except (OSError, ValueError, RuntimeError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if not stream.isatty():
            stream.reconfigure(encoding="utf-8")
    main()
