# Hướng dẫn sử dụng bot đăng bài Zalo

[Trang chủ](../README.md) · [Cài webhook](webhook.md) · [Kiểm thử](kiem-thu.md)

**Đăng bằng bảng bên** nếu giỏ có menu **Zalo**. Người quản lý có thể [cài bảng bên cho Editor](bang-ben.md). Nếu giỏ có menu **Tùy chọn đăng bài**, làm theo mục 1 và đọc kết quả ở mục 2.

1. Mở Google Sheets trên máy tính bằng tài khoản Editor. Chọn một ô được phép sửa trên dòng căn. Mở **Zalo → Đăng bài từ dòng đã chọn**.
2. Đối chiếu mã căn, tab, số dòng và nhãn **Chạy thử** hoặc **Gửi thật**. Điền các trường tùy chọn nếu cần. **Lưu nội dung** lưu chung cho người sửa giỏ. Các trường không sửa giữ định dạng đã chuyển từ bảng cũ. Trường đã sửa dùng văn bản thuần.
3. Để trống giờ rồi bấm **Chạy thử** hoặc **Đăng ngay**. Muốn hẹn, chọn ngày giờ Việt Nam rồi bấm **Đặt lịch**. Khi đã có lịch, có thể **Cập nhật lịch** hoặc **Hủy lịch**.
4. Xem kết quả dưới nút đăng. Chọn căn khác rồi bấm **Tải dòng chọn** để chuyển căn. Nếu mất kết nối, tải lại và kiểm tra nhật ký cùng nhóm trước khi đăng lại.

## 1. Đăng một căn từ Google Sheets

Từ bất kỳ tab nào, mở **Tùy chọn đăng bài** và chọn mục **Ẩn/hiện cột**. Nếu còn cột nào trong nhóm đang hiện, một lần bấm sẽ ẩn cả 8 cột trên mọi tab đăng bài trong tệp. Khi tất cả đã ẩn, bấm lại để hiện đồng loạt.

Hướng dẫn bên dưới dùng vị trí cột mặc định của Hải Vân Bay. Trên giỏ VHGP thật, cuộn sang cuối tab và đối chiếu theo tên cột.

| Giỏ và tab | Tiêu đề đến Liên hệ | Đăng bài | Trạng thái Zalo | Hẹn giờ đăng |
|---|---|---|---|---|
| Hải Vân Bay · Độc quyền GH HVB, GHC | AB–AF | AG | AH | AI |
| VHGP · GHC_07.11.26_CĐT | BI–BM | BN | BO | BP |
| VHGP · Shop_10.11.26_CĐT | BF–BJ | BK | BL | BM |
| VHGP · Shop_10.11.26_ĐQ | BD–BH | BI | BJ | BK |

Khi sắp xếp dữ liệu, chọn cả các cột đăng bài để nội dung và lịch đi cùng mã căn. Bộ lọc cũ có thể kết thúc trước các cột mới.

