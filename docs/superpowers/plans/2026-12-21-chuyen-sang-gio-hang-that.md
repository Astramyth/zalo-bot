# Kế hoạch chuyển Zalo Bot từ giỏ thử sang Google Sheets thật

**Kết luận ngày 22/12/2026 — Đủ điều kiện khảo sát chỉ đọc. Chưa đủ điều kiện chạy `setup` hoặc bật gửi trên giỏ thật.** Hai liên kết đã nhận đều là bản thử. Cần xác nhận tệp thật, tab, nhóm, quyền đăng, vị trí cột và cách mở lịch trước khi cài.

**Cảnh báo vận hành** — Máy ghi nhận **Bật gửi thật** lúc 07:59 ngày 22/12, giờ Việt Nam. Lúc 08:06, cùng một tiến trình đang nghe cổng 8765 và 8766, hai giỏ đều trỏ tới nhóm thử. Tích AG vẫn có thể gửi tin thật. Trước mọi lần thử, kiểm tra lại chế độ trên web và Apps Script theo bước 1.

> **Thực hiện** — Dùng `superpowers:executing-plans` để theo dõi từng bước. Chỉ đánh dấu hoàn tất khi đã có kết quả đối chiếu.

**Mục tiêu** — Người đăng tiếp tục soạn bài, ẩn/hiện cột và hẹn giờ như trên bản thử. Mỗi lệnh phải đi từ đúng tab đến đúng nhóm, tối đa một lần cho mỗi mã yêu cầu.

**Cách triển khai** — Mỗi tệp có menu riêng. Một dự án Apps Script do người quản lý kiểm soát tiếp nhận thao tác đăng và xử lý lịch. Bot trên Windows kiểm tra cặp ID tệp và gid của tab, rồi chọn nhóm Zalo theo ID tệp.

**Công nghệ** — Google Sheets, Apps Script, Python, SQLite, Cloudflare Tunnel, Zalo Web. Đối chiếu [phạm vi vận hành](../../../PRODUCT.md), [hướng dẫn người đăng](../../huong-dan-su-dung.md), [cài webhook](../../webhook.md) và [quản trị web](../../quan-tri-web.md).

## Kết quả đã xác minh

- [x] Ngày 22/12, mã `a8ff2ac` đạt 91/91 kiểm thử với Node.js. `--check-webhook` trả mã 0 trên cổng tạm. Chưa kiểm tra đường truyền từ Google tới webhook thật trong lần rà soát này.
- [x] Mô phỏng hai tệp, năm tab, có gid trùng giữa hai tệp. Webhook tạm từ chối năm nguồn cũ, năm yêu cầu sai chế độ và hai cặp ghép sai. Năm yêu cầu hợp lệ tạo đúng năm bản xem trước kể cả khi lặp mã. Năm lịch đặt, đổi, hủy thành công. Năm lịch khác đến hạn đều về đúng nhóm ở chế độ thử. Không gọi Drive hoặc Zalo.
- [x] Mô phỏng `Code.gs` trên năm tab chưa có cột đăng bằng Node.js. Hai lần `setup` tạo tổng cộng hai trigger chỉnh sửa và một trigger theo phút. Cột bên phải bị dịch, AI hiện lại. Khi AB của tab thứ hai có dữ liệu xung đột, tab đầu đã bị sửa. Khi thiếu trigger theo phút, `enableTestBot` ở chế độ cột vẫn có thể bật gửi.
- [x] Ngày 22/12, chức năng **Quét sheet** đọc được cả hai bản thử. Hải Vân Bay khớp 2 tab đã lưu trong 3 tab quét được, VHGP khớp 3 trong 6. Tên và gid của cả 5 tab đều khớp. Ngày 21/12 đã thấy menu **Tùy chọn đăng bài** trên cả hai bản thử, đủ tiêu đề AB–AI và đã mô phỏng 72 lần ẩn/hiện.
- [x] Lúc 08:06 ngày 22/12, cả hai kho dữ liệu không có bài `QUEUED`, `READY`, `SENDING` hay lịch `PLANNED`, `DUE`, `EXPIRED`. Bản mã nguồn chưa có lịch trong cơ sở dữ liệu. Bản EXE từng có ba lịch gửi thành công và một lịch hủy. Kiểm tra lại sát lúc chuyển.

