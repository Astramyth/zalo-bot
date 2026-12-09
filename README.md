# Thông báo giỏ hàng Beverly qua Zalo

Bản thử đọc tab `Shop_10.11.26_CĐT` của Google Sheets Ann Home và lấy diện tích tim tường cùng giá bán trước VAT, KPBT, chưa trừ ưu đãi. Mã mặc định là `BE601.S03`. Dùng `--unit` để chọn mã khác trong cùng tab. Giá và diện tích được đọc lại ở mỗi lần chạy.

## Giao diện Windows

Mở `Mo GUI.bat` hoặc chạy `python daily_notice_gui.py`. Tool dùng một phiên Zalo đã lưu, nhóm mặc định `TEST BOT` và mã mặc định `BE601.S03`.

1. Chọn **Đăng nhập bằng QR** khi phiên hiện tại cần đăng nhập lại. Nếu cần dùng tài khoản khác, đăng xuất phiên Web trên Zalo rồi quét QR bằng tài khoản mới.
2. Nhập nhóm nhận và chọn **Kiểm tra nhóm**. Tài khoản đang đăng nhập cần là thành viên và thấy nhóm trong danh sách chat.
3. Chọn nguồn, nhập mã căn rồi chọn **Đọc dữ liệu**. Tool đọc link ảnh trên dòng của căn trong Sheet. Nếu cần thay ảnh hoặc Drive chưa cho tải, chọn **Chọn ảnh khác** để dùng tệp PNG, JPEG hoặc WebP trên máy. Thêm mô tả ngắn hoặc View nếu đã xác nhận.
4. Chọn **Gửi thông báo** và xác nhận nhóm, mã căn, tên ảnh. Tool đọc lại nguồn, đưa bản tin vào trình định dạng của Zalo Web rồi gửi ảnh ngay sau tin chữ. Nếu dữ liệu đổi, GUI hiển thị bản mới để bạn xem lại. Mỗi lượt xác nhận gửi lại cùng mã căn sẽ tạo một tin chữ và một ảnh mới.

## Xem trước

Chạy trong PowerShell từ thư mục dự án. Máy cần Python 3.10 trở lên và Google Chrome.

```powershell
python -m pip install -r requirements.txt
python daily_notice.py
```

Lệnh in nội dung ra terminal. Nếu mã căn trùng, thông tin thiếu hoặc màu trạng thái cho biết đã bán, đang lock, cần hỏi admin hay chưa nhận diện được, chương trình báo lỗi.

## Thử trên tài khoản Zalo clone

Xem [hướng dẫn kiểm thử từng bước](TEST_GUIDE.md) để đối chiếu kết quả trong PowerShell và trong nhóm Zalo.

Bot mặc định mở nhóm `TEST BOT` từ danh sách chat của tài khoản clone. Lệnh đầu mở Chrome để bạn quét QR bằng tài khoản clone, sau đó tự đóng cửa sổ và giữ phiên đăng nhập trong `.zalo-bot/`.

```powershell
python daily_notice.py --login
python daily_notice.py --check-group
python daily_notice.py --send --unit BE601.S03
```

`--check-group` chỉ mở và xác nhận nhóm. `--send` tự lấy ảnh từ Drive hoặc dùng ảnh trên máy nếu truyền `--photo 'E:\Images\BE601.S03.jpg'`. Có thể điền thêm `--description` và `--view` hoặc chỉ định nhóm bằng `--group "Tên nhóm"`. Khi Zalo báo chữ đã gửi nhưng ảnh chưa được xác nhận, kiểm tra nhóm trước khi gửi riêng ảnh thủ công. Chạy lại `--send` sẽ gửi lại cả tin chữ và ảnh.

## Chạy hằng ngày sau khi test

Trong Windows Task Scheduler, đặt lịch **Daily** theo giờ bạn chọn. Dùng đường dẫn đầy đủ của `python.exe` làm **Program/script**, dùng `daily_notice.py --send --unit BE601.S03` làm **Add arguments**, và điền thư mục dự án vào **Start in**. Chạy task bằng cùng tài khoản Windows đã đăng nhập Zalo để Chrome dùng được phiên đã lưu.

Nguồn tự động hiện tại gồm Shop Beverly và Giỏ hàng độc quyền Ann Home. Tool đọc link Drive trong cột **Hình Căn**, ưu tiên tệp **Hình Căn** trong thư mục của mã. Với Beverly, nếu link từ Sheet thiếu ảnh, tool tìm lại thư mục đúng mã trong thư viện **Shop khối đế** của dự án. Link Drive cần mở và tải được ảnh. View lấy từ nội dung bạn nhập.

## Kiểm tra mã

```powershell
python -m unittest -v
```
