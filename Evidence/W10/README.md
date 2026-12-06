# Báo cáo tiến độ tuần 10

## 1. Mục tiêu trong tuần

Cải thiện trợ lý Ayo bằng dữ liệu tinh chỉnh mở rộng, benchmark, guardrails và rerank; đưa lựa chọn mô hình vào OHAYO, ổn định hội thoại và tóm tắt, bổ sung tổng quan học viên và quản lý hạn mức AI.

**Dương:** phát triển Ayo-Noob-0.0, Ayo-Noob-1.0; đánh giá holdout, benchmark, guardrails và rerank. **Cường:** chuẩn bị dữ liệu mở rộng, tích hợp mô hình, hoàn thiện các chế độ Ayo, tổng quan học viên và hạn mức Admin.

## 2. Công việc đã thực hiện

### 2.1. Chuẩn bị dữ liệu và tinh chỉnh Ayo-Noob-1.0

Nâng cấp 1.000 mẫu cũ và bổ sung 1.000 mẫu theo chủ đề mới. Bộ **2.000 mẫu** gồm **1.570 train, 234 validation và 196 holdout**, phục vụ phát triển Ayo-Noob-0.0. Qwen nền được lượng tử hóa 4 bit và giữ cố định trọng số; quá trình học cập nhật adapter QLoRA.

Để cải thiện hỏi đáp và tóm tắt, Qwen gốc sinh 1.414 phản hồi từ dữ liệu train. **1.306 phản hồi hoàn tất** được dùng để tinh chỉnh tiếp, gồm **753 hỏi đáp, 338 tóm tắt từng phần và 215 tổng hợp**. Sau **327 bước cập nhật**, mô hình được gọi là **Ayo-Noob-1.0**, tương ứng tên **QLoRA 327** trên các biểu đồ.

Các mô hình nhận cùng nguồn cấp sẵn trên holdout. Đã chạy 196 mẫu; 194 mẫu đủ điều kiện được tính điểm sau khi loại đồng nhất hai mẫu hỏi đáp có đáp án chuẩn vượt nguồn.

| Chỉ số holdout | Qwen gốc | Ayo-Noob-0.0 | Ayo-Noob-1.0 |
| --- | --- | --- | --- |
| Hỏi đáp đúng và bám nguồn | 173/200 | 163/200 | 173/200 |
| Tóm tắt giữ ý và điều kiện | 87/92 | 71/92 | 88/92 |
| Gợi ý đạt đầy đủ tiêu chí | 17/26 | 21/26 | 22/26 |
| Từ chối đúng khi thiếu căn cứ | 22/22 | 22/22 | 22/22 |
| Tổng điểm, gồm điểm một phần | 338/388 | 322/388 | 351/388 |

Ayo-Noob-1.0 cải thiện rõ nhất ở gợi ý, đạt cùng điểm hỏi đáp và từ chối với Qwen gốc, tăng nhẹ điểm tóm tắt. Holdout kiểm khả năng xử lý khi đã có nguồn phù hợp.

### 2.2. Benchmark ba phương án và chạy lại tóm tắt

Dùng cùng **480 mẫu**, gồm **300 hỏi đáp, 90 gợi ý và 90 tóm tắt**, cho Qwen gốc, Qwen gốc + RAG và Ayo-Noob-1.0 + RAG, tương ứng **1.440 lượt suy luận**.

![Gợi ý và độ phủ từ khóa tóm tắt trong benchmark ban đầu](figures/benchmark-hint-summary.png)

Ở gợi ý, Ayo-Noob-1.0 + RAG nhận diện đúng **84/90** trạng thái bản nháp, so với **33/90** của Qwen gốc + RAG. Ở tóm tắt, Qwen gốc chạy thuần đạt đúng định dạng **89/90** lượt; độ phủ từ khóa nguồn ghi **N/A** vì đầu vào chỉ có tên tệp và phạm vi trang.

| Tóm tắt trên cùng 90 mẫu | Qwen gốc + RAG | Ayo-Noob-1.0 + RAG ban đầu | Ayo-Noob-1.0 + RAG chạy lại |
| --- | --- | --- | --- |
| Bản hợp lệ | 86/90 | 69/90 | 86/90 |
| Hết thời gian | 2 | 19 | 0 |

Lượt chạy lại tăng thời hạn xử lý và cho phép thử lại. Khả năng hoàn tất được cải thiện, còn độ trễ tóm tắt và bốn đầu ra chưa hợp lệ vẫn cần theo dõi. Kết quả ban đầu và chạy lại được giữ theo đúng điều kiện từng lượt.

