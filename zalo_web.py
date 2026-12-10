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
    page.locator("#contact-search-input").fill(group)
    group_title = page.locator(".conv-item-title__name").get_by_text(group, exact=True)
    rows = page.locator("[id^='group-item-'].conv-item:visible").filter(has=group_title)
    try:
        expect(rows).to_have_count(1, timeout=10000)
    except AssertionError as error:
        if rows.count() > 1:
            raise RuntimeError(f"Tìm thấy nhiều nhóm tên “{group}” trên Zalo Web.") from error
        raise RuntimeError(f"Không tìm thấy nhóm “{group}” trên Zalo Web. Kiểm tra tên nhóm và tài khoản đã tham gia nhóm.") from error
    rows.click()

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

    try:
        send_photos(page, group, unit_code, photos)
    except RuntimeError as error:
        raise RuntimeError(f"Đã gửi chữ. {error}") from error
    return f"Đã gửi tin chữ và {len(photos)} ảnh của căn {unit_code} vào nhóm “{group}”."


def send_photos(page, group, unit_code, photos):
    photo_selector = ".img-msg-v2.-me[id^='image-mCntr_'], .card--group-photo__row__item [id^='image-mCntr_']"
    receipt_selector = ".bubble-message-status :is(.fa-Check_24_Line, .fa-Duo_Check_24_Line, .fa-Eye_On_24_Line)"
    photo_messages = page.locator(photo_selector)
    confirmed = 0
    for batch in (photos[:1], photos[1:]):
        if not batch:
            continue
        stage = "mở bộ chọn ảnh"
        try:
            previous_ids = photo_messages.evaluate_all("messages => messages.map(message => message.id)")
            with page.expect_file_chooser(timeout=7000) as chooser:
                page.locator("[data-translate-title='STR_SEND_PHOTO']:visible").click(timeout=6000)
            # Zalo stages the image in the composer if the pointer is still over it.
            page.mouse.move(0, 0)
            stage = "nạp tệp ảnh"
            files = [str(photo) for photo in batch]
            chooser.value.set_files(files[0] if len(files) == 1 else files, timeout=10000)
            stage = "xác nhận ảnh trong nhóm"
            page.wait_for_function(
                """({selector, receipt, previousIds, expected}) =>
                    Array.from(document.querySelectorAll('.chat-message.me')).some(message =>
                        message.querySelector(receipt) && Array.from(message.querySelectorAll(selector))
                            .filter(photo => !previousIds.includes(photo.id)).length === expected)""",
                arg={"selector": photo_selector, "receipt": receipt_selector,
                     "previousIds": previous_ids, "expected": len(batch)},
                timeout=45000,
            )
        except Exception as error:
            names = ", ".join(Path(photo).name for photo in batch)
            raise RuntimeError(
                f"Đã xác nhận {confirmed}/{len(photos)} ảnh của căn {unit_code}. "
                f"Chưa hoàn tất bước {stage} cho {names} trong “{group}”."
            ) from error
        confirmed += len(batch)
