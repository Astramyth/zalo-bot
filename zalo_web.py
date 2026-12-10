import os
import re
import sys
from pathlib import Path
from shutil import rmtree
from uuid import uuid4

from project_photos import validate_photo


if getattr(sys, "frozen", False):
    DATA_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "ZaloBot"
else:
    DATA_DIR = Path(__file__).resolve().parent / ".zalo-bot"
ZALO_HOME = "https://chat.zalo.me/"


class ZaloLoginRequired(RuntimeError):
    pass


def select_group(page, group, expect):
    rows = page.locator(".msg-item:visible").filter(has=page.get_by_text(group, exact=True))
    try:
        expect(rows).to_have_count(1, timeout=10000)
    except AssertionError as error:
        raise RuntimeError(f"Không thấy đúng một nhóm “{group}” trong danh sách chat. Kiểm tra tên hoặc ghim nhóm.") from error
    rows.get_by_text(group, exact=True).click()

    # shortcut: verify the title and member label in Zalo Web's header until there's a supported chat API for this sender.
    header = page.locator("header:visible, [id*='header' i]:visible, [class*='header' i]:visible").filter(
        has_text=re.compile(r"\b(?:thành viên|members?)\b", re.IGNORECASE)
    )
    title = header.get_by_text(group, exact=True)
    try:
        expect(title).to_be_visible(timeout=10000)
    except AssertionError as error:
        raise RuntimeError(f"Không xác nhận được tiêu đề và thành viên của nhóm “{group}” sau khi mở.") from error


def run_zalo(group="", login=False, template=None, photos=(), unit_code="", account_info=False):
    unit_code = unit_code.strip().upper()
    if template is not None and not unit_code:
        raise ValueError("Cần mã căn trước khi gửi.")
    if template is not None:
        if not photos:
            raise ValueError("Chọn ảnh của căn trước khi gửi.")
        photos = tuple(validate_photo(photo) for photo in photos)
    try:
        from playwright.sync_api import Error, TimeoutError, expect, sync_playwright
    except ImportError as error:
        raise RuntimeError("Cài Playwright bằng python -m pip install -r requirements.txt.") from error

    marker = DATA_DIR / "active-chrome"
    profile = DATA_DIR / "chrome"
    if login:
        profile = DATA_DIR / f"chrome-{uuid4().hex}"
        profile.mkdir(parents=True)
    elif marker.is_file():
        name = marker.read_text(encoding="ascii")
        if not re.fullmatch(r"chrome-[0-9a-f]{32}", name) or not (DATA_DIR / name).is_dir():
            raise ZaloLoginRequired("Không tìm thấy hồ sơ Zalo đã lưu. Hãy đăng nhập bằng QR.")
        profile = DATA_DIR / name

    saved = False
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch_persistent_context(
                profile, channel="chrome", headless=not login,
                viewport={"width": 1440, "height": 900},
            )
            try:
                page = browser.pages[0] if browser.pages else browser.new_page()
                page.goto(ZALO_HOME, wait_until="domcontentloaded", timeout=30000)
                try:
                    page.locator("#contact-search-input").wait_for(timeout=180000 if login else 15000)
                except TimeoutError as error:
                    if login:
                        raise RuntimeError("Chưa xác nhận được lượt đăng nhập QR.") from error
                    raise ZaloLoginRequired("Chưa thấy phiên Zalo Web. Hãy đăng nhập và quét QR.") from error

                if account_info:
                    avatar = page.locator(".nav__tabs__header .zavatar-container.clickable[title]:visible")
                    try:
                        avatar.wait_for(timeout=5000)
                    except TimeoutError:
                        name = ""
                    else:
                        name = " ".join((avatar.get_attribute("title") or "").split())
                if not login:
                    if account_info:
                        return name
                    select_group(page, group, expect)
                    if template is None:
                        return f"Đã xác nhận nhóm “{group}”."
                    return send_notice(page, group, unit_code, template, photos, expect)
            finally:
                browser.close()

        pending = profile.with_suffix(".pending")
        try:
            pending.write_text(profile.name, encoding="ascii")
            pending.replace(marker)
            saved = True
        finally:
            pending.unlink(missing_ok=True)
        return name if account_info else "Đã lưu phiên Zalo Web của tài khoản vừa đăng nhập."
    except Error as error:
        raise RuntimeError(f"Không thao tác được với Zalo Web. {error.message.splitlines()[0]}") from error
    finally:
        if login and not saved and profile.resolve().parent == DATA_DIR.resolve():
            rmtree(profile, ignore_errors=True)


