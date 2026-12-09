# Hướng dẫn test bot Zalo trong nhóm TEST BOT

Mục tiêu là kiểm tra bot đọc Shop Beverly từ Google Sheets, lấy ảnh đúng mã căn, mở nhóm `TEST BOT` bằng tài khoản clone và gửi một tin chữ kèm một ảnh trong mỗi lượt chạy.

## 1. Chuẩn bị

Tài khoản clone cần là thành viên của nhóm `TEST BOT`. Mở PowerShell và chạy các lệnh dưới đây. Nếu đã cài thư viện ở lần trước, bạn có thể bỏ qua dòng `pip install`.

```powershell
Set-Location 'E:\project-Annhome\zalo-bot'
python -m pip install -r requirements.txt
```

## 2. Xem trước nội dung

```powershell
python daily_notice.py --unit BE601.S03
```

**Đạt khi** PowerShell in tin có mã `BE601.S03`, diện tích tim tường, loại hình và giá trước VAT. Ở lần đối chiếu trước, diện tích là `89,9 m²` và giá là `14.554.320.275 VNĐ`. Dùng giá đang hiển thị trong Sheet làm chuẩn nếu nguồn đã cập nhật. Lệnh này chỉ in nội dung. [Tab giỏ hàng Shop Beverly](https://docs.google.com/spreadsheets/d/1HSKmWXdJzqGq92o8DbLCwRuxS97liBIS7Se8xCh7pVA/edit?gid=1470131364#gid=1470131364)

## 3. Kiểm tra nhóm trước khi gửi (tùy chọn)

```powershell
python daily_notice.py --check-group
```

**Đạt khi** PowerShell hiện `Đã xác nhận nhóm “TEST BOT”.` Bot chạy bước này trong Chrome ẩn và chỉ mở nhóm. Nếu chương trình yêu cầu đăng nhập, chạy lệnh dưới đây, quét QR bằng tài khoản clone rồi chạy lại `--check-group`.

```powershell
python daily_notice.py --login
```

## 4. Gửi thử một tin

Chạy sau khi đã đối chiếu nội dung ở bước 2. Tool tự xác nhận đúng nhóm Zalo trước khi gửi.

```powershell
python daily_notice.py --send --unit BE601.S03
```

Tool tự lấy ảnh chính từ Drive. Có thể truyền `--photo` cùng đường dẫn ảnh, lặp lại cờ này nếu chọn nhiều tệp trên máy. **Đạt khi** PowerShell hiện `Đã gửi tin chữ và 1 ảnh của căn BE601.S03 vào nhóm “TEST BOT”.` Mở nhóm trong Zalo, kiểm tra tiêu đề đậm với tên dự án màu xanh, mã căn màu đỏ, thông tin khớp bản xem trước và ảnh nằm ngay sau phần chữ.

Để thử nhiều ảnh, dùng `python daily_notice.py --send --unit BE501.S01 --all-photos` hoặc bật **Tất cả ảnh từ Drive** trong GUI. Xác nhận số ảnh đã gửi trong log khớp số ảnh trong nhóm.

## 5. Kiểm tra gửi lại

Sau khi bước 4 báo gửi thành công, chạy lại cùng lệnh `--send` để thử gửi lại căn đó vào cùng nhóm.

**Đạt khi** PowerShell báo gửi thành công lần nữa và nhóm có thêm một tin chữ và một ảnh của `BE601.S03`.

## Xử lý khi gặp lỗi

| Hiện tượng | Cách xử lý |
| --- | --- |
| Chưa thấy phiên Zalo Web | Chạy `--login`, quét QR bằng tài khoản clone rồi thử lại `--check-group`. |
| Không thấy đúng một nhóm | Kiểm tra tài khoản clone đã vào nhóm, tên là `TEST BOT` và nhóm hiện trong danh sách chat. Ghim nhóm nếu cần. |
| Căn chưa đủ điều kiện gửi | Mở **Dữ liệu căn** để xem giá, diện tích và trạng thái. Nếu `GIỎ` là ngày, tool đối chiếu màu theo chú giải của Sheet. Căn đã bán, đang lock hoặc **Check Admin** chỉ hiển thị để xem. |
| Nhóm đang có bản nháp | Mở nhóm và xử lý bản nháp trước khi chạy lại lệnh gửi. |
| Lượt gửi chưa được xác nhận | Mở `TEST BOT` để xem tin đã tới chưa. Một lượt gửi lại sẽ gửi cả chữ và ảnh. |

Kiểm tra tin trong nhóm ở cả hai lượt để đối chiếu số tin chữ và ảnh đã nhận.
