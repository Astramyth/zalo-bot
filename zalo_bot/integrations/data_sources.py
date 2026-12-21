import ipaddress
import json
import re
import socket
from dataclasses import dataclass
from unicodedata import normalize
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

from bs4 import BeautifulSoup

from zalo_bot.integrations.project_photos import drive_item, folder_entries


FIELDS = {
    "unit": ("Mã căn", "Mã sản phẩm", "Mã bất động sản"),
    "project": ("Phân khu", "Dự án", "Tên dự án", "Khu"),
    "kind": ("Loại căn", "Loại hình", "Loại sản phẩm"),
    "area": ("Diện tích", "DT Tim", "Diện tích tim tường", "Diện tích đất", "DT đất", "Tổng DT đất"),
    "price": ("Giá trước VAT", "Giá chưa VAT", "Giá bán chưa VAT", "Tổng giá (Chưa VAT", "Tổng giá nhà (chưa VAT"),
    "stock": ("Trạng thái giỏ hàng", "Giỏ", "Giỏ hàng", "Trạng thái", "Tình trạng"),
    "building_area": ("Diện tích xây dựng", "DT xây dựng", "DT XD"),
    "net_area": ("Diện tích thông thủy", "DT TT", "DT thông thủy", "DT thông thuỷ"),
    "title": ("Tiêu đề",),
    "policy": ("CSBH", "Chính sách bán hàng"),
    "offer": ("Ưu đãi",),
    "description": ("Mô tả",),
    "contact": ("Liên hệ",),
    "promotion": ("Chương trình ưu đãi",),
    "photo": ("Ảnh căn", "Hình căn", "Ảnh", "Link ảnh", "PTG"),
    "view": ("View", "Tầm nhìn", "Hướng view"),
}
READ_FIELDS = ("unit", "project", "kind", "area", "price")


@dataclass(frozen=True)
class SheetTab:
    gid: str
    name: str


@dataclass(frozen=True)
class NoticeUnit:
    project: str
    unit: str
    reason: str
    readable: bool = True


@dataclass(frozen=True)
class SourceScan:
    title: str
    summary: str
    checks: tuple
    tabs: tuple = ()
    selected_gid: str | None = None
    ready: bool = False
    notice_units: tuple[NoticeUnit, ...] = ()


def clean_text(value):
    return " ".join(normalize("NFC", value).split())


def promotion_text(value):
    text = clean_text(value)
    return "" if re.fullmatch(r"[-–—−\s]+|0(?:[.,]0+)?%?", text) else text


def public_url(value):
    try:
        url = urlsplit(value.strip())
        if url.scheme != "https" or not url.hostname or url.username or url.password or url.port not in {None, 443}:
            raise ValueError("Dùng link HTTPS công khai để kiểm tra nguồn dữ liệu.")
    except ValueError as error:
        raise ValueError("URL phải là link HTTPS công khai hợp lệ.") from error
    try:
        addresses = {ipaddress.ip_address(item[4][0]) for item in socket.getaddrinfo(url.hostname, 443, type=socket.SOCK_STREAM)}
    except OSError as error:
        raise ValueError("Không phân giải được tên miền của nguồn dữ liệu.") from error
    if not addresses or any(not ip.is_global or ip.is_multicast for ip in addresses):
        raise ValueError("Link cần trỏ tới địa chỉ công khai.")
    return url.geturl()


class PublicRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return super().redirect_request(req, fp, code, msg, headers, public_url(newurl))


def read_html(url):
    limit = 12 * 1024 * 1024
    try:
        with build_opener(PublicRedirect()).open(public_url(url), timeout=15) as response:
            if urlsplit(response.geturl()).hostname == "accounts.google.com":
                raise ValueError("Nguồn yêu cầu đăng nhập Google. Cần link mà phiên đọc của tool có quyền xem.")
            if response.headers.get_content_type() not in {"text/html", "application/xhtml+xml"}:
                raise ValueError("Nguồn truy cập được nhưng nội dung trả về không phải trang hoặc bảng HTML.")
            data = response.read(limit + 1)
    except HTTPError as error:
        raise ValueError(f"Nguồn trả mã HTTP {error.code}. Kiểm tra link và quyền xem.") from error
    except (URLError, TimeoutError) as error:
        raise ValueError("Không kết nối hoặc tải được nguồn dữ liệu.") from error
    if len(data) > limit:
        raise ValueError("Trang lớn hơn 12 MB. Hãy dùng link tab cần đọc hoặc bảng gọn hơn.")
    return data.decode("utf-8", "replace")


