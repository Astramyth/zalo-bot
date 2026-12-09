import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import MagicMock, call, patch
from uuid import uuid4

from daily_notice import build_notice, format_notice, parse_shop
from project_photos import DriveItem, drive_item, fetch_project_photo
from zalo_web import send_notice, validate_photo


def shop_sheet(stock_class="available", price="14.554.320.275", status=""):
    return f"""
        <style>
            .waffle .sold {{background-color:#ff0000}}
            .waffle .locked {{background-color:#ffff00}}
            .waffle .admin {{background-color:#ffffff}}
            .waffle .available {{background-color:#fbe3d5}}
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
                self.assertIn("Đã gửi tin chữ và ảnh", send_notice(page, "TEST BOT", report.unit, template, "photo.jpg", expect))
            self.assertEqual(compose.call_args_list, [call(page, template), call(page, template)])
        self.assertEqual(chooser.value.set_files.call_count, 2)
        self.assertEqual(expect.return_value.to_have_count.call_args_list,
                         [call(2, timeout=15000), call(2, timeout=30000), call(3, timeout=15000), call(3, timeout=30000)])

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
