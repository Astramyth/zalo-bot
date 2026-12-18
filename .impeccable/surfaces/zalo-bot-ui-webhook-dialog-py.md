---
version: 1
slug: "zalo-bot-ui-webhook-dialog-py"
primary_target: "zalo_bot/ui/webhook_dialog.py"
related_targets: ["zalo_bot/ui/main_window.py","zalo_bot/ui/main_window.qss"]
---

## Mode

Operate · Windows desktop

## Direction contract

**THESIS** Người vận hành chọn một nguồn và thấy ngay các sheet cùng nhóm nhận của nguồn đó.

**OWN-WORLD** Nền trắng, thanh điều hướng nhạt, chữ Segoe UI rõ, đường kẻ mảnh. Xanh lam chỉ hành động và lựa chọn, xanh lá xác nhận hoạt động, đỏ báo lỗi.

**STORY** Đọc tên nguồn, kiểm tra từng sheet, chọn nhóm và xác nhận trước khi gửi thật. Chuyển nguồn vẫn giữ các lựa chọn.

**FIRST VIEWPORT** Bốn mục bên trái, khu vực nguồn chiếm phần lớn bên trái của Kết nối. Các tab tên nguồn có gạch dưới, hàng sheet thẳng cột và nhóm nằm trong cùng vùng. Điều khiển webhook bên phải, nhật ký phía dưới.

**FORM** Ứng dụng quản lý Windows. seed: none (pinned) “Giao diện thì để trắng, đơn giản hóa”, “mỗi nguồn chọn một nhóm Zalo”.

**FINISH** unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
