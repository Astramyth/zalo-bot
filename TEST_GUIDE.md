# Hướng dẫn test bot Zalo trong nhóm TEST BOT

Mục tiêu là kiểm tra bot đọc Shop Beverly từ Google Sheets, lấy ảnh đúng mã căn, mở nhóm `TEST BOT` bằng tài khoản clone và gửi một tin chữ kèm một ảnh trong mỗi lượt chạy.

## 1. Chuẩn bị và chạy kiểm thử tự động

Tạo `.venv` và cài thư viện theo [hướng dẫn cài đặt](README.md#cài-đặt-và-chạy-từ-mã-nguồn). Mở PowerShell trong thư mục dự án rồi chạy:

```powershell
.\.venv\Scripts\python.exe -m unittest -v
```

Các bài kiểm thử dùng dữ liệu mô phỏng. Các bước kiểm tra gửi thật bên dưới cần một tài khoản thử nghiệm đã vào nhóm `TEST BOT`.

## 2. Kiểm tra giao diện và xem trước nội dung

1. Mở `Mo GUI.bat`, chọn hoặc dán URL nguồn rồi bấm **Quét nguồn**.
2. Trong tab **Dự án**, đối chiếu cột **Trạng thái / lý do** với tab Sheet đang chọn. Nếu Sheet có cả căn đủ điều kiện và căn bị chặn, kiểm tra cả hai xuất hiện và căn bị chặn có lý do cụ thể.
3. Chọn căn đủ điều kiện rồi bấm **Đọc căn đã chọn**. Kiểm tra đúng mã căn trong bản xem trước, ảnh tương ứng và nhóm nhận `TEST BOT` trước khi thử gửi.

Cũng có thể in bản xem trước bằng PowerShell:

```powershell
.\.venv\Scripts\python.exe daily_notice.py --unit BE601.S03
```

**Đạt khi** PowerShell in tin có mã `BE601.S03`, diện tích tim tường, loại hình và giá trước VAT. Ở lần đối chiếu trước, diện tích là `89,9 m²` và giá là `14.554.320.275 VNĐ`. Dùng giá đang hiển thị trong Sheet làm chuẩn nếu nguồn đã cập nhật. Lệnh này chỉ in nội dung. [Tab giỏ hàng Shop Beverly](https://docs.google.com/spreadsheets/d/1HSKmWXdJzqGq92o8DbLCwRuxS97liBIS7Se8xCh7pVA/edit?gid=1470131364#gid=1470131364)

## 3. Kiểm tra nhóm trước khi gửi (tùy chọn)

```powershell
.\.venv\Scripts\python.exe daily_notice.py --check-group --group 'TEST BOT'
```

**Đạt khi** PowerShell hiện `Đã xác nhận nhóm “TEST BOT”.` Bot chạy bước này trong Chrome ẩn và chỉ mở nhóm. Nếu chương trình yêu cầu đăng nhập, chạy lệnh dưới đây, quét QR bằng tài khoản clone rồi chạy lại `--check-group`.

```powershell
.\.venv\Scripts\python.exe daily_notice.py --login
```

## 4. Gửi thử một tin

Chạy sau khi đã đối chiếu nội dung ở bước 2. Tool tự xác nhận đúng nhóm Zalo trước khi gửi.

```powershell
.\.venv\Scripts\python.exe daily_notice.py --send --unit BE601.S03 --group 'TEST BOT'
```

Tool tự lấy ảnh chính từ Drive. Có thể truyền `--photo` cùng đường dẫn ảnh, lặp lại cờ này nếu chọn nhiều tệp trên máy. **Đạt khi** PowerShell hiện `Đã gửi tin chữ và 1 ảnh của căn BE601.S03 vào nhóm “TEST BOT”.` Mở nhóm trong Zalo, kiểm tra tiêu đề đậm với tên dự án màu xanh, mã căn màu đỏ, thông tin khớp bản xem trước và ảnh nằm ngay sau phần chữ.

Để thử nhiều ảnh, dùng `.\.venv\Scripts\python.exe daily_notice.py --send --unit BE501.S01 --group 'TEST BOT' --all-photos` hoặc bật **Tất cả ảnh từ Drive** trong GUI. Xác nhận số ảnh đã gửi trong log khớp số ảnh trong nhóm.

## 5. Kiểm tra gửi lại

Sau khi bước 4 báo gửi thành công, chạy lại cùng lệnh `--send` để thử gửi lại căn đó vào cùng nhóm.

**Đạt khi** PowerShell báo gửi thành công lần nữa và nhóm có thêm một tin chữ và một ảnh của `BE601.S03`.

## Xử lý khi gặp lỗi

| Hiện tượng | Cách xử lý |
| --- | --- |
| Chưa thấy phiên Zalo Web | Chạy `--login`, quét QR bằng tài khoản clone rồi thử lại `--check-group`. |
| Không thấy đúng một nhóm | Kiểm tra tài khoản clone đã vào nhóm, tên là `TEST BOT` và nhóm hiện trong danh sách chat. Ghim nhóm nếu cần. |
| Căn chưa đủ điều kiện gửi | Xem cột **Trạng thái / lý do** trong tab **Dự án**. Nếu `GIỎ` là ngày, tool đối chiếu màu theo chú giải của Sheet. |
| Nhóm đang có bản nháp | Mở nhóm và xử lý bản nháp trước khi chạy lại lệnh gửi. |
| Lượt gửi chưa được xác nhận | Mở `TEST BOT` để xem tin đã tới chưa. Một lượt gửi lại sẽ gửi cả chữ và ảnh. |

Kiểm tra tin trong nhóm ở cả hai lượt để đối chiếu số tin chữ và ảnh đã nhận.
