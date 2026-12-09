# Bot thông báo Zalo

Bot quét nguồn dữ liệu bạn nhập, đọc thông tin căn từ Google Sheets hoặc bảng HTML phù hợp và gửi thông báo kèm ảnh vào nhóm Zalo.

## Cài đặt

Cần Windows, Python 3.10 trở lên và Google Chrome. Mở PowerShell trong thư mục dự án rồi chạy:

```powershell
python -m pip install -r requirements.txt
```

## Sử dụng

Mở `Mo GUI.bat` hoặc chạy `python daily_notice_gui.py`.

1. Xem tên và trạng thái trong **Tài khoản Zalo đang dùng**. Chọn **Kiểm tra phiên** để đọc lại thông tin hoặc **Đăng nhập bằng QR** nếu chưa có phiên.
2. Nhập tên chính xác của nhóm nhận. **Kiểm tra nhóm** dùng để kiểm tra riêng. Tool tự xác nhận đúng nhóm trong mỗi lượt gửi.
3. Dán URL HTTPS và bấm **Quét nguồn**. Tab **Kiểm tra nguồn** hiển thị trường tìm được, số dòng có dữ liệu và trường thiếu. Với Google Sheets có nhiều tab, chọn đúng tab rồi nhập mã căn và bấm **Đọc dữ liệu**. Có thể dùng **Chọn ảnh khác** để lấy ảnh trên máy hoặc điền View khi nguồn thiếu.
4. Mặc định tool lấy ảnh chính. Bật **Tất cả ảnh từ Drive** để lấy các ảnh PNG, JPEG và WebP ngay trong thư mục của căn, gồm cả ảnh phương án thanh toán nếu có. Nếu nguồn trỏ đến một tệp ảnh, tool lấy tệp đó.
5. Bấm **Xem trước ảnh** để xem từng tệp theo thứ tự gửi. Kiểm tra nội dung, bấm **Gửi thông báo** rồi xác nhận. Tool gửi chữ trước rồi gửi từng ảnh vào cùng nhóm.

Để xem nội dung trong PowerShell, chạy `python daily_notice.py`. Có thể quét link bất kỳ bằng `python daily_notice.py --scan-source --source-url 'https://...'`. Dùng `--source-url` nếu cần đọc hoặc gửi theo link riêng. Thư mục Drive và trang tour có thể kiểm tra nội dung, còn bản tin cần một dòng căn có giá, diện tích, trạng thái đủ điều kiện và ảnh. Xem thêm [hướng dẫn kiểm thử](TEST_GUIDE.md).
