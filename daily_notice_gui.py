import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from tempfile import TemporaryDirectory
from tkinter import filedialog, messagebox, ttk

from daily_notice import DEFAULT_SOURCE, SOURCES, TEST_GROUP, TEST_UNIT, fetch_shop, format_notice
from project_photos import fetch_project_photo, validate_photo
from zalo_web import run_zalo


BACKGROUND = "#EDF2F8"
SURFACE = "#FFFFFF"
INK = "#14253D"
MUTED = "#4F6075"
ACCENT = "#1E40AF"
BORDER = "#D6E0EC"
FIELDS = ("Mã căn", "Phân khu", "Diện tích tim tường", "Loại hình", "Giá trước VAT", "Kiểm tra giỏ")
VIETNAM_TIME = timezone(timedelta(hours=7))


def configure_styles(root):
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", font=("Segoe UI", 11), foreground=INK)
    style.configure("App.TFrame", background=BACKGROUND)
    style.configure("Card.TFrame", background=SURFACE)
    style.configure("TLabel", background=SURFACE)
    style.configure("App.TLabel", background=BACKGROUND, foreground=MUTED)
    style.configure("Title.TLabel", background=BACKGROUND, font=("Segoe UI", 25, "bold"))
    style.configure("Section.TLabel", font=("Segoe UI", 15, "bold"))
    style.configure("Caption.TLabel", foreground=MUTED, font=("Segoe UI", 10))
    style.configure("TButton", background="#EEF3FA", bordercolor=BORDER, padding=(12, 9))
    style.map("TButton", background=[("disabled", "#F2F5F9"), ("active", "#DCE8F9")],
              bordercolor=[("focus", ACCENT)])
    style.configure("Primary.TButton", background=ACCENT, foreground="white", font=("Segoe UI", 11, "bold"))
    style.map("Primary.TButton", background=[("disabled", "#E1E7F1"), ("active", "#1B368E")],
              foreground=[("disabled", "#596980"), ("!disabled", "white")])
    for widget_style in ("TEntry", "TCombobox"):
        style.configure(widget_style, fieldbackground=SURFACE, bordercolor=BORDER, padding=8)
        style.map(widget_style, bordercolor=[("focus", ACCENT)])
    style.configure("Treeview", background=SURFACE, fieldbackground=SURFACE, bordercolor=BORDER, rowheight=25)
    style.configure("Treeview.Heading", background="#EFF4FB", foreground=INK, font=("Segoe UI", 10, "bold"))
    style.map("Treeview", background=[("selected", ACCENT)], foreground=[("selected", "white")])