def spreadsheet_link(url):
    target = urlsplit(url)
    if target.scheme != "https" or target.netloc != "docs.google.com":
        return None
    match = re.match(r"/spreadsheets/(?:u/\d+/)?d/([A-Za-z0-9_-]+)(?:/|$)", target.path)
    if not match or match[1] == "e":
        return None
    gid = (parse_qs(target.fragment).get("gid") or parse_qs(target.query).get("gid") or [None])[0]
    if gid is not None and not re.fullmatch(r"-?[0-9]+", gid):
        raise ValueError("GID trên link Google Sheets không hợp lệ.")
    return f"https://docs.google.com/spreadsheets/d/{match[1]}", gid


def sheet_tabs(html):
    # shortcut: read tab names from Google's public HTML view, use the Sheets API when an authenticated connector is configured.
    matches = re.findall(r'items\.push\(\{\s*name:\s*("(?:\\.|[^"\\])*")[^}]*?\bgid:\s*"(-?\d+)"', html)
    return tuple(SheetTab(gid, json.loads(re.sub(r"\\x([0-9a-fA-F]{2})", r"\\u00\1", name))) for name, gid in matches)


def workbook_index(base):
    """Read only the public workbook index, without loading individual sheet data."""
    html = read_html(base + "/htmlview")
    tabs = sheet_tabs(html)
    if not tabs:
        raise ValueError("Không đọc được danh sách sheet. Kiểm tra quyền xem khi chưa đăng nhập Google.")
    doc = BeautifulSoup(html, "html.parser")
    meta = doc.select_one('meta[property="og:title"]')
    title = (meta.get("content") if meta else "") or (doc.title.get_text() if doc.title else "")
    return re.sub(r" - Google (?:Drive|Sheets)$", "", clean_text(title)), tabs


def sheet_page(base, gid):
    html = read_html(f"{base}/htmlview/sheet?headers=true&gid={gid}")
    # Google omits hidden columns from htmlview. HVB GHC hides L between DT XD and price.
    if f'id="{gid}C11"' in html or f'id="{gid}C10"' not in html or f'id="{gid}C12"' not in html:
        return html
    doc = BeautifulSoup(html, "html.parser")
    _, columns, rows = inventory_rows(doc)
    if not rows or "offer" in columns or "promotion" in columns or "building_area" not in columns:
        return html
    extra = read_html(f"{base}/gviz/tq?tqx=out:html&headers=1&range=C4:L&gid={gid}&tq=select%20C%2CL")
    _, fields, offers = inventory_rows(BeautifulSoup(extra, "html.parser"))
    if fields.get("unit") != 0 or fields.get("promotion") != 1:
        return html
    by_code = {}
    for cells in offers:
        code = clean_text(cells[0].get_text()).upper()
        if code in by_code:
            raise ValueError(f"Mã căn {code} trùng trong cột ưu đãi.")
        by_code[code] = clean_text(cells[1].get_text(" ", strip=True))
    # Join by unit, since the sheet may have been sorted between the two reads.
    header = rows[0][0].parent.find_previous_sibling("tr")
    while header and "unit" not in match_columns([clean_text(c.get_text(" ", strip=True)) for c in row_cells(header)]):
        header = header.find_previous_sibling("tr")
    if not header:
        return html
    label = doc.new_tag("td")
    label.string = FIELDS["promotion"][0]
    header.insert(0, label)
    for cells in rows:
        code = clean_text(cells[columns["unit"]].get_text()).upper()
        cell = doc.new_tag("td")
        cell.string = by_code.get(code, "")
        cells[0].parent.insert(0, cell)
    return str(doc)


def row_cells(row):
    cells = []
    for cell in row.find_all(["td", "th"], recursive=False):
        if {"freezebar-cell", "row-headers-background"}.intersection(cell.get("class", [])):
            continue
        colspan = cell.get("colspan", "1")
        width = min(1000, max(1, int(colspan))) if re.fullmatch(r"[0-9]{1,4}", colspan) else 1
        cells.extend([cell] * width)
    return cells


def match_columns(headers):
    normalized = [value.casefold() for value in headers]
    # Prefer the most explicit header before accepting a prefix such as "Diện tích".
    return {key: index for key, aliases in FIELDS.items() if (
        index := next((i for alias in sorted(aliases, key=len, reverse=True) for i, value in enumerate(normalized)
                       if value == alias.casefold() or (
                           value.startswith(alias.casefold() + " ") and value != "trạng thái zalo"
                       ) or (
                           key == "price" and alias.endswith("VAT") and value.startswith(alias.casefold() + ".")
                       )), None)) is not None}