def compose_notice(page, template):
    plain = page.locator("#richInput:visible")
    if plain.count() and plain.inner_text().strip():
        raise RuntimeError("Nhóm đang có bản nháp. Xử lý bản nháp trước khi gửi.")
    editor = page.locator(".input-v4[contenteditable='true']:visible")
    if not editor.count():
        page.locator("[data-id='div_RTF_Menu']:visible").click(timeout=6000)
    if editor.inner_text().strip():
        raise RuntimeError("Nhóm đang có bản nháp. Xử lý bản nháp trước khi gửi.")

    editor.focus()
    editor.evaluate("""(el, draft) => {
        const clipboard = new DataTransfer();
        clipboard.setData('text/plain', draft.text);
        clipboard.setData('text/html', draft.html);
        el.dispatchEvent(new ClipboardEvent('paste', {clipboardData: clipboard, bubbles: true, cancelable: true}));
    }""", {"text": template.text, "html": template.html})
    if (editor.inner_text().split() != template.text.split()
            or not editor.locator("[style*='font-weight']").count()
            or not editor.locator("[style*='rgb(21, 168, 95)']").count()
            or not editor.locator("[style*='rgb(219, 52, 46)']").count()):
        editor.fill("")
        raise RuntimeError("Nội dung hoặc màu chữ trong Zalo khác bản xem trước.")


def send_notice(page, group, unit_code, template, photos, expect):
    outgoing = page.locator("[class*='message-frame'].me")
    sent_text = outgoing.filter(has_text=re.compile(r"\s*".join(map(re.escape, template.text.split()))))
    compose_notice(page, template)
    before = sent_text.count()
    page.locator(".send-msg-btn[data-translate-title='STR_SEND']:visible").click(timeout=6000)
    try:
        expect(sent_text).to_have_count(before + 1, timeout=15000)
    except AssertionError as error:
        raise RuntimeError(f"Chưa xác nhận được tin chữ của {unit_code} trong “{group}”.") from error

    photo_messages = outgoing.filter(has=page.locator(
        "img[src]:not(.default-react-icon-thumb), [class*='image-msg'], [class*='photo-msg'], [class*='image-message']"
    ))
    for index, photo in enumerate(photos):
        stage = "mở bộ chọn ảnh"
        try:
            before = photo_messages.count()
            with page.expect_file_chooser(timeout=7000) as chooser:
                page.locator("[data-translate-title='STR_SEND_PHOTO']:visible").click(timeout=6000)
            # Zalo stages the image in the composer if the pointer is still over it.
            page.mouse.move(0, 0)
            stage = "nạp tệp ảnh"
            chooser.value.set_files(str(photo), timeout=10000)
            stage = "xác nhận ảnh trong nhóm"
            expect(photo_messages).to_have_count(before + 1, timeout=30000)
        except Exception as error:
            raise RuntimeError(
                f"Đã gửi chữ và xác nhận {index}/{len(photos)} ảnh của căn {unit_code}. "
                f"Chưa hoàn tất bước {stage} cho tệp {Path(photo).name} trong “{group}”."
            ) from error
    return f"Đã gửi tin chữ và {len(photos)} ảnh của căn {unit_code} vào nhóm “{group}”."
