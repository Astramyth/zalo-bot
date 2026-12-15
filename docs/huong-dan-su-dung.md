# Hướng dẫn sử dụng bot đăng bài Zalo

[Trang chủ](../README.md) · [Cài webhook](webhook.md) · [Kiểm thử](kiem-thu.md)

**Nếu bạn chỉ cần đăng từ Google Sheets**, làm theo mục 1 và đọc kết quả ở mục 2. Máy chạy bot do người quản lý phụ trách. Người đăng cần quyền sửa ô **ĐĂNG BÀI** trên đúng tab.

## 1. Đăng một căn từ Google Sheets

> Khi bot ở chế độ **Gửi thật**, một lần tích ô là một lệnh đăng vào nhóm đã chọn trên máy bot. Không có bước hỏi lại trên Google Sheets. Hãy xác nhận tên nhóm với người quản lý trước khi đăng.

1. Mở tab đã được cấu hình, ví dụ **Độc quyền GH HVB**. Khi thử nghiệm, dùng bản sao và nhóm **TEST BOT**.
2. Tìm mã căn ở **C**. Cùng dòng đó, đối chiếu phân khu **B**, diện tích **J/K**, giá chưa VAT **M**, ảnh Drive **W** và tình trạng **X**. Nếu chưa rõ căn còn bán hay không, hỏi người quản lý trước khi đăng.
3. Kéo sang phải đến **AB – ĐĂNG BÀI**. Tích đúng **một ô** ở dòng cần đăng. Không kéo điền hay dán hàng loạt.
4. Theo dõi **AC – TRẠNG THÁI ZALO**. Trong lúc chờ, giữ nguyên dòng và thứ tự bảng. Khi xử lý xong, ô AB thường tự bỏ tích. Đọc kết quả và giờ ở AC trước khi thao tác tiếp.

**Ví dụ** — Nếu C5 đang là `VK4-83` và đây là căn bạn muốn đăng, tích **AB5** rồi đọc **AC5**. Sau khi lọc hoặc sắp xếp, hãy tìm lại mã căn vì số dòng có thể đã đổi.

## 2. Đọc kết quả và xử lý sự cố

| Nội dung ở AC | Việc cần làm |
| --- | --- |
| Đang tiếp nhận… / Đang xử lý… / Đang gửi… | Chờ kết quả. Không tích lại hoặc sửa dòng. |
| Thử OK · chưa tải ảnh, chưa gửi Zalo | Bot đã kiểm tra dữ liệu và soạn tin nháp. Người quản lý có thể xem nội dung trong **Webhook**. |
| Đã gửi chữ và ảnh | Hoàn tất. Đối chiếu tin và ảnh trong nhóm ở lần đầu sử dụng. |
| Mã căn trống hoặc trùng | Kiểm tra mã ở C có xuất hiện đúng một lần trong tab hay không. |
| Căn đã bán hoặc đang book / Trạng thái giỏ không cho phép đăng | Dừng đăng và đối chiếu với người quản lý giỏ hàng. |
| Thiếu link ảnh / Không tải được ảnh | Kiểm tra W trỏ đến đúng tệp hoặc thư mục Drive của căn. Nhờ người quản lý kiểm tra quyền tải ảnh. |
| Dòng thay đổi. Đã hủy gửi. | Kiểm tra lại toàn bộ dòng và tình trạng căn trước khi tạo yêu cầu mới. |
| Chưa rõ kết quả / Chưa xác nhận đủ chữ và ảnh / Bot đã khởi động lại | Mở nhóm, tìm mã căn theo giờ ghi ở AC. Nếu chỉ thiếu ảnh, gửi bổ sung phần thiếu. |
| AC trống, vẫn hiện giờ cũ hoặc báo lỗi kết nối | Báo người quản lý tên tab, mã căn, số dòng, giờ thao tác và thông báo lỗi. |

**Tránh đăng trùng.** Bỏ tích không thu hồi được tin đã gửi. Tích lại tạo một yêu cầu mới, kể cả với cùng mã căn. Nếu AC bị treo, hãy kiểm tra nhóm trước. Nếu sau 6 phút vẫn chưa có kết quả, nhờ người quản lý kiểm tra lịch sử thực thi trước khi thử lại.

