# Zalo Bot

<!-- impeccable:product-schema 1 -->

## Platform

Máy Windows chạy bot bằng Python. Người quản lý có thể dùng bản desktop PySide6 hoặc [trang quản trị web](docs/quan-tri-web.md) qua Cloudflare Tunnel.

## Người dùng và công việc

Người đăng chọn căn và hẹn giờ trên Google Sheets. Người quản lý dùng ứng dụng Windows để kiểm tra phiên Zalo, chọn nhóm nhận cho từng nguồn, bật webhook và theo dõi kết quả.

Trên web, nhiều người quản lý dùng tài khoản riêng để vận hành chung một bot và một phiên Zalo. Mọi thay đổi cấu hình, lịch và chế độ gửi đều dùng chung. Nhật ký quản trị ghi tên người thực hiện.

## Phạm vi vận hành

Mỗi giỏ hàng tương ứng một tệp Google Sheets, ví dụ Hải Vân Bay hoặc VHGP. Người quản lý dán một liên kết cho mỗi giỏ và chọn các sheet được phép đăng từ danh sách bot quét được. Các sheet đã chọn dùng chung danh sách nhóm nhận của giỏ. Mỗi nhóm nhận cùng nội dung và ảnh. Danh sách cấp quyền dựa trên ID tệp và gid. Người quản lý có thể kiểm tra từng nhóm trước khi bật gửi thật và xem kết quả từng nhóm trong Nhật ký.

Ứng dụng dùng tiếng Việt, nền trắng, bố cục đơn giản. Quy trình đăng và hẹn giờ nằm trong [hướng dẫn sử dụng](docs/huong-dan-su-dung.md).
