import unittest
from dataclasses import replace
from pathlib import Path
from runpy import run_path
from unittest.mock import MagicMock, call, patch
from uuid import uuid4

from daily_notice import build_notice, format_notice, parse_shop, require_send_allowed
from data_sources import SourceScan, public_url, scan_source
from project_photos import DriveItem, drive_item, fetch_project_photo, fetch_project_photos
from zalo_web import run_zalo, send_notice, validate_photo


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
    def test_frozen_app_stores_data_in_local_appdata(self):
        module = Path(__file__).with_name("zalo_web.py")
        local_data = Path(__file__).parent / "example-local-appdata"
        with patch.dict("os.environ", {"LOCALAPPDATA": str(local_data)}), patch("sys.frozen", True, create=True):
            self.assertEqual(run_path(str(module))["DATA_DIR"], local_data / "ZaloBot")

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

        with patch("zalo_web.DATA_DIR", data_dir), patch("playwright.sync_api.sync_playwright") as playwright:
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

    def test_scan_lists_eligible_and_blocked_units_on_the_selected_tab(self):
        from daily_notice import assess_notice_units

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

        with patch("data_sources.read_html", side_effect=[index, sheet, index, shop_sheet("sold")]) as read:
            default = scan_source(url, notice_units=assess_notice_units)
            other_tab = scan_source(url, "43", notice_units=assess_notice_units)

        expected = [
            ("Beverly", "BE601.S03", "", True),
            ("Beverly", "BE601.S05", "Giá trước VAT của BE601.S05 không hợp lệ.", False),
            ("Beverly", "BE601.S06", "Thiếu loại căn", True),
            ("Beverly", "BE601.S07", "Mã căn trùng (2 dòng)", False),
            ("beverly", "BE601.S07", "Mã căn trùng (2 dòng)", False),
            ("Glory Heights", "BE601.S04", "Đã bán", True),
            ("The Opus One", "OS204.07", "", True),
        ]
        self.assertEqual([(item.project, item.unit, item.reason, item.readable) for item in default.notice_units], expected)
        self.assertEqual([item.reason for item in other_tab.notice_units], ["Đã bán"])
        self.assertTrue(other_tab.ready)
        self.assertEqual(read.call_count, 4)

    def test_scan_lists_blocked_units_even_when_no_row_can_be_read(self):
        from daily_notice import assess_notice_units

        html = shop_sheet().replace("Giá bán chưa VAT. KPBT", "Giá bán")
        with patch("data_sources.read_html", return_value=html):
            result = scan_source("https://example.com/inventory", notice_units=assess_notice_units)

        self.assertFalse(result.ready)
        self.assertEqual([(item.project, item.reason, item.readable) for item in result.notice_units],
                         [("Beverly", "Thiếu cột Giá trước VAT", False)])

    def test_gui_reuses_recent_successful_sources_after_reopening(self):
        from PySide6.QtWidgets import QApplication
        from daily_notice_gui import NoticeWindow
        from data_sources import NoticeUnit

        app = QApplication.instance() or QApplication([])
        shop = "https://example.com/inventory"
        folder = "https://example.com/photos"
        failed = "https://example.com/private"
        readable = SourceScan("Nguồn", "Đọc được nguồn", (), ready=True, notice_units=(
            NoticeUnit("Beverly", "BE601.S04", ""),
            NoticeUnit("Glory Heights", "GH624.02", "Đã bán"),
            NoticeUnit("The Opus One", "OS204.07", "Mã căn trùng (2 dòng)", readable=False),
        ))
        history_path = Path(__file__).with_name(f"test-source-history-{uuid4().hex}.sqlite3")
        self.addCleanup(history_path.unlink, missing_ok=True)

        def run_scan(_status, work, finished, on_failure):
            try:
                result = work()
            except ValueError as error:
                on_failure(error)
            else:
                finished(result)

        with (
            patch("daily_notice_gui.SOURCE_HISTORY", history_path),
            patch("daily_notice_gui.TemporaryDirectory"),
            patch.object(NoticeWindow, "refresh_account"),
            patch("daily_notice_gui.scan_source", side_effect=[readable, readable, ValueError("Denied"), readable]),
        ):
            window = NoticeWindow()
            try:
                self.assertEqual(window.source_entry.count(), 0)
                with patch.object(window, "start", side_effect=run_scan):
                    for url in (shop, folder, failed, f" {shop} "):
                        window.source_entry.setEditText(url)
                        window.inspect_source()
                self.assertIs(window.notebook.currentWidget(), window.projects_page)
                self.assertEqual(window.projects_table.item(0, 0).text(), "Beverly")
                self.assertEqual(window.projects_table.item(1, 2).text(), "Đã bán")
                self.assertIn("2 dòng bị chặn", window.projects_status.text())
                window.projects_table.selectRow(2)
                self.assertFalse(window.read_project_button.isEnabled())
                window.projects_table.selectRow(1)
                with patch.object(window, "fetch") as fetch:
                    window.read_project_button.click()
                self.assertEqual(window.unit.text(), "GH624.02")
                fetch.assert_called_once_with()
                window.source_entry.setEditText(folder)
                self.assertEqual(window.projects_table.rowCount(), 0)
            finally:
                window.close()

            window = NoticeWindow()
            try:
                app.processEvents()
                self.assertEqual([window.source_entry.itemText(index) for index in range(window.source_entry.count())],
                                 [shop, folder])
                window.source_report = readable
                window.source_entry.setCurrentIndex(1)
                self.assertEqual(window.source_entry.currentText(), folder)
                self.assertIsNone(window.source_report)
            finally:
                window.close()

    def test_exposes_the_source_fields_used_in_the_preview(self):
        report = parse_shop(shop_sheet(), "be601.s03")
        self.assertEqual(
            (report.unit, report.project, report.area, report.kind, report.price),
            ("BE601.S03", "Beverly", "89,9", "Shop khối đế", "14.554.320.275"),
        )
        self.assertEqual(report.message, build_notice(shop_sheet(), "BE601.S03"))

    def test_matches_the_shop_notice_and_uses_pre_vat_price(self):
        self.assertEqual(
            build_notice(shop_sheet(), "be601.s03"),
            "🔥 SIÊU HOT SHOP KHỐI ĐẾ, GIÁ SIÊU HOT CÓ TẠI THE BEVERLY 🔥\n\n"
            "🏢 Căn BE601.S03\n"
            "📐 Diện tích: 89,9 m²\n"
            "🏬 Loại hình: Shop khối đế\n"
            "💵 Giá trước VAT: 14.554.320.275 VNĐ",
        )

    def test_does_not_produce_a_notice_for_unverified_stock(self):
        for stock in ("sold", "locked", "admin", "unknown"):
            with self.subTest(stock=stock), self.assertRaisesRegex(ValueError, "trạng thái"):
                build_notice(shop_sheet(stock), "BE601.S03")
        with self.assertRaisesRegex(ValueError, "trạng thái"):
            build_notice(shop_sheet(status="Đã bán"), "BE601.S03")

    def test_a_date_in_stock_uses_the_sheet_legend_color(self):
        for color, label, allowed in (("has-photo", "Có link hình căn + PTG", True),
                                      ("sold", "Đã bán", False),
                                      ("locked", "Đang lock", False),
                                      ("admin", "Check Admin", False)):
            with self.subTest(color=color):
                source = shop_sheet(color, status="7/11/26")
                source = source.replace("BE601.S03", "OS204.07").replace("Beverly", "The Opus One")
                report = parse_shop(source, "OS204.07", "GHC")
                self.assertEqual((report.stock_status, report.send_allowed), (label, allowed))
                self.assertEqual((report.project, report.area, report.price), ("The Opus One", "89,9", "14.554.320.275"))

    def test_unrecognized_stock_text_can_be_read_but_is_not_sendable(self):
        report = parse_shop(shop_sheet("has-photo", status="Chờ duyệt giá"), "BE601.S03")
        self.assertEqual(report.stock_status, "Chờ duyệt giá")
        self.assertFalse(report.send_allowed)

    def test_missing_price_or_unit_fails(self):
        with self.assertRaisesRegex(ValueError, "Giá"):
            build_notice(shop_sheet(price="Liên hệ"), "BE601.S03")
        with self.assertRaisesRegex(ValueError, "mã căn"):
            build_notice(shop_sheet(), "BE000.S00")

    def test_sends_the_same_unit_with_photo_on_every_call(self):
        report = parse_shop(shop_sheet(), "BE601.S03")
        template = format_notice(report)
        page, texts, photos, expect = MagicMock(), MagicMock(), MagicMock(), MagicMock()
        page.locator.return_value.filter.side_effect = [texts, photos, texts, photos]
        texts.count.side_effect = photos.count.side_effect = [1, 2]
        chooser = page.expect_file_chooser.return_value.__enter__.return_value
        with patch("zalo_web.compose_notice") as compose:
            for _ in range(2):
                status = send_notice(page, "TEST BOT", report.unit, template, ("photo.jpg",), expect)
                self.assertIn("Đã gửi tin chữ và 1 ảnh", status)
            self.assertEqual(compose.call_args_list, [call(page, template), call(page, template)])
        self.assertEqual(chooser.value.set_files.call_count, 2)
        self.assertEqual(expect.return_value.to_have_count.call_args_list,
                         [call(2, timeout=15000), call(2, timeout=30000), call(3, timeout=15000), call(3, timeout=30000)])

    def test_sends_each_image_after_one_text_and_reports_partial_failure(self):
        template = format_notice(parse_shop(shop_sheet(), "BE601.S03"))
        files = ("main.jpg", "payment-a.jpg", "payment-b.png")
        for fail in (False, True):
            with self.subTest(fail=fail):
                page, texts, photos, expect = MagicMock(), MagicMock(), MagicMock(), MagicMock()
                page.locator.return_value.filter.side_effect = [texts, photos]
                texts.count.return_value = 4
                photos.count.side_effect = [2, 3, 4]
                chooser = page.expect_file_chooser.return_value.__enter__.return_value
                if fail:
                    expect.return_value.to_have_count.side_effect = [None, None, AssertionError()]
                with patch("zalo_web.compose_notice") as compose:
                    if fail:
                        with self.assertRaisesRegex(RuntimeError, "1/3 ảnh.*xác nhận ảnh.*payment-a.jpg"):
                            send_notice(page, "TEST BOT", "BE601.S03", template, files, expect)
                    else:
                        status = send_notice(page, "TEST BOT", "BE601.S03", template, files, expect)
                        self.assertIn("Đã gửi tin chữ và 3 ảnh", status)
                    compose.assert_called_once_with(page, template)
                attempted = files[:2] if fail else files
                self.assertEqual(chooser.value.set_files.call_args_list, [call(name, timeout=10000) for name in attempted])
                file_actions = [event for event in page.mock_calls
                                if event[0] in {"mouse.move", "expect_file_chooser().__enter__().value.set_files"}]
                self.assertEqual(file_actions, [event for name in attempted for event in (
                    call.mouse.move(0, 0),
                    call.expect_file_chooser().__enter__().value.set_files(name, timeout=10000),
                )])
                self.assertEqual(expect.return_value.to_have_count.call_args_list,
                                 [call(5, timeout=15000)] + [call(3 + i, timeout=30000) for i in range(len(attempted))])

    def test_template_escapes_description_and_uses_zalo_palette_for_headings(self):
        report = parse_shop(shop_sheet(), "BE601.S03")
        template = format_notice(report, "Gần trường & công viên", "View <hồ>")
        self.assertIn("Căn BE601.S03 – Gần trường & công viên", template.text)
        self.assertIn("🌳 View: View <hồ>", template.text)
        self.assertIn('<strong><span style="color:#15a85f">THE BEVERLY</span></strong>', template.html)
        self.assertIn('<strong><span style="color:#db342e">Căn BE601.S03</span></strong>', template.html)
        self.assertIn("Gần trường &amp; công viên", template.html)
        self.assertIn("View &lt;hồ&gt;", template.html)

    def test_ann_home_source_can_format_a_non_beverly_project(self):
        html = shop_sheet().replace("Beverly", "SOLARI_OASIS").replace(">Shop<", ">3PN<")
        report = parse_shop(html, "BE601.S03", "Giỏ hàng độc quyền")
        self.assertEqual(report.kind, "3PN")
        self.assertIn("SOLARI OASIS", format_notice(report).text)
        with self.assertRaisesRegex(ValueError, "Beverly"):
            parse_shop(html, "BE601.S03")

    def test_pasted_workbook_url_discovers_tabs_and_honors_selected_gid(self):
        base = "https://docs.google.com/spreadsheets/d/test-sheet"
        index = ('<script>items.push({name: "Cao tầng", url: "link", gid: "12"});'
                 'items.push({name: "Shop Beverly", url: "link", gid: "34"});</script>')
        with patch("data_sources.read_html", side_effect=[index, shop_sheet()] * 3) as read:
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
        with patch("data_sources.read_html", side_effect=[missing, blank]):
            no_column = scan_source(url)
            empty = scan_source(url)
        self.assertFalse(no_column.ready)
        self.assertIn(("Giá trước VAT", "Chưa thấy cột"), no_column.checks)
        self.assertFalse(empty.ready)
        self.assertIn("0/1 dòng đủ trường cơ bản", empty.summary)

    def test_low_rise_tab_reads_the_ptg_link_after_a_merged_header(self):
        html = """
            <table class="waffle">
              <tr><th>18</th><td>STT</td><td>Dự án</td><td>Mã căn</td><td>Diện tích đất (m2)</td>
                  <td>Diện tích Xây dựng (m2)</td><td>Tổng giá (chưa VAT + KPBT)</td>
                  <td colspan="2">Vay HTLS 70%</td><td>PTG</td></tr>
              <tr><th>19</th><td>1</td><td>Glory</td><td>V3-143</td><td>375</td>
                  <td>477,8</td><td>85.223.345.667</td><td>18 tháng</td>
                  <td><a href="https://drive.google.com/file/d/unrelated/view">88.206.162.765</a></td>
                  <td><a href="https://www.google.com/url?q=https%3A%2F%2Fdrive.google.com%2Fdrive%2Fu%2F0%2Ffolders%2Fv3-143">V3-143</a></td></tr>
            </table>
        """
        with patch("data_sources.read_html", return_value=html):
            scan = scan_source("https://example.com/thap-tang")
        self.assertTrue(scan.ready)
        self.assertIn("Thiếu Loại căn, Trạng thái giỏ hàng", scan.summary)
        self.assertIn(("Ảnh căn", "PTG · 1/1 dòng có link Drive"), scan.checks)
        report = parse_shop(html, "v3-143", "Thấp tầng")
        self.assertEqual((report.unit, report.project, report.area, report.building_area, report.price),
                         ("V3-143", "Glory", "375", "477,8", "85.223.345.667"))
        self.assertIn("Diện tích xây dựng: 477,8 m²", report.message)
        self.assertNotIn("Loại hình:", report.message)
        self.assertEqual(report.photo_link, DriveItem("folder", "v3-143"))
        self.assertFalse(report.send_allowed)
        with self.assertRaisesRegex(ValueError, "thiếu loại căn"):
            require_send_allowed(report)

    def test_source_scan_rejects_private_addresses_and_plain_http(self):
        with patch("data_sources.socket.getaddrinfo", return_value=[(None, None, None, None, ("192.168.1.1", 443))]):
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
            with patch("project_photos.read_drive", side_effect=[b"<html></html>", directory_listing, unit_listing, picture]) as request:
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
        report = replace(parse_shop(shop_sheet(), "BE601.S03"), photo_link=DriveItem("folder", "unit"))
        listing = (
            '<a href="https://drive.google.com/file/d/payment/view">TT Chuẩn.jpg</a>'
            '<a href="https://drive.google.com/file/d/photo/view">Hình Căn.png</a>'
            '<a href="https://drive.google.com/file/d/photo/view">Hình Căn.png</a>'
            '<a href="https://drive.google.com/file/d/loan/view">TT Vay.webp</a>'
            '<a href="https://drive.google.com/file/d/contract/view">Hợp đồng.pdf</a>'
            '<a href="https://drive.google.com/drive/folders/another">Căn khác</a>'
        ).encode()
        png, jpg, webp = b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"RIFF\x00\x00\x00\x00WEBP"
        try:
            with patch("project_photos.read_drive", side_effect=[listing, png, jpg, webp]) as request:
                photos = fetch_project_photos(report, base, all_photos=True)
            self.assertEqual([photo.name for photo in photos],
                             ["can-BE601.S03-01.png", "can-BE601.S03-02.jpg", "can-BE601.S03-03.webp"])
            self.assertEqual([photo.read_bytes() for photo in photos], [png, jpg, webp])
            self.assertEqual([url_call.args[0].split("id=")[1].split("&")[0] for url_call in request.call_args_list],
                             ["unit", "photo", "payment", "loan"])
            with patch("project_photos.read_drive", side_effect=[listing, png, b"access denied"]):
                with self.assertRaisesRegex(ValueError, "Chưa tải đủ 3 ảnh"):
                    fetch_project_photos(report, base, all_photos=True)
        finally:
            for photo in base.iterdir():
                photo.unlink()
            base.rmdir()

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
