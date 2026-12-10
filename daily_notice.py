import argparse
import re
import sys
from collections import Counter
from dataclasses import dataclass
from html import escape
from tempfile import TemporaryDirectory
from urllib.error import URLError

from bs4 import BeautifulSoup

from data_sources import FIELDS, READ_FIELDS, NoticeUnit, clean_text, inventory_rows, read_inventory, scan_source
from project_photos import DriveItem, drive_item, fetch_project_photos
from zalo_web import run_zalo


SHOP_SHEET = (
    "https://docs.google.com/spreadsheets/d/"
    "1HSKmWXdJzqGq92o8DbLCwRuxS97liBIS7Se8xCh7pVA/edit?gid=1470131364"
)
DEFAULT_SOURCE = "Shop Beverly"
SOURCES = {DEFAULT_SOURCE: SHOP_SHEET, "Giỏ hàng độc quyền": SHOP_SHEET.replace("1470131364", "957053491")}
TEST_UNIT = "BE601.S03"
TEST_GROUP = "TEST BOT"


@dataclass(frozen=True)
class ShopNotice:
    unit: str
    project: str
    area: str
    kind: str
    price: str
    photo_link: DriveItem | None = None
    area_label: str = "Diện tích tim tường"
    view: str = ""
    stock_status: str = "Chưa xác định"
    send_allowed: bool = False
    building_area: str = ""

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
    view = clean_text(view) or report.view
    green, red = "#15a85f", "#db342e"
    project = "THE BEVERLY" if report.project.casefold() == "beverly" else report.project.replace("_", " ").upper()
    unit = [TextRun("🏢 "), TextRun(f"Căn {report.unit}", True, red)]
    if description:
        unit.append(TextRun(f" – {description}"))
    area_label = "Diện tích" if report.area_label == "Diện tích tim tường" else report.area_label
    fields = [(f"📐 {area_label}", f"{report.area} m²")]
    if report.building_area:
        fields.append(("📐 Diện tích xây dựng", f"{report.building_area} m²"))
    if report.kind:
        fields.append(("🏬 Loại hình", report.kind))
    fields.append(("💵 Giá trước VAT", f"{report.price} VNĐ"))
    if view:
        fields.append(("🌳 View", view))
    heading = (TextRun("🔥 SIÊU HOT ", True), TextRun(report.kind.upper(), True, green),
               TextRun(", GIÁ SIÊU HOT CÓ TẠI ", True), TextRun(project, True, green), TextRun(" 🔥"))
    if not report.kind:
        heading = (TextRun("GIỎ HÀNG ", True), TextRun(project, True, green))
    return NoticeTemplate((
        heading,
        (),
        tuple(unit),
        *((TextRun(f"{label}: ", True), TextRun(value)) for label, value in fields),
    ))


def stock_status(text, colors, blocked_colors):
    status = text.casefold()
    named_blocks = {"đã bán": "Đã bán", "đang lock": "Đang lock", "check admin": "Check Admin"}
    if status in named_blocks:
        return named_blocks[status], False
    explicit_available = status in {"còn hàng", "đang bán", "còn trống"}
    for color, label in blocked_colors.items():
        if color in colors and not (explicit_available and color == "#ffffff"):
            return label, False
    if explicit_available:
        return text, True

    # shortcut: use the sheet's color legend when GIỎ is blank or contains a date, replace with a stock-status column when available.
    is_date = re.fullmatch(r"(?:0?[1-9]|[12][0-9]|3[01])/(?:0?[1-9]|1[0-2])/(?:[0-9]{2}|[0-9]{4})", text)
    photo_link_colors = {"#fbe3d5", "#fce5cd"}
    if (not text or is_date) and colors and colors <= photo_link_colors | {"#00ff00"}:
        return ("Có link hình căn + PTG" if colors & photo_link_colors else "Có hình căn"), True
    return (text if text and not is_date else "Chưa xác định"), False


def require_send_allowed(report):
    if not report.send_allowed:
        if not report.kind:
            raise ValueError(f"Căn {report.unit} thiếu loại căn hoặc chưa có trạng thái giỏ hàng đủ điều kiện.")
        raise ValueError(f"Căn {report.unit} có trạng thái “{report.stock_status}” nên chưa đủ điều kiện gửi.")


