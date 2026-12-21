# Kế hoạch nâng cấp bot cho nhiều mẫu giỏ hàng Google Sheets

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Mục tiêu** — Người quản lý dán link, chọn tab, xem các cột bot nhận ra, sửa chỗ chưa rõ và xem thử một căn trước khi quyết định kết nối.

**Kiến trúc** — Windows quét ở chế độ chỉ đọc và lưu lựa chọn theo cặp `spreadsheetId + gid`. Apps Script đối chiếu lại tiêu đề và vị trí thật trên Sheet, kể cả cột ẩn, trước khi cài đặt hoặc đăng bài. Webhook tiếp tục kiểm tra chữ ký, nguồn và dữ liệu trước khi gửi.

**Công nghệ** — Python 3.10+, BeautifulSoup, PySide6, SQLite, FastAPI, Apps Script, Node.js và Playwright.

**Phạm vi** — Bản dự kiến ngày 17/12/2026, dựa trên commit `a30ab53`, [quy trình đăng bài](../../huong-dan-su-dung.md) và [cấu hình webhook](../../webhook.md). Giai đoạn đầu hỗ trợ Google Sheets. Đọc trực tiếp tệp Excel `.xlsx` hoặc tự cấp quyền Google nằm ngoài đợt này.

## Kết quả mong đợi

Ví dụ một tab mới có tiêu đề ở hàng 12, mã căn ở B, phân khu ở D, dữ liệu đã dùng đến AZ. Sau khi quét, ứng dụng hiển thị cột đã nhận diện, số dòng đọc được và lý do từng dòng bị chặn. Nếu thiếu giá trước VAT, người quản lý có thể chọn lại cột rồi xem thử. Khi được phép cài, bot đề xuất BA–BH cho tám cột đăng bài. Năm tab HVB và VHGP hiện tại tiếp tục dùng AB–AI.

| Mốc | Người dùng làm được gì | Điều kiện để chuyển bước |
|---|---|---|
| 1. Quét và đối chiếu | Xem báo cáo, sửa cột, xem tin nháp | Không ghi Sheet, không gửi Zalo |
| 2. Kết nối và hẹn giờ | Thêm tab mới, đặt cột đăng bài, hẹn và hủy lịch | Kiểm tra thành công trên bản sao |
| 3. Tùy chọn ảnh | Chọn loại phiếu theo từng tab | Tách riêng để không làm chậm hai mốc đầu |

## Ràng buộc chung

- Giữ nguyên danh sách cho phép gồm 2 file và 5 tab trong đợt thử. Chỉ thêm nguồn mô phỏng vào cấu hình thử riêng. Quét thành công không cấp quyền đăng.
- Kiểm tra trên bản clone, mặc định tắt **Gửi thật**. Chỉ dùng nhóm **TEST BOT** khi có yêu cầu gửi thử. Chưa thay đổi bảng thật.
- Giữ quyền xem và quyền sửa riêng biệt. Nguồn yêu cầu đăng nhập mà trình đọc không truy cập được phải báo rõ. Không tự đổi quyền chia sẻ.
- Giữ nguyên dữ liệu giỏ hàng, định dạng, ghi chú, ô tích và lịch đang chờ. Chưa chuyển cấu hình tab có yêu cầu đang xử lý.

## Năm tình huống cần kiểm tra kỹ

1. Giá gồm VAT, giá chiết khấu hoặc hai cột giá gần giống nhau có thể làm sai nội dung tin.
2. HTML công khai bỏ qua cột ẩn nên số thứ tự cột trên Windows có thể lệch so với Sheet.
3. Hai file có cùng gid hoặc cùng tên tab phải có cấu hình độc lập.
4. Cột trông trống nhưng chứa công thức, ghi chú, ô gộp hoặc quy tắc nhập liệu phải được giữ nguyên.
5. Sau khi đặt lịch, người dùng có thể sắp xếp lại hàng hoặc chuyển cột. Bot phải tìm lại đúng căn hoặc dừng trước khi gửi.

---

## 1. Nhận diện hàng tiêu đề và tên cột

**Tệp** — Tạo `zalo_bot/integrations/sheet_layout.py`, `tests/test_sheet_layout.py` và `tests/fixtures/sheet_layouts.json`. Sửa `zalo_bot/integrations/data_sources.py`, `zalo_bot/daily_notice.py` và `apps-script/Code.gs`.