class NoticeWindow:
    def __init__(self, root):
        self.root = root
        root.title("Thông báo Zalo · Giỏ hàng dự án")
        root.geometry("1080x775")
        root.minsize(890, 725)
        root.configure(background=BACKGROUND)
        root.protocol("WM_DELETE_WINDOW", self.close)
        configure_styles(root)

        self.executor = ThreadPoolExecutor(max_workers=1)
        self.future = None
        self.report = None
        self.verified_target = None
        self.downloads = TemporaryDirectory(prefix="zalo-notice-")
        self.photo = None
        self.photo_from_drive = False
        self.photo_label = tk.StringVar(value="Chưa chọn ảnh")
        self.group = tk.StringVar(value=TEST_GROUP)
        self.source = tk.StringVar(value=DEFAULT_SOURCE)
        self.unit = tk.StringVar(value=TEST_UNIT)
        self.description = tk.StringVar()
        self.view = tk.StringVar()
        self.group_status = tk.StringVar(value="Chưa xác nhận nhóm.")
        self.updated = tk.StringVar(value="Chưa đọc dữ liệu")
        self.status = tk.StringVar(value="Sẵn sàng. Đọc dữ liệu và kiểm tra nhóm trước khi gửi.")

        shell = ttk.Frame(root, padding=(26, 20), style="App.TFrame")
        shell.pack(fill="both", expand=True)
        shell.columnconfigure(1, weight=1)
        shell.rowconfigure(1, weight=1)
        ttk.Label(shell, text="Thông báo Zalo", style="Title.TLabel").grid(row=0, column=0, sticky="w", pady=(0, 16))
        ttk.Label(shell, text="Google Sheets  /  Giỏ hàng dự án", style="App.TLabel").grid(
            row=0, column=1, sticky="se", pady=(0, 21)
        )
        sidebar = ttk.Frame(shell, padding=18, style="Card.TFrame")
        sidebar.grid(row=1, column=0, sticky="ns", padx=(0, 16))
        self.build_options(sidebar)

        details = ttk.Frame(shell, padding=16, style="Card.TFrame")
        details.grid(row=1, column=1, sticky="nsew")
        self.build_details(details)

        footer = ttk.Frame(shell, style="App.TFrame")
        footer.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(15, 0))
        footer.columnconfigure(0, weight=1)
        ttk.Label(footer, textvariable=self.status, style="App.TLabel", wraplength=500).grid(row=0, column=0, sticky="w")
        self.progress = ttk.Progressbar(footer, mode="indeterminate", length=65)
        self.progress.grid(row=0, column=1, padx=(10, 14))
        self.progress.grid_remove()
        self.send_button = ttk.Button(footer, text="Gửi thông báo", style="Primary.TButton", command=self.send)
        self.send_button.grid(row=0, column=2, sticky="e")

        self.group.trace_add("write", self.target_changed)
        self.source.trace_add("write", self.unit_changed)
        self.unit.trace_add("write", self.unit_changed)
        self.description.trace_add("write", self.render_preview)
        self.view.trace_add("write", self.render_preview)
        self.show_report(None)

    def build_options(self, frame):
        frame.columnconfigure(0, minsize=244, weight=1)
        ttk.Label(frame, text="Cấu hình gửi", style="Section.TLabel").grid(sticky="w", pady=(0, 17))
        ttk.Label(frame, text="Phiên Zalo trên máy").grid(sticky="w", pady=(0, 6))
        login = ttk.Button(frame, text="Đăng nhập bằng QR", command=self.login)
        login.grid(sticky="ew")

        ttk.Separator(frame).grid(sticky="ew", pady=15)
        ttk.Label(frame, text="Nhóm nhận trên Zalo").grid(sticky="w", pady=(0, 6))
        group_entry = ttk.Entry(frame, textvariable=self.group)
        group_entry.grid(sticky="ew", pady=(0, 8))
        check = ttk.Button(frame, text="Kiểm tra nhóm", command=self.check_group)
        check.grid(sticky="ew")
        ttk.Label(frame, textvariable=self.group_status, style="Caption.TLabel", wraplength=260).grid(sticky="w", pady=(7, 0))

        ttk.Separator(frame).grid(sticky="ew", pady=15)
        ttk.Label(frame, text="Nguồn dữ liệu").grid(sticky="w", pady=(0, 6))
        source = ttk.Combobox(frame, textvariable=self.source, values=tuple(SOURCES), state="readonly", width=21)
        source.grid(sticky="ew", pady=(0, 8))
        ttk.Label(frame, text="Mã căn").grid(sticky="w", pady=(0, 6))
        unit_entry = ttk.Entry(frame, textvariable=self.unit)
        unit_entry.grid(sticky="ew", pady=(0, 8))
        unit_entry.bind("<Return>", lambda _: self.fetch())
        read = ttk.Button(frame, text="Đọc dữ liệu", command=self.fetch)
        read.grid(sticky="ew")

        self.controls = (login, group_entry, check, source, unit_entry, read)

    def build_details(self, frame):
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(4, weight=1)
        heading = ttk.Frame(frame, style="Card.TFrame")
        heading.grid(row=0, sticky="ew", pady=(0, 10))
        ttk.Label(heading, text="Dữ liệu đã lấy", style="Section.TLabel").pack(side="left")
        ttk.Label(heading, textvariable=self.updated, style="Caption.TLabel").pack(side="right")

        self.table = ttk.Treeview(frame, columns=("field", "value"), show="headings", height=len(FIELDS))
        self.table.heading("field", text="Thông tin", anchor="w")
        self.table.heading("value", text="Giá trị", anchor="w")
        self.table.column("field", width=192, minwidth=162, stretch=False)
        self.table.column("value", width=360, minwidth=200)
        self.table.tag_configure("alternate", background="#F5F8FC")
        self.table.grid(row=1, sticky="ew")
        for index, label in enumerate(FIELDS):
            self.table.insert("", "end", iid=str(index), values=(label, "—"), tags=("alternate",) if index % 2 else ())

        details = ttk.Frame(frame, style="Card.TFrame")
        details.grid(row=2, sticky="ew", pady=(9, 0))
        details.columnconfigure(0, weight=1)
        details.columnconfigure(1, weight=1)
        ttk.Label(details, text="Mô tả ngắn").grid(row=0, column=0, sticky="w")
        ttk.Label(details, text="View").grid(row=0, column=1, sticky="w")
        description_entry = ttk.Entry(details, textvariable=self.description, width=20)
        description_entry.grid(row=1, column=0, sticky="ew", padx=(0, 8), pady=(4, 0))
        view_entry = ttk.Entry(details, textvariable=self.view, width=20)
        view_entry.grid(row=1, column=1, sticky="ew", pady=(4, 0))
        preview_header = ttk.Frame(frame, style="Card.TFrame")
        preview_header.grid(row=3, sticky="ew", pady=(10, 6))
        ttk.Label(preview_header, text="Xem trước tin nhắn", style="Section.TLabel").pack(side="left")
        photo_button = ttk.Button(preview_header, text="Chọn ảnh khác", command=self.choose_photo)
        photo_button.pack(side="right")
        ttk.Label(preview_header, textvariable=self.photo_label, style="Caption.TLabel", width=20, anchor="e").pack(side="right", padx=(8, 10))
        self.controls += (description_entry, view_entry, photo_button)
        preview_area = ttk.Frame(frame, style="Card.TFrame")
        preview_area.grid(row=4, sticky="nsew")
        self.preview = tk.Text(preview_area, height=6, wrap="word", background="#F0F5FD", foreground=INK,
                               font=("Segoe UI", 11), relief="flat", padx=12, pady=10, cursor="xterm",
                               highlightthickness=1, highlightbackground=BORDER, highlightcolor=ACCENT)
        preview_scrollbar = ttk.Scrollbar(preview_area, command=self.preview.yview)
        self.preview.configure(yscrollcommand=preview_scrollbar.set)
        preview_scrollbar.pack(side="right", fill="y")
        self.preview.pack(side="left", fill="both", expand=True)
        self.preview.tag_configure("bold", font=("Segoe UI", 11, "bold"))
        self.preview.tag_configure("#15a85f", foreground="#14733E")
        self.preview.tag_configure("#db342e", foreground="#AA2924")

        ttk.Label(frame, text="Hoạt động phiên này", style="Caption.TLabel").grid(row=5, sticky="w", pady=(10, 4))
        history = ttk.Frame(frame, style="Card.TFrame")
        history.grid(row=6, sticky="ew")
        self.history = tk.Listbox(history, height=2, font=("Segoe UI", 10), foreground=INK,
                                  background=SURFACE, highlightthickness=1, highlightbackground=BORDER,
                                  highlightcolor=ACCENT, relief="flat", activestyle="none")
        scrollbar = ttk.Scrollbar(history, command=self.history.yview)
        self.history.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.history.pack(side="left", fill="x", expand=True)

    def target(self):
        return " ".join(self.group.get().split())

    def target_changed(self, *_):
        self.verified_target = None
        self.group_status.set("Chưa xác nhận nhóm.")
        self.update_controls()

    def update_controls(self):
        busy = self.future is not None
        for control in self.controls:
            control.state(["disabled" if busy else "!disabled"])
        ready = self.report is not None and self.photo is not None and self.verified_target == self.target() and not busy
        self.send_button.state(["!disabled" if ready else "disabled"])

    def show_report(self, report):
        self.report = report
        values = (report.unit, report.project, f"{report.area} m²", report.kind, f"{report.price} VNĐ",
                  "Đủ điều kiện gửi") if report else ("—",) * len(FIELDS)
        for index, value in enumerate(values):
            self.table.set(str(index), "value", value)
        self.updated.set(datetime.now(VIETNAM_TIME).strftime("Đã đọc lúc %H:%M:%S") if report else "Chưa đọc dữ liệu")
        self.render_preview()
        self.update_controls()

    def render_preview(self, *_):
        self.preview.configure(state="normal")
        self.preview.delete("1.0", "end")
        if self.report:
            template = format_notice(self.report, self.description.get(), self.view.get())
            for index, line in enumerate(template.lines):
                if index:
                    self.preview.insert("end", "\n")
                for run in line:
                    self.preview.insert("end", run.text, tuple(tag for tag in ("bold" if run.bold else "", run.color) if tag))
        else:
            self.preview.insert("1.0", "Chọn Đọc dữ liệu để xem nội dung sẽ gửi.")
        self.preview.configure(state="disabled")

    def log(self, detail):
        self.status.set(detail)
        timestamp = datetime.now(VIETNAM_TIME).strftime("%H:%M:%S")
        self.history.insert("end", f"{timestamp}  {detail}")
        self.history.see("end")

    def start(self, status, work, finished, on_failure=None):
        if self.future is not None:
            return
        self.log(status)
        self.future = self.executor.submit(work)
        self.update_controls()
        self.progress.grid()
        self.progress.start(12)

        def poll():
            if not self.future.done():
                self.root.after(75, poll)
                return
            future, self.future = self.future, None
            self.progress.stop()
            self.progress.grid_remove()
            self.update_controls()
            try:
                result = future.result()
            except Exception as error:
                if on_failure:
                    on_failure()
                detail = str(error).strip().splitlines()
                self.log(f"Có lỗi · {detail[0] if detail else type(error).__name__}")
            else:
                finished(result)

        self.root.after(75, poll)

    def choose_photo(self):
        filename = filedialog.askopenfilename(
            title="Chọn ảnh của căn", filetypes=[("Tệp ảnh", "*.png *.jpg *.jpeg *.webp")], parent=self.root,
        )
        if not filename:
            return
        try:
            photo = validate_photo(filename)
        except (OSError, ValueError) as error:
            messagebox.showerror("Chọn ảnh", str(error), parent=self.root)
            return
        self.set_photo(photo)

    def set_photo(self, photo, from_drive=False):
        self.photo, self.photo_from_drive = photo, from_drive
        if from_drive:
            label = "Đã lấy ảnh Drive"
        elif photo:
            label = photo.name if len(photo.name) <= 20 else f"{photo.name[:13]}…{photo.suffix}"
        else:
            label = "Chưa có ảnh"
        self.photo_label.set(label)
        self.update_controls()

    def unit_changed(self, *_):
        self.set_photo(None)
        self.show_report(None)
        self.description.set("")
        self.view.set("")

    def login(self):
        self.target_changed()
        self.start("Đang mở Chrome. Quét QR bằng tài khoản được dùng để gửi.", lambda: run_zalo(login=True), self.log)

    def check_group(self):
        group = self.target()
        if not group:
            self.log("Nhập đúng tên nhóm muốn nhận thông báo.")
            return
        self.target_changed()

        def finished(status):
            self.verified_target = group
            self.group_status.set("Đã xác nhận bằng phiên Zalo trên máy.")
            self.log(status)
            self.update_controls()

        self.start(f"Đang kiểm tra nhóm “{group}”…", lambda: run_zalo(group=group), finished)

    def fetch(self):
        unit = self.unit.get().strip().upper()
        source = self.source.get()
        if self.future is not None:
            return
        if not unit:
            self.log("Nhập mã căn cần đọc từ nguồn đã chọn.")
            return
        manual = None if self.photo_from_drive else self.photo
        if manual is None:
            self.set_photo(None)
        self.show_report(None)

        def work():
            report = fetch_shop(unit, source)
            if manual:
                return report, None, "Đang dùng ảnh đã chọn trên máy."
            try:
                photo = fetch_project_photo(report, self.downloads.name)
            except (OSError, ValueError) as error:
                return report, None, f"Chưa lấy được ảnh. {error}"
            return report, photo, f"Đã lấy ảnh Drive {photo.name}."

        def finished(result):
            report, photo, photo_status = result
            self.show_report(report)
            if photo:
                self.set_photo(photo, from_drive=True)
            self.log(f"Đã đọc căn {report.unit} từ {source}. {photo_status}")

        self.start(f"Đang đọc dữ liệu và ảnh của căn {unit}…", work, finished)

    def send(self):
        group = self.target()
        report = self.report
        photo = self.photo
        if self.future is not None or report is None or photo is None or self.verified_target != group:
            return
        source, description, view = self.source.get(), self.description.get(), self.view.get()
        if not messagebox.askyesno(
            "Xác nhận gửi",
            f"Gửi tin và ảnh của căn {report.unit} vào nhóm “{group}” bằng phiên Zalo trên máy?",
            detail=f"{report.price} VNĐ trước VAT · {photo.name}", default=messagebox.NO, parent=self.root,
        ):
            return

        def work():
            fresh = fetch_shop(report.unit, source)
            if fresh != report:
                return fresh, None
            template = format_notice(fresh, description, view)
            return fresh, run_zalo(group=group, template=template, photo=photo, unit_code=fresh.unit)

        def finished(result):
            fresh, status = result
            self.show_report(fresh)
            if status:
                self.log(status)
            else:
                if self.photo_from_drive:
                    self.set_photo(None)
                self.log("Dữ liệu trong Sheet vừa thay đổi. Chọn Đọc dữ liệu để cập nhật bản tin và ảnh trước khi gửi.")

        def on_failure():
            self.show_report(None)
            self.target_changed()

        self.start(f"Đang cập nhật dữ liệu và gửi vào “{group}”…", work, finished, on_failure)

    def close(self):
        if self.future is not None:
            self.status.set("Đang thực hiện thao tác. Chờ kết quả trước khi đóng cửa sổ.")
            return
        self.executor.shutdown(wait=False)
        self.downloads.cleanup()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    NoticeWindow(root)
    root.mainloop()
