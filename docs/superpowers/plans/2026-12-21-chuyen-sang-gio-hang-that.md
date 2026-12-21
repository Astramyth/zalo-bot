# Kế hoạch chuyển Zalo Bot từ giỏ thử sang Google Sheets thật

> **Thực hiện** — Dùng `superpowers:executing-plans` để theo dõi từng bước. Chỉ đánh dấu hoàn tất khi đã có kết quả đối chiếu.

**Mục tiêu** — Người đăng tiếp tục soạn bài, ẩn/hiện cột và hẹn giờ như trên bản thử. Mỗi lệnh phải đi từ đúng tab đến đúng nhóm, tối đa một lần cho mỗi mã yêu cầu.

**Cách triển khai** — Mỗi tệp có menu riêng. Một dự án Apps Script do người quản lý kiểm soát tiếp nhận thao tác đăng và xử lý lịch. Bot trên Windows kiểm tra cặp ID tệp và gid của tab, rồi chọn nhóm Zalo theo ID tệp.

**Công nghệ** — Google Sheets, Apps Script, Python, SQLite, Cloudflare Tunnel, Zalo Web. Đối chiếu [phạm vi vận hành](../../../PRODUCT.md), [hướng dẫn người đăng](../../huong-dan-su-dung.md), [cài webhook](../../webhook.md) và [quản trị web](../../quan-tri-web.md).

## Kết quả kiểm tra ngày 21/12/2026

- [x] 89/89 kiểm thử tự động đạt. Lệnh `--check-webhook` trả mã 0 trên cổng tạm, chưa kiểm tra đường truyền từ Google.
- [x] Mô phỏng thay ID hai tệp, giữ nguyên năm gid trên webhook tạm. Năm nguồn cũ và năm yêu cầu sai chế độ đều bị từ chối. Năm yêu cầu mới tạo đúng năm tin nháp kể cả khi lặp lại cùng mã. Cả năm lịch mô phỏng đều đặt, đổi và hủy được.
- [x] Đã thấy menu **Tùy chọn đăng bài** trên cả hai bản thử và đủ tiêu đề AB–AI ở năm tab. Đã mô phỏng 72 lần bấm ẩn/hiện. Chưa bấm đổi cột trên bảng dùng chung trong lần kiểm tra này.
- [x] Lúc 09:44 giờ Việt Nam, cơ sở dữ liệu của bản mã nguồn không có bài đang xử lý hay lịch chờ. Năm lượt `SENT` trong ngày đều ở tab Độc quyền GH HVB. Kiểm tra lại ngay trước khi chuyển vì số liệu có thể thay đổi.

| Tab bản thử | Hàng tiêu đề | Diện tích | Giá chưa VAT | Hình căn | Giỏ | Bằng chứng gửi trong nhật ký cục bộ |
|---|---:|---|---|---|---|---|
| HVB · Độc quyền GH HVB | 4 | J/K | M | W | X | 7 lượt thành công |
| HVB · GHC | 4 | J/K | M | W | X | Chưa thấy |
| VHGP · GHC CĐT | 8 | H/I | J | X | V | Chưa thấy |
| VHGP · Shop CĐT | 9 | H/I | J | V | U | 4 lượt thành công, 1 lần dừng vì chưa xác nhận lại dữ liệu |
| VHGP · Shop ĐQ | 9 | H/I | J | T | S | Chưa thấy |

Các vị trí trên là mốc so sánh. Nhật ký `.zalo-bot/webhook.sqlite3` chỉ phản ánh bản mã nguồn trên máy này. Chưa có bản ghi hẹn giờ ở năm tab trong cơ sở dữ liệu đó. Bản EXE dùng thư mục riêng.

## Giới hạn và năm điểm phải kiểm tra

- Chỉ dùng các tệp và tab đã xác nhận. Không lấy ID, nhóm hoặc lịch của bản thử làm mặc định cho giỏ thật. Mỗi tệp dùng một nhóm cho mọi tab đã chọn.
- Tiếp tục dùng AB–AI. Ẩn cột thay đổi cách hiển thị cho mọi người. Nếu nội dung phải giữ riêng, cần thống nhất phương án trước khi ghi. Không tự đổi quyền chia sẻ hoặc chuyển sang [bảng bên](../../bang-ben.md).
- Không gửi vào nhóm thử hay nhóm chính thức khi chưa được phép. Cả máy bot và Apps Script phải ở chế độ thử trong lúc cài.