**Giao diện** — `detect_layout(rows, overrides=None) -> LayoutResult` và `detectLayout_(rows, overrides)` cùng trả về `headerRow, columns, missing, ambiguous, areaType`. Hàng và cột trong cấu hình bắt đầu từ 1. Chỉ đổi sang chỉ số mảng khi truy cập dữ liệu.

- [ ] Thêm bộ mẫu dùng chung cho Python và Node. Kiểm tra hàng 4, 6, 8, 9, 12, 50, 51, cột B/C đảo vị trí, tiêu đề xuống dòng, hai hàng cùng phù hợp và bảng thiếu cột.

```python
def test_reordered_unit(self):
    layout = detect_layout(self.rows_at_12)
    self.assertEqual((layout.headerRow, layout.columns["unit"], layout.columns["project"]), (12, 2, 4))

def test_ambiguous_price(self):
    self.assertIn("price", detect_layout(self.two_pre_vat_prices).ambiguous)
    self.assertIn("price", detect_layout(self.only_after_vat).missing)
```

- [ ] Chạy `python -m unittest tests.test_sheet_layout -v` và xác nhận lỗi nhận diện trước khi sửa.
- [ ] Dò 50 hàng đầu theo số hàng gốc, bỏ qua hàng trang trí. Cho phép chọn hàng thủ công khi vượt giới hạn hoặc có nhiều ứng viên. Chuẩn hóa Unicode, hoa thường và khoảng trắng. Kế thừa `FIELDS`, bổ sung “Mã BĐS”, “Unit Code”, “DTĐ”, “DTXD”, “Link Drive”. Ưu tiên tên chính xác và báo trùng thay vì lấy cột đầu tiên.
- [ ] Chỉ nhận giá trước hoặc chưa VAT khi ý nghĩa rõ. Loại giá gồm VAT và giá sau chiết khấu. Giữ cách đọc tiêu đề hiện có “Giá bán chưa VAT. KPBT (Chưa trừ ưu đãi)”. Phân biệt cặp đất/xây dựng với tim tường/thông thủy.
- [ ] Cho hai trình đọc chạy cùng bộ mẫu, so sánh từng trường. Chạy lại lệnh trên và `python -m unittest tests.test_daily_notice -v`. Khi đều đạt, commit `feat: detect inventory headers and ambiguous columns`.

## 2. Báo cáo tương thích và lưu lựa chọn

**Tệp** — Sửa `zalo_bot/ui/main_window.py`, `zalo_bot/ui/webhook_dialog.py`, `zalo_bot/daily_notice.py`. Tạo `zalo_bot/integrations/layout_store.py`, `tests/test_layout_store.py`.

**Giao diện** — `save_layout(file_id, gid, layout)` và `load_layout(file_id, gid)` dùng bảng SQLite riêng trong `source-history.sqlite3`. Lưu phiên bản, tiêu đề gốc, dấu hiệu nhận biết cột, loại diện tích và quy tắc trạng thái. Không lưu khóa webhook trong cấu hình tab.

- [ ] Viết `test_same_gid_separate_files` với hai file cùng gid nhưng cột mã căn khác nhau. Kiểm tra `self.assertNotEqual(load_layout("a","42"), load_layout("b","42"))` sau khi mở lại cơ sở dữ liệu. Thêm ca chuyển tab, đổi tiêu đề và cột ẩn.
- [ ] Chạy `python -m unittest tests.test_layout_store -v` để xác nhận thiếu chức năng.
- [ ] Mở rộng **Kiểm tra nguồn** với tên trường, tiêu đề gốc, cột, giá trị mẫu, lý do thiếu hoặc trùng và ô chọn thủ công. Tách ba kết quả **Đọc được**, **Cần kiểm tra**, **Đủ điều kiện cấu hình đăng**. Liệt kê mã trùng, giá sai, thiếu ảnh, đã bán và trạng thái chưa xác định. Báo riêng trường hợp thiếu quyền đọc.
- [ ] Dùng lựa chọn đã lưu khi quét, xem trước và đọc lại trước khi gửi. Khi HTML thiếu tọa độ thật, đánh dấu cột cần đối chiếu. Không lấy thứ tự ô trong HTML làm địa chỉ ghi Sheet. Với dự án mới, yêu cầu xác nhận quy tắc màu và trạng thái giỏ trước khi cho đăng.
- [ ] Chạy lại kiểm thử lưu cấu hình và kiểm thử giao diện. Xác nhận xem thử không gọi hàm gửi, thay đổi tiêu đề làm mất trạng thái sẵn sàng. Commit `feat: preview and save inventory mappings per sheet`.

