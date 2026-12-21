"""A separate HTTP origin for managers. Never mount this on the Sheets webhook."""
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from zalo_bot.paths import SIDEBAR_PATH
from .access import LIFETIME

STATIC = Path(__file__).parent / "static"


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Credentials(Input):
    name: str = Field(max_length=80)
    password: str = Field(max_length=256)


class Change(Input):
    revision: str


class Scan(Change):
    url: str = Field(max_length=4096)


class Workbook(Change):
    key: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,200}$")
    title: str = Field(default="", max_length=250)
    gids: list[str] = Field(default_factory=list, max_length=1000)
    group: str = Field(default="", max_length=200)
    remove: bool = False


class Mode(Change):
    mode: Literal["test", "live", "off"]
    confirm: dict[str, str] | None = None


class Check(Change):
    kind: Literal["account", "login", "group"]
    group: str = Field(default="", max_length=200)


class Schedule(Input):
    id: str
    due: int
    wanted: int


def create_app(bot, origin):
    @asynccontextmanager
    async def lifespan(app):
        try:
            yield
        finally:
            await run_in_threadpool(bot.close)

    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None, lifespan=lifespan, redirect_slashes=False)
    host = urlsplit(origin).netloc
    secure = origin.startswith("https://")
    cookie = "__Host-zalo-manager" if secure else "zalo-manager"

    @app.middleware("http")
    async def protect(request: Request, call_next):
        try:
            if request.method == "POST":
                size = request.headers.get("content-length", "")
                if not size.isdecimal() or len(size) > 5 or int(size) > 65536 or "transfer-encoding" in request.headers:
                    raise HTTPException(413, "Yêu cầu quá lớn.")
                # Drain bounded requests before early rejections to avoid TCP resets on Windows.
                await request.body()
            if request.headers.get("host", "").lower() != host:
                raise HTTPException(403, "Sai địa chỉ quản trị.")
            if secure and request.headers.get("x-forwarded-proto") != "https":
                raise HTTPException(403, "Mở trang quản trị bằng HTTPS qua tunnel.")
            if request.method == "POST":
                if (request.headers.get("origin") != origin or
                        request.headers.get("content-type", "").split(";")[0] != "application/json"):
                    raise HTTPException(403, "Yêu cầu không hợp lệ.")
            if request.scope["path"] not in ("/", "/style.css", "/app.js", "/favicon.ico", "/api/login", "/api/session"):
                request.state.token = request.cookies.get(cookie, "")
                request.state.user = await run_in_threadpool(bot.access.identify, request.state.token)
            response = await call_next(request)
        except HTTPException as error:
            response = JSONResponse({"detail": error.detail}, status_code=error.status_code)
        response.headers.update({
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": ("default-src 'self'; img-src 'self' blob:; frame-ancestors 'none'; "
                                        "form-action 'self'; base-uri 'none'; object-src 'none'"),
        })
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid_input(request, error):
        return JSONResponse({"detail": "Kiểm tra các trường vừa nhập."}, status_code=422)

    @app.exception_handler(ValueError)
    async def invalid_action(request, error):
        return JSONResponse({"detail": str(error)}, status_code=400)

    @app.exception_handler(RuntimeError)
    async def conflict(request, error):
        return JSONResponse({"detail": str(error)}, status_code=409)

    @app.exception_handler(sqlite3.Error)
    @app.exception_handler(OSError)
    async def unavailable(request, error):
        return JSONResponse({"detail": "Không đọc hoặc lưu được dữ liệu trên máy bot. Hãy làm mới."},
                            status_code=503)

    @app.get("/")
    def home():
        return FileResponse(STATIC / "index.html")

    @app.get("/favicon.ico")
    def favicon():
        return Response(status_code=204)

    @app.get("/api/session")
    def session(request: Request):
        return {"present": bool(request.cookies.get(cookie))}

    @app.get("/app.js")
    def javascript():
        return FileResponse(STATIC / "app.js", media_type="text/javascript")

    @app.get("/style.css")
    def css():
        return FileResponse(STATIC / "style.css", media_type="text/css")

    @app.post("/api/login")
    def login(body: Credentials, response: Response):
        name = body.name.strip().lower()
        token = bot.access.login(name, body.password)
        bot.access.record(name, "Đăng nhập quản trị")
        response.set_cookie(cookie, token, httponly=True, secure=secure, samesite="strict", max_age=LIFETIME)
        return {"user": name}

    @app.post("/api/logout")
    def logout(request: Request, response: Response):
        token = request.state.token
        bot.access.logout(token)
        with bot.lock:
            if bot.view and bot.view.owner == token:
                bot.view.cancel()
        response.delete_cookie(cookie, secure=secure, httponly=True, samesite="strict")

    @app.get("/api/state")
    def state(request: Request):
        return bot.state(request.state.user)

    @app.post("/api/scan")
    def scan(body: Scan):
        return bot.scan(body.revision, body.url)

    @app.post("/api/workbook")
    def workbook(request: Request, body: Workbook):
        bot.save(request.state.user, body)

    @app.get("/api/script")
    def script():
        return Response(bot.script(), media_type="text/plain",
                        headers={"Content-Disposition": 'attachment; filename="Code.gs"'})

    @app.get("/api/sidebar")
    def sidebar():
        return FileResponse(SIDEBAR_PATH, media_type="text/plain", filename=SIDEBAR_PATH.name)

    @app.post("/api/schedule")
    def schedule(request: Request, body: Schedule):
        bot.schedule(request.state.user, body)

    @app.post("/api/webhook")
    def webhook(request: Request, body: Mode):
        bot.webhook(request.state.user, body)

    @app.post("/api/zalo")
    def zalo(request: Request, body: Check):
        bot.connect(request.state.user, request.state.token, body)

    @app.post("/api/view")
    def view(request: Request):
        with bot.lock:
            if not bot.view:
                return Response(status_code=204)
            frame = bot.view.read(request.state.token)
            return Response(frame, media_type="image/png", status_code=200 if frame else 202)

    @app.post("/api/cancel")
    def cancel(request: Request):
        with bot.lock:
            if bot.view and bot.view.owner == request.state.token:
                bot.view.cancel()

    return app
