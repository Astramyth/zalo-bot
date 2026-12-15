# Bot thông báo Zalo

Bot quét nguồn dữ liệu bạn nhập, đọc thông tin căn từ Google Sheets hoặc bảng HTML phù hợp và gửi thông báo kèm ảnh vào nhóm Zalo.

Để thử đăng bằng checkbox trong Google Sheets, xem [Cài webhook và Cloudflare Tunnel](WEBHOOK.md). Mặc định chỉ chạy thử.

## Cài đặt và chạy từ mã nguồn

Cần Windows, Python 3.10 trở lên và Google Chrome. Mở PowerShell trong thư mục dự án:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest -v
```

Nếu đã có `.venv`, bỏ qua dòng tạo môi trường. `requirements.txt` cài PySide6 Qt Widgets cho giao diện và Playwright để thao tác với Google Chrome.

Mở `Mo GUI.bat` hoặc chạy từ PowerShell:

```powershell
.\.venv\Scripts\python.exe daily_notice_gui.py
```

## Đóng gói `.exe` trên Windows

Sau khi cài các thư viện ở trên, chạy từ thư mục dự án:

```powershell
.\.venv\Scripts\python.exe -m pip install 'PyInstaller>=6.10,<7'
$styleFile = (Resolve-Path -LiteralPath 'daily_notice_gui.qss').ProviderPath
$playwrightHooks = .\.venv\Scripts\python.exe -c "from pathlib import Path; import playwright; print(Path(playwright.__file__).parent / '_impl' / '__pyinstaller')"
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --onefile --windowed --noupx `
    --name ThongBaoZalo --add-data ($styleFile + ':.') --add-data "$PWD\Code.gs:." `
    --hidden-import uvicorn.loops.asyncio --hidden-import uvicorn.protocols.http.h11_impl --hidden-import uvicorn.lifespan.off `
    --additional-hooks-dir $playwrightHooks `
    --specpath build --workpath build/pyinstaller --distpath dist daily_notice_gui.py
```

Mở `dist\ThongBaoZalo.exe` trên máy Windows có Google Chrome. Bản `.exe` đã kèm Python và PySide6. Lần đầu dùng, chọn **Đăng nhập QR**. Phiên Zalo và lịch sử nguồn của bản `.exe` được lưu trong `%LOCALAPPDATA%\ZaloBot` của tài khoản Windows.

## Sử dụng

1. Xem tên và trạng thái tài khoản Zalo trên thanh đầu cửa sổ. Chọn **Kiểm tra phiên** để đọc lại thông tin. Để đăng nhập hoặc đổi tài khoản, bấm **Đăng nhập QR** và quét mã trên Chrome bằng tài khoản bạn muốn dùng. Tool chỉ chuyển sang phiên mới sau khi Zalo xác nhận đăng nhập.
2. Nhập tên chính xác của nhóm nhận. Tool dùng ô tìm kiếm Zalo Web và xác minh đúng một nhóm trùng tên khi bạn bấm **Kiểm tra nhóm** hoặc gửi thông báo.
3. Dán URL HTTPS hoặc chọn lại nguồn đã quét từ danh sách, rồi bấm **Quét nguồn**. Tab **Dự án** hiển thị các mã căn của tab Sheet đang chọn và lý do nếu không đọc được căn. Chọn một căn có dữ liệu đọc được rồi bấm **Đọc căn đã chọn**, hoặc nhập mã căn và bấm **Đọc dữ liệu**. Tab **Kiểm tra nguồn** hiển thị các trường đã tìm được và trường còn thiếu. Có thể dùng **Chọn ảnh khác** để lấy ảnh trên máy hoặc điền View khi nguồn thiếu.
4. Mặc định tool lấy ảnh chính. Bật **Tất cả ảnh từ Drive** để lấy các ảnh PNG, JPEG và WebP ngay trong thư mục của căn, gồm cả ảnh phương án thanh toán nếu có. Nếu nguồn trỏ đến một tệp ảnh, tool lấy tệp đó.
5. Bấm **Xem trước ảnh** để xem từng tệp theo thứ tự gửi. Kiểm tra nội dung, bấm **Gửi thông báo** rồi xác nhận. Tool gửi chữ trước, gửi riêng ảnh chính và gom các ảnh phụ vào một cụm khi có từ hai ảnh phụ trở lên.

Để xem bản tin hoặc kiểm tra một nguồn từ PowerShell:

```powershell
.\.venv\Scripts\python.exe daily_notice.py --unit BE601.S03
.\.venv\Scripts\python.exe daily_notice.py --scan-source --source-url 'https://...'
```

Dùng `--source-url` để đọc hoặc gửi từ nguồn riêng. Tin gửi cần một mã căn duy nhất, dự án hoặc phân khu, diện tích, giá trước VAT và ít nhất một ảnh hợp lệ. Trạng thái giỏ hiển thị để đối chiếu khi xác nhận gửi. Xem [hướng dẫn kiểm thử](TEST_GUIDE.md).

## Chuẩn bị chạy theo lịch

Lệnh `--send` xử lý một mã căn chỉ định. Để chạy tự động nhiều căn, cần cấu hình nguồn và tab Sheet, nhóm nhận theo dự án, lịch quét và quy tắc chọn căn. Trình chạy theo lịch cần phiên Zalo Web hợp lệ, kiểm tra lại dữ liệu và ảnh trước khi gửi, lưu kết quả từng lượt để chống gửi trùng và ghi nhận riêng trường hợp gửi chữ thành công nhưng gửi ảnh lỗi.