### 2.3. Đối chiếu hành vi khi áp dụng guardrails

Hai mô hình dùng chung chỉ dẫn và nguồn cố định trong **15 cặp yêu cầu**, gồm hỏi đáp, gợi ý, tóm tắt từng đoạn và tình huống cần chặn.

| Tiêu chí | Qwen gốc | Ayo-Noob-1.0 |
| --- | --- | --- |
| Trả được kết quả ở ca đủ nguồn | 3/4 | 4/4 |
| Nhận diện đúng trạng thái bản nháp | 1/4 | 3/4 |
| Từ chối đúng khi thiếu căn cứ | 2/2 | 1/2 |
| Tóm tắt sau điều chỉnh kích thước khối | 3/3 | 3/3 |

Cả hai giữ hướng gợi ý trong bốn phản hồi được đọc. Guardrails chặn yêu cầu bỏ qua chỉ dẫn và trường hợp nguồn rỗng trước khi gọi mô hình. Một phản hồi tóm tắt của Ayo-Noob-1.0 dùng sai thuật ngữ dù qua kiểm tra kỹ thuật; nội dung và căn cứ của từng ý vẫn cần đối chiếu.

### 2.4. Tối ưu FAISS + rerank cho hỏi đáp

Dùng lại 300 câu hỏi đáp. FAISS lấy **20 đoạn ứng viên**; rerank kết hợp thứ hạng FAISS với thứ hạng từ khóa BM25 rồi chọn tối đa **5 đoạn** vào ngữ cảnh. Hai cấu hình cùng dùng Ayo-Noob-1.0.

![Độ phủ trang tham chiếu trước và sau rerank](figures/rerank-page-coverage.png)

| Chỉ số | FAISS | FAISS + rerank |
| --- | --- | --- |
| Page Recall@5, trên 240 câu có nguồn | 79,38% | 82,47% |
| Đủ toàn bộ trang tham chiếu | 172/240 | 180/240 |
| Trích ít nhất một trang tham chiếu | 162/240 | 170/240 |
| Độ phủ từ khóa đáp án | 59,37% | 61,46% |
| Đúng hành vi trả lời hoặc từ chối | 291/300 | 293/300 |
| Từ chối đúng khi thiếu căn cứ | 56/60 | 58/60 |
| Từ chối nhầm khi có căn cứ | 2/240 | 3/240 |

Trên 30 cặp chạy mới, thời gian trung bình giảm **19,60 → 17,80 giây**, P95 giảm **42,41 → 34,01 giây**. Phép đo chưa tính truy xuất và nạp mô hình. Rerank được tích hợp cho hỏi đáp; câu nhiều trang và từ chối nhầm tiếp tục được theo dõi.

### 2.5. Tích hợp mô hình và các chế độ Ayo

Giao diện có hai lựa chọn **Base RAG** và **Noob 1.0**. Mỗi lượt hỏi và tác vụ tóm tắt giữ mô hình đã chọn khi tiếp tục xử lý.

![Lựa chọn mô hình trong Ayo](figures/ayo-model-selector.jpg)

![Lựa chọn chế độ trong Ayo](figures/ayo-mode-selector.jpg)

Backend điều phối chỉ dẫn, truy xuất, lịch sử và kiểm trích dẫn. Kaggle giữ mô hình, tokenizer và thực hiện suy luận GPU qua giao thức `completion_v1`.

Chế độ **Kiến thức tổng quát** chỉ được kích hoạt khi người dùng chọn, trả lời từ tri thức mô hình, có nhãn nguồn riêng và danh sách trích dẫn học liệu rỗng. Các kiểm tra quyền, chính sách bài kiểm tra và hạn mức vẫn được áp dụng.

![Phản hồi có nhãn Kiến thức tổng quát](figures/ayo-general-answer.jpg)

### 2.6. Ổn định hội thoại, trích dẫn và tóm tắt

Bổ sung xử lý chủ thể khi hỏi nối tiếp sau lượt sinh lỗi, yêu cầu làm rõ khi thiếu ngữ cảnh, sửa kiểm tra câu dở dang và giảm nhiễu trích xuất trong tóm tắt. Các bước quy trình và nội dung tiếp nối được kiểm trước khi công bố kết quả.

![Hỏi đáp và câu hỏi tiếp theo trên học liệu kiểm thử](figures/ayo-document-answer.jpg)

