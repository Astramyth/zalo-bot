# Hướng dẫn test bot Zalo trong nhóm TEST BOT

[Trang chủ](../README.md) · [Hướng dẫn sử dụng](huong-dan-su-dung.md) · [Cấu hình webhook](webhook.md)

Bắt đầu bằng kiểm thử cục bộ. Chỉ chạy các bước gửi thật khi đã kiểm tra tên nhóm và được phép đăng vào `TEST BOT`.

## 1. Chuẩn bị và chạy kiểm thử tự động

Tạo `.venv` và cài thư viện theo [hướng dẫn cài đặt](../README.md#cài-đặt-và-chạy-từ-mã-nguồn). Mở PowerShell trong thư mục dự án rồi chạy các lệnh sau.

```powershell
.\.venv\Scripts\python.exe -m unittest -v
.\.venv\Scripts\python.exe -m zalo_bot --check-webhook
```

Các bài kiểm thử dùng dữ liệu mô phỏng. Các bước kiểm tra gửi thật bên dưới cần một tài khoản thử nghiệm đã vào nhóm `TEST BOT`.

### Kiểm tra ưu đãi và các mẫu giỏ hàng

1. Bật webhook ở chế độ chạy thử trên bản sao HVB. Thử một căn để trống AB–AF và một căn có đủ năm trường. Kiểm tra tiêu đề, CSBH, ưu đãi từ AD, mô tả và liên hệ. Đối chiếu giá theo tỷ, ba số thập phân. Với VK4-83 kiểm tra VK4-83.png đứng đầu, sau đó là TT Chuẩn, TT Sớm, 18T và Vay 70% - LSCD. Hai phiếu cuối nằm trong VAY 70%. Bỏ qua thư mục CŨ.
2. Kiểm tra GHC với một căn Bạch Vân. Đối chiếu mã căn, diện tích đất và diện tích xây dựng. Nếu thiếu link Drive, webhook phải báo thiếu ảnh.
3. Lần lượt chọn ba tab VHGP là GHC CĐT, Shop CĐT và Shop ĐQ. So sánh **DT Tim**, **DT TT**, giá bán chưa VAT và hình căn với [bảng cột](webhook.md#khi-nào-bot-nhận-được-yêu-cầu). Xác nhận các cột quà tặng không tạo dòng ưu đãi. Dòng cần Check Admin hoặc đã bán không được gửi qua webhook.
4. Trên tab Shop CĐT của VHGP, kiểm tra **BE601.S12** có hình căn đầu tiên, tiếp đến là TT Chuẩn, TT Sớm, 18T và TT Vay LSCĐ. Thử **BE601.S03** để kiểm tra thư mục dự phòng Beverly khi link gốc trống.
5. Trên GHC CĐT của VHGP, kiểm tra **OS221.07** của The Opus One có hình căn đứng đầu, sau đó là TT Chuẩn, TT Giãn, Vay 80%_15T và Vay 80%_51T. Với **S6.0517.12**, kiểm tra bot chỉ chọn hình căn khi thư mục vẫn giữ các tệp mẫu.
6. Với **BE526.05** trên GHC CĐT, dùng `fetch_project_photos` để tải thử vào thư mục tạm. Kiểm tra đủ 5 ảnh theo thứ tự Hình Căn, TT Chuẩn, TT Sớm, `Vay 70%_HTLS 0%/18 tháng.jpg` và `Vay 70%_LSCĐ.jpg`. Bỏ qua các kỳ 24, 30, 36 tháng và thư mục Cũ.
7. Trên cùng tab, kiểm tra **OS231.03** có đủ 5 ảnh kể cả khi phiếu TT Giãn ghi là `TT Gĩan.jpg`. Với **GH624.02**, kiểm tra đủ 4 ảnh theo thứ tự Hình Căn, TT Chuẩn, TT Giãn và Vay 70%.
8. Trên OS3, kiểm tra **OS327.07** có hình căn, TT Chuẩn, TT Nhanh, Vay 18T. Khi thử trên bản sao thư mục, thêm một phiếu PTG mới và xác nhận bot chọn cả phiếu đó. Truyền đúng `gid` của tab khi kiểm thử trực tiếp bằng `fetch_project_photos`.

### Kiểm tra checkbox trên bản sao HVB

Thử AB có chữ đậm **SIÊU HOT** và **VỊNH MÂY** màu đỏ trong cùng ô. Nhập `💎 Chiết khấu TTS 7,5%` vào AD, hai dòng ở AE và số điện thoại bắt đầu bằng 0 ở AF. Đối chiếu chữ và xuống dòng trong nhật ký chạy thử. Không được lặp emoji hoặc thêm nhãn liên hệ. Để trống AB và xác nhận bot dùng lại tiêu đề mặc định.

1. Làm theo [cấu hình webhook](webhook.md) ở chế độ thử. Chạy `testWebhook` và kiểm tra tên tab trong nhật ký. Dùng Node.js khi chạy bộ test ở trên để kiểm tra cả hàm `postOnEdit` mô phỏng.
2. Chọn một dòng có mã duy nhất và đủ dữ liệu. Tích một ô AG, chờ AH hiện **Thử OK** và AG tự bỏ tích. Đối chiếu tin nháp trong cửa sổ Webhook. Nhóm phải không có tin mới.
3. Nếu dùng tên miền cố định, mở lại bot, bỏ chọn Quick Tunnel và bật webhook ở chế độ thử. Chạy lại `testWebhook` với cùng URL. Nhật ký phải hiện **Kết nối OK · Chạy thử**.
4. Nếu cần kiểm tra gửi thật, làm theo [bước chuyển chế độ](webhook.md#3-khi-muốn-thử-gửi-thật-vào-nhóm-kiểm-thử) rồi tích đúng một lần. Kiểm tra số ảnh báo ở AH và nhóm có đúng một bài với đủ ảnh. Trả cả hai phía về chạy thử khi kết thúc.

## 2. Kiểm tra nguồn, nhóm nhận và nội dung

1. Để **Gửi thật** tắt. Mở **Kết nối** và chọn **Hải Vân Bay**. Đối chiếu hai sheet Độc quyền GH HVB và GHC. Chọn **VHGP** rồi kiểm tra ba sheet GHC CĐT, Shop CĐT và Shop ĐQ. Mỗi nút **Mở** phải mở đúng sheet của nguồn đang chọn.
2. Trên cấu hình thử, nhập một nhóm rồi bấm **Thêm nhóm nhận** cho cùng giỏ. Thử nhập trùng tên và kiểm tra bot chặn lưu. Nhập hai tên khác nhau, lưu rồi chuyển qua lại giữa các giỏ. Mở lại ứng dụng và kiểm tra từng tên còn đúng với giỏ. Chạy thử một bài và đối chiếu cả hai tên trong bản thử. Xóa nhóm thứ hai rồi lưu lại.
3. Đặt **TEST BOT** cho cả hai nguồn thử, bấm **Kiểm tra**, rồi bật webhook ở chế độ chạy thử. Chạy `testWebhook` trên Apps Script. Mỗi sheet phải hiện giờ nhận. Kiểm tra không có tin mới trong nhóm.
4. Chuyển nguồn trong lúc webhook đang chạy. Vẫn xem được các sheet và nhóm đã chọn. Dừng webhook trước khi thêm giỏ hoặc sửa sheet và nhóm.
5. Trên cấu hình thử, bấm **Thêm giỏ hàng** và dán một link của bản sao có nhiều tab. Kiểm tra tên giỏ, danh sách sheet và các ô chưa tích. Tích hai sheet, lưu rồi mở lại. Dán lại liên kết của tab khác trong cùng tệp. Kiểm tra bot vẫn chỉ có một giỏ cho tệp này và chỉ tích sẵn hai sheet đã lưu. Thử bỏ chọn một sheet, lưu và kiểm tra **Sao chép Apps Script** chỉ bao gồm những sheet còn được phép.

Có thể in bản xem trước từ dòng lệnh với nguồn Shop Beverly.

```powershell
.\.venv\Scripts\python.exe -m zalo_bot.daily_notice --unit BE601.S03
```

**Đạt khi** PowerShell in tin có mã `BE601.S03`, diện tích tim tường, loại hình và giá trước VAT. Ở lần đối chiếu trước, diện tích là `89,9 m²` và giá là `14.554.320.275 VNĐ`. Dùng giá đang hiển thị trong Sheet làm chuẩn nếu nguồn đã cập nhật. Lệnh này chỉ in nội dung. [Tab giỏ hàng Shop Beverly](https://docs.google.com/spreadsheets/d/1HSKmWXdJzqGq92o8DbLCwRuxS97liBIS7Se8xCh7pVA/edit?gid=1470131364#gid=1470131364)

## 3. Kiểm tra nhóm trước khi gửi (tùy chọn)

```powershell
.\.venv\Scripts\python.exe -m zalo_bot.daily_notice --check-group --group 'TEST BOT'
```

**Đạt khi** PowerShell hiện `Đã xác nhận nhóm “TEST BOT”.` Bot chạy bước này trong Chrome ẩn và chỉ mở nhóm. Nếu chương trình yêu cầu đăng nhập, chạy lệnh dưới đây, quét QR bằng tài khoản clone rồi chạy lại `--check-group`.

```powershell
.\.venv\Scripts\python.exe -m zalo_bot.daily_notice --login
```

## 4. Gửi thử một tin

Chạy sau khi đã đối chiếu nội dung ở bước 2. Tool tự xác nhận đúng nhóm Zalo trước khi gửi.

```powershell
.\.venv\Scripts\python.exe -m zalo_bot.daily_notice --send --unit BE601.S03 --group 'TEST BOT'
```

Bot tự chọn các phiếu từ Drive. Có thể truyền `--photo` cùng đường dẫn ảnh, lặp lại cờ này nếu chọn nhiều tệp trên máy. Mở nhóm trong Zalo, kiểm tra tiêu đề đậm với tên dự án màu xanh, mã căn màu đỏ, thông tin khớp bản xem trước và ảnh nằm ngay sau phần chữ.

Đối chiếu tổng số ảnh với nhật ký. Hình căn phải hiện riêng trước album phiếu của từng căn. Cờ `--all-photos` chỉ áp dụng cho nguồn ngoài VHGP và VHHVB.

## 5. Kiểm tra gửi lại thủ công (tùy chọn)

Bước này tạo thêm một bài thật. Chỉ khi cần kiểm tra đăng lặp và bước 4 báo gửi thành công, chạy lại cùng lệnh `--send` để thử gửi lại căn đó vào cùng nhóm.

**Đạt khi** PowerShell báo gửi thành công lần nữa và nhóm có thêm một tin chữ và một ảnh của `BE601.S03`.

## Xử lý khi gặp lỗi

| Hiện tượng | Cách xử lý |
| --- | --- |
| Chưa thấy phiên Zalo Web | Chạy `--login`, quét QR bằng tài khoản clone rồi thử lại `--check-group`. |
| Không tìm thấy nhóm hoặc có nhiều nhóm trùng tên | Kiểm tra tài khoản đã tham gia nhóm và kết quả tìm tên nhóm trên Zalo Web. |
| Thiếu nhóm khi bật gửi thật | Kiểm tra nhóm của từng nguồn trong **Kết nối** rồi bấm **Lưu nhóm**. |
| Nhóm đang có bản nháp | Mở nhóm và xử lý bản nháp trước khi chạy lại lệnh gửi. |
| Lượt gửi chưa được xác nhận | Mở `TEST BOT` để xem tin đã tới chưa. Một lượt gửi lại sẽ gửi cả chữ và ảnh. |

Kiểm tra tin trong nhóm ở cả hai lượt để đối chiếu số tin chữ và ảnh đã nhận.
