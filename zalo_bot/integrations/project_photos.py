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


def archived(name):
    return bool(re.search(r"(?:^|[\W_])(?:cũ|old)(?:$|[\W_])", name))


def photo_entries(listing):
    return [(name, item) for name, item in listing
            if item.kind == "file" and Path(name).suffix in PHOTO_EXTENSIONS and not archived(name)]


def select_photos(listing, unit, *, include_loans=False, main_only=False):
    entries = {item: name for name, item in photo_entries(listing)}
    main_names = {"hình căn", unit.casefold(), f"hình căn {unit.casefold()}"}
    photos = sorted(((Path(name).stem not in main_names, name, item) for item, name in entries.items()),
                    key=lambda entry: (entry[0], entry[1], entry[2].identifier))
    if (main_only or include_loans) and sum(not extra for extra, _, _ in photos) != 1:
        raise ValueError("Drive không hiện đúng một tệp Hình Căn cho mã này.")
    if main_only:
        # VHGP also stores TT Vay LSCĐ beside the unit image.
        photos = [entry for entry in photos if not entry[0] or
                  (include_loans and re.search(r"(?:^|[\W_])vay(?:$|[\W_])", entry[1]))]
    if include_loans:
        seen = {item.identifier for _, _, item in photos}
        for name, child in sorted(listing, key=lambda pair: pair[0]):
            if child.kind != "folder" or not re.match(r"^vay(?:$|[\W_])", name) or archived(name):
                continue
            loans = sorted(photo_entries(folder_entries(child)), key=lambda pair: pair[0])
            if not loans:
                raise ValueError(f"Không đọc được ảnh vay trong {name} của căn {unit}.")
            for label, item in loans:
                if item.identifier not in seen:
                    photos.append((True, f"{name}/{label}", item))
                    seen.add(item.identifier)
    return photos


def folder_photos(folder, unit, *, include_loans=False, main_only=False):
    return select_photos(list(folder_entries(folder)), unit, include_loans=include_loans, main_only=main_only)


def select_unit_image(folder, unit):
    return folder_photos(folder, unit, main_only=True)[0][2]


def download_photo(item, unit, directory, number=None):
    image = select_unit_image(item, unit) if item.kind == "folder" else item
    data = read_drive(f"https://drive.google.com/uc?{image.query(export='download')}", MAX_PHOTO_BYTES)
    suffix = photo_suffix(data[:12])
    safe_unit = re.sub(r"[^a-zA-Z0-9._-]", "_", unit)[:80]
    numbered = f"-{number:02d}" if number is not None else ""
    path = Path(directory) / f"can-{safe_unit}{numbered}{suffix}"
    path.write_bytes(data)
    return path


def find_beverly_folder(report):
    if report.project.casefold() not in {"beverly", "the beverly"}:
        return None
    folders = {item for name, item in folder_entries(BEVERLY_LIBRARY)
               if name == report.unit.casefold() and item.kind == "folder"}
    return folders.pop() if len(folders) == 1 else None


def fetch_project_photo(report, directory):
    if report.photo_link:
        try:
            return download_photo(report.photo_link, report.unit, directory)
        except ValueError:
            if report.project.casefold() not in {"beverly", "the beverly"}:
                raise
    folder = find_beverly_folder(report)
    if folder:
        return download_photo(folder, report.unit, directory)
    raise ValueError(f"Chưa tìm được ảnh Drive đúng mã {report.unit}.")


def fetch_project_photos(report, directory, all_photos=False):
    source = report.photo_link
    if not all_photos and not report.loan_photos:
        return (fetch_project_photo(report, directory),)
    if source and source.kind == "file":
        return (download_photo(source, report.unit, directory),)

    # Only fall back for an unavailable or empty root, never for a failed loan subfolder.
    listing = []
    source_error = None
    if source:
        try:
            listing = list(folder_entries(source))
        except ValueError as error:
            if report.project.casefold() not in {"beverly", "the beverly"}:
                raise
            source_error = error
    if not listing:
        fallback = find_beverly_folder(report)
        if fallback and fallback != source:
            listing = list(folder_entries(fallback))
        elif source_error:
            raise source_error
    entries = select_photos(listing, report.unit, include_loans=report.loan_photos, main_only=not all_photos)
    if not entries:
        raise ValueError(f"Không tìm được ảnh trong thư mục Drive của căn {report.unit}.")

    photos = []
    for number, (_, name, item) in enumerate(entries, start=1):
        try:
            photos.append(download_photo(item, report.unit, directory, number))
        except (OSError, ValueError) as error:
            raise ValueError(f"Chưa tải đủ {len(entries)} ảnh. Tệp “{name}” gặp lỗi: {error}") from error
    return tuple(photos)
