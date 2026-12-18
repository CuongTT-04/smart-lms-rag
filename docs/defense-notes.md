# Ghi chú luyện bảo vệ đồ án tốt nghiệp — OHAYO

- **Nguồn đối chiếu chính:** `artifacts/OHAYO_BangChung_BaoVe_2026/01_QuyenDoAn_BanCuoi/E2_QuyenDoAn2026_Revised.docx`
- **Phạm vi phiên hiện tại:** Phần 1 (Mở đầu + Chương I–II) — Vai trò trả lời chính: **Trần Tuấn Cường (`B22DCVT073`)** (kèm mục câu hỏi bổ sung cho **Vũ Nam Dương (`B22DCVT119`)** sau khi kết thúc Phần 1).
- **Lưu ý:** Tài liệu này ghi nhận câu hỏi phản biện, bằng chứng hỗ trợ và khoảng trống còn mở để sinh viên tự rà soát; không phải biên bản đánh giá đạt/không đạt.

---

## Phần luyện hỏi đáp — Trần Tuấn Cường (`B22DCVT073`)

### Câu 1 — Khoảng cách giữa ngưỡng MT-05 ở Chương I với kết quả đo thực tế

- **Nhóm câu hỏi:** Đo lường & ý nghĩa kết quả (*How was it measured / What does it mean*)
- **Khẳng định & vị trí:**
  - Mục 1.2.4, Bảng 1.3 (*Mục tiêu, chỉ số đánh giá và minh chứng*): đặt ngưỡng ban đầu `API LMS p95 ≤ 2 giây` (theo tải thử quy định) và `AI p95 ≤ 120 giây` (trên 50 câu phát triển, 1 lượt sinh đồng thời).
  - Mục 1.1.2: 5 vấn đề lớp học rút từ phân tích nghiệp vụ, chưa qua khảo sát người dùng thực tế.
  - Đối chiếu: Mục 5.3.3, Mục 5.3.4, Bảng 6.1, Bảng 6.2.
- **Điểm yếu trong câu trả lời thử:**
  1. Gộp chung mọi tác vụ AI là chậm, bỏ sót bằng chứng có lợi là hỏi đáp (`P50 = 15,17 s`, `P95 = 41,44 s`) và gợi ý (`P95 = 8,47 s`) nằm dưới ngưỡng 120 s; chỉ riêng tóm tắt nhiều trang vượt ngưỡng (`P50 = 142,31 s`, `P95 = 234,00 s`).
  2. Bỏ qua hoàn toàn vế `API LMS p95 ≤ 2 giây` (chưa có phép thử tải đồng thời; mới kiểm thử chức năng tự động).
  3. Khẳng định quá mức bằng chứng khi nói "tuy lâu nhưng vẫn đảm bảo đầu ra đạt đúng yêu cầu như các bài đo khác": thực tế ở Mục 5.3.3 & Bảng 5.7, sau chạy lại tóm tắt vẫn còn `4/90` đầu ra không hợp lệ, tỷ lệ trùng câu chữ nguồn `55,2%`, và độ phủ ý chính thủ công chưa hoàn tất.
- **Bằng chứng hiện có hỗ trợ đến đâu:**
  - Mục 1.2.4 ghi rõ các ngưỡng trong Bảng 1.3 là *mục tiêu ban đầu*.
  - Mục 5.3.3–5.3.4 & Bảng 6.1: QA và gợi ý có độ trễ ngoại tuyến thấp hơn 120 s; tóm tắt nhiều trang vượt ngưỡng do xử lý nhiều bước trên GPU T4 (NF4, 1 lượt đồng thời) và tăng timeout/retry.
  - Mục 1.3.5 & Mục 2.3.6: tách dịch vụ suy luận khỏi LMS giúp nghiệp vụ lớp học (đọc tài liệu, nộp bài) vẫn chạy khi phiên GPU Kaggle kết thúc; quy mô kiểm chứng hiện là nguyên mẫu (1 lượt sinh đồng thời, tối đa 5 tác vụ chờ).
