# Bot thông báo Zalo

Bot đọc thông tin căn từ Google Sheets và gửi thông báo kèm ảnh vào nhóm Zalo. Có hai nguồn dữ liệu: Shop Beverly và Giỏ hàng độc quyền.

## Cài đặt

Cần Windows, Python 3.10 trở lên và Google Chrome. Mở PowerShell trong thư mục dự án rồi chạy:

```powershell
python -m pip install -r requirements.txt
```

## Sử dụng

Mở `Mo GUI.bat` hoặc chạy `python daily_notice_gui.py`.

1. Chọn **Đăng nhập bằng QR** nếu chưa có phiên Zalo.
2. Nhập tên nhóm nhận rồi bấm **Kiểm tra nhóm**.
3. Chọn nguồn, nhập mã căn rồi bấm **Đọc dữ liệu**. Có thể dùng **Chọn ảnh khác** để lấy ảnh trên máy.
4. Xem trước nội dung, bấm **Gửi thông báo** rồi xác nhận.

Để xem nội dung trong PowerShell, chạy `python daily_notice.py`. Xem thêm [hướng dẫn kiểm thử](TEST_GUIDE.md).
