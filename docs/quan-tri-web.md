# Quản lý chung một Zalo Bot qua web

Mỗi người quản lý dùng tài khoản web riêng. Mọi quản lý có quyền ngang nhau, bao gồm thay phiên Zalo chung, đổi nhóm nhận, bật gửi thật, sửa và hủy lịch. Chỉ cấp tài khoản cho người được phép thực hiện các thao tác này. Người đăng bài từ Google Sheets không cần tài khoản web.

## Mở web trên máy chạy bot

1. Dùng máy Windows đã [cài bot từ mã nguồn](../README.md#cài-đặt-và-chạy-từ-mã-nguồn), có Chrome và `cloudflared`. Bản web dùng hồ sơ Chrome, cấu hình, khóa và lịch sử trong `.zalo-bot` giống `Mo GUI.bat`. Bản EXE dùng thư mục khác ở `%LOCALAPPDATA%\ZaloBot`.
2. Chờ xử lý xong các bài đang gửi, dừng webhook trên bản Windows và đóng ứng dụng. Tránh chuyển lúc sắp đến giờ đăng. Chỉ mở một bản điều khiển bot.
3. Kiểm tra dịch vụ `cloudflared` đang chạy rồi mở [Mo Web.bat](../Mo%20Web.bat). Lần đầu, đặt tên quản trị không dấu và nhập hai lần mật khẩu riêng dài ít nhất 12 ký tự. Khi nhập mật khẩu, cửa sổ không hiện ký tự. Không dùng mật khẩu Zalo.
4. Nếu web chưa có khóa và bản EXE đã cấu hình cùng các tệp và sheet, cửa sổ sẽ hỏi có dùng khóa EXE không. Nhập `y` khi tiếp tục dùng Apps Script của bản EXE. Chọn `N` để tạo khóa riêng và cập nhật `WEBHOOK_SECRET` trong Apps Script. Chờ dòng **Trang quản trị** rồi mở liên kết HTTPS được cấp. Chỉ gửi liên kết cho các quản lý đã cấp tài khoản.
5. Vào **Kết nối**. Mỗi lần khởi động web, webhook đều đang tắt. Kiểm tra đúng giỏ hàng, nhóm và chế độ rồi bật lại. Người quản lý có thể đóng trình duyệt sau khi thiết lập. Giữ máy thức, có mạng và giữ cửa sổ chạy web mở.

Lưu [trang quản trị cố định](https://annhome-noti.astramyth.us) vào dấu trang. Nếu mở `Mo Web.bat` lần nữa khi web đang chạy, cửa sổ mới sẽ hiện địa chỉ quản trị. Có thể đóng cửa sổ mới mà vẫn giữ phiên đăng nhập và trạng thái webhook. Khi chuyển từ liên kết tạm, đăng nhập lại bằng tài khoản web đã có.

## Cấp và thu hồi quyền trên máy bot

Mở PowerShell tại thư mục dự án. Các lệnh này dùng được cả khi web đang chạy. Thay `lan` bằng tên người quản lý.

```powershell
# Thêm người quản lý hoặc đặt lại mật khẩu cho tài khoản đã có
.\.venv\Scripts\python.exe -m zalo_bot.web --user lan

# Xem danh sách tài khoản
.\.venv\Scripts\python.exe -m zalo_bot.web --users

# Thu hồi quyền
.\.venv\Scripts\python.exe -m zalo_bot.web --remove lan
```

Đổi mật khẩu hoặc thu hồi quyền làm các phiên cũ mất hiệu lực từ yêu cầu tiếp theo. Phiên quản trị tối đa 8 giờ và hết hiệu lực khi dừng web. Đăng xuất web không đăng xuất tài khoản Zalo chung. Tài khoản quản lý và lịch sử thao tác nằm trong `.zalo-bot\web-admin.sqlite3`. Giữ riêng thư mục dữ liệu trên máy bot.

## Kết nối và điều hành

- **Kiểm tra phiên** trước. Nếu phiên Zalo còn hiệu lực, không cần quét lại. Khi phải kết nối lại, dừng webhook và chọn **Đăng nhập QR → Mở đăng nhập**. Mở web trên máy tính và dùng điện thoại của tài khoản Zalo chung để quét. [Kiểm tra thông tin thiết bị và xác nhận trên Zalo](https://help.zalo.me/huong-dan/chuyen-muc/moi-bat-dau/cach-dang-nhap-tai-khoan-zalo-tren-may-tinh-bang/). Thao tác này đăng nhập Chrome trên máy bot. Không quét bằng Zalo cá nhân hoặc chia sẻ ảnh mã.
- Chỉ phiên web đã mở đăng nhập được xem cửa sổ đăng nhập. Lượt đăng nhập dừng sau tối đa 3 phút hoặc khi trình duyệt ngừng lấy trạng thái quá 15 giây. Nếu mã hết hạn, đóng và mở lại. Khi kết nối xong, đối chiếu tên tài khoản trước khi bật gửi thật.
- **Thêm giỏ hàng** hoặc **Chỉnh sửa** khi webhook đã tắt. Với giỏ mới, dán liên kết, bấm **Quét sheet** rồi tích các sheet được phép đăng. Sau khi đổi danh sách sheet, chọn **Tải Code.gs** và [cập nhật Apps Script](webhook.md#2-cài-apps-script-một-lần).
- **Thêm nhóm nhận** để gửi cùng bài vào nhiều nhóm, ví dụ nhóm nội bộ và nhóm F1. Mỗi dòng nhập đúng một tên, bấm **Kiểm tra** bên cạnh để tìm trên Zalo mà không gửi tin. Bấm **×** để gỡ một nhóm. Bấm **Lưu giỏ hàng** rồi kiểm tra lại danh sách. Nếu chỉ đổi nhóm, giữ nguyên Apps Script. Chờ các lịch cũ hoàn tất hoặc hủy và đợi đồng bộ trước khi đổi.
- **Tải ZaloSidebar.gs** để [chuyển phần đăng bài sang bảng bên cho Editor](bang-ben.md). Với giỏ đã chuyển, thử từ menu **Zalo** thay cho ô AG.
- **Chạy thử** với `SEND_LIVE` để trống trên Apps Script. Chạy `testWebhook` và thử một dòng trên bản sao. Xem bản thử ở **Kết nối**. Muốn gửi thật, dừng webhook, xác minh phiên Zalo và chọn **Bật gửi thật**. Đối chiếu từng cặp giỏ hàng và nhóm nhận, xác nhận rồi [chuyển chế độ Apps Script](webhook.md#3-khi-muốn-thử-gửi-thật-vào-nhóm-kiểm-thử).
- **Lịch đăng bài** cho phép đổi giờ Việt Nam và hủy các lịch đang chờ. Thao tác được đồng bộ ở lần Apps Script kiểm tra tiếp theo. Lịch cũ giữ nguyên nguồn, chế độ và nhóm. Nếu hai người cùng sửa một lịch hoặc cấu hình, người mở bản cũ cần tải lại rồi kiểm tra trước khi lưu.
- **Tổng quan** tính theo lượt đăng, mỗi lần đăng nhiều nhóm vẫn tính một lượt. **Nhật ký** liệt kê 500 lượt đăng gần nhất và 100 thao tác quản trị gần nhất. Xem kết quả từng nhóm trong cột **Chi tiết**. Nếu chỉ một số nhóm nhận được bài, [đối chiếu trước khi đăng lại](huong-dan-su-dung.md#2-đọc-kết-quả-và-xử-lý-sự-cố).
- Để tắt, chờ xử lý xong, bấm **Dừng webhook** rồi nhấn `Ctrl+C` trong cửa sổ chạy web. Nếu muốn quay lại bản Windows, mở `Mo GUI.bat` sau khi web đã dừng.

## Hai địa chỉ cùng trỏ về máy bot

| Mục đích | Cổng máy bot | Địa chỉ dùng từ xa |
| --- | --- | --- |
| Quản trị qua trình duyệt | `127.0.0.1:8766` | `https://annhome-noti.astramyth.us` |
| Google Sheets gửi yêu cầu đã ký | `127.0.0.1:8765` | `https://<tên-miền-webhook>/webhook/post` trong `WEBHOOK_URL` |

`Mo Web.bat` chạy máy chủ quản trị. Dịch vụ `cloudflared` trên Windows duy trì [tunnel cố định](webhook.md#5-tunnel-cố-định-cho-máy-windows) cho cả hai địa chỉ. Giữ nguyên route của Google Sheets và `WEBHOOK_URL` hiện có khi đổi địa chỉ quản trị.

Khi đổi tên miền, [thêm route quản trị trên Cloudflare](https://developers.cloudflare.com/tunnel/get-started/#publish-an-application) trỏ tới `http://127.0.0.1:8766`, để trống Path, giữ Host gốc rồi đổi giá trị `--origin` trong `Mo Web.bat` thành địa chỉ HTTPS tương ứng. Chỉ áp dụng bước đăng nhập Cloudflare Access cho hostname quản trị để Apps Script vẫn gọi được webhook.

Nếu cần [Quick Tunnel](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/) để thử tạm, dừng web đang chạy rồi chạy `.\.venv\Scripts\python.exe -m zalo_bot.web --quick` trong PowerShell. Liên kết tạm thay đổi sau mỗi lần chạy.

Để thử riêng trên máy, chạy `.\.venv\Scripts\python.exe -m zalo_bot.web`, mở [http://127.0.0.1:8766](http://127.0.0.1:8766). Chế độ này không khởi chạy tunnel.

## Khi nhiều dòng cùng báo sai khóa hoặc lệch đồng hồ

Nếu vừa chuyển từ EXE sang web, kiểm tra khóa dùng để ký trong Apps Script. Bản EXE đọc `%LOCALAPPDATA%\ZaloBot\webhook.key`, còn web đọc `.zalo-bot\webhook.key`. Mật khẩu quản trị và mã QR Zalo không dùng để ký yêu cầu. Giữ kín khóa.

Webhook đọc khóa khi bật. Sau khi đồng bộ khóa trên máy, vào **Kết nối → Dừng webhook**, đối chiếu nhóm rồi bật lại đúng chế độ của Apps Script. Giữ nguyên cửa sổ web và URL tunnel. Chạy `testWebhook` trong Apps Script để kiểm tra từng tab mà không gửi bài. Lỗi cũ ở AH không tự mất và bot không tự gửi lại các dòng đó.