| Rủi ro | Điều kiện đạt |
|---|---|
| Tên tab giống nhau hoặc gid trùng với bản thử | Danh sách nguồn trên máy và trong Apps Script khớp từng cặp ID tệp và gid. Nguồn cũ bị từ chối. |
| Dữ liệu bị dịch khi cài cột | Đã kiểm tra cả cột ẩn, công thức, vùng gộp, bộ lọc, bảo vệ và dữ liệu bên phải. Chạy cài đặt lại trên bản sao không nhân đôi cột hay trigger. |
| Tin sai giá, trạng thái hoặc ảnh | Đối chiếu từng mẫu giỏ với dòng gốc và tải được đúng hình căn, phiếu đi kèm. Căn bị chặn không tạo bài. |
| Người đăng không mở được lịch hoặc phát sinh hai lệnh | Thử bằng tài khoản Editor trên từng tệp. Một lần chọn giờ chỉ mở một cửa sổ, một lần tích AG chỉ tạo một yêu cầu. |
| Lịch cũ hoặc kết quả chưa rõ gây gửi trùng | Đối soát lịch, nhật ký và nhóm nhận trước khi đổi nguồn hoặc thử lại. |

## 1. Chốt đợt thử

**Đối chiếu** — [Quy trình kiểm thử](../../kiem-thu.md), `tests/test_picker.py`, `tests/test_sheet_webhook.py` và `tests/schedule_harness.js`.

- [ ] Kiểm tra chế độ đang chạy, không suy ra từ tên nhóm có chữ “test”. Trước khi tích AG, xác nhận **Chạy thử** trên máy, `SEND_LIVE` để trống và `testWebhook` báo chạy thử cho đúng tab.
- [ ] Ưu tiên ba tab chưa có bằng chứng gửi. Kiểm tra một dòng hợp lệ mỗi tab. Xác nhận đúng nhóm trên bản xem trước, AH báo **Thử OK**, AG tự bỏ tích và không phát sinh tin Zalo.
- [ ] Trên bản thử, kiểm tra một lịch đến hạn và một lịch đổi rồi hủy cho mỗi giỏ. Đối chiếu giờ Việt Nam, AH, ghi chú lịch và trang quản trị. Kiểm tra lại ca Shop CĐT có dữ liệu thay đổi trước xác nhận. Khi dữ liệu thay đổi, bot phải dừng trước khi gửi.
- [ ] Thử ẩn/hiện từ một tab khác, kể cả khi các tab đang hiển thị khác nhau. Đối chiếu số tab, cột ngoài AB–AI, ô tích và lịch trước/sau. Giữ nguyên tệp còn lại. Khôi phục trạng thái hiển thị ban đầu.

## 2. Khi nhận liên kết thật, kiểm tra trước khi ghi

**Đầu vào** — Mỗi giỏ cần một liên kết, các tab được phép đăng, tên nhóm Zalo chính xác và thời điểm có thể tạm ngừng thao tác. Xác định tài khoản cài trigger và người có quyền đăng. Không yêu cầu gửi khóa hay mật khẩu qua chat.

- [ ] Ghi lại tên tệp, ID, gid, hàng tiêu đề, mã căn, phân khu, loại căn, diện tích, giá chưa VAT, hình căn và trạng thái của từng tab. Kiểm tra màu theo chú thích thực tế. Nếu bot không quét được tệp riêng tư, đối chiếu bằng tài khoản có quyền và liên kết từng tab.
- [ ] Kiểm tra `layout_` và `snapshot_` trong [Code.gs](../../../apps-script/Code.gs). Hiện mã dò hàng 4, 8 hoặc 9 trong A–AA, yêu cầu phân khu ở B và mã căn ở C. Nếu khác mẫu, ghi rõ cột sai và thử điều chỉnh trên bản sao trước khi cài.
- [ ] Đối chiếu tên giỏ Hải Vân Bay. Hiện nhánh chọn phiếu của giỏ đất dựa vào chuỗi `VHHVB` trong tên tệp. Nếu tên thật khác, kiểm tra và điều chỉnh nhận diện trên mẫu thử để giữ đúng bộ phiếu, không tự đổi tên giỏ.
- [ ] Kiểm kê AB–AI và toàn bộ vùng bên phải, kể cả ô có công thức trả chuỗi rỗng, ghi chú và quy tắc nhập. Kiểm tra menu, `onOpen`, `onEdit`, trigger và vùng liên kết sẵn có. Lập bảng theo từng tab gồm **dùng lại / thêm mới / cần xử lý xung đột**, nhóm nhận và thay đổi dự kiến.