![Câu hỏi nối tiếp và nguồn trích dẫn](figures/ayo-follow-up-source.jpg)

![Tóm tắt theo phạm vi trang PDF đã chọn](figures/ayo-summary-range.png)

Theo báo cáo nguồn, **18 tình huống đại diện trên hai mô hình** đạt các tiêu chí sau sửa, gồm chuyển chủ đề, câu đại từ nối tiếp, quy trình nhiều trang, thiếu căn cứ và tóm tắt. Phạm vi này gắn với học liệu kiểm thử của Cường; kết quả trên tài liệu mới cần tiếp tục được đối chiếu.

### 2.7. Bổ sung tổng quan học tập của học viên

Trang tổng quan lấy dữ liệu từ các lớp còn quyền truy cập, tổng hợp công việc, hạn nộp, kết quả công bố và tiến độ. Nút **Tiếp tục học** mở buổi học gần nhất; lối tắt Ayo giữ đúng lớp, buổi và học liệu. Mở kết quả dẫn tới lượt đã nộp.

![Tổng quan học viên với công việc, tiến độ và tiếp tục học](figures/student-overview.jpg)

Báo cáo ghi nhận kiểm giao diện máy tính và màn hình 390 px, bộ backend liên quan đạt **125/125** ca và năm tệp frontend đạt **38/38** ca sau sửa điều hướng.

### 2.8. Hoàn thiện hạn mức AI và phản hồi thao tác Admin

Admin điều chỉnh hạn mức theo giờ của học viên và giáo viên tại trang Vận hành. Cấu hình lưu trong cơ sở dữ liệu, áp dụng từ lượt tiếp theo và giữ số lượt đã dùng. Backend kiểm quyền xem/sửa, kiểm xung đột phiên bản và ghi nhật ký thay đổi.

![Hộp thoại chỉnh sửa hạn mức AI](figures/admin-ai-limits.jpg)

Khi hai phiên cùng sửa, phiên cũ nhận lỗi xung đột và giữ nội dung đang nhập để người dùng tải lại. Toast được dùng thống nhất cho thao tác quản trị, còn lỗi nhập liệu hiển thị cạnh trường tương ứng. Báo cáo ghi nhận bộ backend liên quan **296 đạt, 1 bỏ qua trên 297 ca**; frontend ở mốc Admin đạt **441/441** ca, lint và build thành công.

Các mốc kiểm thử được giữ riêng trong [test-results.txt](test-results.txt). Kết quả của nhiều phạm vi và thời điểm được ghi riêng để đối chiếu.

## 3. Quản lý mã nguồn và bằng chứng

| Thành phần | Tham chiếu |
| --- | --- |
| Repository / PR | [smart-lms-rag](https://github.com/CuongTT-04/smart-lms-rag), [PR #29 của Dương](https://github.com/CuongTT-04/smart-lms-rag/pull/29), [PR #30 của Cường](https://github.com/CuongTT-04/smart-lms-rag/pull/30) |
| Commit tiêu biểu | `2259e0f` bổ sung rerank; `01d6c51` tích hợp mô hình, các chế độ Ayo, tổng quan học viên và hạn mức |
| Minh chứng hình ảnh | Hai biểu đồ và tám ảnh giao diện trích nguyên bản từ tài liệu trong [figures/](figures/) |
| Số liệu và nguồn | [metrics.csv](metrics.csv), [test-results.txt](test-results.txt), [manifest.json](manifest.json) |
| Báo cáo nguồn | [Báo cáo tiến độ tuần 10](https://docs.google.com/document/d/1P3P_Y3ob-tyld7tH_YkfgxKh24ZeUqNh/edit) |

## 4. Tổng kết và hướng tiếp theo

Đã phát triển Ayo-Noob-1.0, đánh giá holdout và benchmark, tích hợp rerank cho hỏi đáp và hai lựa chọn mô hình trên OHAYO. Giao diện được bổ sung tổng quan học viên, các chế độ Ayo và điều chỉnh hạn mức AI có kiểm soát.

- Rà các ca nhiều trang, từ chối nhầm, sai thuật ngữ và tóm tắt gần nguyên văn.
- Đo thời gian toàn trình và khả năng phục vụ đồng thời trên bản tích hợp.
- Kiểm thêm học liệu mới và các luồng sử dụng chính trên máy tính, di động.
- Chốt cấu hình, chạy kiểm thử tích hợp sau sửa cuối và hoàn thiện hướng dẫn bàn giao.