def inventory_rows(doc):
    tables = doc.select("table.waffle") or doc.find_all("table")
    best_headers, best_columns, best_rows = (), {}, ()
    for table in tables:
        rows = table.find_all("tr")
        for index, row in enumerate(rows):
            headers = [clean_text(cell.get_text(" ", strip=True)) for cell in row_cells(row)]
            columns = match_columns(headers)
            if "unit" in columns and len(columns) > len(best_columns):
                best_headers, best_columns, best_rows = headers, columns, rows[index + 1:]
    unit_column = best_columns.get("unit")
    inventory = []
    if unit_column is not None:
        for row in best_rows:
            cells = row_cells(row)
            code = clean_text(cells[unit_column].get_text(" ", strip=True)) if unit_column < len(cells) else ""
            if re.fullmatch(r"[\w][\w./-]{1,69}", code) and any(c.isdigit() for c in code):
                inventory.append(cells)
    return best_headers, best_columns, inventory


def check_inventory(doc, title, tabs=(), gid=None, *, notice_units=None):
    headers, columns, rows = inventory_rows(doc)
    if not columns:
        return SourceScan(title, "Đọc được trang. Chưa tìm thấy bảng theo mã căn.",
                          tuple((names[0], "Chưa thấy cột") for names in FIELDS.values()), tabs, gid)
    checks = []
    for key, names in FIELDS.items():
        index = columns.get(key)
        if index is None:
            checks.append((names[0], "Chưa thấy cột"))
            continue
        cells = [row[index] for row in rows if index < len(row)]
        if key == "photo":
            found = sum(any(drive_item(anchor["href"]) for anchor in cell.find_all("a", href=True)) for cell in cells)
            checks.append((names[0], f"{headers[index]} · {found}/{len(rows)} dòng có link Drive"))
        elif key == "stock":
            checks.append((names[0], f"{headers[index]} · Đối chiếu trạng thái hoặc màu theo từng mã"))
        elif key == "promotion":
            found = sum(bool(promotion_text(cell.get_text(" ", strip=True))) for cell in cells)
            checks.append((names[0], f"{found}/{len(rows)} dòng có ưu đãi"))
        else:
            found = sum(bool(cell.get_text(" ", strip=True)) for cell in cells)
            checks.append((names[0], f"{headers[index]} · {found}/{len(rows)} dòng có dữ liệu"))
    missing = [FIELDS[key][0] for key in READ_FIELDS if key not in columns]
    summary = f"Đọc được nguồn · {len(rows)} dòng có mã căn"
    if missing:
        summary += " · Thiếu " + ", ".join(missing)
    complete = 0
    if all(key in columns for key in READ_FIELDS):
        fields = [columns[key] for key in READ_FIELDS]
        complete = sum(len(row) > max(fields) and all(row[index].get_text(strip=True) for index in fields)
                       for row in rows)
        summary += f" · {complete}/{len(rows)} dòng đủ trường cơ bản"
    units = notice_units(doc, headers, columns, rows) if rows and notice_units else ()
    return SourceScan(title, summary, tuple(checks), tabs, gid, complete > 0, units)


def scan_source(url, selected_gid=None, *, notice_units=None):
    sheet = spreadsheet_link(url)
    if sheet:
        base, link_gid = sheet
        _, tabs = workbook_index(base)
        gid = selected_gid or link_gid or tabs[0].gid
        tab = next((tab for tab in tabs if tab.gid == gid), None)
        if not tab:
            raise ValueError("Tab trên link không có trong danh sách tab công khai của workbook.")
        return check_inventory(BeautifulSoup(sheet_page(base, gid), "html.parser"), tab.name, tabs, gid,
                               notice_units=notice_units)

    drive = drive_item(url)
    if drive and drive.kind == "folder":
        items = list(folder_entries(drive))
        folders = sum(item.kind == "folder" for _, item in items)
        return SourceScan("Thư mục Google Drive", f"Đọc được thư mục · {folders} thư mục con, {len(items)-folders} tệp nhìn thấy",
                          tuple(("Thư mục" if item.kind == "folder" else "Tệp", name) for name, item in items))

    doc = BeautifulSoup(read_html(url), "html.parser")
    title = clean_text(doc.title.get_text()) if doc.title else urlsplit(url).hostname or "Trang web"
    inventory = check_inventory(doc, title, notice_units=notice_units)
    if not inventory.ready and not inventory.notice_units and doc.find("iframe", src=True) and "360" in title:
        return SourceScan(title, "Đọc được trang tour 360. Không thấy bảng dữ liệu theo mã căn.", inventory.checks)
    return inventory


def read_inventory(url, selected_gid=None):
    sheet = spreadsheet_link(url)
    if sheet:
        base, link_gid = sheet
        gid = selected_gid or link_gid
        if gid is None:
            raise ValueError("Quét nguồn và chọn tab Google Sheets trước khi đọc căn.")
        if not re.fullmatch(r"-?[0-9]+", gid):
            raise ValueError("GID của tab không hợp lệ.")
        return sheet_page(base, gid)
    return read_html(url)
