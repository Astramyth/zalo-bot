import unittest
from dataclasses import replace
from pathlib import Path
from runpy import run_path
from threading import Event
from unittest.mock import MagicMock, call, patch
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from zalo_bot import paths
from zalo_bot.daily_notice import build_notice, format_notice, parse_shop
from zalo_bot.integrations.data_sources import public_url, scan_source
from zalo_bot.integrations.project_photos import DriveItem, drive_item, fetch_project_photo, fetch_project_photos
from zalo_bot.integrations.zalo_web import draft_matches, run_zalo, select_group, send_notice, sent_pattern, validate_photo
from zalo_bot.post_fields import TextRun, separate_phone_digits, zalo_color


def shop_sheet(stock_class="available", price="14.554.320.275", status=""):
    return f"""
        <style>
            .waffle .sold {{background-color:#ff0000}}
            .waffle .locked {{background-color:#ffff00}}
            .waffle .admin {{background-color:#ffffff}}
            .waffle .available {{background-color:#fbe3d5}}
            .waffle .has-photo {{background-color:#fce5cd}}
        </style>
        <table class="waffle">
            <tr><td class="sold">Đã bán</td></tr>
            <tr><td class="locked">Đang lock</td></tr>
            <tr><td class="admin">Check Admin</td></tr>
            <tr><th>9</th><td>STT</td><td>Phân khu</td><td>Mã căn</td>
                <td class="freezebar-cell"></td><td>Loại căn</td><td>DT Tim</td>
                <td>DT TT</td><td>Giá bán chưa VAT. KPBT<br>(Chưa trừ ưu đãi)</td>
                <td>Giá bán gồm VAT. KPBT</td><td>GIỎ</td></tr>
            <tr><th>18</th><td>9</td><td>Beverly</td>
                <td class="{stock_class}">BE601.S03</td>
                <td class="freezebar-cell"></td><td>Shop</td><td>89,9</td>
                <td>83,5</td><td>{price}</td><td>16.144.412.772</td>
                <td class="{stock_class}">{status}</td></tr>
        </table>
    """