## 3. Cài cột đăng bài đúng vị trí

**Tệp** — Sửa `apps-script/Code.gs`, `zalo_bot/ui/webhook_dialog.py`, `zalo_bot/sheet_webhook.py` và `tests/test_sheet_webhook.py`. Tạo `tests/layout_harness.js`.

**Giao diện** — `resolveLayout_(sheet, config)` đối chiếu tiêu đề thật. `planPostColumns_(sheet, layout)` trả về `firstField, check, status, when, action`. Giá trị `action` là `reuse`, `append` hoặc `blocked`.

- [ ] Dùng Node mô phỏng tab đã có AB–AI, tab có dữ liệu đến AZ, vùng chứa công thức trả chuỗi rỗng, ghi chú, ô gộp, cột ẩn, vùng bảo vệ và hai cụm tiêu đề giống nhau. Với tab mới trống sau AZ, kiểm tra kết quả sau.

```js
assert.deepEqual(planPostColumns_(sheet, layout), {
  firstField: 53, check: 58, status: 59, when: 60, action: 'append'
})
```

- [ ] Chạy `node tests/layout_harness.js` để thấy ca mới lỗi trước khi đổi `Code.gs`. Bộ thử nạp trực tiếp tệp script trong repo.
- [ ] Xuất ánh xạ đã xác nhận cùng danh sách tab từ `copy_script()`. Khi cài, Apps Script đọc cả cột ẩn, xác thực lại tên, vị trí và vùng ghi theo từng tab. Nếu cần chọn lại, trả danh sách chênh lệch và dừng trước lần ghi đầu tiên. Giữ cơ chế cấp quyền, chữ ký HMAC và giới hạn theo cặp file/tab.
- [ ] Tái sử dụng cụm tám cột đúng mẫu. Với tab mới, đề xuất tám cột liên tiếp sau vùng dữ liệu, kiểm tra toàn bộ vùng dự kiến và hiển thị địa chỉ trước khi cài. Nếu có xung đột thì dừng. Chạy lại `setup` không tạo thêm cột hay trigger. Lưu địa chỉ đã chốt theo tab để script xử lý đăng và lịch cùng đọc được.
- [ ] Thay các tham chiếu cố định trong `layout_`, `setupTab_`, `snapshot_`, `postOnEdit` và phần kiểm tra lại mã căn. Chỉ xử lý sửa một ô hợp lệ. Nếu cột đã đổi kể từ lần xác nhận, yêu cầu quét lại.
- [ ] Chạy lại Node và `python -m unittest tests.test_sheet_webhook -v`. Kiểm tra tab chưa đăng ký nhận HTTP 403 và tab thứ sáu đã đăng ký trên webhook tạm nhận `TESTED`. Commit `feat: install posting controls per sheet without overwriting data`.

## 4. Dùng đúng cột khi hẹn giờ, đổi và hủy lịch

**Tệp** — Sửa `apps-script/Code.gs`, `apps-script/ZaloPicker.gs`, `zalo_bot/ui/schedule_page.py`, `tests/schedule_harness.js`, `tests/test_picker.py` và `tests/test_sheet_webhook.py`.

**Giao diện** — `zaloPickerRow_(sheet, row)` đọc địa chỉ đã xác nhận của tab. Hai dự án Apps Script riêng phải cùng đọc được cấu hình vị trí, ví dụ qua vùng có tên theo gid trên chính Sheet. Không đưa khóa vào script mở lịch.

