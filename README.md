# Bot thông báo Zalo

**[Quản trị qua web](docs/quan-tri-web.md)** cho nhiều người cùng quản lý một bot và một tài khoản Zalo. Đóng giao diện Windows rồi mở [Mo Web.bat](Mo%20Web.bat) trên máy bot. Tạo tài khoản quản trị lần đầu và mở liên kết HTTPS cố định hiện trong cửa sổ. Cùng một Cloudflare Tunnel chuyển yêu cầu quản trị tới cổng 8766 và webhook Google Sheets tới cổng 8765.

Đăng thông tin căn và ảnh vào nhóm Zalo từ Google Sheets. Dùng **AI** để hẹn giờ, **AG** để đăng và **AH** để xem kết quả. Chọn [**Tùy chọn đăng bài → Ẩn/hiện cột AB–AI trên mọi tab đăng bài**](docs/webhook.md#thêm-nút-ẩnhiện-cột-đăng-bài) để thu gọn hoặc mở lại cả 8 cột trên các tab đăng bài trong cùng tệp.

Máy chạy bot nhận yêu cầu qua Cloudflare Tunnel. Trang **Lịch đăng bài** trên máy cho phép xem, đổi giờ và hủy lịch. Giỏ cần lưu nội dung đăng riêng có thể dùng [bảng bên dành cho Editor](docs/bang-ben.md).

Vào [**Kết nối → Thêm giỏ hàng**](docs/webhook.md#thêm-giỏ-hàng-và-chọn-sheet), dán một liên kết Google Sheets cho mỗi giỏ. Tích chọn các sheet được phép đăng. Mỗi giỏ có thể gửi cùng bài và ảnh vào một hoặc nhiều nhóm Zalo, cả khi đăng ngay lẫn hẹn giờ. Trên web, chọn **Chỉnh sửa → Thêm nhóm nhận** để thêm nhóm vào giỏ có sẵn.

Mở **Tổng quan** để xem biểu đồ, số lượt gửi thật, lỗi và tình trạng kết nối. Bấm vào số liệu để mở danh sách tương ứng. [Hướng dẫn đọc nhật ký và kiểm tra kết nối](docs/huong-dan-su-dung.md#theo-dõi-trên-máy-windows).

**[Mở hướng dẫn sử dụng →](docs/huong-dan-su-dung.md)**

| Bạn cần làm gì? | Xem ở đâu? |
| --- | --- |
| Đăng một căn, đọc trạng thái, xử lý khi thiếu ảnh | [Hướng dẫn cho người đăng](docs/huong-dan-su-dung.md#1-đăng-một-căn-từ-google-sheets) |
| Mở bot đầu ngày, chọn và kiểm tra nhóm | [Hướng dẫn cho người quản lý](docs/huong-dan-su-dung.md#3-mở-bot-đầu-ngày-trên-máy-quản-lý) |
| Kết nối Google Sheets, dùng tên miền cố định, đổi khóa | [Cài đặt webhook và Cloudflare](docs/webhook.md) |
| Thử trước khi sử dụng với nhóm chính thức | [Quy trình kiểm thử](docs/kiem-thu.md) |

> Lần đầu cài đặt, dùng bản sao của bảng tính và để **Gửi thật** tắt. Khi bật gửi thật trên cả bot và Apps Script, một lần tích hợp lệ sẽ đăng vào tất cả nhóm của giỏ.

## Cài đặt và chạy từ mã nguồn

Cần Windows, Google Chrome và Python 3.10 trở lên. Mở PowerShell tại thư mục gốc của repo. Bỏ qua lệnh đầu nếu đã có `.venv`.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m zalo_bot
```

Các lần sau, mở **[Mo GUI.bat](Mo%20GUI.bat)**. Nếu chỉ cần giao diện Windows và đã có bản EXE, mở `ThongBaoZalo-Webhook.exe` trực tiếp.

### Kiểm tra cục bộ

```powershell
.\.venv\Scripts\python.exe -m unittest -v
.\.venv\Scripts\python.exe -m zalo_bot --check-webhook
.\.venv\Scripts\python.exe -m zalo_bot.daily_notice --help
```

Cài Node.js và thêm vào `PATH` nếu muốn chạy cả bài kiểm thử Apps Script mô phỏng. Lệnh `--check-webhook` kiểm tra tài nguyên, khởi động webhook trên cổng tạm và gửi PING cục bộ. Các lệnh trên không gửi tin Zalo.

### Đóng gói trên Windows

```powershell
.\.venv\Scripts\python.exe -m pip install 'PyInstaller>=6.10,<7'
.\scripts\build-webhook.ps1
```

Kết quả là `dist\ThongBaoZalo-Webhook.exe`, gồm giao diện Qt và mẫu Apps Script. Để giữ bản đang chạy, dùng `.\scripts\build-webhook.ps1 -DistPath dist\verified`. Xem [cách kiểm tra EXE và cài cloudflared](docs/webhook.md#6-kiểm-tra-và-đóng-gói).

## Cấu trúc dự án

```text
zalo_bot/
  __main__.py          Khởi động giao diện và kiểm tra webhook
  paths.py             Đường dẫn tài nguyên và dữ liệu cục bộ
  daily_notice.py      Soạn thông báo và giao diện dòng lệnh
  sheet_webhook.py     Xác thực, xử lý yêu cầu và lưu trạng thái
  ui/                  Tổng quan, lịch, nhật ký, kết nối và giao diện QSS
  web/                 Trang quản trị dùng chung, tài khoản web và tunnel quản trị
  workbooks.py         Cấu hình giỏ hàng và mẫu Apps Script cho cả hai giao diện
  integrations/        Đọc nguồn, tải ảnh Drive và thao tác với Zalo Web
apps-script/Code.gs    Mẫu cho Google Apps Script
apps-script/ZaloPicker.gs  Menu hẹn giờ và ẩn/hiện cột đăng bài
apps-script/ZaloSidebar.gs  Menu và bảng bên cho người sửa giỏ
scripts/               Công cụ đóng gói Windows
tests/                 Kiểm thử tự động
docs/                  Hướng dẫn sử dụng, cấu hình và kiểm thử
```

**Khi cập nhật từ bản cũ**, giữ nguyên `.zalo-bot` ở gốc repo. Bản EXE tiếp tục dùng `%LOCALAPPDATA%\ZaloBot`. Hai bản có phiên đăng nhập, khóa và lịch sử riêng. Không cần cài lại trigger chỉ vì chuyển thư mục mã nguồn. Nếu có tác vụ gọi trực tiếp `daily_notice.py`, đổi thành `python -m zalo_bot.daily_notice` và chạy tại thư mục gốc.

Không đưa phiên đăng nhập, khóa webhook, token Cloudflare hay tệp cấu hình thật vào Git.
