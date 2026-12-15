# Đăng từ giỏ hàng HVB qua Cloudflare Tunnel

Bản thử dành cho một tab và một nhóm trên mỗi máy. Khi không có yêu cầu, bot không quét Sheets. Chỉ trong lúc xử lý một lần tick, Apps Script kiểm tra trạng thái của mã yêu cầu đó khoảng 2,5 giây một lần, tối đa khoảng 4 phút. Cột AC giữ kết quả kể cả khi đóng hộp thoại webhook.

## 1. Mở bot ở chế độ thử

1. Giữ `ThongBaoZalo-Webhook.exe`, `cloudflared.exe` và `webhook-source.txt` cạnh nhau trong thư mục `dist`. Có thể chạy mã nguồn bằng `Mo GUI.bat` sau khi cài các gói trong requirements.txt.
2. Mở **Webhook**. So sánh URL với bản sao trên Drive, đúng tab **Độc quyền GH HVB**. Dùng URL trên thanh địa chỉ có `gid`. Nút **Sao chép Apps Script** tự điền ID file và gid từ URL này.
3. Để trống **Gửi thật**, chọn **Mở Cloudflare Quick Tunnel**, bấm **Bật webhook**. Chờ địa chỉ dạng `https://….trycloudflare.com/webhook/post`. Nếu không có URL, xem mục xử lý lỗi cuối trang.
4. Giữ ứng dụng chạy. Có thể đóng riêng hộp thoại Webhook. Trong lúc đang chạy, nhóm nhận, tab và tùy chọn ảnh được giữ theo lúc bật. Muốn đổi thì dừng webhook và bật lại.

[Quick Tunnel của Cloudflare](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/) cấp URL tạm, không yêu cầu tên miền, tài khoản hay token Cloudflare. URL có thể đổi sau mỗi lần khởi động. Chỉ dùng để thử. Đường dẫn này công khai, mọi lệnh gửi đến bot đều cần chữ ký HMAC.

## 2. Cài Apps Script một lần