- [ ] Viết ca `test_shifted_schedule_columns`. Ví dụ dòng 13 có mã căn ở B, cụm BA–BH phải dùng BF13 để đăng, BG13 cho trạng thái và BH13 cho giờ. Kiểm tra `self.assertIn("range=BH13", url)` khi vị trí đã được xác nhận.
- [ ] Chạy `python -m unittest tests.test_picker tests.test_sheet_webhook -v` để xác nhận ca dịch cột thất bại.
- [ ] Cập nhật menu, nút chọn giờ, lời nhắc, xử lý đến hạn, đổi giờ và hủy. Khi dòng bị sắp xếp, tìm bằng ghi chú mã lịch và đối chiếu mã căn duy nhất. Nếu không còn khớp thì dừng, không tự gửi bù.
- [ ] Nút mở Sheet trên Windows dùng cột giờ đã chốt. Với tab chưa xác định được vị trí, mở đúng tab và hiển thị mã căn để tìm. Giữ hành vi AI với năm tab cũ đã xác minh.
- [ ] Chạy lại hai bộ kiểm thử, gồm cả mở lại ứng dụng, sắp xếp dòng, lịch cũ và thao tác trùng. Commit `feat: resolve scheduling controls from the selected sheet`.

## 5. Tùy chọn ảnh theo dự án sau khi ổn định phần quét

**Tệp** — Sửa `zalo_bot/integrations/project_photos.py`, `zalo_bot/integrations/layout_store.py`, `zalo_bot/ui/main_window.py`, `zalo_bot/sheet_webhook.py`, `tests/test_daily_notice.py`.

- [ ] Thêm `test_photo_policy_per_tab` với hai tab cùng mã căn và lựa chọn khác nhau. Kiểm tra `self.assertEqual(len(default_photos), 6)` và `self.assertEqual(len(all_photos), 8)` trên bộ mẫu BE601.S11.
- [ ] Chạy `python -m unittest tests.test_daily_notice -k photo -v` và kiểm tra ca mới thất bại.
- [ ] Bổ sung `photo_policy_for(file_id, gid)` cho ba lựa chọn **Ảnh căn**, **Ảnh căn và phiếu vay**, **Tất cả ảnh**. Kế thừa mặc định hiện tại khi chưa có cấu hình. Liệt kê các tệp sẽ gửi và cho phép chọn thêm nhóm TT Chuẩn, TT Sớm, TT Giãn. Áp dụng cùng lựa chọn cho xem trước và webhook.
- [ ] Chạy lại kiểm thử với thư mục vay 50%, 70%, 80%, kỳ hạn 20T, ảnh trùng, thư mục Cũ và thư mục vay không đọc được. Commit `feat: configure Drive photo selection per sheet`.

## Nghiệm thu và quay lại bản cũ

- [ ] Chạy `.\.venv\Scripts\python.exe -m unittest -v` với Node trong PATH. Giữ đủ 54 kiểm thử tại mốc cơ sở và các ca mới. Chạy `.\.venv\Scripts\python.exe -m zalo_bot --check-webhook` và xác nhận mã thoát 0.
- [ ] Kiểm tra bằng Playwright trên 2 tab HVB và 3 tab VHGP bản clone. Đối chiếu giá trước VAT, diện tích, thứ tự ảnh, emoji, chặn dòng đã bán hoặc Check Admin, mở lịch, đổi giờ, hủy và thao tác lặp. Đối chiếu dữ liệu với bản sao trước khi thử.
- [ ] Thử bảng thứ ba mô phỏng với hàng 12 và cột BA–BH. Khi có bản clone thứ ba được phép chỉnh sửa, kiểm tra cài đặt hai lần, cột ẩn, một lần đăng thử và một lịch thử. Ghi rõ kết quả mô phỏng và kết quả trên Google Sheets riêng biệt.
- [ ] Cập nhật `docs/huong-dan-su-dung.md`, `docs/webhook.md` và `docs/kiem-thu.md`. Đóng gói vào thư mục riêng bằng `.\scripts\build-webhook.ps1 -DistPath dist\layout-preview`, kiểm tra EXE với `--check-webhook`.
- [ ] Nếu có sai lệch, tắt nhận bài trên tab thử, đối chiếu các yêu cầu đang xử lý, khôi phục EXE, script và danh sách tab đã sao lưu. Giữ nguyên lịch sử và dữ liệu Sheet. Kiểm tra lại năm tab cũ ở chế độ thử trước khi bật lại. Không đưa tab mới có vị trí cột khác vào script cũ.
