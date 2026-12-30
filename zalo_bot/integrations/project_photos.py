import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from unicodedata import normalize
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

from bs4 import BeautifulSoup


PHOTO_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
MAX_PHOTO_BYTES = 20 * 1024 * 1024
OPUS_SLIPS = {"ttgiãn": "TT Giãn", "vay80%15t": "Vay 80%_15T", "vay80%51t": "Vay 80%_51T"}
SLIP_LABELS = ("TT Chuẩn", "TT Sớm", "18T", "Vay LSCĐ", *OPUS_SLIPS.values(), "Vay 70%")


class ProjectPhotoError(ValueError):
    """A short, user-facing explanation safe to show in the Sheet."""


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
            if item.kind == "file" and Path(name).suffix.lower() in PHOTO_EXTENSIONS and not archived(name.casefold())]


def select_payment_slips(listing, project, *, all_slips=False):
    matches = {label: {} for label in SLIP_LABELS}

    def slip_key(name):
        return re.sub(r"[\s_-]+", "", normalize("NFC", name).casefold().replace("đ", "d"))

    def collect(entries, names):
        for name, item in sorted(photo_entries(entries), key=lambda pair: pair[0].casefold()):
            stem = Path(name).stem
            key = slip_key(stem)
            if all_slips and (key.startswith(("tt", "vay", "ptg", "phiếutínhgiá", "thanhtoán", "tiếndộ"))
                              or re.fullmatch(r"\d+(?:t|tháng)", key)):
                names.setdefault(key, stem)
            if key in names:
                matches.setdefault(names[key], {})[item.identifier] = item

    opus = {**OPUS_SLIPS, "ttgĩan": "TT Giãn"}
    if not all_slips and project.casefold() in {"the opus one", "opus one"}:
        collect(listing, opus)
    elif not all_slips and project.casefold() == "glory heights":
        collect(listing, {"ttgiãn": "TT Giãn", "vay70%": "Vay 70%"})
    if not any(matches.values()):
        fixed = {"ttvaylscd": "Vay LSCĐ", "vay70%lscd": "Vay LSCĐ"}
        names = {"ttchuẩn": "TT Chuẩn", "ttsớm": "TT Sớm", **fixed}
        if all_slips:
            names.update(opus)
        collect(listing, names)
        for name, child in listing:
            if child.kind == "folder" and slip_key(name) in {"vay70%", "vayhtls70%", "vay70%htls0%"}:
                collect(folder_entries(child), {"18t": "18T", "18tháng": "18T", **fixed})
    else:
        collect(listing, {"ttchuẩn": "TT Chuẩn"})

    duplicates = [label for label, files in matches.items() if len(files) > 1]
    if duplicates:
        raise ProjectPhotoError("Trùng phiếu " + ", ".join(duplicates) + ". Kiểm tra thư mục Drive.")
    slips = [(label, next(iter(files.values()))) for label, files in matches.items() if files]
    if len({item.identifier for _, item in slips}) != len(slips):
        raise ProjectPhotoError("Nhiều phiếu trỏ đến cùng một ảnh. Kiểm tra thư mục Drive.")
    return slips


def select_photos(listing, unit, *, main_only=False):
    entries = {item: name for name, item in photo_entries(listing)}
    main_names = {"hình căn", unit.casefold(), f"hình căn {unit.casefold()}"}
    photos = sorted(((Path(name).stem.casefold() not in main_names, name, item) for item, name in entries.items()),
                    key=lambda entry: (entry[0], entry[1], entry[2].identifier))
    if main_only and sum(not extra for extra, _, _ in photos) != 1:
        raise ProjectPhotoError("Cần đúng một ảnh Hình Căn hoặc ảnh tên mã căn trong thư mục Drive.")
    if main_only:
        photos = [entry for entry in photos if not entry[0]]
    return [(name, item) for _, name, item in photos]


def select_unit_image(folder, unit):
    return select_photos(folder_entries(folder), unit, main_only=True)[0][1]


def download_photo(item, unit, directory, number=None, label=""):
    image = select_unit_image(item, unit) if item.kind == "folder" else item
    data = read_drive(f"https://drive.google.com/uc?{image.query(export='download')}", MAX_PHOTO_BYTES)
    suffix = photo_suffix(data[:12])
    safe_unit = re.sub(r"[^a-zA-Z0-9._-]", "_", unit)[:80]
    numbered = f"-{number:02d}" if number is not None else ""
    if label == "Hình Căn" or label in SLIP_LABELS:
        numbered += f"-{label}"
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


def fetch_project_photos(report, directory, all_photos=False, *, gid=None):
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
    entries = select_photos(listing, report.unit, main_only=report.loan_photos)
    if report.loan_photos:
        main = entries[0][1]
        # VHGP OS3 and OS units on GHC use every current payment option in the linked folder.
        all_slips = gid == "957053491" or (gid == "1813487535" and report.unit.startswith("OS"))
        slips = select_payment_slips(listing, report.project, all_slips=all_slips)
        if any(item.identifier == main.identifier for _, item in slips):
            raise ProjectPhotoError("Hình căn và phiếu trỏ đến cùng một ảnh. Kiểm tra thư mục Drive.")
        entries = [("Hình Căn", main), *slips]
    if not entries:
        raise ValueError(f"Không tìm được ảnh trong thư mục Drive của căn {report.unit}.")

    def download(indexed_entry):
        number, (name, item) = indexed_entry
        try:
            return download_photo(item, report.unit, directory, number, name if report.loan_photos else "")
        except (OSError, ValueError) as error:
            if report.loan_photos:
                label = "hình căn" if number == 1 else f"phiếu {name}"
                raise ProjectPhotoError(f"Không tải được {label}. Kiểm tra quyền Drive.") from error
            raise ValueError(f"Chưa tải đủ {len(entries)} ảnh. Tệp “{name}” gặp lỗi: {error}") from error

    # map preserves the main photo and slip order even when downloads finish out of order.
    with ThreadPoolExecutor(max_workers=5) as pool:
        return tuple(pool.map(download, enumerate(entries, start=1)))
