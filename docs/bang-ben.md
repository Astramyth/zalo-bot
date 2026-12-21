# Một link giỏ hàng, bảng đăng Zalo cho Editor

[Trang chủ](../README.md) · [Cách đăng một căn](huong-dan-su-dung.md) · [Cấu hình webhook](webhook.md)

Editor và chủ sở hữu chọn dòng căn rồi mở **Zalo → Đăng bài từ dòng đã chọn** trên Google Sheets bản máy tính. Viewer và Commenter mở cùng link để xem giỏ. [Google không chạy menu onOpen trong chế độ xem hoặc nhận xét](https://developers.google.com/apps-script/guides/triggers#restrictions).

**Với giỏ cũ, AB–AI vẫn còn cho tới khi người quản lý gỡ các cột đó ở bước 4.** [Ẩn cột hoặc bảo vệ vùng không bảo mật dữ liệu](https://support.google.com/docs/answer/1218656?hl=vi). Bản mới lưu nội dung tùy chọn, giờ hẹn và trạng thái trong một tệp riêng trên Drive của người cài, theo ID giỏ, tab và mã căn. Chỉ người cài cần quản lý tệp này. Không chia sẻ tệp lưu hay dự án webhook cho người xem hoặc Editor của giỏ.

## 1. Chuẩn bị

- Thử trước trên bản sao có dữ liệu mẫu. Một dự án webhook chuyển tất cả tab trong danh sách cho phép cùng lúc. Chờ hết bài đang xử lý, hủy hoặc chờ hoàn tất lịch đã đặt, kể cả lịch chạy thử. Dừng sửa AB–AI trong lúc chuyển và giữ một bản sao lưu riêng tư.
- Trong **Kết nối**, kiểm tra danh sách giỏ và tab, bật webhook ở **Chạy thử**. Lấy **Code.gs** và **ZaloSidebar.gs** từ trang quản trị web. Trên Windows dùng **Sao chép Apps Script** và **Sao chép bảng bên** lần lượt khi dán vào hai nơi dưới đây.
- Với giỏ mới, cấu hình [dịch vụ Sheets, URL và khóa](webhook.md#2-cài-apps-script-một-lần) trong dự án riêng. Bỏ qua bước cài cột bằng `setup`.

## 2. Cài trong dự án riêng tại script.google.com

1. Cập nhật [Code.gs](../apps-script/Code.gs) bằng bản do bot điền sẵn ID. Giữ nguyên `WEBHOOK_URL`, `WEBHOOK_SECRET` và dịch vụ Google Sheets API. Xóa thuộc tính `SEND_LIVE` để chạy thử.
2. Chạy `setupSidebar` bằng tài khoản quản lý có quyền sửa tất cả giỏ. Hàm kiểm tra webhook, nhập dữ liệu AB–AI của tab mới vào kho riêng, lưu ID vào `SIDEBAR_STORE` và cài đồng hồ `processSchedules`. Kiểm tra link kho trong nhật ký thực thi, đặt **Quyền truy cập chung → Bị hạn chế** và kiểm tra danh sách người có quyền. Giữ nguyên ID này khi cập nhật mã. Chạy lại chỉ khởi tạo tab chưa có trong kho.
3. Gỡ trigger `postOnEdit` của dự án cũ cho các giỏ vừa chuyển. Giữ một trigger `processSchedules`. Khi có `SIDEBAR_STORE`, bản Code.gs mới cũng tự bỏ qua thao tác tích AG cũ.
4. Chọn **Deploy → New deployment → Web app**, chạy bằng tài khoản người cài (**Execute as me**). Chọn **Anyone** để Apps Script của giỏ có thể gọi máy chủ mà không chuyển thông tin đăng nhập của Editor. Sao chép URL kết thúc bằng `/exec`. [Hướng dẫn triển khai Web App của Google](https://developers.google.com/apps-script/guides/web#deploy_a_script_as_a_web_app).

URL Web App nhận được yêu cầu từ Internet. Máy chủ chỉ xử lý tab trong danh sách cho phép khi có bằng chứng vừa ghi trên đúng tab. Bảng bên tạo mã ngẫu nhiên và ghi tạm [metadata của trang tính](https://developers.google.com/apps-script/reference/spreadsheet/sheet#addDeveloperMetadata(String,String,DeveloperMetadataVisibility)) chứa giá trị băm của yêu cầu. Máy chủ kiểm tra thời gian trong vòng 90 giây và xóa bằng chứng trước khi đọc kho riêng. Khóa webhook chỉ ở dự án riêng. Yêu cầu bị từ chối vẫn có thể tiêu tốn hạn mức Apps Script. Nếu tổ chức chặn Web App cho phép truy cập ẩn danh, chế độ này cần một cách triển khai khác.

## 3. Cài trong mỗi file giỏ hàng

1. Vào **Tiện ích mở rộng → Apps Script**. Thay mã popup Zalo cũ trong dự án gắn với giỏ bằng [ZaloSidebar.gs](../apps-script/ZaloSidebar.gs). Nếu có menu khác, giữ chúng và gộp lệnh tạo menu Zalo vào `onOpen` hiện có. Không dán Code.gs hay khóa webhook tại đây.
2. Thay `YOUR_WEB_APP_EXEC_URL` bằng URL `/exec` ở bước 2. Lưu, tải lại giỏ, chọn một ô có quyền sửa trên dòng căn, mở menu **Zalo** và cấp quyền khi Google yêu cầu. Mỗi Editor dùng tài khoản Google của mình.
3. Kiểm tra mã căn, nội dung đã chuyển, dòng trạng thái và giờ Việt Nam. Trường cũ giữ chữ đậm và màu nếu nội dung không đổi. Trường chỉnh sửa trong bảng bên dùng văn bản thuần. Giữ nguyên mã căn duy nhất trên từng tab, tránh dùng lại mã cũ cho một căn khác.

## 4. Kiểm tra và chuyển sang gửi thật

1. Đối chiếu kho riêng với giỏ gốc. Cột A của kho là mã căn, B là nội dung theo trường, C là cờ xử lý, D là kết quả, E là giờ hẹn và F là phiên bản. Kiểm tra số điện thoại có số 0 đầu, emoji và dữ liệu mẫu. Kho không sao lưu công thức, chú thích tùy ý hay bố cục giỏ.
2. Khi đã xác nhận dữ liệu, gỡ đúng **8 cột của bot từ Tiêu đề đến Hẹn giờ đăng** ở từng tab cũ. Kiểm tra trước các công thức phụ thuộc, ô gộp và dữ liệu ngoài vùng bot. Bỏ qua nếu giỏ mới chưa cài cột. Script không tự xóa dữ liệu nguồn.
3. Vào bằng tài khoản Viewer và Commenter để kiểm tra giỏ không còn cột đăng và không có menu Zalo. Vào bằng Editor, kiểm tra **Lưu nội dung**, **Chạy thử**, đặt và hủy một lịch thử. Chuyển sang dòng khác trước khi bấm đăng phải báo đổi dòng. Chế độ thử không gửi tin Zalo.
4. Chỉ khi sẵn sàng gửi thật, bật **Gửi thật** đúng nhóm trên máy bot rồi chạy `enableTestBot` trong dự án riêng. Tải lại dòng trên bảng bên để kiểm tra nhãn **Gửi thật**.

Khi đổi danh sách giỏ hoặc tab, cập nhật Code.gs, chạy lại `setupSidebar` ở chế độ thử và [cập nhật bản triển khai hiện có](https://developers.google.com/apps-script/concepts/deployments#edit_a_versioned_deployment) bằng phiên bản mới để giữ URL. Ngừng các bản triển khai cũ không còn dùng. Khi mất kết nối, đối chiếu nhật ký và nhóm trước khi thử lại để tránh gửi trùng.