- **Còn mở / cần sinh viên nắm chắc:**
  - Nói thẳng hai phần chưa có bằng chứng: thử tải đồng thời cho API LMS (`p95 ≤ 2 s`) và độ trễ toàn trình (end-to-end) trực tiếp trên LMS kết hợp Kaggle.
  - Không khẳng định hệ thống đã chứng minh sẵn sàng vận hành đại trà 24/7 hoặc đảm bảo 100% đầu ra tóm tắt đạt yêu cầu.

### Câu 2 — Cơ chế kiểm tra quyền đa chặng khi thu hồi học liệu & dấu chìm định danh

- **Nhóm câu hỏi:** Ai làm & chứng minh trong mã nguồn (*Whose work*)
- **Khẳng định & vị trí:**
  - Mục 1.1.4 & Mục 2.1.5: kiểm tra quyền ở thời điểm nhận câu hỏi là chưa đủ; trước khi hiển thị phản hồi phải xác định học viên còn được đọc nguồn hay không.
  - Mục 2.1.10: dấu chìm nhận diện bản xem của từng người; tạo vectơ từ nội dung học liệu trước khi thêm dấu chìm.
  - Mục 1.4.4: Trần Tuấn Cường phụ trách xử lý học liệu, quản lý phiên bản và kiểm soát quyền truy xuất.
- **Điểm yếu trong câu trả lời thử:**
  1. Vế 1 trả lời quá chung ("khi thu hồi thì quyền sử dụng ayo cũng sẽ bị thu hồi"), không nêu được 4 chặng kiểm tra quyền trong pipeline hỏi đáp và 2 chặng khi mở lại PDF/trích dẫn.
  2. Vế 2 **sai lệch kỹ thuật so với mã nguồn thật**: trả lời là "gắn trên bề mặt nội dung khi chiếu trên giao diện" (nghe như overlay phía client/CSS dễ bị gỡ qua DevTools), trong khi mã nguồn nhúng watermark trực tiếp vào bytes PDF ở phía máy chủ.
  3. Bỏ sót hoàn toàn ý giải thích cơ chế đảm bảo dấu chìm không lọt vào kho vector FAISS.
- **Bằng chứng trong mã nguồn hỗ trợ điều gì:**
  - `backend/apps/ai/services.py` (dòng 280–345) & `backend/apps/documents/access.py` (dòng 14–54): kiểm tra quyền trực tiếp từ DB (`refresh_live_user`: `is_active`, `status`, `role`, `auth_version`, `password`) qua **4 chặng**: (1) trước truy xuất, (2) sau truy xuất (`enforce_chat_policy` + `assert_scope_and_citations_live`, dòng 281–283), (3) sau khi qua hàng đợi trong `generation_slot` ngay trước khi gửi ngữ cảnh cho LLM (dòng 299–301), và (4) sau khi sinh & kiểm định trích dẫn (`validate_final_scope`, dòng 316 & 345) -> trả `409 SCOPE_CHANGED` / từ chối nếu có thay đổi.
  - `backend/apps/documents/api/views.py` (dòng 272–355) & `backend/apps/documents/processors/watermark.py` (dòng 11–47): khi mở tài liệu `PROTECTED`, server kiểm tra quyền 2 lần (trước & sau đọc tệp), đối chiếu `expected_version_id`, đọc lại **bản PDF sạch đã kiểm SHA-256** rồi dùng `pypdf` + `reportlab` nhúng trực tiếp email (hoặc `username`) chéo trang và chân trang (`identity | document_id | v{version_number} | PDF {number}`) vào bytes PDF trả về kèm `Cache-Control: private, no-store`.
  - `backend/apps/documents/chunking.py` (dòng 24–47) & `watermark.py` (dòng 37–38): trích xuất/chia đoạn/FAISS chỉ đọc tệp sạch (`original_storage_key`) có kiểm SHA-256; `create_watermarked_pdf` cấm ghi đè tệp gốc.
- **Còn mở / cần sinh viên nắm chắc:**
  - Cần nắm rõ 4 chặng kiểm tra quyền trong `backend/apps/ai/services.py` và phân biệt rõ **nhúng watermark phía server vào bytes PDF** (không phải overlay giao diện) để không tự làm giảm giá trị kỹ thuật của chính mã nguồn mình làm.