def parse_shop(html, unit_code, source=DEFAULT_SOURCE):
    sheet = BeautifulSoup(html, "html.parser")
    unit_code = unit_code.strip().upper()
    headers, indexes, rows = inventory_rows(sheet)
    missing = [FIELDS[key][0] for key in READ_FIELDS if key not in indexes]
    if missing:
        raise ValueError(f"Nguồn {source} thiếu cột {', '.join(missing)}.")

    matching = [cells for cells in rows if cell_text(cells[indexes["unit"]]).upper() == unit_code]
    if len(matching) != 1:
        raise ValueError(f"Phải tìm được đúng một dòng cho mã căn {unit_code}.")
    return parse_shop_row(matching[0], unit_code, headers, indexes, shop_stock_colors(sheet), source)


def cell_text(cell):
    return clean_text(cell.get_text(" ", strip=True))


def shop_stock_colors(sheet):
    styles = "\n".join(style.get_text() for style in sheet.find_all("style"))
    colors = dict(re.findall(
        r"\.([\w-]+)\s*\{[^}]*?background-color\s*:\s*(#[0-9a-fA-F]{6})\b", styles
    ))

    def background(cell):
        return next((colors[name].lower() for name in cell.get("class", []) if name in colors), "")

    blocked_colors = {"#ff0000": "Đã bán", "#ffff00": "Đang lock", "#ffffff": "Check Admin"}
    for cell in sheet.find_all("td"):
        text = cell_text(cell)
        if text.casefold() in {"đã bán", "đang lock", "check admin"} and background(cell):
            blocked_colors[background(cell)] = text
    return background, blocked_colors


def parse_shop_row(cells, unit_code, headers, indexes, stock_colors, source):
    background, blocked_colors = stock_colors

    def field(key):
        index = indexes.get(key, len(cells))
        return cell_text(cells[index]) if index < len(cells) else ""

    stock_column = indexes.get("stock")
    if stock_column is None or stock_column >= len(cells):
        status, eligible = "Chưa có trạng thái giỏ hàng", False
    else:
        colors_in_row = {background(cells[index]) for index in (stock_column, indexes["unit"])}
        status, eligible = stock_status(field("stock"), colors_in_row, blocked_colors)
    project = field("project")
    unit_type = field("kind")
    if not project:
        raise ValueError(f"Căn {unit_code} thiếu phân khu.")
    if source == DEFAULT_SOURCE and (project.casefold() not in {"beverly", "the beverly"} or unit_type.casefold() not in {"shop", "shop khối đế"}):
        raise ValueError(f"Căn {unit_code} chưa được xác nhận là shop Beverly.")
    if unit_type.casefold() in {"shop", "shop khối đế"}:
        unit_type = "Shop khối đế"

    area = re.sub(r"\s*m(?:²|2)$", "", field("area"), flags=re.I)
    building_area = re.sub(r"\s*m(?:²|2)$", "", field("building_area"), flags=re.I)
    price = re.sub(r"\s*(?:VNĐ|VND|đ)$", "", field("price"), flags=re.I)
    if not re.fullmatch(r"[0-9]+(?:,[0-9]+)?", area) or float(area.replace(",", ".")) <= 0:
        raise ValueError(f"Diện tích của {unit_code} không hợp lệ.")
    if not re.fullmatch(r"[1-9][0-9]{0,2}(?:\.[0-9]{3})+|[1-9][0-9]*", price):
        raise ValueError(f"Giá trước VAT của {unit_code} không hợp lệ.")
    price = format(int(price.replace(".", "")), ",").replace(",", ".")
    photo_links = set()
    photo_index = indexes.get("photo")
    if photo_index is not None and photo_index < len(cells):
        photo_links = {item for anchor in cells[photo_index].find_all("a", href=True) if (item := drive_item(anchor["href"]))}
    photo_link = photo_links.pop() if len(photo_links) == 1 else None
    area_header = headers[indexes["area"]].casefold()
    area_label = "Diện tích tim tường" if "tim" in area_header else ("Diện tích đất" if "đất" in area_header else "Diện tích")
    return ShopNotice(unit_code, project, area, unit_type, price, photo_link, area_label, field("view"), status,
                      eligible and bool(unit_type), building_area)


