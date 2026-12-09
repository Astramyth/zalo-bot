import argparse
import re
import sys
from dataclasses import dataclass
from html import escape
from tempfile import TemporaryDirectory
from urllib.error import URLError
from urllib.request import urlopen

from bs4 import BeautifulSoup

from project_photos import DriveItem, drive_item, fetch_project_photo
from zalo_web import run_zalo


SHOP_SHEET = (
    "https://docs.google.com/spreadsheets/d/"
    "1HSKmWXdJzqGq92o8DbLCwRuxS97liBIS7Se8xCh7pVA/htmlview/sheet"
    "?headers=true&gid=1470131364"
)
DEFAULT_SOURCE = "Shop Beverly"
SOURCES = {DEFAULT_SOURCE: SHOP_SHEET, "Giỏ hàng độc quyền": SHOP_SHEET.replace("1470131364", "957053491")}
TEST_UNIT = "BE601.S03"
TEST_GROUP = "TEST BOT"
PRICE_HEADER = "Giá bán chưa VAT. KPBT"


@dataclass(frozen=True)
class ShopNotice:
    unit: str
    project: str
    area: str
    kind: str
    price: str
    photo_link: DriveItem | None = None

    @property
    def message(self):
        return format_notice(self).text


@dataclass(frozen=True)
class TextRun:
    text: str
    bold: bool = False
    color: str = ""

    @property
    def html(self):
        value = escape(self.text)
        if self.color:
            value = f'<span style="color:{self.color}">{value}</span>'
        return f"<strong>{value}</strong>" if self.bold else value


@dataclass(frozen=True)
class NoticeTemplate:
    lines: tuple

    @property
    def text(self):
        return "\n".join("".join(run.text for run in line) for line in self.lines)

    @property
    def html(self):
        return "".join(f"<p>{''.join(run.html for run in line) or '<br>'}</p>" for line in self.lines)


def format_notice(report, description="", view=""):
    description = " ".join(description.split())
    view = " ".join(view.split())
    green, red = "#15a85f", "#db342e"
    project = "THE BEVERLY" if report.project.casefold() == "beverly" else report.project.replace("_", " ").upper()
    unit = [TextRun("🏢 "), TextRun(f"Căn {report.unit}", True, red)]
    if description:
        unit.append(TextRun(f" – {description}"))
    fields = [("📐 Diện tích", f"{report.area} m²"), ("🏬 Loại hình", report.kind), ("💵 Giá trước VAT", f"{report.price} VNĐ")]
    if view:
        fields.append(("🌳 View", view))
    return NoticeTemplate((
        (TextRun("🔥 SIÊU HOT ", True), TextRun(report.kind.upper(), True, green),
         TextRun(", GIÁ SIÊU HOT CÓ TẠI ", True), TextRun(project, True, green), TextRun(" 🔥")),
        (),
        tuple(unit),
        *((TextRun(f"{label}: ", True), TextRun(value)) for label, value in fields),
    ))


