# Đăng từ giỏ hàng Google Sheets qua Cloudflare Tunnel

[Trang chủ](../README.md) · [Hướng dẫn sử dụng](huong-dan-su-dung.md) · [Kiểm thử](kiem-thu.md)

Một máy có thể nhận bài từ nhiều giỏ qua cùng một webhook. Mỗi file Google Sheets là một giỏ. Các tab đã chọn trong cùng file dùng chung danh sách nhóm Zalo. Bot soạn bài và tải ảnh một lần rồi gửi lần lượt tới từng nhóm. Apps Script kiểm tra trạng thái khoảng 2,5 giây một lần, tối đa khoảng 4 phút. Nếu gửi nhiều nhóm lâu hơn thời gian này, xem **Nhật ký** trên bot trước khi đăng lại.

**Giỏ dùng chung một link với người xem** có thể [chuyển sang bảng bên dành cho Editor](bang-ben.md). Khi đó kết quả nằm trong bảng bên. Các bước cài cột AB–AI, trigger chỉnh sửa và popup dưới đây chỉ dành cho giỏ dùng cột.

## Thêm giỏ hàng và chọn sheet

1. Vào **Kết nối** (**Ctrl+4**). Dừng webhook nếu đang chạy. Kiểm tra lịch chờ trước khi gỡ giỏ hoặc bỏ chọn sheet.
2. Chọn **Thêm giỏ hàng** rồi dán một liên kết Google Sheets. Dùng link chia sẻ của tệp hoặc link của bất kỳ tab nào trong tệp. Bot tự quét tên giỏ và danh sách sheet. Bạn có thể sửa tên hiển thị.
3. Tích các sheet được phép đăng và bấm **Lưu giỏ hàng**. Giỏ mới bắt đầu với mọi ô bỏ trống. Dán lại cùng tệp sẽ mở các lựa chọn đã lưu. Các tab mới tìm thấy chỉ được cấp quyền khi bạn tích và lưu.
4. Chọn và [lưu nhóm nhận](#chọn-nhóm-riêng-cho-từng-giỏ). Khi thêm hoặc bớt sheet, bật webhook ở chế độ thử, dùng **Sao chép Apps Script** để cập nhật `Code.gs` rồi chạy `setup` theo [hướng dẫn cài đặt](#2-cài-apps-script-một-lần). Kiểm tra [mẫu cột](#khi-nào-bot-nhận-được-yêu-cầu) trước khi cài. Bước quét chỉ đọc danh sách sheet.

Để sửa, chọn giỏ rồi bấm **Chọn sheet**. Bot quét lại và tích sẵn các sheet đã lưu theo ID. Bấm **Quét lại** khi thay đổi trên Google Sheets. Nếu một sheet đã lưu không xuất hiện trong kết quả, bot đánh dấu để bạn kiểm tra trước khi bỏ chọn. **Gỡ giỏ hàng** chỉ gỡ khỏi cấu hình bot, dữ liệu Google Sheets vẫn được giữ.

Bot quét được các tab Google cho phép xem qua liên kết khi chưa đăng nhập. Nếu Google yêu cầu đăng nhập hoặc mạng gặp lỗi, bot giữ cấu hình đã lưu. Không cần đổi quyền chia sẻ của giỏ đang dùng để tiếp tục chạy cấu hình cũ.

## Chọn nhóm riêng cho từng giỏ

Trong **Kết nối** (**Ctrl+4**), chọn tên nguồn để xem các sheet được phép đăng. Bấm **Mở** để kiểm tra đúng bảng tính. Bạn vẫn chuyển qua lại giữa các nguồn khi webhook chạy.

| Nguồn | Sheet được phép đăng trong cấu hình hiện tại |
| --- | --- |
| Hải Vân Bay | Độc quyền GH HVB, GHC |
| VHGP | GHC_07.11.26_CĐT, Shop_10.11.26_CĐT, Shop_10.11.26_ĐQ |

Bot đọc được danh sách cũ trong `webhook-tabs.txt` và tự gộp các tab theo ID tệp. Mỗi khi lưu giỏ, bot tự ghi các cặp ID tệp và gid được phép đăng vào tệp này. Tên giỏ và tên sheet lưu riêng trong `webhook-sheet-names.json` trên máy. Nếu đổi tên sheet trên Google, mở **Chọn sheet** rồi lưu lại để cập nhật tên hiển thị.

1. Trước khi đổi nhóm, chờ các lịch cũ của nguồn gửi xong hoặc hủy lịch và đợi đồng bộ. Lịch đang chờ giữ nguyên nhóm cũ. Hộp xác nhận gửi thật sẽ cảnh báo nếu có lịch không khớp với cấu hình mới.
2. Dừng webhook. Với mỗi nguồn, nhập đúng tên nhóm hoặc chọn trong danh sách gợi ý. Bấm **Thêm nhóm nhận** để thêm từng nhóm khác. Bấm **Kiểm tra** bên cạnh mỗi tên để tìm nhóm mà không gửi tin. Dùng **Xóa** để gỡ nhóm khỏi giỏ. Hai giỏ có thể dùng chung một nhóm. Trong cùng một giỏ, mỗi tên chỉ được xuất hiện một lần.
3. Bấm **Lưu nhóm** để lưu các lựa chọn trong `webhook-groups.json` trên máy. Đổi thứ tự liên kết vẫn giữ nhóm theo ID tệp. Bản cũ dùng nhóm chung cần chọn lại cho từng nguồn lần đầu. Khi bật webhook từ giao diện, bot cũng lưu các nhóm.
4. Đối chiếu các nhóm trong phần **Webhook**. Giữ **Gửi thật vào nhóm Zalo** tắt để chạy thử. Khi bật gửi thật, đọc lại các cặp nguồn và nhóm trước khi xác nhận. Nếu chỉ đổi nhóm thì không cần cài lại Apps Script hoặc trigger.

Nếu đã lưu chế độ nhóm riêng, tham số khởi động `--live-group` sẽ mở trang **Kết nối** để bạn kiểm tra nhóm và tự bật gửi.

## Nâng cấp để hẹn giờ

Với bảng đang dùng AB–AD để đăng bài, chờ hết lịch và lệnh đang xử lý. Cập nhật EXE, `Code.gs` và các bản `ZaloPicker.gs`, giữ nguyên danh sách tab và Script Properties. Chạy `setupPostFields` một lần để chèn 5 cột trước nút đăng. Hàm giữ các ghi chú, lịch và ô tích trong AG–AI. Chạy lại sẽ bỏ qua tab đã nâng cấp. Bảng mới dùng `setup` để thiết lập cả cột và trigger.

AI dùng văn bản dạng `dd/MM/yyyy HH:mm` theo UTC+7. Bot lưu giờ, mã căn, tab, nhóm và chế độ vào `webhook.sqlite3`. Khi có lịch, Apps Script hỏi máy bot mỗi phút. Các nút đổi giờ và hủy trên máy được đồng bộ trong lượt kiểm tra tiếp theo. Bot không tự gửi bù nếu khởi động sau giờ hẹn hoặc chưa nhận được lượt kiểm tra trong 2 phút từ giờ hẹn. Các lịch cùng đợt đã được tiếp nhận đúng giờ tiếp tục xếp hàng. Giữ nguyên ghi chú ở AH để đối chiếu lịch khi sắp xếp bảng.

Lịch chỉ chạy khi nguồn, danh sách nhóm theo đúng thứ tự và chế độ vẫn khớp lúc đặt. Nếu thêm, bớt hoặc đổi thứ tự nhóm, hãy hủy và đợi đồng bộ lịch cũ trước khi đổi, rồi đặt lại lịch cần gửi. Khi gỡ tích hợp, xóa cả trigger theo giờ và các trigger chỉnh sửa.

### Cài menu chọn ngày giờ trên Google Sheets

**Giữ vị trí cột khi cập nhật mã.** Hai mẫu mặc định dùng AB–AI. Trước khi thay mã, giữ lại cấu hình cho các tab có [vị trí cột riêng](huong-dan-su-dung.md#1-đăng-một-căn-từ-google-sheets). Cột đầu tiên tính từ 1. Trong dự án gắn với giỏ, `ZALO_PICKER_STARTS` dùng gid làm khóa. Trong dự án nhận bài, `POST_STARTS` dùng khóa `ID_tệp/gid` để phân biệt tệp thật và bản sao có trùng gid. Bản tải từ web để trống hai cấu hình này.

Với VHGP thật, GHC CĐT bắt đầu ở BI (61), Shop CĐT ở BF (58), Shop ĐQ ở BD (56). Chỉ định cùng vị trí ở cả hai dự án. Giữ lại hàm `zaloPickerEdit` trong dự án gắn với tệp nếu đã có. `setup` kiểm tra tám tiêu đề tại vị trí riêng và dừng nếu chúng chưa khớp. Khi chỉ cập nhật menu, không cần chạy `setup`.

Mỗi file Google Sheets dùng một bản [ZaloPicker.gs](../apps-script/ZaloPicker.gs) trong **Extensions → Apps Script** của chính file đó. Tạo tệp riêng, giữ nguyên các hàm đang dùng. Điền các gid dạng số vào `ZALO_PICKER_TABS`, ví dụ `[648542232, 2114237994]`. Nếu đã có `onOpen`, gộp phần tạo menu vào hàm hiện có. Với dự án chỉ chứa popup, thêm `/** @OnlyCurrentDoc */` trên cùng để giới hạn quyền bảng tính. Không đưa khóa hay URL webhook vào mã popup.

Lưu và tải lại bảng. Chọn một dòng căn, mở **Tùy chọn đăng bài → Chọn ngày và giờ đăng**. Nếu thêm vào dự án đang chạy trigger, kiểm tra quyền của tài khoản cài trigger rồi chạy `testWebhook`. Tránh cấp quyền ngoài phạm vi cần thiết. [Google hướng dẫn về hộp thoại](https://developers.google.com/apps-script/guides/dialogs) và [quyền thực thi](https://developers.google.com/apps-script/guides/services/authorization).

Popup chỉ ghi văn bản vào **HẸN GIỜ ĐĂNG**. [Chỉnh sửa bằng script không kích hoạt onEdit](https://developers.google.com/apps-script/guides/triggers). Người đăng tích **ĐĂNG BÀI** bằng tay để xác nhận lịch.

### Thêm nút ẩn/hiện cột đăng bài

Để cập nhật menu, mở **Tiện ích mở rộng → Apps Script** của từng giỏ và cập nhật tệp chứa `toggleZaloColumns` theo [ZaloPicker.gs](../apps-script/ZaloPicker.gs). Giữ nguyên `ZALO_PICKER_TABS` và các menu khác trong `onOpen`. Lưu rồi tải lại giỏ. Không cần chạy lại `setup` hay thêm trigger.

Chọn **Tùy chọn đăng bài → Ẩn/hiện cột AB–AI trên mọi tab đăng bài**. Lệnh chỉ áp dụng trong tệp đang mở, trên các tab không bị ẩn, có gid trong `ZALO_PICKER_TABS` và đủ 8 tiêu đề từ **Tiêu đề** đến **HẸN GIỜ ĐĂNG**. Nếu còn cột đang hiện trên bất kỳ tab hợp lệ nào, lệnh sẽ ẩn cả nhóm trên tất cả các tab hợp lệ. Khi tất cả đã ẩn, bấm lại để hiện. Thông báo cho biết số tab đã cập nhật và tên tab gặp lỗi, nếu có.

Mọi người cùng thấy thay đổi. Nếu muốn đặt nút ngay trên trang tính, [gán hàm cho hình vẽ](https://developers.google.com/apps-script/guides/menus#clickable_images_and_drawings_in_google_sheets) bằng tên `toggleZaloColumns` không kèm dấu ngoặc.

### Mở lịch bằng ô vuông ở AI

Trong dự án xử lý `postOnEdit`, thêm cả `ZaloPicker.gs` với danh sách gid của tất cả tab được phép mở lịch. Dùng `Code.gs` có hàm `setupZaloButtons`. Sau khi đã cài AG–AI, chạy `setupZaloButtons` một lần. Chạy lại khi bổ sung nhiều dòng mới. Không cần cài thêm trigger chỉnh sửa. Giữ menu từng file để dùng dự phòng.

Nút AI dùng quy tắc checkbox tùy chỉnh có giá trị tích là `CHỌN GIỜ`, giá trị bỏ tích là ô trống. Trigger hiện có nhận thao tác này, xóa dấu tích và mở lịch cho đúng dòng. Khi chọn xong, giờ thay cho nút. Khi người dùng xóa giờ hoặc bot gửi thành công, nút hiện lại. Hàm cài chỉ bổ sung quy tắc cho ô AI trống trên dòng có mã căn, bỏ qua công thức và quy tắc đang có.

## Khi nào bot nhận được yêu cầu?

Hàm `postOnEdit` chỉ xử lý một ô trên tab đã cấu hình khi các tiêu đề AG–AI vẫn đúng. Tích **AG dưới hàng tiêu đề** để đăng ngay nếu AI trống, hoặc đặt lịch nếu AI có giờ trong tương lai. Sửa AI khi đang hẹn để đổi giờ. Bỏ tích AG hoặc xóa giờ đang hẹn sẽ hủy lịch. Sửa giá, tích trên tab khác hoặc dán một vùng nhiều ô đều không tạo lệnh đăng.

| Mẫu giỏ | Tiêu đề | Ô đăng đầu tiên | Diện tích | Giá trước VAT | Hình căn | Giỏ |
|---|---|---|---|---|---|---|
| HVB độc quyền và GHC | 4 | AG5 | J, K | M | W | X |
| VHGP GHC CĐT | 8 | AG9 | H, I | J | X | V |
| VHGP Shop CĐT | 9 | AG10 | H, I | J | V | U |
| VHGP Shop ĐQ | 9 | AG10 | H, I | J | T | S |

Apps Script đọc tên cột của giỏ hàng, kể cả cột ẩn. AB–AF lần lượt là Tiêu đề, CSBH, Ưu đãi, Mô tả và Liên hệ. Năm trường này đều tùy chọn và được kiểm tra lại trước khi gửi. Cột AD là nguồn ưu đãi duy nhất cho bài từ webhook.

**Khi nâng cấp để giữ định dạng AB–AF**, mở bản bot mới và vào **Kết nối → Sao chép Apps Script**. Thay nội dung `Code.gs` trong dự án riêng đang chạy `postOnEdit`, giữ nguyên các tab, `ZaloPicker.gs`, Script Properties và trigger. Lưu rồi chạy `testWebhook`. Nếu danh sách tab không đổi thì không cần chạy lại `setup`. Bản script cũ chỉ chuyển văn bản, thiếu dữ liệu chữ đậm và màu chữ. Khi có thay đổi về nội dung hoặc định dạng trong lúc tải ảnh, bot dừng trước khi gửi.

```mermaid
sequenceDiagram
    participant E as Người đăng
    participant S as Google Sheets
    participant A as Apps Script
    participant B as Bot trên PC
    participant Z as Nhóm Zalo
    E->>S: Tích một ô AG
    S->>A: postOnEdit
    A->>S: Đọc dòng, ghi trạng thái vào AH
    A->>B: POST_UNIT qua Cloudflare Tunnel
    alt Chạy thử
        B-->>A: TESTED sau khi soạn nội dung
    else Gửi thật
        B->>B: Kiểm tra dữ liệu và tải ảnh
        A->>B: STATUS theo mã yêu cầu
        B-->>A: READY
        A->>S: Đọc lại dòng và checkbox
        opt Dòng còn nguyên và vẫn được tích
            A->>B: CONFIRM
            B->>Z: Gửi chữ và ảnh
            A->>B: STATUS
            B-->>A: SENT hoặc REVIEW
        end
    end
    A->>S: Ghi kết quả vào AH và bỏ tích AG
```

Bot trả kết quả qua phản hồi HTTP. Apps Script dùng cùng mã yêu cầu để hỏi trạng thái trong lúc chờ, kể cả khi chạy thử. Nếu dòng đã chuyển sang mã khác, script dừng ghi kết quả lên dòng đó. Không cần mở cổng trên router hay triển khai Apps Script thành Web App.

Bot tải trước ảnh của một bài kế tiếp, tối đa 5 ảnh cùng lúc. Bot vẫn kiểm tra lại dòng khi tới lượt, rồi gửi lần lượt từng nhóm trên cùng phiên Zalo.

Sau mỗi bài gửi thành công, mở **Nhật ký → Chi tiết** để xem thời gian từ lúc bot nhận lệnh đến khi gửi xong. **Chờ lượt** là thời gian đợi các bài trước. **Drive** là thời gian còn phải chờ ảnh và soạn tin khi tới lượt. **Chờ Sheet** đo thời gian đợi Apps Script kiểm tra lại dòng. **Zalo** gồm mở Chrome, chọn nhóm, gửi và xác nhận chữ cùng ảnh. Tổng này chưa tính thời gian chạy trigger trước khi bot nhận lệnh và thời gian cập nhật AH sau khi gửi.

## 1. Mở bot ở chế độ thử

1. Mở `ThongBaoZalo-Webhook.exe` hoặc [chạy từ mã nguồn](../README.md#cài-đặt-và-chạy-từ-mã-nguồn). Bot ghi nhớ danh sách trong `webhook-tabs.txt` khi bật webhook. Có thể điền sẵn tệp này cạnh EXE cho lần đầu sử dụng. Bot vẫn đọc `webhook-source.txt` cũ nếu chưa có danh sách.
2. [Thêm từng giỏ và chọn sheet](#thêm-giỏ-hàng-và-chọn-sheet). Nút **Sao chép Apps Script** tự điền ID file và gid của từng tab được chọn. Mỗi file chỉ cần một trigger chỉnh sửa cho tất cả các tab được phép.
3. Bỏ chọn **Gửi thật**. Chọn cách kết nối bên dưới rồi bấm **Bật webhook**.
   - **Tên miền cố định** — [Cấu hình tunnel trên máy](#5-tunnel-cố-định-cho-máy-windows) và **bỏ chọn Dùng Cloudflare Quick Tunnel**. Bot hiển thị địa chỉ cục bộ. Dùng URL HTTPS của tên miền đã cấu hình cho Apps Script.
   - **Thử nhanh** — Chọn **Dùng Cloudflare Quick Tunnel**, chờ địa chỉ dạng `https://….trycloudflare.com/webhook/post`. Khi có URL, bấm **Sao chép URL**.
4. Giữ ứng dụng chạy. Có thể chuyển về **Tổng quan**. Trong lúc đang chạy, nhóm nhận và danh sách sheet được giữ theo lúc bật. Muốn đổi thì dừng webhook và bật lại.

[Quick Tunnel của Cloudflare](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/) cấp URL tạm, không yêu cầu tên miền, tài khoản hay token Cloudflare. URL có thể đổi sau mỗi lần khởi động. Chỉ dùng để thử. Đường dẫn này công khai, mọi lệnh gửi đến bot đều cần chữ ký HMAC.

## 2. Cài Apps Script một lần

1. Mở [dự án riêng tại Apps Script](https://script.google.com/home/projects/create) bằng tài khoản có quyền sửa bản sao. Không chia sẻ quyền sửa dự án script. Người đăng cần quyền sửa AG và quyền sửa AI nếu muốn hẹn giờ. Tránh đặt khóa trong bảng tính hoặc dự án gắn với bảng tính có nhiều người cùng chỉnh sửa.
2. Bấm **Sao chép Apps Script** ở bot. Dán vào `Code.gs` của dự án và lưu. Kiểm tra `FILE_ID`, `TAB_ID` của tab đầu tiên và các cặp `["ID file", "gid"]` trong `OTHER_TABS` của [tệp mẫu](../apps-script/Code.gs).
3. Trong **Editor → Services → +**, thêm **Google Sheets API** với tên `Sheets`. Bước này cho phép [đọc thẻ Drive trong cột Hình căn](https://developers.google.com/workspace/sheets/api/guides/chips). Với dự án Google Cloud tự chọn, [bật thêm Sheets API trong Cloud Console](https://developers.google.com/apps-script/guides/services/advanced).
4. Vào **Project Settings → Script Properties → Add script property** và điền theo bảng sau. [Hướng dẫn của Google](https://developers.google.com/apps-script/guides/properties).

| Thuộc tính | Giá trị |
|---|---|
| `WEBHOOK_URL` | Tên miền cố định dùng `https://<hostname>/webhook/post`. Quick Tunnel dùng URL HTTPS đã sao chép. Không nhập `127.0.0.1` vào đây. |
| `WEBHOOK_SECRET` | Bấm **Sao chép khóa** rồi dán trong 60 giây. Khóa gồm 64 ký tự hex do bot tạo từ 32 byte ngẫu nhiên. |
| `SEND_LIVE` | Bỏ trống hoặc bỏ hẳn thuộc tính này khi thử. |

5. Quay lại **Editor**, chọn `testWebhook` rồi **Run**. Kiểm tra tài khoản và các quyền Google yêu cầu. Nhật ký cần có **Kết nối OK · Chạy thử** và đúng tên tab.
6. Chọn `setup` rồi **Run** một lần. Hàm chỉ cài khi hàng tiêu đề đúng cấu trúc và cột AG, AH từ hàng này trở xuống trống hoặc đã có đúng tiêu đề do bot tạo. Lần đầu cài trên vùng trống, hàm hiện AG và AH, tạo checkbox bên dưới tiêu đề, đặt trạng thái ở AH và cài [trình kích hoạt chỉnh sửa](https://developers.google.com/apps-script/guides/triggers/installable) dưới tài khoản cài đặt. Không cần Deploy Web App. Không chạy thủ công `postOnEdit`.
7. Trên bản sao, đối chiếu mã căn ở C và tích **AG** cùng dòng khi đã đủ dữ liệu. Chờ AH hiện **Thử OK · chưa tải ảnh, chưa gửi Zalo** và AG tự bỏ tick. Mở **Kết nối** để xem nội dung đã soạn. Dòng thiếu link ảnh sẽ báo lỗi ở AH.

Luồng thử kiểm tra mã, phân khu, diện tích, giá, trạng thái và định dạng link Drive. Bot không đăng nhập Google để tải ảnh. Khi gửi thật, ảnh Drive cần cho phép bot tải bằng link. Không cần công khai bản giỏ hàng. Chỉ nội dung dùng để soạn tin của dòng được tick, thông tin định danh và liên kết ảnh đi qua tunnel. Google cấp quyền đọc bảng tính cho tài khoản cài trigger.

## 3. Khi muốn thử gửi thật vào nhóm kiểm thử

Nếu đã thiết lập tunnel cố định, phiên Zalo, danh sách tab và Apps Script, có thể mở ứng dụng với tham số `--live-group "TEST BOT"`. Khi chưa lưu cấu hình nhóm riêng, tùy chọn này **bật gửi thật ngay** cho toàn bộ danh sách đã lưu, không mở Quick Tunnel và không hỏi lại tên nhóm. Mở ứng dụng bình thường để tự chọn chế độ trước khi bật.

1. Dừng webhook, đăng nhập Zalo, chọn **TEST BOT** ở từng nguồn trong **Kết nối** và bấm **Kiểm tra**. Đối chiếu nhóm nhận của từng giỏ. VHGP và VHHVB tự chọn phiếu theo [hướng dẫn đăng bài](huong-dan-su-dung.md#1-đăng-một-căn-từ-google-sheets).
2. Trong **Kết nối** chọn **Gửi thật**, bật lại, kiểm tra tên nhóm trước khi xác nhận. Cập nhật `WEBHOOK_URL` nếu URL đổi.
3. Trong Apps Script, chạy `enableTestBot` bằng tài khoản đã chạy `setup`. Hàm kiểm tra kết nối gửi thật trên từng tab và một trigger `postOnEdit` cho mỗi file, sau đó đặt `SEND_LIVE` thành `YES`. Nhật ký cần hiện **Kết nối OK · GỬI THẬT** và đúng tên các tab. Hàm không kiểm tra tên nhóm, nhóm nhận do máy bot quyết định. Từ đây mỗi lần editor tick là một lệnh gửi thật, không có hộp thoại xác nhận từng bài.
4. Chỉ tick một ô mỗi lần. Khi tải ảnh xong, script kiểm tra lại dòng và checkbox. Nếu dữ liệu thay đổi, bot hủy trước khi gửi. Sau khi đã xác nhận gửi, bỏ tick không thu hồi được tin.
5. Để quay về chạy thử, xóa `SEND_LIVE`, dừng webhook và bật lại với **Gửi thật** tắt. Nếu muốn gỡ tích hợp, xóa trigger `postOnEdit` trong mục **Triggers** của Apps Script và dừng webhook.

Webhook chặn màu đỏ, vàng, vàng nhạt ở mã căn hoặc cột GIỎ. Với HVB, ô GIỎ được phép trống hoặc ghi còn hàng, còn trống, đang bán. Với VHGP, màu trắng cần **Check Admin** nếu chưa có chữ xác nhận còn hàng. Ngày trong GIỎ được bỏ qua khi cả mã căn và GIỎ có màu theo chú thích có hình căn hoặc có link hình căn + PTG. Luôn kiểm tra quy ước màu trước khi chạy thật. Đừng sắp xếp hoặc sửa cấu trúc bảng trong khi đang xử lý.

## 4. Khóa, lỗi và khôi phục

- Khóa dùng để ký JSON bằng HMAC-SHA256, không gửi khóa trong payload. Bản EXE lưu khóa trong `%LOCALAPPDATA%\ZaloBot\webhook.key`. Bản mã nguồn dùng `.zalo-bot\webhook.key`. Đây là tệp cục bộ dạng văn bản, cần giới hạn quyền đọc. Không gửi qua chat, không đưa vào Git. Clipboard hiện tại được xóa sau 60 giây nếu vẫn chứa khóa. Chú ý lịch sử clipboard Windows. Để đổi khóa, dừng webhook, đổi tên tệp khóa cũ, bấm **Sao chép khóa** để tạo lại và cập nhật Script Properties. Hủy bản cũ sau khi xác nhận khóa mới.
- **401** kiểm tra khóa đúng phiên bản bot, ngày giờ máy Windows. **403** kiểm tra ID file, gid và chế độ gửi. **409** kiểm tra yêu cầu trùng hoặc thay đổi dữ liệu. **502/503** kiểm tra máy bot và địa chỉ tunnel. Nếu có **429 khi cấp URL** thì chờ trước khi thử lại hoặc dùng tunnel cố định.
- Nếu không liên lạc được, script thử lại tối đa hai lần với cùng mã yêu cầu. Khi hết lượt, kiểm tra trạng thái, mở nhóm để đối chiếu trước khi tick lại. Bot không tự gửi lại bài cũ sau khi khởi động. Nếu trigger bị Google ngắt giữa chừng, kiểm tra nhóm, chờ ít nhất 6 phút rồi bỏ tick và tick lại khi cần. Mỗi lần tick mới là một yêu cầu mới.
- SQLite lưu lịch sử trong `webhook.sqlite3` bên cạnh tệp khóa. Cùng mã yêu cầu chỉ xử lý một lần. Trạng thái `REVIEW` yêu cầu kiểm tra nhóm, nhất là khi đã gửi chữ nhưng lỗi ảnh. Thay đổi URL không cần tạo lại khóa hay chạy lại setup, chỉ cập nhật `WEBHOOK_URL` và chạy `testWebhook`.

## 5. Tunnel cố định cho máy Windows

Khi đã có tên miền quản lý trên Cloudflare, xem [tạo tunnel trong dashboard](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/get-started/create-remote-tunnel/).

1. Vào **Networking → Tunnels → Create a tunnel**, chọn Windows. Dùng lệnh cài connector do dashboard cung cấp trên máy chạy bot. Giữ kín token của connector. Token này chỉ dùng cho cloudflared, không dán vào Apps Script.
2. Tại **Routes → Add route → Published application**, chọn hostname riêng. Để trống **Path**, đặt **Service URL** là `http://127.0.0.1:8765`. Chỉ dùng cổng này cho bot.
3. Khi bật Webhook, bỏ chọn **Dùng Cloudflare Quick Tunnel**. Điền `https://<hostname>/webhook/post` vào Script Properties. Không dùng URL localhost trong Google. Kiểm tra bằng `testWebhook`.
4. Khi khởi động lại bot, kiểm tra connector còn chạy và bật webhook với Quick Tunnel tắt. URL cố định vẫn giữ nguyên. Khi chuyển sang tên miền công ty, tạo route mới trỏ về cùng dịch vụ, cập nhật `WEBHOOK_URL` rồi chạy `testWebhook` trước khi gỡ route cũ.

## 6. Kiểm tra và đóng gói

Chạy `.\.venv\Scripts\python.exe -m unittest -v`. Nếu máy có Node, bộ kiểm thử chạy cả Code.gs với dữ liệu mô phỏng. Dùng `.\scripts\build-webhook.ps1` từ gốc repo sau khi cài PyInstaller theo [README](../README.md#đóng-gói-trên-windows). Khi không có sẵn cloudflared cạnh ứng dụng, cài [cloudflared cho Windows](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/downloads/) vào PATH. Kiểm tra bản EXE bằng PowerShell mà không đăng nhập, không gửi tin và không mở tunnel công khai.

```powershell
$check = Start-Process -FilePath '.\dist\ThongBaoZalo-Webhook.exe' -ArgumentList '--check-webhook' -WindowStyle Hidden -Wait -PassThru
$check.ExitCode  # 0 là PING cục bộ thành công
```