class DailyNoticeTest(unittest.TestCase):
    def test_source_layout_keeps_data_next_to_launcher(self):
        root = Path(__file__).resolve().parents[1]
        self.assertEqual(paths.APP_DIR, root)
        self.assertEqual(paths.DATA_DIR, root / ".zalo-bot")
        self.assertTrue(paths.STYLE_PATH.is_file())
        self.assertTrue(paths.SCRIPT_PATH.is_file())

    def test_frozen_app_stores_data_in_local_appdata(self):
        module = Path(paths.__file__)
        local_data = Path(__file__).parent / "example-local-appdata"
        with patch.dict("os.environ", {"LOCALAPPDATA": str(local_data)}), patch("sys.frozen", True, create=True):
            with patch("sys.executable", str(local_data / "dist" / "bot.exe")):
                frozen = run_path(str(module))
            self.assertEqual(frozen["DATA_DIR"], local_data / "ZaloBot")
            self.assertEqual(frozen["APP_DIR"], local_data / "dist")

    def test_qr_login_switches_profiles_only_after_sign_in(self):
        from playwright.sync_api import TimeoutError

        data_dir = Path(__file__).with_name(f".test-zalo-{uuid4().hex}")
        data_dir.mkdir()
        self.addCleanup(data_dir.rmdir)
        marker = data_dir / "active-chrome"
        self.addCleanup(marker.unlink, missing_ok=True)
        browser = MagicMock()
        page = browser.pages[0]
        page.locator.return_value.get_attribute.return_value = "Tài khoản mới"

        with patch("zalo_bot.integrations.zalo_web.DATA_DIR", data_dir), patch("playwright.sync_api.sync_playwright") as playwright:
            launch = playwright.return_value.__enter__.return_value.chromium.launch_persistent_context

            def open_browser(profile, *, headless, **kwargs):
                if not headless:
                    self.assertNotEqual(profile, data_dir / "chrome")
                    if marker.exists():
                        self.assertNotEqual(profile.name, marker.read_text(encoding="ascii"))
                    self.addCleanup(lambda: profile.rmdir() if profile.exists() else None)
                return browser

            launch.side_effect = open_browser
            page.locator.return_value.wait_for.side_effect = TimeoutError("test QR timeout")
            with self.assertRaisesRegex(RuntimeError, "QR"):
                run_zalo(login=True, account_info=True)
            self.assertFalse(marker.exists())

            page.locator.return_value.wait_for.side_effect = None
            self.assertEqual(run_zalo(login=True, account_info=True), "Tài khoản mới")
            profile = launch.call_args.args[0]
            self.assertEqual(marker.read_text(encoding="ascii"), profile.name)

            page.locator.return_value.wait_for.side_effect = TimeoutError("test QR timeout")
            with self.assertRaisesRegex(RuntimeError, "QR"):
                run_zalo(login=True, account_info=True)
            self.assertEqual(marker.read_text(encoding="ascii"), profile.name)

            page.locator.return_value.wait_for.side_effect = None
            self.assertEqual(run_zalo(account_info=True), "Tài khoản mới")
            self.assertEqual(launch.call_args.args[0], profile)
            self.assertTrue(launch.call_args.kwargs["headless"])

    def test_scan_distinguishes_readable_rows_from_invalid_rows(self):
        from zalo_bot.daily_notice import assess_notice_units

        html = shop_sheet()
        row = html[html.rfind("<tr>"):html.index("</table>")]
        other = row.replace("BE601.S03", "OS204.07").replace("Beverly", "The Opus One")
        sold = row.replace("BE601.S03", "BE601.S04").replace("Beverly", "Glory Heights")
        sold = sold.replace('class="available"', 'class="sold"')
        invalid = row.replace("BE601.S03", "BE601.S05").replace("14.554.320.275", "Chờ duyệt")
        missing_kind = row.replace("BE601.S03", "BE601.S06").replace("<td>Shop</td>", "<td></td>")
        duplicate = row.replace("BE601.S03", "BE601.S07")
        sheet = html.replace("</table>", other + sold + invalid + missing_kind + duplicate + duplicate.lower() + "</table>")
        index = 'items.push({name: "Mặc định", gid: "42"}); items.push({name: "Khác", gid: "43"});'
        url = "https://docs.google.com/spreadsheets/d/example/edit#gid=42"

        with patch("zalo_bot.integrations.data_sources.read_html", side_effect=[index, sheet, index, shop_sheet("sold")]) as read:
            default = scan_source(url, notice_units=assess_notice_units)
            other_tab = scan_source(url, "43", notice_units=assess_notice_units)

        expected = [
            ("Beverly", "BE601.S03", "", True),
            ("Beverly", "BE601.S05", "Giá trước VAT của BE601.S05 không hợp lệ.", False),
            ("Beverly", "BE601.S06", "Căn BE601.S06 thiếu loại căn.", False),
            ("Beverly", "BE601.S07", "Mã căn trùng (2 dòng)", False),
            ("beverly", "BE601.S07", "Mã căn trùng (2 dòng)", False),
            ("Glory Heights", "BE601.S04", "", True),
            ("The Opus One", "OS204.07", "", True),
        ]
        self.assertEqual([(item.project, item.unit, item.reason, item.readable) for item in default.notice_units], expected)
        self.assertEqual([item.reason for item in other_tab.notice_units], [""])
        self.assertTrue(other_tab.ready)
        self.assertEqual(read.call_count, 4)

    def test_scan_lists_blocked_units_even_when_no_row_can_be_read(self):
        from zalo_bot.daily_notice import assess_notice_units

        html = shop_sheet().replace("Giá bán chưa VAT. KPBT", "Giá bán")
        with patch("zalo_bot.integrations.data_sources.read_html", return_value=html):
            result = scan_source("https://example.com/inventory", notice_units=assess_notice_units)

        self.assertFalse(result.ready)
        self.assertEqual([(item.project, item.reason, item.readable) for item in result.notice_units],
                         [("Beverly", "Thiếu cột Giá trước VAT", False)])

    def test_exposes_the_source_fields_used_in_the_preview(self):
        report = parse_shop(shop_sheet(), "be601.s03")
        self.assertEqual(
            (report.unit, report.project, report.area, report.kind, report.price),
            ("BE601.S03", "Beverly", "89,9", "Shop", "14.554.320.275"),
        )
        self.assertEqual(report.message, build_notice(shop_sheet(), "BE601.S03"))

    def test_matches_the_shop_notice_and_uses_pre_vat_price(self):
        self.assertEqual(
            build_notice(shop_sheet(), "be601.s03"),
            "🔥 SIÊU HOT SHOP, GIÁ SIÊU HOT CÓ TẠI THE BEVERLY 🔥\n\n"
            "🏢 Mã căn: BE601.S03\n"
            "🏬 Loại căn: Shop\n"
            "📐 Diện tích: 89,9 m² tim tường - 83,5 m² thông thủy\n"
            "💵 Giá trước VAT: 14,554 tỷ",
        )

    def test_heading_uses_the_unit_and_project_only_for_blank_titles(self):
        report = replace(parse_shop(shop_sheet(), "BE601.S03"), kind="2PN", title="  \t ")
        self.assertEqual(report.message.splitlines()[0], "🔥 SIÊU HOT 2PN, GIÁ SIÊU HOT CÓ TẠI THE BEVERLY 🔥")
        self.assertIn('<span style="color:#15a85f">THE BEVERLY</span>', format_notice(report).html)
        self.assertIn('<span style="color:#15a85f">2PN</span>', format_notice(report).html)
        custom = format_notice(replace(report, title="🌅 Căn góc <2PN> & hồ"))
        self.assertEqual(custom.text.splitlines()[0], "🌅 Căn góc <2PN> & hồ")
        self.assertNotIn("SIÊU HOT", custom.text)
        self.assertIn("🌅 Căn góc &lt;2PN&gt; &amp; hồ", custom.html)

    def test_optional_fields_override_old_offer_and_round_half_up(self):
        def notice(offer):
            html = shop_sheet().replace("14.554.320.275", "14.554.500.000").replace(
                "<td>GIỎ", "<td>Chương trình ưu đãi</td><td>Tiêu đề</td><td>CSBH</td>"
                "<td>Ưu đãi</td><td>Mô tả</td><td>Liên hệ</td><td>GIỎ").replace(
                "<td>16.144.412.772</td>", "<td>16.144.412.772</td><td>Cũ</td>"
                f"<td>Tin mới</td><td>Trả chậm</td><td>{offer}</td><td>Gần trường</td><td>01234</td>")
            return parse_shop(html, "BE601.S03").message

        self.assertEqual(notice("CK 5%"), (
            "Tin mới\n\n🏢 Mã căn: BE601.S03\n🏬 Loại căn: Shop\n"
            "📐 Diện tích: 89,9 m² tim tường - 83,5 m² thông thủy\n💵 Giá trước VAT: 14,555 tỷ\n\n"
            "Trả chậm\nCK 5%\nGần trường\n01234"))
        self.assertIn("Trả chậm\nGần trường", notice(""))
        self.assertIn("Trả chậm\n💎 CK 5%\nGần trường", notice("💎 CK 5%"))
        self.assertNotIn("Cũ", notice(""))

    def test_desktop_optional_fields_keep_mixed_styles_emoji_and_lines(self):
        html = shop_sheet().replace("<style>", "<style>.waffle .s23 {font-weight:700;color:#000000;}").replace(
            "<td>GIỎ", "<td>Tiêu đề</td><td>Mô tả</td><td>Liên hệ</td><td>GIỎ").replace(
            "<td>16.144.412.772</td>", '<td>16.144.412.772</td><td class="s23">SIÊU HOT '
            '<span style="color:#ff0000;">VỊNH MÂY</span></td>'
            '<td>🏠 Nhà<br><br>🌳 Sân  vườn &amp; hồ</td><td>☎️ 01234</td>')
        report = parse_shop(html, "BE601.S03")
        template = format_notice(report)
        self.assertTrue(template.text.startswith("SIÊU HOT VỊNH MÂY\n\n🏢 Mã căn"))
        self.assertIn('<strong>SIÊU HOT </strong><strong><span style="color:#db342e">VỊNH MÂY</span></strong>',
                      template.html)
        self.assertTrue(template.text.endswith("🏠 Nhà\n\n🌳 Sân  vườn & hồ\n☎️ 01234"))
        self.assertIn("<p>🏠 Nhà</p><p><br></p>", template.html)
        self.assertNotIn("🏠 Nhà", format_notice(report, "Mới").text)

    def test_zalo_rich_text_palette_and_adjacent_emojis(self):
        from zalo_bot.daily_notice import NoticeTemplate
        for source, expected in [("#172f46", ""), ("#333333", ""), ("#FF0000", "#db342e"),
                                 ("#ff9900", "#f27806"), ("#ffff00", "#f7b503"), ("#00ff00", "#15a85f")]:
            self.assertEqual(zalo_color(source), expected)
            self.assertEqual(zalo_color(expected), expected)
        template = NoticeTemplate(((TextRun("VỊNH MÂY", True, "#ff0000"),), (TextRun("🏡✨"),)))
        red = "rgb(219, 52, 46)"
        blocks = [[["VỊNH MÂY", True, red]], [["", True, red], ["🏡", False, ""], ["✨", False, ""]]]
        self.assertTrue(draft_matches(template, blocks))
        blocks[0][0][2] = ""
        self.assertFalse(draft_matches(template, blocks))
        blocks[0][0][2] = red
        blocks[1].pop()
        self.assertFalse(draft_matches(template, blocks))

    def test_numbers_are_separated_only_in_outgoing_message_across_styles(self):
        report = replace(parse_shop(shop_sheet(), "BE601.S03"), contact="☎️ 0901234567",
                         formatted={"contact": (TextRun("☎️ 0901", True), TextRun("234567", False, "#ff0000"))})
        template = format_notice(report, description="💎 +84 901 234 567 / 024.1234.5678")
        self.assertEqual(report.contact, "☎️ 0901234567")
        self.assertTrue(template.text.endswith("☎️ 090\u200b123\u200b4567"))
        self.assertIn('<strong>☎️ 090\u200b1</strong><span style="color:#db342e">23\u200b4567</span>', template.html)
        self.assertEqual(template.text.count("\u200b"), 6)
        pattern = sent_pattern(template.text)
        self.assertRegex(template.text, pattern)
        self.assertRegex(template.text.replace("\u200b", " ", 1), pattern)
        self.assertNotRegex(template.text.replace("\u200b", ""), pattern)
        self.assertNotRegex(template.text.replace("4567", "4568"), pattern)
        self.assertEqual(separate_phone_digits(template.lines[-1]), template.lines[-1])
        other = (TextRun("BE601.S03 9.320.000.000 01234 090123456789 https://zalo.me/0901234567"),)
        self.assertEqual(separate_phone_digits(other), other)

    def test_promotion_uses_its_own_header_and_skips_placeholders(self):
        def sheet(value):
            return shop_sheet().replace("<td>GIỎ", "<td>CHƯƠNG<br>TRÌNH ƯU ĐÃI</td><td>GIỎ").replace(
                "<td>16.144.412.772</td>", f"<td>16.144.412.772</td><td>{value}</td>")

        plain = build_notice(shop_sheet(), "BE601.S03")
        for empty in ("", "  ", " - ", "—", "–", "0", "0,0%"):
            self.assertEqual(build_notice(sheet(empty), "BE601.S03"), plain)
        html = sheet(" CK 5% <br> &amp; quà tặng ")
        report = parse_shop(html, "BE601.S03")
        self.assertEqual(report.message, plain + "\n\nCK 5% & quà tặng")
        self.assertIn("<p>CK 5% &amp; quà tặng</p>", format_notice(report).html)
        with patch("zalo_bot.integrations.data_sources.read_html", return_value=sheet("-")):
            scan = scan_source("https://example.com/inventory")
        self.assertIn(("Chương trình ưu đãi", "0/1 dòng có ưu đãi"), scan.checks)

    def test_hidden_hvb_promotion_is_joined_by_unit_not_row_number(self):
        from zalo_bot.integrations.data_sources import sheet_page

        html = """<table class="waffle">
            <tr><th id="42C10">K</th><th id="42C12">M</th></tr>
            <tr><td>Phân khu</td><td>Mã căn</td><td>Loại căn</td><td>DT đất</td><td>DT XD</td>
                <td>Giá bán chưa VAT</td><td>TRẠNG THÁI ZALO</td></tr>
            <tr><td>Bạch Vân</td><td>ĐLHV-169</td><td>Liền kề</td><td>80</td><td>242,6</td>
                <td>8.734.794.420</td><td>Đã gửi</td></tr></table>"""
        hidden = """<table><tr><td>Mã căn</td><td>Chương trình ưu đãi</td></tr>
            <tr><td>ĐLHV-203</td><td>Quà</td></tr>
            <tr><td>ĐLHV-169</td><td>Giảm 3%</td></tr></table>"""
        with patch("zalo_bot.integrations.data_sources.read_html", side_effect=[html, hidden]):
            report = parse_shop(sheet_page("https://docs.google.com/spreadsheets/d/test", "42"), "ĐLHV-169", "GHC")
        self.assertEqual(report.promotion, "Giảm 3%")
        self.assertEqual(report.stock_status, "Chưa có trạng thái giỏ hàng")
        self.assertEqual(report.price, "8.734.794.420")

    def test_notice_can_be_built_for_any_stock_status(self):
        expected = build_notice(shop_sheet(), "BE601.S03")
        for html in (shop_sheet("sold"), shop_sheet("locked"), shop_sheet("admin"),
                     shop_sheet("unknown", status="Hàng độc quyền"), shop_sheet().replace("GIỎ", "Ghi chú")):
            with self.subTest(status=parse_shop(html, "BE601.S03").stock_status):
                self.assertEqual(build_notice(html, "BE601.S03"), expected)

    def test_a_date_in_stock_uses_the_sheet_legend_color(self):
        for color, label in (("has-photo", "Có link hình căn + PTG"), ("sold", "Đã bán"),
                             ("locked", "Đang lock"), ("admin", "Check Admin")):
            with self.subTest(color=color):
                source = shop_sheet(color, status="7/11/26")
                source = source.replace("BE601.S03", "OS204.07").replace("Beverly", "The Opus One")
                report = parse_shop(source, "OS204.07", "GHC")
                self.assertEqual(report.stock_status, label)
                self.assertEqual((report.project, report.area, report.price), ("The Opus One", "89,9", "14.554.320.275"))

    def test_unrecognized_stock_text_is_retained(self):
        report = parse_shop(shop_sheet("has-photo", status="Chờ duyệt giá"), "BE601.S03")
        self.assertEqual(report.stock_status, "Chờ duyệt giá")

    def test_missing_price_or_unit_fails(self):
        with self.assertRaisesRegex(ValueError, "Giá"):
            build_notice(shop_sheet(price="Liên hệ"), "BE601.S03")
        with self.assertRaisesRegex(ValueError, "mã căn"):
            build_notice(shop_sheet(), "BE000.S00")

    def test_sends_the_same_unit_with_photo_on_every_call(self):
        report = parse_shop(shop_sheet(), "BE601.S03")
        template = format_notice(report)
        page, outgoing, texts, photos, expect = (MagicMock() for _ in range(5))
        selector = ".img-msg-v2.-me[id^='image-mCntr_'], .card--group-photo__row__item [id^='image-mCntr_']"
        outgoing.filter.return_value = texts
        locators = {"[class*='message-frame'].me": outgoing, selector: photos}
        page.locator.side_effect = lambda css: locators.get(css, MagicMock())
        texts.count.side_effect = [1, 2]
        photos.evaluate_all.side_effect = [["old"], ["first"]]
        chooser = page.expect_file_chooser.return_value.__enter__.return_value
        with patch("zalo_bot.integrations.zalo_web.compose_notice") as compose:
            for _ in range(2):
                status = send_notice(page, "TEST BOT", report.unit, template, ("photo.jpg",), expect)
                self.assertIn("Đã gửi tin chữ và 1 ảnh", status)
            self.assertEqual(compose.call_args_list, [call(page, template), call(page, template)])
        self.assertEqual(chooser.value.set_files.call_count, 2)
        waits = page.wait_for_function.call_args_list
        self.assertEqual([item.kwargs["arg"]["previousIds"] for item in waits], [["old"], ["first"]])
        for item in waits:
            self.assertEqual(item.kwargs["arg"]["selector"], selector)
            self.assertEqual(item.kwargs["arg"]["expected"], 1)
            self.assertIn(".fa-Duo_Check_24_Line", item.kwargs["arg"]["receipt"])
            self.assertIn("querySelector(receipt)", item.args[0])
        self.assertEqual(expect.return_value.to_have_count.call_args_list,
                         [call(2, timeout=15000), call(3, timeout=15000)])

    def test_group_lookup_searches_exact_group_titles_and_rejects_duplicates(self):
        page, expect = MagicMock(), MagicMock()
        search, items, titles = MagicMock(), MagicMock(), MagicMock()
        locators = {
            "#contact-search-input": search,
            "[id^='group-item-'].conv-item:visible": items,
            ".conv-item-title__name": titles,
        }
        page.locator.side_effect = lambda selector: locators.get(selector, MagicMock())
        rows = items.filter.return_value
        rows.count.return_value = 2
        expect.return_value.to_have_count.side_effect = AssertionError()

        with self.assertRaisesRegex(RuntimeError, "nhiều nhóm"):
            select_group(page, "TEST BOT", expect)

        search.fill.assert_called_once_with("TEST BOT")
        titles.get_by_text.assert_called_once_with("TEST BOT", exact=True)
        items.filter.assert_called_once_with(has=titles.get_by_text.return_value)
        rows.click.assert_not_called()

    def test_group_lookup_refreshes_empty_search_and_still_requires_full_title(self):
        page, expect = MagicMock(), MagicMock()
        search, items, titles = MagicMock(), MagicMock(), MagicMock()
        locators = {"#contact-search-input": search, "[id^='group-item-'].conv-item:visible": items,
                    ".conv-item-title__name": titles}
        page.locator.side_effect = lambda selector: locators.get(selector, MagicMock())
        rows = items.filter.return_value
        rows.count.return_value = 0
        expect.return_value.to_have_count.side_effect = [AssertionError(), None]

        select_group(page, "TEST BOT VHGP", expect)

        self.assertEqual(search.fill.call_args_list, [call("TEST BOT VHGP"), call("TEST BOT")])
        titles.get_by_text.assert_called_once_with("TEST BOT VHGP", exact=True)
        rows.click.assert_called_once_with()
        expect.return_value.to_be_visible.assert_called_once()

    def test_main_photo_confirmed_before_four_slips_in_one_album(self):
        page, expect = MagicMock(), MagicMock()
        template = format_notice(parse_shop(shop_sheet(), "BE601.S03"))
        files = ("01-main.png", "02-chuan.jpg", "03-som.jpg", "04-18t.jpg", "05-lscd.jpg")
        with patch("zalo_bot.integrations.zalo_web.compose_notice"):
            send_notice(page, "Test", "BE601.S03", template, files, expect)
        chooser = page.expect_file_chooser.return_value.__enter__.return_value
        self.assertEqual(chooser.value.set_files.call_args_list,
                         [call(files[0], timeout=10000), call(list(files[1:]), timeout=10000)])
        self.assertEqual([c.kwargs["arg"]["expected"] for c in page.wait_for_function.call_args_list], [1, 4])
        page.reset_mock()
        page.wait_for_function.side_effect = TimeoutError()
        with patch("zalo_bot.integrations.zalo_web.compose_notice"), self.assertRaisesRegex(RuntimeError, "0/5 ảnh"):
            send_notice(page, "Test", "BE601.S03", template, files, expect)
        chooser.value.set_files.assert_called_once_with(files[0], timeout=10000)

    def test_sends_main_photo_then_one_album_and_reports_partial_failure(self):
        template = format_notice(parse_shop(shop_sheet(), "BE601.S03"))
        files = ("main.jpg", "payment-a.jpg", "payment-b.png")
        for fail in (False, True):
            with self.subTest(fail=fail):
                page, texts, expect = MagicMock(), MagicMock(), MagicMock()
                page.locator.return_value.filter.return_value = texts
                texts.count.return_value = 4
                snapshots = [["old"], ["first"]]
                page.locator.return_value.evaluate_all.side_effect = snapshots
                chooser = page.expect_file_chooser.return_value.__enter__.return_value
                if fail:
                    page.wait_for_function.side_effect = [None, TimeoutError()]
                with patch("zalo_bot.integrations.zalo_web.compose_notice") as compose:
                    if fail:
                        with self.assertRaisesRegex(RuntimeError, "1/3 ảnh.*xác nhận ảnh.*payment-a.jpg"):
                            send_notice(page, "TEST BOT", "BE601.S03", template, files, expect)
                    else:
                        status = send_notice(page, "TEST BOT", "BE601.S03", template, files, expect)
                        self.assertIn("Đã gửi tin chữ và 3 ảnh", status)
                    compose.assert_called_once_with(page, template)
                attempted = (files[0], list(files[1:]))
                self.assertEqual(chooser.value.set_files.call_args_list, [call(batch, timeout=10000) for batch in attempted])
                file_actions = [event for event in page.mock_calls
                                if event[0] in {"mouse.move", "expect_file_chooser().__enter__().value.set_files"}]
                self.assertEqual(file_actions, [event for name in attempted for event in (
                    call.mouse.move(0, 0),
                    call.expect_file_chooser().__enter__().value.set_files(name, timeout=10000),
                )])
                expect.return_value.to_have_count.assert_called_once_with(5, timeout=15000)
                self.assertEqual([item.kwargs["arg"]["previousIds"] for item in page.wait_for_function.call_args_list],
                                 snapshots[:len(attempted)])
                self.assertEqual([item.kwargs["arg"]["expected"] for item in page.wait_for_function.call_args_list],
                                 [1, 2])

    def test_template_escapes_description_and_uses_zalo_palette_for_headings(self):
        report = parse_shop(shop_sheet(), "BE601.S03")
        template = format_notice(report, "Gần trường & công viên", "View <hồ>")
        self.assertIn("Gần trường & công viên · View: View <hồ>", template.text)
        self.assertIn('<strong><span style="color:#15a85f">14,554 tỷ</span></strong>', template.html)
        self.assertIn('<strong><span style="color:#db342e">BE601.S03</span></strong>', template.html)
        self.assertIn("Gần trường &amp; công viên", template.html)
        self.assertIn("View &lt;hồ&gt;", template.html)

    def test_ann_home_source_can_format_a_non_beverly_project(self):
        html = shop_sheet().replace("Beverly", "SOLARI_OASIS").replace(">Shop<", ">3PN<")
        report = parse_shop(html, "BE601.S03", "Giỏ hàng độc quyền")
        self.assertEqual(report.kind, "3PN")
        self.assertIn("Loại căn: 3PN", format_notice(report).text)
        self.assertEqual(report.message.splitlines()[0], "🔥 SIÊU HOT 3PN, GIÁ SIÊU HOT CÓ TẠI SOLARI OASIS 🔥")
        with self.assertRaisesRegex(ValueError, "Beverly"):
            parse_shop(html, "BE601.S03")

    def test_pasted_workbook_url_discovers_tabs_and_honors_selected_gid(self):
        base = "https://docs.google.com/spreadsheets/d/test-sheet"
        index = ('<script>items.push({name: "Cao tầng", url: "link", gid: "12"});'
                 'items.push({name: "Shop Beverly", url: "link", gid: "34"});</script>')
        with patch("zalo_bot.integrations.data_sources.read_html", side_effect=[index, shop_sheet()] * 3) as read:
            default = scan_source(base + "/edit?usp=sharing")
            selected = scan_source(base + "/edit#gid=34")
            changed = scan_source(base + "/edit#gid=34", "12")
        self.assertEqual([tab.gid for tab in default.tabs], ["12", "34"])
        self.assertEqual((default.selected_gid, selected.selected_gid, changed.selected_gid), ("12", "34", "12"))
        self.assertTrue(selected.ready)
        self.assertIn(("View", "Chưa thấy cột"), selected.checks)
        self.assertTrue(read.call_args_list[3].args[0].endswith("gid=34"))

    def test_source_scan_reports_missing_and_empty_required_fields(self):
        url = "https://example.com/inventory"
        missing = shop_sheet().replace("Giá bán chưa VAT. KPBT", "Giá ưu đãi")
        blank = shop_sheet(price="")
        with patch("zalo_bot.integrations.data_sources.read_html", side_effect=[missing, blank]):
            no_column = scan_source(url)
            empty = scan_source(url)
        self.assertFalse(no_column.ready)
        self.assertIn(("Giá trước VAT", "Chưa thấy cột"), no_column.checks)
        self.assertFalse(empty.ready)
        self.assertIn("0/1 dòng đủ trường cơ bản", empty.summary)

    def test_low_rise_tab_reads_the_ptg_link_after_a_merged_header(self):
        html = """
            <table class="waffle">
              <tr><th>18</th><td>STT</td><td>Dự án</td><td>Mã căn</td><td>Loại căn</td><td>Diện tích đất (m2)</td>
                  <td>Diện tích Xây dựng (m2)</td><td>Tổng giá (chưa VAT + KPBT)</td>
                  <td colspan="2">Vay HTLS 70%</td><td>PTG</td></tr>
              <tr><th>19</th><td>1</td><td>Glory</td><td>V3-143</td><td>Biệt thự</td><td>375</td>
                  <td>477,8</td><td>85.223.345.667</td><td>18 tháng</td>
                  <td><a href="https://drive.google.com/file/d/unrelated/view">88.206.162.765</a></td>
                  <td><a href="https://www.google.com/url?q=https%3A%2F%2Fdrive.google.com%2Fdrive%2Fu%2F0%2Ffolders%2Fv3-143">V3-143</a></td></tr>
            </table>
        """
        with patch("zalo_bot.integrations.data_sources.read_html", return_value=html):
            scan = scan_source("https://example.com/thap-tang")
        self.assertTrue(scan.ready)
        self.assertIn("1/1 dòng đủ trường cơ bản", scan.summary)
        self.assertIn(("Trạng thái giỏ hàng", "Chưa thấy cột"), scan.checks)
        self.assertIn(("Ảnh căn", "PTG · 1/1 dòng có link Drive"), scan.checks)
        report = parse_shop(html, "v3-143", "Thấp tầng")
        self.assertEqual((report.unit, report.project, report.area, report.building_area, report.price),
                         ("V3-143", "Glory", "375", "477,8", "85.223.345.667"))
        self.assertIn("375 m² đất - 477,8 m² xây dựng", report.message)
        self.assertNotIn("Loại hình:", report.message)
        self.assertEqual(report.photo_link, DriveItem("folder", "v3-143"))
        self.assertEqual(report.stock_status, "Chưa có trạng thái giỏ hàng")

        abbreviated = html.replace("Diện tích đất (m2)", "DT đất").replace("Diện tích Xây dựng (m2)", "DT XD")
        with patch("zalo_bot.integrations.data_sources.read_html", return_value=abbreviated):
            self.assertTrue(scan_source("https://example.com/thap-tang").ready)
        self.assertEqual(parse_shop(abbreviated, "v3-143", "Thấp tầng"), report)

    def test_source_scan_rejects_private_addresses_and_plain_http(self):
        with patch("zalo_bot.integrations.data_sources.socket.getaddrinfo", return_value=[(None, None, None, None, ("192.168.1.1", 443))]):
            with self.assertRaisesRegex(ValueError, "công khai"):
                public_url("https://private.example")
        with self.assertRaisesRegex(ValueError, "HTTPS"):
            public_url("http://example.com")

    def test_reads_the_drive_link_from_the_unit_photo_column(self):
        html = shop_sheet().replace("<td>GIỎ</td>", "<td>GIỎ</td><td>HÌNH CĂN<br>PTG</td>")
        html = html.replace('class="available"></td></tr>', 'class="available"></td><td>'
                            '<a href="https://www.google.com/url?q=https%3A%2F%2Fdrive.google.com%2Fdrive%2Ffolders%2Fabc123&amp;ust=100">BE601.S03</a></td></tr>')
        report = parse_shop(html, "BE601.S03")
        self.assertEqual(report.photo_link, DriveItem("folder", "abc123"))
        self.assertTrue(report.loan_photos)
        self.assertEqual(report, parse_shop(html.replace("ust=100", "ust=200"), "BE601.S03"))
        self.assertIsNone(drive_item("https://www.google.com/url?q=https://example.com/unit.png"))

    def test_beverly_fallback_downloads_only_the_photo_from_the_matching_folder(self):
        base = Path(__file__).resolve().parent / f".test-photos-{uuid4().hex}"
        base.mkdir()
        report = replace(parse_shop(shop_sheet(), "BE601.S03"), photo_link=DriveItem("folder", "empty"))
        directory_listing = (
            '<a href="https://drive.google.com/drive/folders/wrong">BE501.S01</a>'
            '<a href="https://drive.google.com/drive/folders/correct">BE601.S03</a>'
        ).encode()
        unit_listing = (
            '<a href="https://drive.google.com/file/d/payment/view">TT Chuẩn.jpg</a>'
            '<a href="https://drive.google.com/file/d/photo/view">Hình Căn.jpg</a>'
        ).encode()
        picture = b"\xff\xd8\xff\x00test-image"
        photo = base / "can-BE601.S03.jpg"
        try:
            with patch("zalo_bot.integrations.project_photos.read_drive", side_effect=[b"<html></html>", directory_listing, unit_listing, picture]) as request:
                self.assertEqual(fetch_project_photo(report, base), photo)
                self.assertEqual(photo.read_bytes(), picture)
                self.assertIn("id=correct", request.call_args_list[2].args[0])
                self.assertIn("id=photo", request.call_args_list[3].args[0])
        finally:
            photo.unlink(missing_ok=True)
            base.rmdir()

    def test_all_mode_downloads_direct_images_once_main_first(self):
        base = Path(__file__).resolve().parent / f".test-photos-{uuid4().hex}"
        base.mkdir()
        report = replace(parse_shop(shop_sheet(), "BE601.S03"), loan_photos=False, photo_link=DriveItem("folder", "unit"))
        listing = (
            '<a href="https://drive.google.com/file/d/payment/view">TT Chuẩn.jpg</a>'
            '<a href="https://drive.google.com/file/d/photo/view">Hình Căn.png</a>'
            '<a href="https://drive.google.com/file/d/photo/view">Hình Căn.png</a>'
            '<a href="https://drive.google.com/file/d/loan/view">TT Vay.webp</a>'
            '<a href="https://drive.google.com/file/d/contract/view">Hợp đồng.pdf</a>'
            '<a href="https://drive.google.com/drive/folders/another">Căn khác</a>'
        ).encode()
        png, jpg, webp = b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"RIFF\x00\x00\x00\x00WEBP"
        files = {"unit": listing, "photo": png, "payment": jpg, "loan": webp}
        loan_started = Event()

        def read(url, limit):
            key = parse_qs(urlsplit(url).query)["id"][0]
            if key == "photo":
                self.assertTrue(loan_started.wait(2), "Images should download concurrently")
            if key == "loan":
                loan_started.set()
            return files[key]

        try:
            with patch("zalo_bot.integrations.project_photos.read_drive", side_effect=read) as request:
                photos = fetch_project_photos(report, base, all_photos=True)
            self.assertEqual([photo.name for photo in photos],
                             ["can-BE601.S03-01.png", "can-BE601.S03-02.jpg", "can-BE601.S03-03.webp"])
            self.assertEqual([photo.read_bytes() for photo in photos], [png, jpg, webp])
            self.assertEqual(request.call_count, len(files))
            files["payment"] = b"access denied"
            with patch("zalo_bot.integrations.project_photos.read_drive", side_effect=read):
                with self.assertRaisesRegex(ValueError, "Chưa tải đủ 3 ảnh.*tt chuẩn.jpg"):
                    fetch_project_photos(report, base, all_photos=True)
        finally:
            for photo in base.iterdir():
                photo.unlink()
            base.rmdir()

    def test_vhgp_four_slips_even_in_beverly_fallback(self):
        report = replace(parse_shop(shop_sheet(), "BE601.S03"), photo_link=DriveItem("folder", "empty"))
        folders = {
            "empty": [],
            "unit": [("hình căn.jpg", DriveItem("file", "main")), ("tt sớm.jpg", DriveItem("file", "early")),
                     ("tt chuẩn.jpg", DriveItem("file", "normal")), ("tt vay lscđ.jpg", DriveItem("file", "fixed")),
                     ("vay htls 70%", DriveItem("folder", "loan")), ("vay cũ", DriveItem("folder", "old")),
                     ("tt vay cũ.jpg", DriveItem("file", "old-file"))],
            "loan": [(f"{n}t.jpg", DriveItem("file", str(n))) for n in (36, 18, 30, 20)]
                    + [("tt vay.jpg", DriveItem("file", "fixed"))],
        }
        with (
            patch("zalo_bot.integrations.project_photos.folder_entries", side_effect=lambda f: folders[f.identifier]),
            patch("zalo_bot.integrations.project_photos.find_beverly_folder",
                  return_value=DriveItem("folder", "unit")) as fallback,
            patch("zalo_bot.integrations.project_photos.download_photo", side_effect=lambda item, *_: item.identifier),
        ):
            for source in ("empty", "unit"):
                current = replace(report, photo_link=DriveItem("folder", source))
                for all_photos in (False, True):
                    self.assertEqual(fetch_project_photos(current, ".", all_photos), ("main", "normal", "early", "18", "fixed"))
            folders["loan"] = []
            fallback.reset_mock()
            self.assertEqual(fetch_project_photos(current, "."), ("main", "normal", "early", "fixed"))
            fallback.assert_not_called()

    def test_ghc_beverly_picks_only_18_months_and_the_root_fixed_loan(self):
        source = shop_sheet().replace("BE601.S03", "BE526.05").replace(">Shop<", ">3PN<")
        report = replace(parse_shop(source, "BE526.05", "GHC"), photo_link=DriveItem("folder", "unit"))
        root = [("Hình Căn.jpg", DriveItem("file", "main")), ("TT Chuẩn.jpg", DriveItem("file", "normal")),
                ("TT Sớm.jpg", DriveItem("file", "early")), ("Vay 70%_LSCĐ.jpg", DriveItem("file", "fixed")),
                ("Cũ", DriveItem("folder", "old")), ("Vay 70%_HTLS 0%", DriveItem("folder", "loan"))]
        loans = [(f"{n} tháng.jpg", DriveItem("file", str(n))) for n in (24, 18, 30, 36)]
        loans.append(("Cũ", DriveItem("folder", "old")))
        with (patch("zalo_bot.integrations.project_photos.folder_entries",
                    side_effect=lambda f: {"unit": root, "loan": loans}[f.identifier]),
              patch("zalo_bot.integrations.project_photos.download_photo", side_effect=lambda item, *_: item.identifier)):
            self.assertEqual(fetch_project_photos(report, "."), ("main", "normal", "early", "18", "fixed"))
            loans.append(("18T.jpg", DriveItem("file", "another")))
            with self.assertRaisesRegex(ValueError, "Trùng phiếu 18T"):
                fetch_project_photos(report, ".")

    def test_opus_one_sends_the_unit_and_four_matching_slips_in_order(self):
        source = shop_sheet().replace("BE601.S03", "OS221.07").replace("Beverly", "The Opus One")
        report = replace(parse_shop(source, "OS221.07", "GHC"), photo_link=DriveItem("folder", "unit"))
        root = [("Vay 80%_51T.jpg", DriveItem("file", "51")), ("TT Giãn.jpg", DriveItem("file", "stretch")),
                ("Hình Căn.jpg", DriveItem("file", "main")), ("Vay 80%_15T.jpg", DriveItem("file", "15")),
                ("TT Chuẩn.jpg", DriveItem("file", "normal"))]
        with (patch("zalo_bot.integrations.project_photos.folder_entries", return_value=root),
              patch("zalo_bot.integrations.project_photos.download_photo", side_effect=lambda item, *_: item.identifier)):
            expected = ("main", "normal", "stretch", "15", "51")
            self.assertEqual(fetch_project_photos(report, "."), expected)
            root[1] = ("TT Gĩan.jpg", DriveItem("file", "stretch"))
            self.assertEqual(fetch_project_photos(report, "."), expected)
            root.extend([("TT Sớm.jpg", DriveItem("file", "early")), ("VAY 70%", DriveItem("folder", "loan")),
                         ("Vay 80%_15T_cũ.jpg", DriveItem("file", "old"))])
            self.assertEqual(fetch_project_photos(report, ".", True), expected)
            root.pop(0)
            self.assertEqual(fetch_project_photos(report, "."), expected[:-1])
            root.append(("VAY 80% - 15T.PNG", DriveItem("file", "other")))
            with self.assertRaisesRegex(ValueError, "Trùng phiếu Vay 80%_15T"):
                fetch_project_photos(report, ".")
            root[:] = [("Hình Căn.jpg", DriveItem("file", "main")), ("TT Sớm.jpg", DriveItem("file", "early"))]
            self.assertEqual(fetch_project_photos(report, "."), ("main", "early"))

    def test_os_on_ghc_and_os3_include_all_current_payment_slips(self):
        source = shop_sheet().replace("BE601.S03", "OS327.07").replace("Beverly", "The Opus One")
        report = replace(parse_shop(source, "OS327.07", "OS3"), photo_link=DriveItem("folder", "unit"))
        root = [("Vay 18T.jpg", DriveItem("file", "18")), ("TT Nhanh.jpg", DriveItem("file", "fast")),
                ("OS327.07.png", DriveItem("file", "main")), ("TT Chuẩn.jpg", DriveItem("file", "normal")),
                ("TT Nhanh_cũ.jpg", DriveItem("file", "old")), ("Nội thất.jpg", DriveItem("file", "other")),
                ("Vay 18T.jpg", DriveItem("file", "18")), ("PTG.pdf", DriveItem("file", "pdf"))]
        with (patch("zalo_bot.integrations.project_photos.folder_entries", return_value=root),
              patch("zalo_bot.integrations.project_photos.download_photo", side_effect=lambda item, *_: item.identifier)):
            self.assertEqual(fetch_project_photos(report, ".", gid="957053491"), ("main", "normal", "fast", "18"))
            self.assertEqual(fetch_project_photos(report, ".", gid="1470131364"), ("main", "normal"))
            root.extend([("TT Gĩan.jpg", DriveItem("file", "stretch")), ("Vay 80%_51T.jpg", DriveItem("file", "51")),
                         ("PTG phương án mới.webp", DriveItem("file", "new")),
                         ("Tiến độ đặc biệt.jpg", DriveItem("file", "special"))])
            for gid in ("1813487535", "957053491"):
                photos = fetch_project_photos(report, ".", gid=gid)
                self.assertEqual(photos[:2], ("main", "normal"))
                self.assertCountEqual(photos[2:], ("stretch", "fast", "18", "51", "new", "special"))
            root.append(("TT_Nhanh.png", DriveItem("file", "second")))
            with self.assertRaisesRegex(ValueError, "Trùng phiếu"):
                fetch_project_photos(report, ".", gid="957053491")

    def test_ghc_glory_heights_uses_deferred_and_unqualified_70_percent_slips(self):
        source = shop_sheet().replace("BE601.S03", "GH624.02").replace("Beverly", "Glory Heights")
        report = replace(parse_shop(source, "GH624.02", "GHC"), photo_link=DriveItem("folder", "unit"))
        root = [("Vay 70%.jpg", DriveItem("file", "loan")), ("TT Giãn.jpg", DriveItem("file", "stretch")),
                ("Hình Căn.jpg", DriveItem("file", "main")), ("TT Chuẩn.jpg", DriveItem("file", "normal")),
                ("Vay 80%_15T.jpg", DriveItem("file", "15")), ("TT Sớm.jpg", DriveItem("file", "early"))]
        with (patch("zalo_bot.integrations.project_photos.folder_entries", return_value=root),
              patch("zalo_bot.integrations.project_photos.download_photo", side_effect=lambda item, *_: item.identifier)):
            self.assertEqual(fetch_project_photos(report, ".", gid="1813487535"), ("main", "normal", "stretch", "loan"))
            self.assertEqual(fetch_project_photos(replace(report, project="Beverly"), "."), ("main", "normal", "early"))
            del root[:2]
            self.assertEqual(fetch_project_photos(report, "."), ("main", "normal", "early"))

    def test_vhhvb_fixed_loan_is_in_subfolder_and_archived_images_are_excluded(self):
        report = replace(parse_shop(shop_sheet(), "BE601.S03"), unit="VK4-83", area_label="Diện tích đất", loan_photos=True,
                         photo_link=DriveItem("folder", "root"))
        root = [("VK4-83.png", DriveItem("file", "main")), ("TT Sớm.jpg", DriveItem("file", "early")),
                ("TT Chuẩn.JPG", DriveItem("file", "normal")),
                ("cũ", DriveItem("folder", "archive")), ("VAY 70%", DriveItem("folder", "loans"))]
        loans = [("24t.jpg", DriveItem("file", "24")), ("18t.jpg", DriveItem("file", "18")),
                 ("Vay 70% - LSCD.jpg", DriveItem("file", "fixed")), ("18T_Cũ.jpg", DriveItem("file", "old")),
                 ("18t.jpg", DriveItem("file", "18")), ("note.pdf", DriveItem("file", "skip"))]
        for all_photos in (False, True):
            with patch("zalo_bot.integrations.project_photos.folder_entries",
                       side_effect=lambda f: {"root": root, "loans": loans}[f.identifier]), patch(
                    "zalo_bot.integrations.project_photos.download_photo", side_effect=lambda item, *_: item.identifier):
                self.assertEqual(fetch_project_photos(report, ".", all_photos), ("main", "normal", "early", "18", "fixed"))

    def test_main_photo_required_even_when_slips_exist_and_no_guessing_duplicates(self):
        report = replace(parse_shop(shop_sheet(), "BE601.S03"), photo_link=DriveItem("folder", "root"))
        root = [("hình căn.jpg", DriveItem("file", "main")), ("TT Giãn.jpg", DriveItem("file", "stretch")),
                ("Vay 80%_15T.jpg", DriveItem("file", "15")), ("Vay 80%_51T.jpg", DriveItem("file", "51"))]
        with (patch("zalo_bot.integrations.project_photos.folder_entries", return_value=root),
              patch("zalo_bot.integrations.project_photos.download_photo", side_effect=lambda item, *_: item.identifier)):
            self.assertEqual(fetch_project_photos(report, ".", True), ("main",))
            root.append(("TT Chuẩn.jpg", DriveItem("file", "normal")))
            self.assertEqual(fetch_project_photos(report, "."), ("main", "normal"))
            main = root.pop(0)
            with self.assertRaisesRegex(ValueError, "Hình Căn"):
                fetch_project_photos(report, ".")
            root.extend([main, ("BE601.S03.jpg", DriveItem("file", "second-main"))])
            with self.assertRaisesRegex(ValueError, "Hình Căn"):
                fetch_project_photos(report, ".")
            root.pop()
            root.append(("TT Chuẩn.png", DriveItem("file", "another")))
            with self.assertRaisesRegex(ValueError, "Trùng phiếu TT Chuẩn"):
                fetch_project_photos(report, ".")

    def test_rejects_missing_and_mislabeled_photo(self):
        with self.assertRaisesRegex(ValueError, "Chọn ảnh"):
            validate_photo(None)
        photo = Path(__file__).resolve().parent / f".test-photo-{uuid4().hex}.png"
        try:
            photo.write_bytes(b"not an image")
            with self.assertRaisesRegex(ValueError, "PNG"):
                validate_photo(photo)
            photo.write_bytes(b"\x89PNG\r\n\x1a\n")
            self.assertEqual(validate_photo(photo), photo)
        finally:
            photo.unlink(missing_ok=True)