Lệnh giữ nguyên dữ liệu, ô tích và lịch hẹn. Khi mở cột, người chỉ xem cũng thấy nội dung. [Cập nhật menu nếu chưa có nút](webhook.md#thêm-nút-ẩnhiện-cột-đăng-bài).

> Khi bot ở chế độ **Gửi thật**, một lần tích ô sẽ đăng cùng bài và ảnh vào **tất cả nhóm nhận của giỏ**. Không có bước hỏi lại trên Google Sheets. Hãy xác nhận danh sách nhóm với người quản lý trước khi đăng.

1. Mở tab đã được cấu hình, ví dụ **Độc quyền GH HVB**. Khi thử nghiệm, dùng bản sao và nhóm **TEST BOT**.
2. Tìm mã căn ở **C**. Cùng dòng đó, đối chiếu phân khu, diện tích, giá bán chưa VAT, ảnh Drive và tình trạng giỏ. Với HVB, các cột tương ứng là **B, J/K, M, W, X**. Nếu chưa rõ căn còn bán hay không, hỏi người quản lý trước khi đăng.
3. Để trống **AI – HẸN GIỜ ĐĂNG** để gửi ngay. Muốn hẹn, nhập ngày giờ Việt Nam trước, ví dụ `20/12/2026 08:30`. Tích đúng **một ô AG – ĐĂNG BÀI** ở dòng cần đăng. Không kéo điền hay dán hàng loạt.
4. Theo dõi **AH – TRẠNG THÁI ZALO**. Trong lúc chờ, giữ nguyên dòng và thứ tự bảng. Khi xử lý xong, ô AG thường tự bỏ tích. Đọc kết quả và giờ ở AH trước khi thao tác tiếp.

**Ví dụ** — Nếu C5 đang là `VK4-83` và đây là căn bạn muốn đăng, tích **AG5** rồi đọc **AH5**. Sau khi lọc hoặc sắp xếp, hãy tìm lại mã căn vì số dòng có thể đã đổi.

**Tiêu đề (AB)** có thể để trống. Bot sẽ tự tạo tiêu đề 🔥 SIÊU HOT theo loại căn và phân khu. Nếu tự nhập tiêu đề, bạn có thể kèm emoji và bot sẽ dùng đúng tiêu đề đó.

**Nội dung tự chọn** gồm chính sách bán hàng ở AC, ưu đãi ở AD, mô tả ở AE và liên hệ ở AF. Sau giá bán, bot chừa một dòng trống rồi xếp các mục có nội dung trên các dòng liền nhau. Người đăng tự nhập emoji, nhãn và nội dung. Ví dụ, nhập `💎 Chiết khấu TTS 7,5%` thì tin có đúng dòng đó. Nhập riêng số điện thoại thì tin chỉ hiện số. Muốn hiện `📞 Liên hệ` thì gõ cả phần này trong ô AF. Dùng định dạng văn bản để giữ số 0 đầu số điện thoại.

Bot giữ xuống dòng, emoji và chữ đậm theo từng đoạn trong AB–AF. Bot chuyển các tông đỏ, cam, vàng và xanh lá sang màu tương ứng trong bảng màu của Zalo Web. Các màu khác, kể cả xanh đậm của giỏ hàng, dùng màu chữ mặc định của Zalo. Ô AC–AF trống sẽ được bỏ qua. Riêng AD vẫn bỏ qua dấu gạch và giá trị 0 dùng làm ký hiệu trống. Cột L của VHHVB không tự điền vào Ưu đãi.

Khi soạn tin, bot chèn hai dấu cách vô hình (U+200B) vào số điện thoại Việt Nam để hạn chế Zalo tự hiện thẻ liên hệ. Zalo Web có thể hiển thị dấu đầu tiên thành khoảng trắng thường. Số trong Sheet vẫn nguyên vẹn. Khi sao chép số từ tin nhắn, ứng dụng nhận có thể giữ cả ký tự vô hình. Nếu cần số chỉ gồm chữ số, hãy sao chép từ Sheet.

Bot lấy mã căn, loại căn, hai diện tích và giá trước VAT từ dòng đã chọn. Giá được làm tròn đến ba chữ số thập phân theo đơn vị tỷ đồng. Với VHGP, diện tích lần lượt là tim tường và thông thủy. Ví dụ tin VHHVB khi để trống AB–AF

```text
🔥 SIÊU HOT LIỀN KỀ, GIÁ SIÊU HOT CÓ TẠI BẠCH VÂN 🔥

🏢 Mã căn: VK4-83
🏬 Loại căn: Liền kề
📐 Diện tích: 75 m² đất - 228,2 m² xây dựng
💵 Giá trước VAT: 9,320 tỷ
```

**Hình căn và phiếu thanh toán của VHGP và VHHVB.** Bot gửi tin chữ, sau đó gửi riêng hình căn. Khi Zalo xác nhận hình căn đã gửi, bot gửi tiếp các phiếu có sẵn theo thứ tự dưới đây, gộp thành một album nếu có nhiều phiếu. Quy tắc này áp dụng cho gửi ngay và hẹn giờ.

**Căn OS trên GHC CĐT và tab OS3 của VHGP** lấy tất cả ảnh phiếu hiện hành trong thư mục căn, không giới hạn ở bốn phiếu trong bảng. Đặt tên ảnh bắt đầu bằng TT, Vay, PTG, Phiếu tính giá, Thanh toán, Tiến độ hoặc theo kỳ hạn như `18T`. Ví dụ, OS327.07 có một hình căn và ba phiếu TT Chuẩn, TT Nhanh, Vay 18T. Bot bỏ qua bản Cũ, Old và ảnh không liên quan.

| Thứ tự | VHGP · The Opus One | VHGP · Glory Heights | VHGP · Bộ thông thường | VHHVB |
|---|---|---|---|---|
| 1 | TT Chuẩn | TT Chuẩn | TT Chuẩn | TT Chuẩn |
| 2 | TT Giãn | TT Giãn | TT Sớm | TT Sớm |
| 3 | Vay 80%_15T | Vay 70% | Vay HTLS 70% → 18T hoặc Vay 70%_HTLS 0% → 18 tháng | VAY 70% → 18T |
| 4 | Vay 80%_51T | — | TT Vay LSCĐ hoặc Vay 70%_LSCĐ | VAY 70% → Vay 70% - LSCD |

Với **Beverly** trên GHC CĐT, đặt `Vay 70%_LSCĐ.jpg` cùng thư mục với hình căn. Trong thư mục `Vay 70%_HTLS 0%`, bot chỉ lấy kỳ 18 tháng (`18 tháng.jpg` hoặc `18T.jpg`). Chỉ giữ một bản hiện hành của mỗi phiếu.

Với **The Opus One** và **Glory Heights**, đặt các phiếu cùng thư mục với hình căn. Ngoài các căn lấy toàn bộ phiếu ở trên, bot dùng bộ riêng nếu có TT Giãn hoặc phiếu vay của phân khu đó. Nếu không có các phiếu này, bot dùng bộ thông thường của VHGP. Riêng The Opus One, bot nhận cả tên `TT Gĩan` và `TT Giãn` cho cùng một phiếu.

Thư mục **Hình căn PTG** cần có đúng một hình căn, ví dụ **Hình Căn.jpg** hoặc **VK4-83.png**. Nếu thiếu phiếu, bot bỏ qua loại đó. Nếu không có phiếu nào phù hợp, bot chỉ gửi hình căn sau tin chữ. Link trực tiếp đến một ảnh được coi là hình căn. Nếu thiếu hoặc trùng hình căn, trùng một loại phiếu hoặc tải ảnh thất bại, bot dừng trước khi gửi chữ.

### Hẹn giờ, đổi giờ và hủy

**Chọn ngày giờ bằng chuột** trên Google Sheets bản web.

1. Bấm **ô vuông ở AI** trên dòng cần hẹn rồi chờ cửa sổ chọn giờ hiện ra. Ô vuông sẽ tự bỏ tích. Chưa tích AG trong lúc này. Nếu không thấy ô vuông, chọn dòng căn rồi dùng **Tùy chọn đăng bài → Chọn ngày và giờ đăng**. Lần đầu Google có thể yêu cầu cấp quyền.
2. Kiểm tra mã căn và dòng ở đầu cửa sổ. Chọn ngày trên lịch hoặc bấm **Hôm nay**, **Ngày mai**, **Sau 30 phút**. Chọn giờ và phút theo giờ Việt Nam.
3. Bấm **Điền giờ vào AI**. Kiểm tra giờ vừa điền, sau đó **tích AG** để xác nhận. Đóng cửa sổ khi chưa bấm điền giờ sẽ giữ nguyên dữ liệu.
4. Nếu muốn đổi bằng popup, bỏ tích AG, đợi AH hiện **Đã hủy lịch**, rồi xóa giờ ở AI để hiện lại ô vuông. Chọn lại ngày giờ và tích AG. Để đăng ngay, để ô vuông AI trống rồi tích AG.

- Kiểm tra AH hiện **Đã lên lịch** kèm đúng ngày giờ và AG vẫn được tích. Nếu nhập sai hoặc chọn giờ đã qua, sửa AI rồi tích lại.
- **Đổi giờ** bằng cách sửa AI khi AG đang được tích. **Hủy** bằng cách bỏ tích AG. Xóa AI trong lúc chờ cũng hủy lịch. Để chuyển sang gửi ngay, chờ AH xác nhận hủy, xóa AI rồi tích lại AG.
- Trong ứng dụng Windows, chọn tab **Lịch đăng bài**. Chọn một dòng để mở Sheet, đổi giờ hoặc hủy. Chờ đồng bộ sang Sheet, thường trong lần kiểm tra mỗi phút tiếp theo. Lịch sử trên tab hiển thị 7 ngày gần nhất.
- Giữ webhook chạy đúng nhóm và chế độ khi đặt lịch và khi đến giờ. Lịch vẫn còn khi mở lại ứng dụng. Nếu máy tắt qua giờ hẹn, AH báo **Quá hạn** khi kết nối lại. Chọn giờ mới và tích lại nếu vẫn muốn đăng.
- Đến giờ, bot đọc lại giá, ưu đãi, trạng thái và ảnh. Các căn cùng giờ được xử lý lần lượt nên giờ gửi có thể muộn hơn giờ hẹn. Khi đã gửi thành công, AG tự bỏ tích, AI tự xóa và AH ghi giờ gửi. Khi AH đã hiện **Đang gửi**, thao tác hủy không thu hồi tin.

## 2. Đọc kết quả và xử lý sự cố

| Nội dung ở AH | Việc cần làm |
| --- | --- |
| Đang tiếp nhận… / Đang xử lý… / Đang gửi… | Chờ kết quả. Không tích lại hoặc sửa dòng. |
| Thử OK · chưa tải ảnh, chưa gửi Zalo | Bot đã kiểm tra dữ liệu và soạn tin nháp. Người quản lý có thể xem nội dung trong **Kết nối**. |
| Đã gửi chữ và 5 ảnh | Hoàn tất. Số ảnh gồm hình căn và các phiếu đã gửi. Đối chiếu tin và ảnh trong nhóm ở lần đầu sử dụng. |
| Đã gửi chữ và 5 ảnh vào 2/2 nhóm | Cả hai nhóm đều đã nhận đủ bài. Số ảnh tính cho mỗi nhóm. |
| Đã xác nhận 1/2 nhóm | Mở **Nhật ký → Chi tiết** trên bot để biết nhóm nào đã nhận. Kiểm tra nhóm còn lại trước khi đăng lại. |
| Chưa gửi được nhóm nào | Xem lỗi từng nhóm trong **Nhật ký** rồi kiểm tra phiên đăng nhập, tên nhóm và bản nháp. |
| Trùng phiếu / Không tải được phiếu | Kiểm tra đúng loại phiếu ghi trong thông báo. Chỉ giữ một bản hiện hành và kiểm tra quyền tải tệp. |
| Mã căn trống hoặc trùng | Kiểm tra mã ở C có xuất hiện đúng một lần trong tab hay không. |
| Căn đã bán hoặc đang book / Trạng thái giỏ không cho phép đăng | Dừng đăng và đối chiếu với người quản lý giỏ hàng. |
| Thiếu link ảnh / Không tải được ảnh | Kiểm tra cột Hình căn trỏ đến đúng tệp hoặc thư mục Drive của căn. Nhờ người quản lý kiểm tra quyền tải ảnh. |
| Check Admin | Liên hệ quản lý để xác nhận tình trạng căn trước khi đăng. |
| Dòng thay đổi. Đã hủy gửi. | Kiểm tra lại toàn bộ dòng và tình trạng căn trước khi tạo yêu cầu mới. |
| Chưa gửi | Bot dừng trước khi bấm Gửi. Kiểm tra phiên Zalo, nhóm nhận hoặc ô soạn tin theo thông báo. Giữ lại nội dung cần dùng trước khi xóa bản nháp. |
| Chưa rõ kết quả / Chưa xác nhận đủ chữ và ảnh / Bot đã khởi động lại | Mở nhóm, tìm mã căn theo giờ ghi ở AH. Nếu chỉ thiếu ảnh, gửi bổ sung phần thiếu. |
| AH trống, vẫn hiện giờ cũ hoặc báo lỗi kết nối | Báo người quản lý tên tab, mã căn, số dòng, giờ thao tác và thông báo lỗi. |

**Tránh đăng trùng.** Bỏ tích không thu hồi được tin đã gửi. Nếu AH bị treo, kiểm tra Nhật ký và từng nhóm trước. Nếu sau 6 phút vẫn chưa có kết quả, nhờ người quản lý kiểm tra lịch sử thực thi.

**Thử lại sau khi chỉ một số nhóm nhận bài.** Khi đăng ngay lại đúng dòng trên cùng tab, bot chỉ bỏ qua nhóm đã nhận đủ ở lượt gửi dở gần nhất nếu dữ liệu, danh sách nhóm, nội dung và thứ tự từng ảnh đều giữ nguyên. Nếu ảnh thay đổi dù link Drive vẫn như cũ, hoặc lượt cũ chưa lưu thông tin đối chiếu ảnh, bot gửi lại cả bài tới tất cả nhóm. Tạo lịch mới hay đăng lại sau khi thành công cũng gửi tới toàn bộ danh sách. Nếu chỉ thiếu vài ảnh ở một nhóm, đối chiếu Zalo rồi gửi bù thủ công để tránh trùng bài.

### Theo dõi trên máy Windows

Dùng **Ctrl+1** để mở Tổng quan, **Ctrl+2** để xem Lịch đăng bài, **Ctrl+3** để xem Nhật ký và **Ctrl+4** để quản lý Kết nối. Khi gửi thật, thanh bên hiện tên nhóm hoặc số nhóm đang nhận bài.

- **Tổng quan** cập nhật mỗi 3 giây. Ba số đầu tính các lượt gửi thật trên máy theo ngày Việt Nam. **Lỗi** gồm yêu cầu bị từ chối và lịch quá hạn. **Cần kiểm tra** nghĩa là chưa xác nhận đủ chữ và ảnh. Mở nhóm để đối chiếu trước khi gửi lại. **Lịch đang chờ** gồm cả lịch thử và lịch ở các ngày sau.
- Bấm từng con số để lọc danh sách. Chọn 60 phút, 24 giờ hoặc 7 ngày trên biểu đồ. Các cột nhóm theo khoảng thời gian, gồm cả khoảng hiện tại. Mốc giờ lấy theo lúc bot tiếp nhận bài từ Sheet, ghi nhận kết quả gửi thủ công hoặc đánh dấu lịch quá hạn.
- **Nhật ký** hiển thị 500 lượt gần nhất và tối đa 300 sự kiện ứng dụng của phiên này. Tìm mã căn hoặc nhóm, lọc theo nguồn và trạng thái. Chọn một dòng để sao chép chi tiết. Tổng số trên trang Tổng quan có thể cao hơn số dòng hiển thị. Gửi từ dòng lệnh và lỗi chỉ xảy ra bên Apps Script trước khi tới bot không có trong thống kê.
- **Kết nối** hiển thị thời điểm nhận yêu cầu hợp lệ gần nhất từ mỗi tab kể từ khi bật webhook. Chạy `testWebhook` nếu muốn kiểm tra cả đường truyền mà không gửi bài. Trạng thái Zalo dựa trên lần kiểm tra phiên gần nhất. Bấm **Kiểm tra phiên** để xác minh lại.

## 3. Mở bot đầu ngày trên máy quản lý

Nếu đây là lần cài đầu tiên, xem [thiết lập Google Sheets và Cloudflare](webhook.md). Các bước dưới đây dành cho máy đã cài xong và dùng tên miền cố định.

1. Mở `ThongBaoZalo-Webhook.exe` hoặc `Mo GUI.bat` theo cách vẫn dùng trên máy đó. Chỉ chạy một bản. Chọn **Kiểm tra phiên**. Nếu cần, chọn **Đăng nhập QR**, dùng điện thoại quét mã trên Chrome rồi kiểm tra tên tài khoản.
2. Mở **Kết nối**. Chọn từng giỏ để đối chiếu các sheet được phép đăng. Bấm **Mở** trên từng dòng nếu cần xem bảng tính. Để [thêm giỏ hàng](webhook.md#thêm-giỏ-hàng-và-chọn-sheet), dán một link Google Sheets, tích chọn sheet rồi bấm **Lưu giỏ hàng**. Với giỏ có sẵn, bấm **Chọn sheet** để sửa.
3. Với mỗi giỏ, nhập đúng tên nhóm Zalo hoặc chọn tên đã lưu. Bấm **Thêm nhóm nhận** nếu cần gửi thêm nhóm khác. Bấm **Kiểm tra** cạnh từng tên để tìm nhóm mà không gửi tin. Xử lý tên trùng nếu có. Bấm **Lưu nhóm** rồi đối chiếu ở phần **Webhook**. [Xem chi tiết cách đổi nhóm](webhook.md#chọn-nhóm-riêng-cho-từng-giỏ).
4. Bỏ chọn **Dùng Cloudflare Quick Tunnel** khi dùng tên miền cố định và kiểm tra dịch vụ Cloudflare trên máy. Chọn chế độ theo bảng dưới rồi bấm **Bật webhook**. Khi gửi thật, đọc kỹ từng cặp nguồn và nhóm trong hộp xác nhận.
5. Chạy `testWebhook` trong Apps Script để kiểm tra kết nối và chế độ. Hàm này không gửi bài. Khi đúng tên tab và chế độ, thông báo cho người đăng biết nhóm đang nhận bài.

| Chế độ | Trên máy bot | `SEND_LIVE` trong Apps Script |
| --- | --- | --- |
| Chạy thử | Bỏ chọn **Gửi thật** | Xóa thuộc tính hoặc để trống |
| Gửi vào nhóm | Chọn **Gửi thật** | `YES` viết hoa |

Có thể chuyển về **Tổng quan**. Giữ cửa sổ chính chạy, máy thức và có mạng trong lúc nhận bài. Khi ngừng nhận bài, báo cho người đăng, chờ các dòng gửi xong rồi bấm **Dừng webhook**. Khi mở lại ứng dụng, kiểm tra lại hai tùy chọn Quick Tunnel và Gửi thật.