**Điểm dừng** — Chưa chạy `setup` nếu có vùng chồng lấn, thiếu quyền, chưa rõ giá, quy tắc trạng thái hoặc nhóm nhận. Hàm này có thể chèn năm cột trước AB, định dạng lại AG–AI và xử lý lần lượt nhiều tab.

## 3. Chuẩn bị thay đổi và thử trên bản sao

Thử với ID của bản sao trong cấu hình tách biệt. Chỉ điền ID thật ở bước 4. Đối chiếu mã đang chạy với mã trong dự án, giữ lại các hàm riêng của giỏ và ghi nhận những khác biệt trước khi cập nhật.

| Nơi thay đổi | Công việc |
|---|---|
| Google Sheets | Dùng lại cột đúng mẫu hoặc bổ sung AB tiêu đề, AC CSBH, AD ưu đãi, AE mô tả, AF liên hệ, AG đăng bài, AH trạng thái, AI hẹn giờ. Giữ nguyên các tab ngoài phạm vi. |
| [ZaloPicker.gs](../../../apps-script/ZaloPicker.gs) của từng tệp | Điền `ZALO_PICKER_TABS` theo gid của tệp, gộp menu vào `onOpen` hiện có. Giữ hai mục **Chọn ngày và giờ đăng** và **Ẩn/hiện cột AB–AI trên mọi tab đăng bài**. |
| Dự án nhận lệnh | Sinh `Code.gs` theo danh sách đã chọn. Kèm `ZaloPicker.gs` để `setupZaloButtons` tạo nút AI. Đối chiếu `FILE_ID`, `TAB_ID`, `OTHER_TABS`, dịch vụ Sheets, URL webhook và khóa trong Script Properties. Để trống `SEND_LIVE`. |
| Máy bot | Qua **Kết nối**, lưu tab, tên và nhóm theo ID tệp. Kiểm tra `webhook-tabs.txt`, `webhook-sheet-names.json`, `webhook-groups.json` trong đúng thư mục dữ liệu. Giữ nguyên lịch sử và phiên Zalo. |