def assess_notice_units(sheet, headers, indexes, rows):
    codes = [cell_text(cells[indexes["unit"]]).upper() for cells in rows]
    occurrences = Counter(codes)
    missing = [FIELDS[key][0] for key in READ_FIELDS if key not in indexes]
    stock_colors = shop_stock_colors(sheet) if not missing else None
    project_index = indexes.get("project", -1)
    units = []
    for code, cells in zip(codes, rows):
        project = cell_text(cells[project_index]) if 0 <= project_index < len(cells) else ""
        if occurrences[code] > 1:
            units.append(NoticeUnit(project, code, f"Mã căn trùng ({occurrences[code]} dòng)", readable=False))
            continue
        if missing:
            units.append(NoticeUnit(project, code, f"Thiếu cột {', '.join(missing)}", readable=False))
            continue

        try:
            report = parse_shop_row(cells, code, headers, indexes, stock_colors, "đã chọn")
        except ValueError as error:
            units.append(NoticeUnit(project, code, str(error), readable=False))
            continue
        reason = ""
        if not report.send_allowed:
            reason = report.stock_status if report.kind else "Thiếu loại căn"
        units.append(NoticeUnit(project, code, reason))
    return tuple(sorted(units, key=lambda unit: (unit.project.casefold(), unit.unit)))


def build_notice(html, unit_code):
    report = parse_shop(html, unit_code)
    require_send_allowed(report)
    return report.message


def fetch_shop(unit_code, source=DEFAULT_SOURCE):
    return parse_shop(read_inventory(SOURCES[source]), unit_code, source)


def fetch_source_notice(url, unit_code, gid=None):
    return parse_shop(read_inventory(url, gid), unit_code, "đã chọn")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Soạn thông báo giỏ hàng dự án từ Google Sheets.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--login", action="store_true", help="Mở Chrome để đăng nhập hoặc đổi tài khoản Zalo.")
    mode.add_argument("--check-group", action="store_true", help="Kiểm tra có mở đúng nhóm đã cấu hình.")
    mode.add_argument("--send", action="store_true", help="Gửi thông báo vào nhóm Zalo đã cấu hình.")
    mode.add_argument("--scan-source", action="store_true", help="Kiểm tra quyền đọc, tab và trường dữ liệu của nguồn.")
    parser.add_argument("--group", default=TEST_GROUP, help=f"Tên chính xác của nhóm Zalo. Mặc định {TEST_GROUP}.")
    parser.add_argument("--source", choices=SOURCES, default=DEFAULT_SOURCE, help=f"Nguồn dữ liệu. Mặc định {DEFAULT_SOURCE}.")
    parser.add_argument("--source-url", help="URL nguồn dữ liệu công khai thay cho nguồn chọn sẵn.")
    parser.add_argument("--unit", default=TEST_UNIT, help=f"Mã căn cần đọc. Mặc định {TEST_UNIT}.")
    parser.add_argument("--photo", action="append", help="Ảnh trên máy thay cho ảnh Drive. Có thể truyền nhiều lần.")
    parser.add_argument("--all-photos", action="store_true", help="Gửi tất cả ảnh trong thư mục Drive của căn.")
    parser.add_argument("--description", default="", help="Mô tả ngắn sau mã căn.")
    parser.add_argument("--view", default="", help="Thông tin View của căn, nếu đã xác nhận.")
    args = parser.parse_args()
    group = " ".join(args.group.split())
    if (args.send or args.check_group) and not group:
        parser.error("Tên nhóm Zalo không được để trống.")

    try:
        if args.login or args.check_group:
            if args.login:
                print("Quét mã QR trong Chrome bằng tài khoản Zalo bạn muốn dùng.", flush=True)
            print(run_zalo(group=group, login=args.login))
            return 0
        if args.scan_source:
            scan = scan_source(args.source_url or SOURCES[args.source])
            print(f"{scan.title}\n{scan.summary}")
            if scan.tabs:
                print("Tab: " + ", ".join(f"{tab.name} ({tab.gid})" for tab in scan.tabs))
            for label, status in scan.checks:
                print(f"{label} · {status}")
            return 0
        if args.source_url:
            scan = scan_source(args.source_url)
            report = fetch_source_notice(args.source_url, args.unit, scan.selected_gid)
        else:
            report = fetch_shop(args.unit, args.source)
        if args.send:
            require_send_allowed(report)
        elif not report.send_allowed:
            print(f"Chỉ xem dữ liệu · {report.stock_status}")
        template = format_notice(report, args.description, args.view)
        print(template.text)
        if args.send:
            with TemporaryDirectory(prefix="zalo-notice-") as directory:
                photos = args.photo or fetch_project_photos(report, directory, args.all_photos)
                print(run_zalo(group=group, unit_code=report.unit, template=template, photos=photos))
    except (URLError, OSError, ValueError, RuntimeError) as error:
        print(f"Lỗi: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