## 3. Mở bot đầu ngày trên máy quản lý

Nếu đây là lần cài đầu tiên, xem [thiết lập Google Sheets và Cloudflare](webhook.md). Các bước dưới đây dành cho máy đã cài xong và dùng tên miền cố định.

1. Mở `ThongBaoZalo-Webhook.exe` hoặc `Mo GUI.bat` theo cách vẫn dùng trên máy đó. Chỉ chạy một bản. Chọn **Kiểm tra phiên**. Nếu cần, chọn **Đăng nhập QR**, dùng điện thoại quét mã trên Chrome rồi kiểm tra tên tài khoản.
2. Nhập tên nhóm chính xác và bấm **Kiểm tra nhóm**. Nếu có nhiều nhóm trùng tên, xử lý tên trùng trước khi tiếp tục. Chọn **Tất cả ảnh từ Drive** nếu muốn gửi cả ảnh phụ.
3. Mở **Webhook**. Đối chiếu đường dẫn tab, bỏ chọn **Mở Cloudflare Quick Tunnel** khi dùng tên miền cố định. Kiểm tra dịch vụ Cloudflare Tunnel trên máy đang chạy.
4. Chọn chế độ theo bảng dưới, bấm **Bật webhook**. Khi gửi thật, đọc kỹ tên nhóm trong hộp xác nhận. Nếu cần đổi nhóm, nguồn hoặc tùy chọn ảnh, chờ xử lý xong rồi dừng và bật lại webhook.
5. Chạy `testWebhook` trong Apps Script để kiểm tra kết nối và chế độ. Hàm này không gửi bài. Khi đúng tên tab và chế độ, thông báo cho người đăng biết nhóm đang nhận bài.

| Chế độ | Trên máy bot | `SEND_LIVE` trong Apps Script |
| --- | --- | --- |
| Chạy thử | Bỏ chọn **Gửi thật** | Xóa thuộc tính hoặc để trống |
| Gửi vào nhóm | Chọn **Gửi thật** | `YES` viết hoa |

Có thể đóng hộp thoại **Webhook**. Giữ cửa sổ chính chạy, máy thức và có mạng trong lúc nhận bài. Khi ngừng nhận bài, báo cho người đăng, chờ các dòng gửi xong rồi bấm **Dừng webhook**. Khi mở lại ứng dụng, kiểm tra lại hai tùy chọn Quick Tunnel và Gửi thật.

## 4. Gửi thủ công từ ứng dụng Windows

Dùng khi cần xem trước hoặc chọn ảnh trên máy. **Nút Gửi thông báo có thể gửi thật dù webhook đang chạy thử.**

1. Đăng nhập và kiểm tra nhóm nhận như ở mục 3.
2. Dán URL nguồn HTTPS mà bot có thể đọc hoặc chọn lại nguồn trong lịch sử, bấm **Quét nguồn**. Xem tab **Kiểm tra nguồn** nếu thiếu trường dữ liệu.
3. Trong **Dự án**, chọn một dòng đọc được rồi bấm **Đọc căn đã chọn**. Nếu đã biết mã căn, nhập mã rồi bấm **Đọc dữ liệu**.
4. Kiểm tra mã căn, giá, diện tích và tình trạng giỏ. Chỉ điền **View** khi đã xác minh. Trạng thái giỏ ở chế độ thủ công cần người gửi tự đối chiếu.
5. Mặc định bot lấy ảnh chính. Dùng **Chọn ảnh khác** để chọn tệp trên máy hoặc **Tất cả ảnh từ Drive** để lấy thêm ảnh PNG, JPEG và WebP trong thư mục căn. Bấm **Xem trước ảnh** để kiểm tra thứ tự. Nếu có ảnh không muốn gửi, chẳng hạn ảnh phương án thanh toán, hãy chọn lại ảnh.
6. Bấm **Gửi thông báo**, đọc lại tên nhóm và nội dung rồi chọn **Gửi** hoặc **Hủy**. Kiểm tra tin chữ, ảnh chính và các ảnh phụ trong nhóm. Nếu lỗi giữa chừng, đối chiếu phần đã nhận trước khi gửi bổ sung.
