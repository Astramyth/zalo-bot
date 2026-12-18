---
name: Zalo Bot
description: Ứng dụng Windows quản lý nguồn Google Sheets và nhóm nhận thông báo Zalo.
colors:
  primary: "#175BD3"
  surface: "#FFFFFF"
  rail: "#F7F9FC"
  ink: "#19263B"
  muted: "#56667C"
  line: "#DCE3ED"
  selected: "#E5EFFF"
  mint: "#087750"
  coral: "#BF303A"
  amber: "#935510"
  lilac: "#5452A3"
typography:
  headline: {fontFamily: "Segoe UI", fontSize: "26px", fontWeight: 700}
  title: {fontFamily: "Segoe UI", fontSize: "17px", fontWeight: 600}
  body: {fontFamily: "Segoe UI", fontSize: "13px", fontWeight: 400}
  label: {fontFamily: "Segoe UI", fontSize: "14px", fontWeight: 600}
  small: {fontFamily: "Segoe UI", fontSize: "12px", fontWeight: 400}
  metric: {fontFamily: "Segoe UI", fontSize: "29px", fontWeight: 700}
rounded:
  chip: "6px"
  control: "7px"
  panel: "12px"
spacing:
  field: "10px"
  section: "16px"
  panel: "18px"
  page: "22px"
components:
  button-primary: {backgroundColor: "{colors.primary}", textColor: "{colors.surface}", rounded: "{rounded.control}", padding: "0 12px"}
  button-secondary: {backgroundColor: "{colors.surface}", textColor: "{colors.ink}", rounded: "{rounded.control}", padding: "0 12px"}
  button-link: {textColor: "{colors.primary}", rounded: "{rounded.control}", padding: "0 4px"}
  field: {backgroundColor: "{colors.surface}", textColor: "{colors.ink}", rounded: "{rounded.control}", padding: "0 10px"}
  nav-selected: {backgroundColor: "{colors.selected}", rounded: "{rounded.control}", padding: "0 12px"}
  chip-idle: {textColor: "{colors.muted}", rounded: "{rounded.chip}", padding: "4px 9px"}
  panel: {backgroundColor: "{colors.surface}", textColor: "{colors.ink}", rounded: "{rounded.panel}", padding: "18px"}
  source-selected: {textColor: "{colors.primary}", padding: "9px 15px"}
  button-metric: {backgroundColor: "{colors.surface}", textColor: "{colors.ink}", rounded: "{rounded.panel}", padding: "0"}
---

# Giao diện Zalo Bot

## Tổng quan

**Bảng điều hành trên nền trắng**

Zalo Bot dùng nền trắng và thanh điều hướng xám nhạt. Người vận hành đọc tên nguồn, đối chiếu nhóm Zalo và kiểm tra chế độ gửi trong cùng một cửa sổ.

Các bảng dùng đường kẻ ngang mảnh. Màu và độ đậm giúp phân biệt điều khiển, dữ liệu và trạng thái.

**Điểm chính**
- Tên nguồn đi kèm số sheet.
- Nhóm nhận luôn gắn với nguồn đang chọn.
- Trạng thái có nhãn tiếng Việt.

## Màu sắc

Xanh lam đánh dấu thao tác chính, liên kết và lựa chọn hiện thời. Xanh lá thể hiện gửi thành công, đỏ báo lỗi, hổ phách yêu cầu kiểm tra và tím đánh dấu lịch chờ. Chữ xanh đen trên nền trắng dành cho nội dung chính, xám xanh dành cho thông tin phụ.

**Nhãn trạng thái.** Ghi rõ trạng thái bằng chữ trên nền màu nhạt để phân biệt chạy thử, gửi thật và lỗi.

## Kiểu chữ

Dùng Segoe UI cho cả giao diện. Tiêu đề trang và số liệu tổng quan in đậm. Nhãn trường và tên khu vực dùng nét vừa. Chú thích nhỏ hơn nội dung bảng một cỡ.

## Bố cục

Cửa sổ tối thiểu 996 × 650 px. Thanh bên rộng 194 px. Vùng nội dung có lề ngang 22 px, lề dọc 18 px và khoảng cách giữa các khu vực 16 px. Trên trang Kết nối, nguồn và webhook chia chiều rộng theo tỉ lệ 3:2, nhật ký nằm phía dưới. Bảng hoạt động ẩn cột nhóm nhận khi chiều rộng bảng dưới 855 px.

## Phân tách các vùng

Các khung phẳng, không đổ bóng. Viền 1 px tách khung khỏi nền. Đầu bảng, thanh bên và các dòng được chọn có nền nhạt.

## Hình dạng

Góc bo tăng dần từ nhãn trạng thái (6 px), ô nhập và nút (7 px) đến khung nội dung (12 px). Biểu tượng SVG dùng nét mảnh, đầu nét tròn.

## Thành phần

- **Nút** có chiều cao nội dung tối thiểu 35 px. Nút chính dùng chữ trắng trên nền lam đậm dần khi rê chuột và nhấn. Nút phụ có viền. Liên kết dùng chữ lam.
- **Trường nhập** có viền xám chuyển sang lam khi nhận tiêu điểm. Ô chỉ đọc dùng nền nhạt.
- **Điều hướng** tô nền lam nhạt cho trang hiện hành. Thẻ nguồn đang chọn có gạch dưới lam 2 px. Khi webhook chạy, người dùng vẫn xem được từng nguồn trong khi ô chọn nhóm bị khóa.
- **Bảng** dùng hàng cao 43–44 px. Cột tên sheet giãn theo cửa sổ, mỗi hàng có liên kết mở riêng.
- **Nhãn trạng thái** dùng chữ đậm vừa trên nền cùng tông, cách mép dọc 4 px và mép ngang 9 px.

## Lưu ý khi chỉnh giao diện

- Dùng tên nguồn trong nhãn chọn nhóm.
- Giữ cột thời gian thẳng hàng giữa các dòng.
- Không dùng màu làm dấu hiệu duy nhất cho chế độ gửi.
- Không lấy ID rút gọn thay tên khi đã biết tên nguồn.