| Tab bản thử | Hàng tiêu đề | Diện tích | Giá chưa VAT | Hình căn | Giỏ | Lượt `SENT` bản mã nguồn / EXE |
|---|---:|---|---|---|---|---|
| HVB · Độc quyền GH HVB | 4 | J/K | M | W | X | 7 / 19 |
| HVB · GHC | 4 | J/K | M | W | X | 0 / 0 |
| VHGP · GHC CĐT | 8 | H/I | J | X | V | 0 / 7 |
| VHGP · Shop CĐT | 9 | H/I | J | V | U | 6 / 8 |
| VHGP · Shop ĐQ | 9 | H/I | J | T | S | 0 / 0 |

Các cột trên chỉ là mốc cho bản thử. Web và GUI từ mã nguồn dùng `.zalo-bot/webhook.sqlite3`. Bản EXE dùng `%LOCALAPPDATA%\ZaloBot\webhook.sqlite3`. Mỗi kho có một lượt `REVIEW` cần đối soát. Các số liệu lịch sử không xác nhận độ tương thích của giỏ thật.

## Giới hạn và năm điểm phải kiểm tra

- Chỉ dùng các tệp và tab đã xác nhận. Không lấy ID, nhóm hoặc lịch của bản thử làm mặc định cho giỏ thật. Mỗi tệp dùng một nhóm cho mọi tab đã chọn.
- Tiếp tục dùng AB–AI. [Menu do `onOpen` tạo](https://developers.google.com/apps-script/guides/triggers#onopene) dành cho người có quyền sửa. Khi Editor hiện cột, người xem cũng thấy dữ liệu. Nếu cần giữ riêng nội dung, dừng và thống nhất phương án. Không tự đổi quyền chia sẻ hoặc chuyển sang [bảng bên](../../bang-ben.md).
- Quyền sửa AG quyết định ai có thể tích đăng. Mã hiện tại không kiểm tra danh sách email người tích. Nếu chỉ một số Editor được đăng, xác nhận bảo vệ AG, AI và các vùng nội dung liên quan. Tài khoản cài trigger cần sửa được AG–AI, kể cả ghi chú AH.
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

- [ ] Đối chiếu nhóm, mã căn, giờ và số ảnh của hai lượt `REVIEW` lúc 15:35 ngày 17/12 trên EXE và 09:54 ngày 21/12 trên bản mã nguồn. Cả hai đều có lượt `SENT` sau đó cho cùng căn và nhóm. Không suy ra lượt đầu đã thất bại, không tích lại.
- [ ] Thống nhất thời gian tạm ngừng tích AG và sửa AI với người đăng và quản lý web. Chờ bot rảnh, xử lý hết lịch cũ trong đúng chế độ, gỡ `SEND_LIVE` ở dự án thử, dừng webhook rồi chọn **Chạy thử**. Chạy `testWebhook` và kiểm tra **Kết nối OK · Chạy thử** cùng giờ liên hệ mới của từng tab trên web trước khi tích AG.
- [ ] Thử một dòng hợp lệ mỗi tab. Ưu tiên HVB · GHC và VHGP · Shop ĐQ chưa có lượt gửi thành công ở cả hai kho, sau đó VHGP · GHC CĐT chỉ có lịch sử ở EXE. Đối chiếu ngay bản xem trước và nhóm ở **Kết nối**, AH báo **Thử OK**, AG tự bỏ tích, không có tin Zalo.
- [ ] Trên bản thử, kiểm tra một lịch đến hạn và một lịch đổi rồi hủy cho mỗi giỏ. Đối chiếu giờ Việt Nam, AH, ghi chú lịch và trang quản trị sau lượt đồng bộ. Lịch thử đến hạn phải ra `TESTED`. Kiểm tra lại AI vì giờ có thể còn sau khi thử hoặc hủy.
- [ ] Kiểm tra riêng sự cố Shop CĐT ngày 18/12. Nhật ký ghi thiếu xác nhận lần hai, chưa xác định nguyên nhân. Dùng mô phỏng [sửa dòng khi chờ](../../../tests/schedule_harness.js) và [thay đổi dữ liệu lúc xác nhận](../../../tests/test_sheet_webhook.py) để kiểm tra bot dừng trước khi gửi. **Chạy thử** kết thúc trước bước tải ảnh và `READY → CONFIRM`.
- [ ] Thử ẩn/hiện từ một tab khác, kể cả khi các tab đang hiển thị khác nhau. Đối chiếu số tab, cột ngoài AB–AI, ô tích và lịch trước/sau. Giữ nguyên tệp còn lại. Khôi phục trạng thái hiển thị ban đầu.

## 2. Khi nhận liên kết thật, kiểm tra trước khi ghi

**Đầu vào** — Mỗi giỏ cần một liên kết, các tab được phép đăng, tên nhóm Zalo chính xác và thời điểm có thể tạm ngừng thao tác. Xác định tài khoản cài trigger và người có quyền đăng. Không yêu cầu gửi khóa hay mật khẩu qua chat.

- [ ] Ghi tên tệp, ID và gid từ từng liên kết thật. So với danh sách được phép, loại tab ẩn và tab ngoài phạm vi. [Quét sheet](../../../zalo_bot/integrations/data_sources.py) đọc danh sách khi chưa đăng nhập. Với giỏ riêng tư, kiểm tra bằng tài khoản được cấp quyền. Nếu web không quét được giỏ mới, dừng bước thêm giỏ và thử cách cấu hình được xác minh trên bản sao, giữ nguyên quyền chia sẻ.
- [ ] Kiểm tra `layout_` và `snapshot_` trong [Code.gs](../../../apps-script/Code.gs). Dò hàng 4, 8 hoặc 9 trong A–AA, B là **Phân khu**, C là **Mã căn**. Đối chiếu **Loại căn**, **DT đất + DT XD** hoặc **DT Tim + DT TT**, **Giá bán chưa VAT**, **Hình căn**, **Giỏ**. Dừng nếu thiếu hoặc trùng cột vì mã lấy tiêu đề khớp đầu tiên. Kiểm tra giá bằng giá trị số gốc và mã căn duy nhất trong tab.
- [ ] So màu nền thực tế ở C và Giỏ với chú thích. Đỏ `#ff0000`, vàng `#ffff00` và `#feff66` bị chặn. Với DT Tim, ô trắng thiếu xác nhận còn hàng phải báo **Check Admin**. Kiểm tra riêng ngày trong cột Giỏ. Không suy ra màu lạ là căn được phép đăng.
- [ ] Đối chiếu tên giỏ Hải Vân Bay. Hiện nhánh chọn phiếu của giỏ đất dựa vào chuỗi `VHHVB` trong tên tệp. Nếu tên thật khác, kiểm tra và điều chỉnh nhận diện trên mẫu thử để giữ đúng bộ phiếu, không tự đổi tên giỏ.
- [ ] Kiểm kê AB–AI và toàn bộ vùng bên phải, kể cả ô có công thức trả chuỗi rỗng, ghi chú và quy tắc nhập. Kiểm tra menu, `onOpen`, `onEdit`, trigger và vùng liên kết sẵn có. Lập bảng theo từng tab gồm **dùng lại / thêm mới / cần xử lý xung đột**, nhóm nhận và thay đổi dự kiến.

**Kiểm tra trước khi ghi trên tất cả tab** — `testWebhook` kiểm tra PING và tiêu đề nguồn. Nó không kiểm tra xung đột AB–AI, quyền ghi, nhóm Zalo hay trigger. `setup` ghi lần lượt trên toàn bộ `TARGETS`, không tự hoàn tác khi một tab phía sau gặp lỗi.

| Hiện trạng trước cài | Cách xử lý trên bản sao |
|---|---|
| Chưa có cột đăng | `setupFields_` chèn 5 cột trước AB. AB–AD cũ dịch sang AG–AI, kể cả ô phía trên hàng tiêu đề. Nếu AI sau dịch có nội dung hoặc quy tắc, `setupTime_` có thể chèn thêm một cột. Đối chiếu cả các công thức và liên kết phụ thuộc vào vị trí cột. |
| Đã có đủ AB–AI đúng mẫu | Đối chiếu từng tiêu đề và dữ liệu. Nếu cần cài lại, `setup` đặt lại quy tắc AG, xuống dòng AH, hiện và định dạng AI. Ghi nhận rồi khôi phục trạng thái ẩn mong muốn. |
| Còn mẫu cũ AB–AD | Kiểm tra hết lịch, ghi chú đang xử lý và ô tích. Thử `setupPostFields` chỉ với các tab tương thích. Kiểm tra lại AG–AI và trigger trước khi tiếp tục. |
| Chồng dữ liệu, vùng gộp, bảo vệ, bộ lọc hoặc mẫu khác | Dừng trước khi ghi. Chốt cách xử lý và thử lại trên bản sao. Không xóa nội dung để cho qua kiểm tra. |

## 3. Chuẩn bị thay đổi và thử trên bản sao

Thử với ID và gid của bản sao trong cấu hình tách biệt. Chỉ điền ID thật vào cấu hình vận hành ở bước 4. So mã đang chạy với bản đã kiểm thử. Giữ lại các hàm riêng của giỏ, kiểm tra mã gắn với bản sao trước khi mở cho Editor thử.

| Nơi thay đổi | Công việc |
|---|---|
| Google Sheets | Dùng lại cột đúng mẫu hoặc bổ sung AB tiêu đề, AC CSBH, AD ưu đãi, AE mô tả, AF liên hệ, AG đăng bài, AH trạng thái, AI hẹn giờ. Giữ nguyên các tab ngoài phạm vi. |
| [ZaloPicker.gs](../../../apps-script/ZaloPicker.gs) gắn với từng tệp | Điền `ZALO_PICKER_TABS` bằng gid **dạng số** của riêng tệp đó. Gộp menu vào một `onOpen`, giữ **Chọn ngày và giờ đăng** và **Ẩn/hiện cột AB–AI trên mọi tab đăng bài**. Không đặt khóa ở đây. |
| Dự án Apps Script riêng của quản lý | Tải `Code.gs` từ web theo danh sách đã lưu. Đối chiếu `FILE_ID`, `TAB_ID` và từng cặp trong `OTHER_TABS` với gid **dạng chuỗi**. Bật dịch vụ Sheets API tên `Sheets`. Đặt `WEBHOOK_URL` trỏ đến tên miền webhook với đường dẫn `/webhook/post`, `WEBHOOK_SECRET` khớp đúng máy. Để trống `SEND_LIVE` và `SIDEBAR_STORE`. Không chạy `setupSidebar`. |
| Máy bot | Qua **Kết nối**, lưu tab, tên và nhóm theo ID tệp. Kiểm tra `webhook-tabs.txt`, `webhook-sheet-names.json`, `webhook-groups.json` trong đúng thư mục dữ liệu. Giữ nguyên lịch sử và phiên Zalo. |

- [ ] Tách dự án nhận lệnh khỏi tệp Google Sheets dùng chung. Nếu khóa từng nằm trong dự án cho nhiều Editor, đổi khóa khi webhook đã dừng và cập nhật dự án riêng. Không sao chép các thuộc tính `SCHEDULE_ACTIVE`, `SCHEDULE_BUSY` hoặc cờ gửi từ dự án thử.
- [ ] **Xử lý nút AI trước khi đưa lên giỏ thật.** Ở `a8ff2ac`, `setupZaloButtons` thêm quy tắc ô, còn `postOnEdit` gọi `zaloAdEdit_` trong chính dự án nhận lệnh. [Google chỉ cho `getUi()` mở hộp thoại từ mã gắn với tệp đang mở](https://developers.google.com/apps-script/reference/spreadsheet/spreadsheet-app#getUi()). Mô phỏng lỗi này cho thấy ô chọn giờ bị xóa dấu tích rồi hiện thông báo mở menu. Nếu AI trống, tích AG sẽ yêu cầu đăng ngay.
- [ ] Để giữ nút như bản thử, cần bổ sung xử lý `CHỌN GIỜ` trong dự án gắn với từng tệp và loại xử lý nút trùng trong dự án riêng. Giữ đặt, đổi, hủy lịch và lệnh gửi ở dự án riêng. Chỉ chuyển sang dùng menu và nhập giờ trực tiếp thay nút khi được đồng ý. Khi đó không cài checkbox AI và kiểm tra không còn quy tắc `CHỌN GIỜ` cũ.
- [ ] Trên bản sao, bật **Chạy thử**, chạy `testWebhook` cho mọi tab, sau đó chạy `setup` hai lần. So sánh số cột và trigger, công thức, bộ lọc, định dạng, quyền và menu sau mỗi lần. Thử cài nút AI sau khi có đủ cột và đã tách xử lý nút.
- [ ] Dùng tài khoản cài và một Editor khác để mở lịch. Mỗi lần bấm chỉ mở một cửa sổ, lưu đúng dòng, chưa tạo lịch cho tới khi tích AG. Kiểm tra lại thao tác nhập giờ tay, đổi và hủy. **Dừng nếu chưa đạt**. Thử bằng Viewer để đối chiếu menu và phạm vi nội dung nhìn thấy.
- [ ] Khi Editor tích AG trên bản sao, kiểm tra lịch sử thực thi. [Google lưu ý về quyền xem dự án độc lập và quyền của người cài trigger](https://developers.google.com/apps-script/guides/triggers/installable#restrictions). Nếu thiếu quyền, dừng để rà soát cách cấp quyền và [phạm vi Script Properties](https://developers.google.com/apps-script/guides/properties). Không tự chia sẻ dự án chứa khóa.
- [ ] Kiểm tra mã trống hoặc trùng, đã bán, đang giữ chỗ, **Check Admin** và thiếu link ảnh. Mỗi ca phải dừng trước khi gửi. Thử trùng phiếu bằng hàm tải ảnh riêng và thử sửa dòng khi chờ bằng mô phỏng ở bước 1.
- [ ] Tải ảnh mẫu của từng tab vào thư mục tạm bằng [`fetch_project_photos`](../../../zalo_bot/integrations/project_photos.py), không gọi hàm gửi. Đối chiếu ảnh đúng căn đứng đầu, sau đó là các phiếu hiện có theo thứ tự TT Chuẩn, TT Sớm, 18T và Vay LSCĐ. Link trỏ thẳng đến tệp chỉ lấy một ảnh. Nếu cần phiếu, kiểm tra đúng thư mục và đủ phiếu dự kiến.
- [ ] Nếu phải sửa mã, thêm kiểm thử cho đúng mẫu vừa gặp. Chạy lại hai lệnh dưới đây. Yêu cầu toàn bộ kiểm thử đạt với Node.js và webhook cục bộ trả mã 0.

```powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest
.\.venv\Scripts\python.exe -X utf8 -m zalo_bot --check-webhook
```

## 4. Chuyển sang tệp thật ở chế độ thử

- [ ] Chỉ chuyển sau khi đạt các bước trên và đã chốt phạm vi ghi. Tạm ngừng tích AG, sửa AI và sắp xếp bảng. Đối chiếu cả ghi chú `Lịch` và `Webhook` tại AH với nhật ký. Đợi lịch cũ hoàn tất hoặc hủy theo quyết định của quản lý rồi chờ đồng bộ. Không đổi nguồn khi còn bài đang xử lý, lịch chờ, quá hạn chưa đồng bộ hoặc yêu cầu đổi/hủy chưa xong.
- [ ] Dừng webhook khi đã rảnh. Lưu bản sao riêng của bảng, mã Apps Script, danh sách trigger, cấu hình và cơ sở dữ liệu nhất quán. Ghi phiên bản đang chạy, trạng thái cột ban đầu và cách khôi phục. Không đưa bản sao hoặc khóa vào Git.
- [ ] Khi webhook tắt, gỡ nguồn thử **khỏi cấu hình bot**, giữ nguyên các tệp Google. Ngắt đúng trigger cũ của bot theo bản kiểm kê. Lưu từng giỏ thật, chỉ tích tab đã chốt. Kiểm tra phiên và nhóm khi webhook còn tắt. Tải lại `Code.gs` sau lần lưu cuối, so tập cặp ID tệp và gid ở web, `TARGETS` và menu mỗi tệp. Không giữ ID bản sao.
- [ ] Kiểm tra `SEND_LIVE` và `SIDEBAR_STORE` đều trống trong dự án nhận lệnh. Bật **Chạy thử** trên máy, chạy `testWebhook`. Mỗi tab phải có **Kết nối OK · Chạy thử** và giờ liên hệ mới dưới đúng giỏ. PING thử với chữ ký hợp lệ, đúng chế độ và cặp ID cũ phải bị bot từ chối với HTTP 403. Không tích AG để thử nguồn cũ.
- [ ] Đọc lại toàn bộ vùng sẽ ghi trên tất cả tab. Nếu khác lúc khảo sát, dừng. Dùng đúng phiên bản và trình tự đã thử trên bản sao. Chạy `setup` một lần cho danh sách đã chốt, không chạy tay `postOnEdit`. Nếu lỗi giữa chừng, tiếp tục tạm ngừng đăng, lập danh sách tab đã đổi và đối chiếu bản sao trước khi làm tiếp.
- [ ] Xác minh đúng một `postOnEdit` cho mỗi tệp và một `processSchedules` chạy mỗi phút cho cả dự án. Đối chiếu với các tài khoản từng cài vì [`getProjectTriggers()` chỉ liệt kê trigger của người hiện tại trong dự án đó](https://developers.google.com/apps-script/reference/script/script-app#getProjectTriggers()). Kiểm tra thực thi sau một lịch thử, kể cả tab ngoài tệp đầu tiên nếu có.
- [ ] Tải lại từng tệp. Dùng dòng thử đã thống nhất, AG bỏ tích, AH và AI trống, không có ghi chú hay lịch đang dùng. Thử theo bước 1 với Editor. Khi hẹn, chỉ tích AG sau khi AI hiện đúng ngày và giờ tương lai. Xác nhận không có tin Zalo, mỗi thao tác chỉ tạo một yêu cầu mới. Sau thử, dọn đúng giá trị thử, giữ lịch sử và khôi phục trạng thái ẩn đã thống nhất.

**Biên bản trước khi bật gửi** — Ghi riêng một dòng cho mỗi tab. Lưu kết quả, giờ kiểm tra và mã yêu cầu trong sổ vận hành nội bộ. Chỉ chuyển bước khi mọi tab trong danh sách đều đạt và hết lịch thử.

| Giỏ, tab và gid | Nhóm đã xác minh | Cột, quyền Editor và menu | PING, tin nháp và ảnh Drive | Đặt, đổi, hủy và đến hạn | Kết luận |
|---|---|---|---|---|---|
| Chờ liên kết thật | Chưa xác minh | Chưa kiểm tra | Chưa kiểm tra | Chưa kiểm tra | Chưa bật gửi |

## 5. Bật gửi và phương án dừng

- [ ] Báo cáo biên bản và chỉ bật gửi thật sau khi được phép. Dừng webhook thử khi rảnh. Trên web bấm **Kiểm tra phiên**, đối chiếu tài khoản rồi **Kiểm tra** từng nhóm. Dừng nếu không tìm thấy, có nhiều kết quả trùng tên hoặc chưa xác nhận đúng nhóm. Không dùng `--live-group` để khởi động.
- [ ] Kiểm tra lại trigger theo phút. Bật **Gửi thật** trên máy, đối chiếu từng cặp giỏ và nhóm rồi mới chạy `enableTestBot` bằng tài khoản cài trigger. Dù có chữ “Test”, hàm đặt `SEND_LIVE=YES` cho cả danh sách. Ở chế độ cột, hàm không xác minh tên nhóm hay trigger theo phút. Chạy lại `testWebhook` và kiểm tra **Kết nối OK · GỬI THẬT** ở từng tab trước khi cho phép thao tác.
- [ ] Theo dõi bài đầu tiên được phép đăng ở từng giỏ. Đối chiếu mã căn, giá, nhóm, chữ, ảnh, AH và nhật ký. Khi bài đầu khớp mới tiếp tục. Nếu có lịch thật, đối chiếu thêm sau lần đến hạn đầu tiên.
- [ ] Nếu sai nhóm, lệch dữ liệu, gửi lặp hoặc trạng thái không rõ, ngừng thao tác mới, xóa `SEND_LIVE`, đối chiếu bài đang xử lý và dừng webhook khi rảnh. Lệnh đã xác nhận vẫn có thể hoàn tất. Với `REVIEW` hoặc đã có chữ nhưng thiếu ảnh, kiểm tra nhóm trước khi xử lý. Không tích lại để thử vì lần tích mới sinh mã mới.
- [ ] Khôi phục cấu hình và mã theo bản đã lưu, ngắt trigger mới gây lỗi và kiểm tra lại ở chế độ thử. Chỉ hoàn tác phần cột của bot sau khi đối chiếu chỉnh sửa phát sinh. Giữ nhật ký mới, không khôi phục đè cả bảng hoặc cơ sở dữ liệu đang có giao dịch mới. Tin đã gửi không được thu hồi bằng việc phục hồi cấu hình.