- [ ] Tách mã nhận lệnh khỏi bản thử Hải Vân Bay. Giữ khóa ngoài mã gắn với giỏ chung vì [Editor của tệp có thể sửa mã gắn với tệp](https://developers.google.com/apps-script/guides/collaborating). Kiểm tra việc thay khóa nếu dự án thử từng cấp quyền rộng hơn phạm vi vận hành thật.
- [ ] Kiểm tra riêng nút AI. [Google giới hạn hộp thoại vào tệp gắn với mã](https://developers.google.com/apps-script/guides/bound). Để phần mở lịch trong từng giỏ. Nếu cần, tách sự kiện `CHỌN GIỜ` khỏi `postOnEdit` dùng chung, giữ xử lý giờ nhập tay, đổi và hủy lịch. Thử bằng Editor khác người cài.
- [ ] Chạy cài đặt hai lần trên bản sao. Đối chiếu số cột và trigger, công thức, bộ lọc, định dạng, quyền và menu trước/sau. Kiểm tra mã trống hoặc trùng, đã bán, đang giữ chỗ, **Check Admin**, thiếu ảnh, trùng phiếu và sửa dòng trong khi chờ.
- [ ] Tải thử ảnh vào thư mục tạm bằng [hàm lấy ảnh của bot](../../../zalo_bot/integrations/project_photos.py), không gọi hàm gửi. Kiểm tra ảnh đúng căn đứng đầu, tiếp theo là các phiếu hiện có theo thứ tự TT Chuẩn, TT Sớm, 18T và Vay LSCĐ. Chế độ thử thông thường chỉ kiểm tra liên kết và soạn tin.
- [ ] Nếu phải sửa mã, thêm kiểm thử cho đúng mẫu vừa gặp. Chạy lại hai lệnh dưới đây. Yêu cầu toàn bộ kiểm thử đạt với Node.js và webhook cục bộ trả mã 0.

```powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest
.\.venv\Scripts\python.exe -X utf8 -m zalo_bot --check-webhook
```

## 4. Chuyển sang tệp thật ở chế độ thử

- [ ] Thống nhất thời điểm ngừng tích AG. Kiểm tra không còn bài đang xử lý. Đợi lịch cũ hoàn tất hoặc hủy theo quyết định của người quản lý rồi chờ đồng bộ. Lịch cũ giữ nguyên nguồn, nhóm và chế độ.
- [ ] Dừng webhook khi đã rảnh. Lưu bản sao riêng của bảng, mã Apps Script, danh sách trigger, cấu hình và cơ sở dữ liệu nhất quán. Ghi phiên bản đang chạy, trạng thái cột ban đầu và cách khôi phục. Không đưa bản sao hoặc khóa vào Git.
- [ ] Tách nguồn thử khỏi danh sách được phép, kiểm tra trigger cũ không còn nhận lệnh cho nguồn mới. Cấu hình đúng tệp thật trên máy và Apps Script. Chọn **Chạy thử**. Chạy `testWebhook` và đối chiếu từng tab báo **Kết nối OK · Chạy thử** trước khi cài.
- [ ] Đọc lại vùng sẽ ghi ngay trước khi cài. Nếu khác lúc khảo sát, dừng và đối chiếu lại. Áp dụng đúng phương án đã thử cho các tab đã chốt, kiểm tra sau từng tệp. Giữ nguyên liên kết gốc.
- [ ] Xác minh một `postOnEdit` cho mỗi tệp và một `processSchedules` mỗi phút cho dự án nhận lệnh. Đối chiếu với người cài cũ vì [trigger của tài khoản khác có thể không hiện trong danh sách](https://developers.google.com/apps-script/guides/triggers/installable).
- [ ] Tải lại từng tệp. Thử trên dòng đã thống nhất ở từng tab, ghi nhận nội dung, nhóm, trạng thái và kết quả hẹn giờ. Không ghi đè lịch hoặc AH đang dùng. Xác nhận nguồn thử bị từ chối, không có tin gửi và không còn lịch thử trước khi đổi chế độ.

## 5. Bật gửi và phương án dừng

- [ ] Báo cáo bảng đối chiếu từng giỏ, tab, nhóm, kết quả thử và điểm còn thiếu. Chỉ bật gửi thật sau khi được phép. Xác minh phiên Zalo và đúng một nhóm khớp tên cho mỗi giỏ. Không dùng `--live-group` để khởi động.
- [ ] Dừng webhook thử khi đã rảnh. Bật **Gửi thật** trên máy, đối chiếu lại toàn bộ danh sách, sau đó mới chạy `enableTestBot` để đặt `SEND_LIVE=YES`. Hàm này bật gửi thật cho cả danh sách và không xác minh tên nhóm. Kiểm tra `testWebhook` lại, chưa tích AG.
- [ ] Theo dõi bài đầu tiên được phép đăng ở từng giỏ. Đối chiếu mã căn, giá, nhóm, chữ, ảnh, AH và nhật ký. Khi bài đầu khớp mới tiếp tục. Nếu có lịch thật, đối chiếu thêm sau lần đến hạn đầu tiên.
- [ ] Nếu sai nhóm, lệch dữ liệu, gửi lặp hoặc trạng thái không rõ, ngừng nhận thao tác mới, tắt `SEND_LIVE`, đối chiếu bài đang xử lý và dừng webhook khi rảnh. Với `REVIEW` hoặc đã có chữ nhưng thiếu ảnh, kiểm tra nhóm trước khi xử lý. Không tích lại để thử.
- [ ] Khôi phục cấu hình và mã theo bản đã lưu, ngắt trigger mới gây lỗi và kiểm tra lại ở chế độ thử. Chỉ hoàn tác phần cột của bot sau khi đối chiếu chỉnh sửa phát sinh. Giữ nhật ký mới, không khôi phục đè cả bảng hoặc cơ sở dữ liệu đang có giao dịch mới. Tin đã gửi không được thu hồi bằng việc phục hồi cấu hình.
