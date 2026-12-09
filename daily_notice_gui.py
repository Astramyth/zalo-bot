import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from tempfile import TemporaryDirectory
from tkinter import filedialog, messagebox, ttk

from daily_notice import SHOP_SHEET, TEST_GROUP, TEST_UNIT, fetch_source_notice, format_notice, require_send_allowed
from data_sources import scan_source
from project_photos import fetch_project_photos, validate_photo
from zalo_web import ZaloLoginRequired, run_zalo


BACKGROUND = "#EDF2F8"
SURFACE = "#FFFFFF"
INK = "#14253D"
MUTED = "#4F6075"
ACCENT = "#1E40AF"
BORDER = "#D6E0EC"
FIELDS = ("Mã căn", "Phân khu", "Diện tích", "Loại hình", "Giá trước VAT", "Kiểm tra giỏ", "View")
VIETNAM_TIME = timezone(timedelta(hours=7))
UNCHECKED_GROUP = "Tool sẽ xác nhận nhóm khi gửi."


def configure_styles(root):
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", font=("Segoe UI", 11), foreground=INK)
    style.configure("App.TFrame", background=BACKGROUND)
    style.configure("Card.TFrame", background=SURFACE)
    style.configure("TLabel", background=SURFACE)
    style.configure("App.TLabel", background=BACKGROUND, foreground=MUTED)
    style.configure("SendHint.TLabel", background=BACKGROUND, foreground="#804514", font=("Segoe UI", 10, "bold"))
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
        root.geometry("1120x820")
        root.minsize(900, 760)
        root.configure(background=BACKGROUND)
        root.protocol("WM_DELETE_WINDOW", self.close)
        configure_styles(root)

        self.executor = ThreadPoolExecutor(max_workers=1)
        self.future = None
        self.report = None
        self.downloads = TemporaryDirectory(prefix="zalo-notice-")
        self.photos = ()
        self.photo_from_drive = False
        self.all_photos = tk.BooleanVar(value=False)
        self.group = tk.StringVar(value=TEST_GROUP)
        self.source = tk.StringVar(value=SHOP_SHEET)
        self.source_report = None
        self.source_tabs = ()
        self.source_status = tk.StringVar(value="Chưa quét nguồn")
        self.account_name = tk.StringVar(value="—")
        self.account_status = tk.StringVar(value="Chưa kiểm tra phiên")
        self.unit = tk.StringVar(value=TEST_UNIT)
        self.description = tk.StringVar()
        self.view = tk.StringVar()
        self.group_status = tk.StringVar(value=UNCHECKED_GROUP)
        self.updated = tk.StringVar(value="Chưa đọc dữ liệu")
        self.status = tk.StringVar(value="Sẵn sàng. Đọc dữ liệu và lấy ảnh trước khi gửi.")

        shell = ttk.Frame(root, padding=(26, 20), style="App.TFrame")
        shell.pack(fill="both", expand=True)
        shell.columnconfigure(1, weight=1)
        shell.rowconfigure(1, weight=1)
        ttk.Label(shell, text="Thông báo Zalo", style="Title.TLabel").grid(row=0, column=0, sticky="w", pady=(0, 16))
        ttk.Label(shell, text="Giỏ hàng dự án", style="App.TLabel").grid(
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
        ttk.Label(footer, textvariable=self.status, style="App.TLabel", wraplength=320).grid(row=0, column=0, sticky="w")
        self.progress = ttk.Progressbar(footer, mode="indeterminate", length=65)
        self.progress.grid(row=0, column=1, padx=(10, 14))
        self.progress.grid_remove()
        self.send_hint = ttk.Label(footer, style="SendHint.TLabel", wraplength=250, justify="right")
        self.send_hint.grid(row=0, column=2, sticky="e", padx=(8, 12))
        self.send_button = ttk.Button(footer, text="Gửi thông báo", style="Primary.TButton", command=self.send)
        self.send_button.grid(row=0, column=3, sticky="e")

        self.group.trace_add("write", self.target_changed)
        self.source.trace_add("write", self.source_changed)
        self.unit.trace_add("write", self.unit_changed)
        self.description.trace_add("write", self.render_preview)
        self.view.trace_add("write", self.render_preview)
        self.show_report(None)
        self.root.after_idle(self.refresh_account)

    def build_options(self, frame):
        frame.columnconfigure(0, minsize=244, weight=1)
        ttk.Label(frame, text="Cấu hình gửi", style="Section.TLabel").grid(sticky="w", pady=(0, 12))
        ttk.Label(frame, text="Tài khoản Zalo đang dùng").grid(sticky="w", pady=(0, 6))
        ttk.Label(frame, textvariable=self.account_name, style="Section.TLabel", wraplength=234).grid(sticky="w")
        ttk.Label(frame, textvariable=self.account_status, style="Caption.TLabel", wraplength=234).grid(sticky="w", pady=(3, 7))
        login = ttk.Button(frame, text="Đăng nhập bằng QR", command=self.login)
        login.grid(sticky="ew")
        refresh = ttk.Button(frame, text="Kiểm tra phiên", command=self.refresh_account)
        refresh.grid(sticky="ew", pady=(6, 0))

        ttk.Separator(frame).grid(sticky="ew", pady=10)
        ttk.Label(frame, text="Nhóm nhận trên Zalo").grid(sticky="w", pady=(0, 6))
        group_entry = ttk.Entry(frame, textvariable=self.group)
        group_entry.grid(sticky="ew", pady=(0, 8))
        check = ttk.Button(frame, text="Kiểm tra nhóm", command=self.check_group)
        check.grid(sticky="ew")
        ttk.Label(frame, textvariable=self.group_status, style="Caption.TLabel", wraplength=260).grid(sticky="w", pady=(7, 0))

        ttk.Separator(frame).grid(sticky="ew", pady=10)
        ttk.Label(frame, text="Mã căn").grid(sticky="w", pady=(0, 6))
        unit_entry = ttk.Entry(frame, textvariable=self.unit)
        unit_entry.grid(sticky="ew", pady=(0, 8))
        unit_entry.bind("<Return>", lambda _: self.fetch())
        self.read_button = ttk.Button(frame, text="Đọc dữ liệu", command=self.fetch)
        self.read_button.grid(sticky="ew")
        photo_mode = ttk.Checkbutton(frame, text="Tất cả ảnh từ Drive", variable=self.all_photos,
                                    command=self.photo_mode_changed)
        photo_mode.grid(sticky="w", pady=(8, 0))

        self.controls = (login, refresh, group_entry, check, unit_entry, photo_mode)

    def build_details(self, frame):
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(6, weight=1)
        heading = ttk.Frame(frame, style="Card.TFrame")
        heading.grid(row=0, sticky="ew", pady=(0, 10))
        ttk.Label(heading, text="Nguồn dữ liệu", style="Section.TLabel").pack(side="left")
        ttk.Label(heading, textvariable=self.updated, style="Caption.TLabel").pack(side="right")

        source_controls = ttk.Frame(frame, style="Card.TFrame")
        source_controls.grid(row=1, sticky="ew")
        source_controls.columnconfigure(0, weight=1)
        source_entry = ttk.Entry(source_controls, textvariable=self.source, width=20)
        source_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        source_entry.bind("<Return>", lambda _: self.inspect_source())
        scan_button = ttk.Button(source_controls, text="Quét nguồn", command=self.inspect_source)
        scan_button.grid(row=0, column=1, sticky="e")
        self.controls += (source_entry, scan_button)

        source_detail = ttk.Frame(frame, style="Card.TFrame")
        source_detail.grid(row=2, sticky="ew", pady=(6, 7))
        source_detail.columnconfigure(1, weight=1)
        ttk.Label(source_detail, text="Tab Sheet", style="Caption.TLabel").grid(row=0, column=0, padx=(0, 8), sticky="w")
        self.source_tab = ttk.Combobox(source_detail, state="disabled", width=22)
        self.source_tab.grid(row=0, column=1, sticky="ew")
        self.source_tab.bind("<<ComboboxSelected>>", self.select_tab)
        ttk.Label(source_detail, textvariable=self.source_status, style="Caption.TLabel", wraplength=478).grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(4, 0),
        )

        self.notebook = ttk.Notebook(frame)
        self.notebook.grid(row=3, sticky="ew")
        self.data_tab = ttk.Frame(self.notebook, style="Card.TFrame")
        self.scan_tab = ttk.Frame(self.notebook, style="Card.TFrame")
        history_tab = ttk.Frame(self.notebook, style="Card.TFrame")
        self.notebook.add(self.data_tab, text="Dữ liệu căn")
        self.notebook.add(self.scan_tab, text="Kiểm tra nguồn")
        self.notebook.add(history_tab, text="Hoạt động")
        self.table = self.build_table(self.data_tab, "Giá trị")
        self.scan_table = self.build_table(self.scan_tab, "Kết quả")
        for index, label in enumerate(FIELDS):
            self.table.insert("", "end", iid=str(index), values=(label, "—"), tags=("alternate",) if index % 2 else ())

        details = ttk.Frame(frame, style="Card.TFrame")
        details.grid(row=4, sticky="ew", pady=(9, 0))
        details.columnconfigure(0, weight=1)
        details.columnconfigure(1, weight=1)
        ttk.Label(details, text="Mô tả ngắn").grid(row=0, column=0, sticky="w")
        ttk.Label(details, text="View").grid(row=0, column=1, sticky="w")
        description_entry = ttk.Entry(details, textvariable=self.description, width=20)
        description_entry.grid(row=1, column=0, sticky="ew", padx=(0, 8), pady=(4, 0))
        view_entry = ttk.Entry(details, textvariable=self.view, width=20)
        view_entry.grid(row=1, column=1, sticky="ew", pady=(4, 0))
        preview_header = ttk.Frame(frame, style="Card.TFrame")
        preview_header.grid(row=5, sticky="ew", pady=(10, 6))
        ttk.Label(preview_header, text="Xem trước tin nhắn", style="Section.TLabel").pack(side="left")
        photo_button = ttk.Button(preview_header, text="Chọn ảnh khác", command=self.choose_photo)
        photo_button.pack(side="right")
        self.photo_preview_button = ttk.Button(preview_header, text="Xem trước ảnh", command=self.preview_photos)
        self.photo_preview_button.pack(side="right", padx=(8, 8))
        self.controls += (description_entry, view_entry, photo_button)
        preview_area = ttk.Frame(frame, style="Card.TFrame")
        preview_area.grid(row=6, sticky="nsew")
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

        self.history = tk.Listbox(history_tab, height=5, font=("Segoe UI", 10), foreground=INK,
                                  background=SURFACE, highlightthickness=1, highlightbackground=BORDER,
                                  highlightcolor=ACCENT, relief="flat", activestyle="none")
        scroll_y = ttk.Scrollbar(history_tab, command=self.history.yview)
        scroll_x = ttk.Scrollbar(history_tab, orient="horizontal", command=self.history.xview)
        self.history.configure(yscrollcommand=scroll_y.set, xscrollcommand=scroll_x.set)
        scroll_x.pack(side="bottom", fill="x")
        scroll_y.pack(side="right", fill="y")
        self.history.pack(side="left", fill="both", expand=True)

    def build_table(self, frame, value_heading):
        table = ttk.Treeview(frame, columns=("field", "value"), show="headings", height=5)
        table.heading("field", text="Thông tin", anchor="w")
        table.heading("value", text=value_heading, anchor="w")
        table.column("field", width=174, minwidth=140, stretch=False)
        table.column("value", width=330, minwidth=170)
        table.tag_configure("alternate", background="#F5F8FC")
        scrollbar = ttk.Scrollbar(frame, command=table.yview)
        table.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        table.pack(side="left", fill="both", expand=True)
        return table

    def target(self):
        return " ".join(self.group.get().split())

    def target_changed(self, *_):
        self.group_status.set(UNCHECKED_GROUP if self.target() else "Nhập tên nhóm nhận.")
        self.update_controls()

    def send_block_reason(self):
        if self.future is not None:
            return "Chờ thao tác hiện tại hoàn tất."
        if self.report is None:
            if self.source_report and self.source_report.ready:
                return "Nhập mã căn và bấm Đọc dữ liệu."
            return "Quét nguồn và chọn tab có dữ liệu căn."
        if not self.report.send_allowed:
            if not self.report.kind:
                return f"Căn {self.report.unit} thiếu loại căn. {self.report.stock_status}."
            return f"Căn {self.report.unit} chưa thể gửi. Trạng thái giỏ hàng là “{self.report.stock_status}”."
        if not self.target():
            return "Nhập tên nhóm Zalo nhận thông báo."
        if not self.photos:
            return "Chưa có ảnh. Bấm Đọc dữ liệu hoặc Chọn ảnh khác."
        return ""

    def update_controls(self):
        busy = self.future is not None
        for control in self.controls:
            control.state(["disabled" if busy else "!disabled"])
        self.source_tab.configure(state="readonly" if self.source_tabs and not busy else "disabled")
        can_read = self.source_report is not None and self.source_report.ready and not busy
        self.read_button.state(["!disabled" if can_read else "disabled"])
        self.photo_preview_button.state(["!disabled" if self.photos and not busy else "disabled"])
        reason = self.send_block_reason()
        self.send_hint.configure(text=reason)
        self.send_button.state(["disabled" if reason else "!disabled"])

    def show_report(self, report):
        self.report = report
        values = (report.unit, report.project, f"{report.area} m²", report.kind or "Chưa có trong nguồn", f"{report.price} VNĐ",
                  report.stock_status, report.view or "Chưa có trong nguồn") if report else ("—",) * len(FIELDS)
        for index, value in enumerate(values):
            self.table.set(str(index), "value", value)
        self.table.set("2", "field", report.area_label if report else FIELDS[2])
        if self.table.exists("building_area"):
            self.table.delete("building_area")
        if report and report.building_area:
            self.table.insert("", 3, iid="building_area", values=("Diện tích xây dựng", f"{report.building_area} m²"))
        self.updated.set(datetime.now(VIETNAM_TIME).strftime("Đã đọc lúc %H:%M:%S") if report else "Chưa đọc dữ liệu")
        self.render_preview()
        self.update_controls()

    def render_preview(self, *_):
        self.preview.configure(state="normal")
        self.preview.delete("1.0", "end")
        if self.report:
            if not self.report.send_allowed:
                self.preview.insert("end", f"Chỉ xem dữ liệu · {self.report.stock_status}\n\n", "bold")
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
                if isinstance(error, ZaloLoginRequired):
                    self.account_name.set("—")
                    self.account_status.set("Cần đăng nhập bằng QR")
                    self.target_changed()
                if on_failure:
                    on_failure(error)
                detail = str(error).strip().splitlines()
                self.log(f"Có lỗi · {detail[0] if detail else type(error).__name__}")
            else:
                finished(result)

        self.root.after(75, poll)

    def choose_photo(self):
        filenames = filedialog.askopenfilenames(
            title="Chọn ảnh của căn", filetypes=[("Tệp ảnh", "*.png *.jpg *.jpeg *.webp")], parent=self.root,
        )
        if not filenames:
            return
        try:
            photos = tuple(validate_photo(filename) for filename in filenames)
        except (OSError, ValueError) as error:
            messagebox.showerror("Chọn ảnh", str(error), parent=self.root)
            return
        self.set_photos(photos)

    def set_photos(self, photos=(), from_drive=False):
        self.photos, self.photo_from_drive = photos, from_drive
        self.photo_preview_button.configure(text=f"Xem trước ảnh ({len(photos)})" if photos else "Xem trước ảnh")
        self.update_controls()

    def preview_photos(self):
        photos = self.photos
        if not photos or self.future is not None:
            return
        try:
            from PIL import Image, ImageOps, ImageTk
        except ImportError:
            messagebox.showerror("Xem trước ảnh", "Cài Pillow bằng python -m pip install -r requirements.txt.",
                                 parent=self.root)
            return

        window = tk.Toplevel(self.root)
        window.title(f"Xem trước ảnh · {self.report.unit}" if self.report else "Xem trước ảnh")
        window.transient(self.root)
        window.resizable(False, False)
        width = min(900, window.winfo_screenwidth() - 80)
        height = min(680, window.winfo_screenheight() - 175)
        frame = ttk.Frame(window, padding=12, style="Card.TFrame")
        frame.pack(fill="both", expand=True)
        viewport = ttk.Frame(frame, width=width, height=height, style="Card.TFrame")
        viewport.pack()
        viewport.pack_propagate(False)
        picture = ttk.Label(viewport, anchor="center", background="#F0F5FD")
        picture.pack(fill="both", expand=True)
        caption = ttk.Label(frame, style="Caption.TLabel", anchor="center", wraplength=width)
        caption.pack(fill="x", pady=(8, 6))
        navigation = ttk.Frame(frame, style="Card.TFrame")
        navigation.pack(fill="x")
        previous = ttk.Button(navigation, text="Ảnh trước", command=lambda: show(index - 1))
        previous.pack(side="left")
        following = ttk.Button(navigation, text="Ảnh tiếp", command=lambda: show(index + 1))
        following.pack(side="left", padx=(8, 0))
        ttk.Button(navigation, text="Đóng", command=window.destroy).pack(side="right")

        index, photo_image = 0, None

        def show(position):
            nonlocal index, photo_image
            if not 0 <= position < len(photos):
                return
            index = position
            path = photos[index]
            caption.configure(text=f"Ảnh {index + 1}/{len(photos)} · {path.name}")
            previous.state(["!disabled" if index else "disabled"])
            following.state(["!disabled" if index + 1 < len(photos) else "disabled"])
            try:
                with Image.open(path, formats=("PNG", "JPEG", "WEBP")) as source:
                    ImageOps.exif_transpose(source, in_place=True)
                    source.thumbnail((width, height), Image.Resampling.LANCZOS)
                    photo_image = ImageTk.PhotoImage(source, master=window)
            except (OSError, ValueError, Image.DecompressionBombError):
                photo_image = None
                picture.configure(image="", text="Không mở được ảnh này.")
            else:
                picture.configure(image=photo_image, text="")

        window.bind("<Left>", lambda _: show(index - 1))
        window.bind("<Right>", lambda _: show(index + 1))
        window.bind("<Escape>", lambda _: window.destroy())
        show(0)
        window.wait_visibility()
        window.grab_set()
        window.focus_set()

    def photo_mode_changed(self):
        if self.report:
            self.set_photos()
            self.fetch()

    def unit_changed(self, *_):
        self.set_photos()
        self.show_report(None)
        self.description.set("")
        self.view.set("")

    def source_changed(self, *_):
        self.source_report = None
        self.source_tabs = ()
        self.source_tab.configure(values=())
        self.source_tab.set("")
        self.source_status.set("Chưa quét nguồn")
        self.scan_table.delete(*self.scan_table.get_children())
        self.unit_changed()

    def select_tab(self, _event):
        index = self.source_tab.current()
        if 0 <= index < len(self.source_tabs):
            self.inspect_source(self.source_tabs[index].gid)

    def inspect_source(self, gid=None):
        if self.future is not None:
            return
        url = self.source.get().strip()
        if not url:
            self.log("Nhập URL nguồn dữ liệu trước khi quét.")
            return
        self.source_report = None
        self.unit_changed()
        self.scan_table.delete(*self.scan_table.get_children())
        self.source_status.set("Đang quét, chưa có kết quả…")
        self.notebook.select(self.scan_tab)

        def finished(result):
            self.source_report = result
            self.source_tabs = result.tabs
            self.source_tab.configure(values=[tab.name for tab in result.tabs])
            for index, tab in enumerate(result.tabs):
                if tab.gid == result.selected_gid:
                    self.source_tab.current(index)
                    break
            for index, values in enumerate(result.checks):
                self.scan_table.insert("", "end", values=values, tags=("alternate",) if index % 2 else ())
            self.source_status.set(result.summary)
            self.log(f"{result.title} · {result.summary}")
            self.update_controls()

        self.start("Đang kiểm tra quyền đọc và cấu trúc nguồn…", lambda: scan_source(url, gid), finished,
                   lambda error: self.source_status.set(str(error)))

    def refresh_account(self, login=False):
        if self.future is not None:
            return
        self.account_status.set("Đang kiểm tra phiên…")

        def finished(name):
            self.account_name.set(name or "Chưa đọc được tên")
            timestamp = datetime.now(VIETNAM_TIME).strftime("%H:%M")
            self.account_status.set(f"Đã đăng nhập · Kiểm tra lúc {timestamp}")
            self.log("Đã xác nhận phiên Zalo đang đăng nhập.")

        def on_failure(error):
            self.account_name.set("—")
            if not isinstance(error, ZaloLoginRequired):
                self.account_status.set("Chưa xác minh được phiên")

        status = "Đang mở Chrome để quét QR…" if login else "Đang kiểm tra phiên Zalo đã lưu…"
        self.start(status, lambda: run_zalo(login=login, account_info=True), finished, on_failure)

    def login(self):
        self.target_changed()
        self.refresh_account(login=True)

    def check_group(self):
        group = self.target()
        if not group:
            self.log("Nhập đúng tên nhóm muốn nhận thông báo.")
            return
        self.target_changed()

        def finished(status):
            self.group_status.set("Đã xác nhận bằng phiên Zalo trên máy.")
            self.log(status)
            self.update_controls()

        self.start(f"Đang kiểm tra nhóm “{group}”…", lambda: run_zalo(group=group), finished)

    def fetch(self):
        unit = self.unit.get().strip().upper()
        source = self.source_report
        url = self.source.get().strip()
        if self.future is not None:
            return
        if not unit:
            self.log("Nhập mã căn cần đọc từ nguồn đã chọn.")
            return
        if not source or not source.ready:
            self.log("Quét nguồn và chọn tab có mã căn, dự án, diện tích và giá trước VAT.")
            return
        manual = () if self.photo_from_drive else self.photos
        all_photos = self.all_photos.get()
        if not manual:
            self.set_photos()
        self.show_report(None)

        def work():
            report = fetch_source_notice(url, unit, source.selected_gid)
            if manual:
                return report, (), f"Đang dùng {len(manual)} ảnh đã chọn trên máy."
            try:
                photos = fetch_project_photos(report, self.downloads.name, all_photos)
            except (OSError, ValueError) as error:
                return report, (), f"Chưa lấy được ảnh. {error}"
            return report, photos, f"Đã lấy {len(photos)} ảnh từ Drive."

        def finished(result):
            report, photos, photo_status = result
            self.show_report(report)
            self.notebook.select(self.data_tab)
            if photos:
                self.set_photos(photos, from_drive=True)
            status = report.stock_status if report.send_allowed else f"Chỉ xem dữ liệu · {report.stock_status}"
            self.log(f"Đã đọc căn {report.unit} · {status}. {photo_status}")

        self.start(f"Đang đọc dữ liệu và ảnh của căn {unit}…", work, finished)

    def send(self):
        group = self.target()
        report = self.report
        photos = self.photos
        if self.send_block_reason():
            return
        source, description, view = self.source_report, self.description.get(), self.view.get()
        url = self.source.get().strip()
        if not messagebox.askyesno(
            "Xác nhận gửi",
            f"Gửi tin và {len(photos)} ảnh của căn {report.unit} vào nhóm “{group}”?",
            detail=f"{report.price} VNĐ trước VAT", default=messagebox.NO, parent=self.root,
        ):
            return

        def work():
            fresh = fetch_source_notice(url, report.unit, source.selected_gid)
            if fresh != report:
                return fresh, None
            require_send_allowed(fresh)
            template = format_notice(fresh, description, view)
            return fresh, run_zalo(group=group, template=template, photos=photos, unit_code=fresh.unit)

        def finished(result):
            fresh, status = result
            self.show_report(fresh)
            if status:
                self.group_status.set("Đã xác nhận nhóm khi gửi.")
                self.log(status)
            else:
                if self.photo_from_drive:
                    self.set_photos()
                self.log("Dữ liệu nguồn vừa thay đổi. Chọn Đọc dữ liệu để cập nhật bản tin và ảnh trước khi gửi."
                         if fresh.send_allowed else f"Trạng thái căn {fresh.unit} vừa đổi · {fresh.stock_status}.")

        def on_failure(_error):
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