1. Mở [dự án riêng tại Apps Script](https://script.google.com/home/projects/create) bằng tài khoản có quyền sửa bản sao. Không chia sẻ quyền sửa dự án script. Editor của Sheet chỉ cần quyền sửa ô AB. Tránh đặt khóa trong bảng tính hoặc dự án gắn với bảng tính có nhiều người cùng chỉnh sửa.
2. Bấm **Sao chép Apps Script** ở bot. Dán vào `Code.gs` của dự án mới và lưu. Kiểm tra hai dòng `FILE_ID`, `TAB_ID`. Nếu dùng tệp mẫu trong repo thì phải thay hai chỗ giữ chỗ thủ công.
3. Trong **Editor → Services → +**, thêm **Google Sheets API** với tên `Sheets`. Bước này cho phép [đọc thẻ Drive trong cột W](https://developers.google.com/workspace/sheets/api/guides/chips). Với dự án Google Cloud tự chọn, [bật thêm Sheets API trong Cloud Console](https://developers.google.com/apps-script/guides/services/advanced).
4. Vào **Project Settings → Script Properties → Add script property** và lưu hai thuộc tính sau. [Hướng dẫn của Google](https://developers.google.com/apps-script/guides/properties).

| Thuộc tính | Giá trị |
|---|---|
| `WEBHOOK_URL` | Bấm **Sao chép URL** trong bot, dán cả phần `/webhook/post`. Phải là HTTPS công khai. |
| `WEBHOOK_SECRET` | Bấm **Sao chép khóa** rồi dán trong 60 giây. Khóa gồm 64 ký tự hex do bot tạo từ 32 byte ngẫu nhiên. |
| `SEND_LIVE` | Bỏ trống hoặc bỏ hẳn thuộc tính này khi thử. |

5. Quay lại **Editor**, chọn `testWebhook` rồi **Run**. Kiểm tra tài khoản và các quyền Google yêu cầu. Nhật ký cần có **Kết nối OK · Chạy thử** và đúng tên tab.
6. Chọn `setup` rồi **Run** một lần. Hàm chỉ cài khi hàng 4 đúng cấu trúc và cột AB, AC trống hoặc đã có đúng tiêu đề do bot tạo. Hàm tạo checkbox từ AB5, đặt trạng thái ở AC, cài [trình kích hoạt chỉnh sửa](https://developers.google.com/apps-script/guides/triggers/installable) dưới tài khoản cài đặt. Không cần Deploy Web App. Không chạy thủ công `postOnEdit`.
7. Kiểm tra C5 trên bản sao. Nếu là **VK4-83**, tick **AB5**. Chờ AC5 hiện **Thử OK · chưa tải ảnh, chưa gửi Zalo** và AB5 tự bỏ tick. Mở Webhook để xem nội dung đã soạn. Tab GHC thiếu link ảnh sẽ báo lỗi ở AC.

Luồng thử kiểm tra mã, phân khu, diện tích, giá, trạng thái và định dạng link Drive. Bot không đăng nhập Google để tải ảnh. Khi gửi thật, ảnh Drive cần cho phép bot tải bằng link. Không cần công khai bản giỏ hàng. Chỉ nội dung dùng để soạn tin của dòng được tick, thông tin định danh và liên kết ảnh đi qua tunnel. Google cấp quyền đọc bảng tính cho tài khoản cài trigger.

## 3. Khi muốn thử gửi thật vào nhóm kiểm thử

1. Dừng webhook, đăng nhập Zalo, nhập đúng tên nhóm thử ở màn hình chính và bấm **Kiểm tra nhóm**. Kiểm tra tùy chọn **Tất cả ảnh từ Drive**.
2. Trong Webhook chọn **Gửi thật**, bật lại, kiểm tra tên nhóm trước khi xác nhận. Cập nhật `WEBHOOK_URL` nếu URL đổi.
3. Đặt `SEND_LIVE` thành đúng chữ `YES` trong Script Properties. Chạy `testWebhook` và kiểm tra nhật ký. Từ đây mỗi lần editor tick là một lệnh gửi thật, không có hộp thoại xác nhận từng bài.
4. Chỉ tick một ô mỗi lần. Khi tải ảnh xong, script kiểm tra lại dòng và checkbox. Nếu dữ liệu thay đổi, bot hủy trước khi gửi. Sau khi đã xác nhận gửi, bỏ tick không thu hồi được tin.
5. Để quay về chạy thử, xóa `SEND_LIVE`, dừng webhook và bật lại với **Gửi thật** tắt. Nếu muốn gỡ tích hợp, xóa trigger `postOnEdit` trong mục **Triggers** của Apps Script và dừng webhook.

Các cột dùng cho HVB gồm B phân khu, C mã căn, I loại, J/K diện tích, M giá trước VAT, W ảnh và X tình trạng. Màu đỏ, vàng, vàng nhạt ở C hoặc X chặn gửi. Trạng thái X chỉ chấp nhận trống, còn hàng, còn trống hoặc đang bán. **Ô X trống được hiểu là có thể đăng nếu không có màu chặn.** Kiểm tra quy ước này trước khi chạy thật. Đừng sắp xếp hoặc sửa cấu trúc bảng trong khi đang xử lý.

## 4. Khóa, lỗi và khôi phục

- Khóa dùng để ký JSON bằng HMAC-SHA256, không gửi khóa trong payload. Bản EXE lưu khóa trong `%LOCALAPPDATA%\ZaloBot\webhook.key`. Bản mã nguồn dùng `.zalo-bot\webhook.key`. Đây là tệp cục bộ dạng văn bản, cần giới hạn quyền đọc. Không gửi qua chat, không đưa vào Git. Clipboard hiện tại được xóa sau 60 giây nếu vẫn chứa khóa. Chú ý lịch sử clipboard Windows. Để đổi khóa, dừng webhook, đổi tên tệp khóa cũ, bấm **Sao chép khóa** để tạo lại và cập nhật Script Properties. Hủy bản cũ sau khi xác nhận khóa mới.
- **401** kiểm tra khóa đúng phiên bản bot, ngày giờ máy Windows. **403** kiểm tra ID file, gid và chế độ gửi. **409** kiểm tra yêu cầu trùng hoặc thay đổi dữ liệu. **502/503** kiểm tra máy bot và địa chỉ tunnel. Nếu có **429 khi cấp URL** thì chờ trước khi thử lại hoặc dùng tunnel cố định.
- Nếu không liên lạc được, script thử lại tối đa hai lần với cùng mã yêu cầu. Khi hết lượt, kiểm tra trạng thái, mở nhóm để đối chiếu trước khi tick lại. Bot không tự gửi lại bài cũ sau khi khởi động. Nếu trigger bị Google ngắt giữa chừng, kiểm tra nhóm, chờ ít nhất 6 phút rồi bỏ tick và tick lại khi cần. Mỗi lần tick mới là một yêu cầu mới.
- SQLite lưu lịch sử trong `webhook.sqlite3` bên cạnh tệp khóa. Cùng mã yêu cầu chỉ xử lý một lần. Trạng thái `REVIEW` yêu cầu kiểm tra nhóm, nhất là khi đã gửi chữ nhưng lỗi ảnh. Thay đổi URL không cần tạo lại khóa hay chạy lại setup, chỉ cập nhật `WEBHOOK_URL` và chạy `testWebhook`.

## 5. Tunnel cố định cho máy Windows

Khi đã có tên miền quản lý trên Cloudflare, xem [tạo tunnel trong dashboard](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/get-started/create-remote-tunnel/).

1. Vào **Networking → Tunnels → Create a tunnel**, chọn Windows. Dùng lệnh cài connector do dashboard cung cấp trên máy chạy bot. Giữ kín token của connector. Token này chỉ dùng cho cloudflared, không dán vào Apps Script.
2. Tại **Routes → Add route → Published application**, chọn hostname riêng. Đặt dịch vụ HTTP trỏ về `127.0.0.1:8765`. Chỉ dùng cổng này cho bot.
3. Khi bật Webhook, bỏ chọn **Mở Cloudflare Quick Tunnel**. Điền `https://<hostname>/webhook/post` vào Script Properties. Không dùng URL localhost trong Google. Kiểm tra bằng `testWebhook`.

## 6. Kiểm tra và đóng gói

Chạy `.\.venv\Scripts\python.exe -m unittest -v`. Nếu máy có Node, bộ kiểm thử chạy cả Code.gs với dữ liệu mô phỏng. Dùng `.\build-webhook.ps1` để đóng gói sau khi cài PyInstaller theo README. Khi không có sẵn cloudflared cạnh ứng dụng, cài [cloudflared cho Windows](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/downloads/) vào PATH. Kiểm tra bản EXE bằng PowerShell mà không đăng nhập, không gửi tin và không mở tunnel công khai.

```powershell
$check = Start-Process -FilePath '.\dist\ThongBaoZalo-Webhook.exe' -ArgumentList '--check-webhook' -WindowStyle Hidden -Wait -PassThru
$check.ExitCode  # 0 là PING cục bộ thành công
```
