import re
from pathlib import Path
from shutil import rmtree
from uuid import uuid4

from zalo_bot.integrations.project_photos import validate_photo
from zalo_bot.paths import DATA_DIR
from zalo_bot.post_fields import ZWSP, zalo_color

ZALO_HOME = "https://chat.zalo.me/"


class ZaloLoginRequired(RuntimeError):
    pass


class ZaloGroupError(RuntimeError):
    pass


class ZaloComposeError(RuntimeError):
    """The send button has not been pressed. Keep the message safe for Sheets."""


def select_group(page, group, expect):
    search = page.locator("#contact-search-input")
    group_title = page.locator(".conv-item-title__name").get_by_text(group, exact=True)
    rows = page.locator("[id^='group-item-'].conv-item:visible").filter(has=group_title)
    # Zalo can keep an empty result after startup sync until the query changes.
    for query in (group, group.rsplit(" ", 1)[0], group):
        search.fill(query)
        try:
            expect(rows).to_have_count(1, timeout=8000)
            break
        except AssertionError as error:
            if rows.count() > 1:
                raise ZaloGroupError(f"Tìm thấy nhiều nhóm tên “{group}” trên Zalo Web.") from error
            search.clear()
    else:
        raise ZaloGroupError(f"Không tìm thấy nhóm “{group}” trên Zalo Web. Kiểm tra tên nhóm và tài khoản đã tham gia nhóm.")
    rows.click()

    # shortcut: verify the title and member label in Zalo Web's header until there's a supported chat API for this sender.
    # Community headers join adjacent spans into text like "260thành viên".
    header = page.locator("header:visible, [id*='header' i]:visible, [class*='header' i]:visible").filter(
        has_text=re.compile(r"(?:\b|\d)(?:thành viên|members?)\b", re.IGNORECASE)
    )
    title = header.get_by_text(group, exact=True)
    try:
        expect(title).to_be_visible(timeout=10000)
    except AssertionError as error:
        raise ZaloGroupError(f"Không xác nhận được tiêu đề và thành viên của nhóm “{group}” sau khi mở.") from error


def run_zalo(group="", login=False, template=None, photos=(), unit_code="", account_info=False,
             *, login_view=None):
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
                profile, channel="chrome", headless=not login or login_view is not None,
                viewport={"width": 620 if login_view else 1440, "height": 900},
            )
            try:
                page = browser.pages[0] if browser.pages else browser.new_page()
                page.goto(ZALO_HOME, wait_until="domcontentloaded", timeout=30000)
                if login and login_view:
                    login_view.wait_for_login(page)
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
            if login_view:
                login_view.activate(pending, marker)
            else:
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


def draft_matches(template, blocks):
    # Zalo renders adjacent emoji as separate elements. innerText inserts
    # line breaks between them, so read textContent within each real block.
    text = "\n".join("".join(part[0] for part in block) for block in blocks)
    if text.split() != template.text.split():
        return False

    # Emoji have their own styling. Compare letters and digits by position,
    # even when the editor merges runs or leaves styled empty spans.
    expected = []
    for line in template.lines:
        for run in line:
            color = zalo_color(run.color)
            rgb = f"rgb{tuple(bytes.fromhex(color[1:]))}" if color else ""
            expected.extend((run.bold, rgb) for char in run.text if char.isalnum())
    actual = [(bold, color) for block in blocks for value, bold, color in block
              for char in value if char.isalnum()]
    return actual == expected


def compose_notice(page, template):
    plain = page.locator("#richInput:visible")
    if plain.count() and plain.inner_text().strip():
        raise ZaloComposeError("Nhóm đang có bản nháp. Xử lý bản nháp trước khi gửi.")
    editor = page.locator(
        ".input-v4[contenteditable='true']:visible, "
        ".chat-input-content .tiptap.ProseMirror[contenteditable='true']:visible"
    )
    if not editor.count():
        page.locator("[data-id='div_RTF_Menu']:visible").click(timeout=6000)
    if editor.inner_text(timeout=6000).strip():
        raise ZaloComposeError("Nhóm đang có bản nháp. Xử lý bản nháp trước khi gửi.")

    editor.focus()
    editor.evaluate("""(el, draft) => {
        const clipboard = new DataTransfer();
        clipboard.setData('text/plain', draft.text);
        clipboard.setData('text/html', draft.html);
        el.dispatchEvent(new ClipboardEvent('paste', {clipboardData: clipboard, bubbles: true, cancelable: true}));
    }""", {"text": template.text, "html": template.html})
    blocks = editor.evaluate("""el => {
        if (el.matches('.ProseMirror')) {
            // Tiptap mixes bare text and nested formatting, with color on a parent span.
            return Array.from(el.querySelectorAll(':scope > p'), row => {
                const runs = [], walker = document.createTreeWalker(row, NodeFilter.SHOW_TEXT);
                for (let node = walker.nextNode(); node; node = walker.nextNode()) {
                    const parent = node.parentElement;
                    const color = parent.closest('[data-text-color-token], span[style*="color:"]');
                    runs.push([node.data, !!parent.closest('strong, b'), color ? getComputedStyle(color).color : '']);
                }
                return runs;
            });
        }
        return Array.from(el.querySelectorAll('[data-component=rtf-block]'),
            row => Array.from(row.children, span => [
                span.textContent, Number(span.style.fontWeight) >= 500 || span.style.fontWeight === 'bold',
                span.style.color
            ]));
    }""")
    if not draft_matches(template, blocks):
        editor.fill("")
        raise ZaloComposeError("Nội dung hoặc màu chữ trong Zalo khác bản xem trước.")


def sent_pattern(text):
    # Zalo Web can turn the first zero-width space into a normal space
    # after sending. Still require a separator and every original digit.
    words = (re.escape(word).replace(ZWSP, r"[ \u200b]") for word in text.split())
    return re.compile(r"\s*".join(words))


def send_notice(page, group, unit_code, template, photos, expect):
    from playwright.sync_api import Error

    outgoing = page.locator("[class*='message-frame'].me")
    sent_text = outgoing.filter(has_text=sent_pattern(template.text))
    try:
        compose_notice(page, template)
    except Error as error:
        raise ZaloComposeError("Không thao tác được với ô soạn tin Zalo. Kiểm tra bản nháp trong nhóm.") from error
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
