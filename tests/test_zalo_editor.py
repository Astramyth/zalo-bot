"""Exercise Zalo group selection and editing in an offline, empty Chrome profile."""
import unittest

from playwright.sync_api import Error, expect, sync_playwright

from zalo_bot.daily_notice import NoticeTemplate
from zalo_bot.integrations.zalo_web import compose_notice, select_group
from zalo_bot.post_fields import TextRun


class ZaloEditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pw = sync_playwright().start()
        cls.addClassCleanup(pw.stop)
        cls.browser = pw.chromium.launch(channel="chrome", headless=True)
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.page = self.browser.new_page(offline=True)
        self.addCleanup(self.page.close)
        self.page.set_default_timeout(1200)
        self.template = NoticeTemplate(((TextRun("🏢 Mã ", True), TextRun("A1", True, "#db342e")), (),
                                        (TextRun("Giá "), TextRun("123", False, "#15a85f"))))

    def test_group_and_community_member_labels(self):
        for label in ("19 thành viên", "Cộng đồng•<span>260</span><span>thành viên</span>"):
            with self.subTest(label=label):
                self.page.set_content(f"""
                    <input id="contact-search-input">
                    <div id="group-item-1" class="conv-item" onclick="document.querySelector('header').hidden=false">
                      <div class="conv-item-title__name"><span>TEST F1</span></div>
                    </div>
                    <header hidden><div>TEST&nbsp;F1</div><div>{label}</div></header>""")
                select_group(self.page, "TEST F1", expect)

    def load_editor(self, classes, body):
        self.page.set_content("""
            <style>.red { color: #db342e } .green { color: #15a85f }</style>
            <div class="chat-box-input-container">
              <div id="richInput" contenteditable="true"></div>
              <button data-id="div_RTF_Menu" onclick="this.parentNode.classList.toggle('--rtf-mode');
                 document.querySelector('#editor').hidden = false;">Format</button>
              <div class="chat-input-content">
                <div id="editor" class="%s" contenteditable="true" hidden></div>
              </div>
            </div>""" % classes)
        self.page.locator("#editor").evaluate("""(el, html) => el.addEventListener('paste', event => {
            event.preventDefault();
            if (event.clipboardData.getData('text/html')) el.innerHTML = html;
        })""", body)

    def test_tiptap_preserves_plain_text_nested_bold_colors_and_emoji(self):
        self.load_editor("tiptap ProseMirror", """
            <p><span data-emoji="🏢">🏢</span><strong> Mã </strong><span class="red"
                data-text-color-token="text-color-red"><strong>A1</strong></span></p>
            <p><br></p><p>Giá <span class="green" data-text-color-token="text-color-green">123</span></p>""")
        try:
            compose_notice(self.page, self.template)
        except Error as exc:
            self.fail(str(exc))
        editor = self.page.locator("#editor")
        self.assertEqual(editor.locator("strong").all_text_contents(), [" Mã ", "A1"])
        with self.assertRaisesRegex(RuntimeError, "bản nháp"):
            compose_notice(self.page, self.template)
        self.assertIn("A1", editor.inner_text())

    def test_tiptap_rejects_lost_color_before_sending(self):
        self.load_editor("tiptap ProseMirror", self.template.html.replace('style="color:#db342e"', ''))
        with self.assertRaisesRegex(RuntimeError, "màu chữ"):
            compose_notice(self.page, self.template)
        self.assertEqual(self.page.locator("#editor").inner_text().strip(), "")

    def test_original_editor_accepts_formatted_spans(self):
        self.load_editor("input-v4", """
            <div data-component="rtf-block"><span style="font-weight: 600">🏢 Mã </span>
                <span style="font-weight: bold; color:#db342e">A1</span></div>
            <div data-component="rtf-block"></div>
            <div data-component="rtf-block"><span>Giá </span><span style="color:#15a85f">123</span></div>""")
        compose_notice(self.page, self.template)
        self.assertIn("A1", self.page.locator("#editor").inner_text())
