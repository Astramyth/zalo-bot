import re
from dataclasses import dataclass
from pathlib import Path
from unicodedata import normalize
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

from bs4 import BeautifulSoup


PHOTO_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
MAX_PHOTO_BYTES = 20 * 1024 * 1024


@dataclass(frozen=True)
class DriveItem:
    kind: str
    identifier: str
    resource_key: str = ""

    def query(self, **params):
        if self.resource_key:
            params["resourcekey"] = self.resource_key
        return urlencode({"id": self.identifier, **params})


BEVERLY_LIBRARY = DriveItem("folder", "1k-U_6LmvXWv0F6CYtp4qHXLRXWKqGsbF")


def drive_item(href):
    try:
        url = urlsplit(href)
        if url.scheme == "https" and url.netloc in {"www.google.com", "google.com"} and url.path == "/url":
            url = urlsplit(parse_qs(url.query).get("q", [""])[0])
    except ValueError:
        return None
    if url.scheme != "https" or url.netloc not in {"drive.google.com", "drive.usercontent.google.com"}:
        return None
    query = parse_qs(url.query)
    resource_key = query.get("resourcekey", [""])[0]
    folder = re.fullmatch(r"/drive/(?:u/\d+/)?folders/([\w-]+)/?", url.path, re.ASCII)
    if folder:
        return DriveItem("folder", folder[1], resource_key)
    file = re.fullmatch(r"/file/d/([\w-]+)(?:/view|/preview)?/?", url.path, re.ASCII)
    if file:
        return DriveItem("file", file[1], resource_key)
    identifier = query.get("id", [""])[0]
    if url.path in {"/uc", "/download", "/open"} and re.fullmatch(r"[\w-]+", identifier, re.ASCII):
        return DriveItem("file", identifier, resource_key)
    return None


class DriveRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        if target.scheme != "https" or target.netloc not in {"drive.google.com", "drive.usercontent.google.com"}:
            raise ValueError("Drive yêu cầu quyền truy cập hoặc chuyển đến link ngoài Drive.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def read_drive(url, limit):
    try:
        with build_opener(DriveRedirect()).open(url, timeout=15) as response:
            data = response.read(limit + 1)
    except HTTPError as error:
        raise ValueError(f"Drive trả mã {error.code}. Kiểm tra quyền xem và tải ảnh.") from error
    except (URLError, TimeoutError) as error:
        raise ValueError("Không kết nối được Drive để lấy ảnh.") from error
    if len(data) > limit:
        raise ValueError(f"Tệp Drive vượt giới hạn {limit // (1024 * 1024)} MB.")
    return data


def photo_suffix(header):
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if header.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        return ".webp"
    raise ValueError("Không nhận được ảnh PNG, JPEG hoặc WebP hợp lệ.")


def validate_photo(filename):
    if not filename:
        raise ValueError("Chọn ảnh của căn trước khi gửi.")
    photo = Path(filename).resolve(strict=True)
    with photo.open("rb") as image:
        suffix = photo_suffix(image.read(12))
    actual_suffix = photo.suffix.lower()
    if suffix != (".jpg" if actual_suffix == ".jpeg" else actual_suffix):
        raise ValueError("Đuôi tệp không khớp với định dạng ảnh.")
    return photo


def folder_entries(folder):
    # shortcut: read the public Drive folder view, use the Drive API if access needs OAuth or pagination.
    source = read_drive(f"https://drive.google.com/embeddedfolderview?{folder.query()}", 4 * 1024 * 1024)
    doc = BeautifulSoup(source.decode("utf-8", "replace"), "html.parser")
    for anchor in doc.find_all("a", href=True):
        item = drive_item(anchor["href"])
        if item:
            yield normalize("NFC", anchor.get_text(" ", strip=True)).casefold(), item


def select_unit_image(folder, unit):
    candidates = {item for name, item in folder_entries(folder)
                  if item.kind == "file" and Path(name).suffix in PHOTO_EXTENSIONS
                  and Path(name).stem in {"hình căn", unit.casefold(), f"hình căn {unit.casefold()}"}}
    if len(candidates) != 1:
        raise ValueError("Drive không hiện đúng một tệp Hình Căn cho mã này.")
    return candidates.pop()


def download_photo(item, unit, directory):
    image = select_unit_image(item, unit) if item.kind == "folder" else item
    data = read_drive(f"https://drive.google.com/uc?{image.query(export='download')}", MAX_PHOTO_BYTES)
    suffix = photo_suffix(data[:12])
    safe_unit = re.sub(r"[^a-zA-Z0-9._-]", "_", unit)[:80]
    path = Path(directory) / f"can-{safe_unit}{suffix}"
    path.write_bytes(data)
    return path


def fetch_project_photo(report, directory):
    if report.photo_link:
        try:
            return download_photo(report.photo_link, report.unit, directory)
        except ValueError:
            if report.project.casefold() not in {"beverly", "the beverly"}:
                raise
    if report.project.casefold() in {"beverly", "the beverly"}:
        folders = {item for name, item in folder_entries(BEVERLY_LIBRARY)
                   if name == report.unit.casefold() and item.kind == "folder"}
        if len(folders) == 1:
            return download_photo(folders.pop(), report.unit, directory)
    raise ValueError(f"Chưa tìm được ảnh Drive đúng mã {report.unit}.")