def parse_shop(html, unit_code, source=DEFAULT_SOURCE):
    sheet = BeautifulSoup(html, "html.parser")
    rows = sheet.select("table.waffle tr")
    unit_code = unit_code.strip().upper()
    columns = ["Phân khu", "Mã căn", "Loại căn", "DT Tim", PRICE_HEADER, "GIỎ"]
    styles = "\n".join(style.get_text() for style in sheet.find_all("style"))
    colors = dict(re.findall(
        r"\.([\w-]+)\s*\{[^}]*?background-color\s*:\s*(#[0-9a-fA-F]{6})\b", styles
    ))

    def background(cell):
        return next((colors[name].lower() for name in cell.get("class", []) if name in colors), "")

    excluded_colors = {"#ff0000", "#ffff00", "#ffffff"}
    # shortcut: the current tab uses fill colors for stock, replace this with a status column when available.
    eligible_colors = {"#00ff00", "#fbe3d5", "#fce5cd"}
    indexes = {}
    matching = []
    photo_index = None
    for row in rows:
        cells = [cell for cell in row.find_all("td", recursive=False) if "freezebar-cell" not in cell.get("class", [])]
        values = [" ".join(cell.get_text(" ", strip=True).split()) for cell in cells]
        for cell, value in zip(cells, values):
            if value in {"Đã bán", "Đang lock", "Check Admin"}:
                excluded_colors.add(background(cell))
        if "Mã căn" in values and "STT" in values:
            indexes = {
                label: next((i for i, value in enumerate(values) if value == label or (
                    label == PRICE_HEADER and value.startswith(PRICE_HEADER + " ")
                )), -1)
                for label in columns
            }
            if -1 in indexes.values():
                raise ValueError(f"Cấu trúc cột của nguồn {source} đã thay đổi.")
            photo_index = next((i for i, title in enumerate(values) if title.casefold().startswith("hình căn")), None)
        elif indexes and len(values) > max(indexes.values()) and values[indexes["Mã căn"]].upper() == unit_code:
            matching.append((cells, values))

    if not indexes:
        raise ValueError(f"Không đọc được tiêu đề cột của nguồn {source}.")
    if len(matching) != 1:
        raise ValueError(f"Phải tìm được đúng một dòng cho mã căn {unit_code}.")

    cells, values = matching[0]
    stock = values[indexes["GIỎ"]].casefold()
    stock_colors = {background(cells[indexes[label]]) for label in ("GIỎ", "Mã căn")}
    if stock not in {"", "còn hàng"} or stock_colors & excluded_colors or not stock_colors <= eligible_colors:
        raise ValueError(f"Căn {unit_code} có trạng thái chưa đủ điều kiện gửi. Kiểm tra cột GIỎ.")
    project = values[indexes["Phân khu"]]
    unit_type = values[indexes["Loại căn"]]
    if not project or not unit_type:
        raise ValueError(f"Căn {unit_code} thiếu phân khu hoặc loại hình.")
    if source == DEFAULT_SOURCE and (project.casefold() not in {"beverly", "the beverly"} or unit_type.casefold() not in {"shop", "shop khối đế"}):
        raise ValueError(f"Căn {unit_code} chưa được xác nhận là shop Beverly.")
    if unit_type.casefold() in {"shop", "shop khối đế"}:
        unit_type = "Shop khối đế"

    area = values[indexes["DT Tim"]]
    price = values[indexes[PRICE_HEADER]]
    if not re.fullmatch(r"[0-9]+(?:,[0-9]+)?", area) or float(area.replace(",", ".")) <= 0:
        raise ValueError(f"Diện tích tim tường của {unit_code} không hợp lệ.")
    if not re.fullmatch(r"[1-9][0-9]{0,2}(?:\.[0-9]{3})+|[1-9][0-9]*", price):
        raise ValueError(f"Giá trước VAT của {unit_code} không hợp lệ.")
    price = format(int(price.replace(".", "")), ",").replace(",", ".")
    photo_links = set()
    if photo_index is not None and photo_index < len(cells):
        photo_links = {item for anchor in cells[photo_index].find_all("a", href=True) if (item := drive_item(anchor["href"]))}
    photo_link = photo_links.pop() if len(photo_links) == 1 else None
    return ShopNotice(unit_code, project, area, unit_type, price, photo_link)


def build_notice(html, unit_code):
    return parse_shop(html, unit_code).message


def fetch_shop(unit_code, source=DEFAULT_SOURCE):
    with urlopen(SOURCES[source], timeout=30) as response:
        return parse_shop(response.read().decode("utf-8"), unit_code, source)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Soạn thông báo giỏ hàng dự án từ Google Sheets.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--login", action="store_true", help="Mở Chrome để đăng nhập tài khoản Zalo clone.")
    mode.add_argument("--check-group", action="store_true", help="Kiểm tra có mở đúng nhóm đã cấu hình.")
    mode.add_argument("--send", action="store_true", help="Gửi thông báo vào nhóm Zalo đã cấu hình.")
    parser.add_argument("--group", default=TEST_GROUP, help=f"Tên chính xác của nhóm Zalo. Mặc định {TEST_GROUP}.")
    parser.add_argument("--source", choices=SOURCES, default=DEFAULT_SOURCE, help=f"Nguồn dữ liệu. Mặc định {DEFAULT_SOURCE}.")
    parser.add_argument("--unit", default=TEST_UNIT, help=f"Mã căn cần đọc. Mặc định {TEST_UNIT}.")
    parser.add_argument("--photo", help="Ảnh trên máy thay cho ảnh lấy từ Drive.")
    parser.add_argument("--description", default="", help="Mô tả ngắn sau mã căn.")
    parser.add_argument("--view", default="", help="Thông tin View của căn, nếu đã xác nhận.")
    args = parser.parse_args()
    group = " ".join(args.group.split())
    if (args.send or args.check_group) and not group:
        parser.error("Tên nhóm Zalo không được để trống.")

    try:
        if args.login or args.check_group:
            print(run_zalo(group=group, login=args.login))
            return 0
        report = fetch_shop(args.unit, args.source)
        template = format_notice(report, args.description, args.view)
        print(template.text)
        if args.send:
            with TemporaryDirectory(prefix="zalo-notice-") as directory:
                photo = args.photo or fetch_project_photo(report, directory)
                print(run_zalo(group=group, unit_code=report.unit, template=template, photo=photo))
    except (URLError, OSError, ValueError, RuntimeError) as error:
        print(f"Lỗi: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
