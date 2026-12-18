# Danh sách các vấn đề cần sửa — Quyển Đồ án tốt nghiệp (OHAYO / Ayo)

> **Lưu ý quan trọng:** Danh sách này tổng hợp đầy đủ **40 cảnh báo** (**9 cao, 23 vừa, 8 thấp**) từ 2 lần rà trong `docs/gate-record.md` (ngày `2026-12-17`, commit `08f047e`) đối với bản thảo `E2_QuyenDoAn2026_Revised.docx` (`SHA-256: D7AADFF74A613A350ACACC4E4C12861D599E5B930A8B2CAFEC5D7A0A50D49D1C`) và bản xuất PDF 162 trang từ Microsoft Word (`E2_QuyenDoAn2026_Revised.pdf`).
>
> - Đây **không phải xác nhận đạt hay đánh giá đủ điều kiện nộp/bảo vệ**; quyền quyết định thuộc giảng viên hướng dẫn và hội đồng.
> - Căn cứ trình bày tạm thời: Học viện Công nghệ Bưu chính Viễn thông (PTIT), Khoa CNTT1 *(chờ sinh viên xác nhận)*, tham chiếu `profiles/ptit.md` (**đề xuất cộng đồng, không phải quy định chính thức**) và tệp mẫu `artifacts/ptit-template-20261213/Mau_quyen_DATN_Khoa_CNTT1.docx`.
> - Số thứ tự `#1–#40` khớp trực tiếp với cột `#` trong `docs/gate-record.md`.

---

## Tổng quan nhanh

| Mức độ | Số lượng | Phân bố theo Gate |
|---|---:|---|
| **Cao (Ưu tiên 1 — xử lý trước)** | **9** | Honesty: 5 · Logic: 2 · Structure: 1 · Format: 1 · Style: 0 |
| **Vừa (Ưu tiên 2)** | **23** | Honesty: 7 · Logic: 5 · Structure: 3 · Format: 6 · Style: 2 |
| **Thấp (Ưu tiên 3 — hoàn thiện)** | **8** | Honesty: 1 · Logic: 0 · Structure: 1 · Format: 4 · Style: 2 |
| **Tổng cộng** | **40** | Honesty: 13 · Logic: 7 · Structure: 5 · Format: 11 · Style: 4 |

---

## Thứ tự thực hiện gợi ý

1. **Chốt dữ liệu & kiểm thử gốc** (`#1`, `#2`, `#7`, `#18`) để mọi số liệu ở Chương V–VI có tệp đối chiếu khớp commit nộp cuối.
2. **Sửa nội dung & lập luận Chương I, III, V, VI** (`#5`, `#12`, `#13`, `#14`, `#15`, `#16`, `#17`, `#19`).
3. **Thay/cập nhật ảnh chụp & sơ đồ** (`#3`, `#4`, `#8`, `#21`, `#25`, `#26`, `#27`, `#35`, `#36`, `#38`, `#39`).
4. **Sửa hình thức, cỡ giấy, font dán Google Docs, dẫn chiếu hình/bảng & thống nhất thuật ngữ** (`#20`, `#23`, `#24`, `#28`, `#29`, `#30`, `#31`, `#32`, `#33`, `#34`, `#37`).
5. **Hoàn thiện hồ sơ quy trình, cập nhật Mục lục & xuất PDF bằng Microsoft Word** (`#6`, `#9`, `#10`, `#11`, `#22`, `#40`).

---

## Ưu tiên 1 — Mức Cao (9 mục)

### Gate 1 — Trung thực & Bằng chứng (5 mục)

- [ ] **`#1` `[Agent]` — Bổ sung dữ liệu thô đầu ra của `Ayo-Noob-1.0` vào gói bằng chứng**
  - **Vị trí:** `Mục 5.3`, `Bảng 5.6`, `Hình 5.14–5.21` (`P2457–P2527`); `Evidence/W10/metrics.csv`; `artifacts/OHAYO_BangChung_BaoVe_2026/05_ThucNghiem_AI_Va_DanhGia/`.
  - **Vấn đề:** Toàn bộ số liệu `Ayo-Noob-1.0` (huấn luyện 327 bước, holdout 194 mẫu, benchmark 480 mẫu, chạy lại 90 tóm tắt, rerank 300 QA) trong `Evidence/W10/metrics.csv` chỉ trỏ sang liên kết Google Docs (Báo cáo tuần 10), không có tệp JSON/CSV/log đầu ra thô của `Ayo-Noob-1.0` trong kho mã nguồn hay thư mục bằng chứng (thư mục `05_ThucNghiem_AI_Va_DanhGia/` hiện chỉ chứa kết quả cũ W7 của adapter 193 bước / 300 QA).
  - **Cách sửa:** Xuất và lưu đầy đủ các tệp đầu ra thô (JSON/CSV kết quả holdout 194 mẫu, benchmark 480 mẫu, chạy lại 90 tóm tắt, rerank 300 QA và log huấn luyện 327 bước) vào `Evidence/W10/` và `05_ThucNghiem_AI_Va_DanhGia/`, đồng thời cập nhật đường dẫn nội bộ trong `Evidence/W10/metrics.csv`.

- [ ] **`#2` `[Agent]` — Đồng bộ kết quả kiểm thử `Bảng 5.5` với commit nộp cuối (hoặc ghi rõ ngày/commit)**
  - **Vị trí:** `Bảng 5.5` (`P2427–P2456`), `Bảng 6.1` (`P2589`, `P2624`), đối chiếu `Evidence/W10/test-results.txt` & `03_KiemThu_HeThong_Va_Guardrails/nonai-verification-20261206/RESULTS.md`.
  - **Vấn đề:** `Bảng 5.5` báo kết quả `1.068/1.073` backend, `96/96` common, `421/421` frontend, `27/27` worker, `28/28` công cụ, `36/36` guardrails mà không ghi ngày chạy (`04/12/2026`) và commit (`cd81e5a`). Sau `cd81e5a` có 15 commit tới `08f047e`; ngày `06/12/2026` (`01d6c51`) ghi nhận 3 phương thức `OpenAPITests` fail (endpoint `ai-limits` hiện vẫn chưa có trong `backend/tests/common/test_schema.py`).
  - **Cách sửa:** Sửa kiểm thử OpenAPI cho `ai-limits`, chạy lại toàn bộ bộ kiểm thử hồi quy trên commit chốt nộp, lưu log vào gói bằng chứng và cập nhật `Bảng 5.5` + `Bảng 6.1` kèm rõ **ngày chạy và mã commit**. (Nếu không chạy lại phần nào, phải ghi rõ ngày và mã commit của đúng lần chạy đó trong `Bảng 5.5`.)

- [ ] **`#3` `[Agent]` — Thay ảnh `Hình 5.4` (lộ tên/email giảng viên thật và nét vẽ/ghi chú thiếu trang trọng)**
  - **Vị trí:** `Hình 5.4` (`P2392`, PDF tr. 119 / thân bài tr. 101, `word/media/image47.png`).
  - **Vấn đề:** Ảnh chụp trình xem PDF để lộ tên và email công vụ thật của giảng viên PTIT (`ThS. Đinh Xuân Trường`, `truongdx@ptit.edu.vn`) không kèm ghi nhận quyền sử dụng, đồng thời có nét vẽ tay (`Ptit :)`, `hello`, `Bất cầu bất khổ`) và ghi chú thử nghiệm thiếu trang trọng (*"Chỉ cần tâm luôn tĩnh thì trời đất có nổi bão dông gì thì mình cũng chẳng quan tâm!"*).
  - **Cách sửa:** Chụp lại `Hình 5.4` bằng một học liệu mẫu sạch (không lộ thông tin cá nhân bên thứ ba) với ghi chú và nét đánh dấu học thuật nghiêm túc.

- [ ] **`#4` `[Agent]` — Sửa lệch giữa ảnh `Hình 5.8` và mô tả "gợi ý câu hỏi tiếp theo"**
  - **Vị trí:** `Mục 5.2.5`, `Hình 5.8` (`P2406–P2408`, PDF tr. 122 / thân bài tr. 104, `word/media/image51.png`).
  - **Vấn đề:** Chú thích `Hình 5.8` và văn xuôi `P2406` nêu hiển thị *"trích dẫn và gợi ý câu hỏi tiếp theo"*, nhưng ảnh thực tế chỉ thấy câu trả lời, ký hiệu `[1]` và mục `Nguồn học liệu (1)` đang đóng — không hiển thị vùng gợi ý câu hỏi nối tiếp.
  - **Cách sửa:** Chụp lại `Hình 5.8` có đủ vùng trích dẫn mở và danh sách gợi ý câu hỏi tiếp theo, hoặc chỉnh lại chú thích và câu dẫn `P2406` cho đúng những gì ảnh hiển thị.

- [ ] **`#5` `[Agent]` — Ghi rõ đơn vị điểm / số mẫu trong `Bảng 5.6` để tổng `388` khớp rõ ràng**
  - **Vị trí:** `Mục 5.3.2`, `Bảng 5.6` (`P2470–P2495`).
  - **Vấn đề:** `Bảng 5.6` trộn **điểm** (`173/200`, `87/92`) với **số mẫu** (`17/26`, `22/22`) mà không ghi đơn vị trên từng dòng, rồi cộng tổng theo điểm (`338/388`, `322/388`, `351/388`). Nếu nhìn bề mặt mẫu số (`200 + 92 + 26 + 22 = 340 ≠ 388`), hội đồng dễ bắt lỗi tính sai.
  - **Cách sửa:** Ghi rõ **cả điểm và số mẫu** cho từng dòng (ví dụ: `Gợi ý (26 mẫu / tối đa 52 điểm): 34/52 điểm (17/26 đạt đủ); 44/52 điểm (22/26); 46/52 điểm (22/26)`; `Từ chối (22 mẫu / tối đa 44 điểm): 44/44 điểm (22/22)`) kèm 1 câu chú thích cách quy đổi thang điểm `0–2`.

### Gate 2 — Lập luận & Khớp câu hỏi nghiên cứu (2 mục)

- [ ] **`#12` `[Agent]` — Xử lý chỗ khuyết bảng kết quả 3 cấu hình cho 300 câu QA (RQ1)**
  - **Vị trí:** `Mục 1.2.3` (`P0714–P0731`), `Bảng 3.15` (`P1661–P1663`, RQ1), đối chiếu `Mục 5.3` (`P2457–P2527`) và `Bảng 6.1` (`P2619`).
  - **Vấn đề:** Chương V không báo cáo kết quả so sánh 3 cấu hình (`Base LLM`, `Qwen gốc + RAG`, `Ayo-Noob-1.0 + RAG`) trên tác vụ chính **300 câu Hỏi đáp (QA)**; nhánh `Base LLM` hoàn toàn vắng bóng ở QA, khiến câu hỏi nghiên cứu **RQ1** (*"Cấp học liệu ảnh hưởng thế nào đến phản hồi?"*) chưa được trả lời trực tiếp cho tác vụ cốt lõi.
  - **Cách sửa:** Chọn 1 trong 2 phương án rõ ràng:
    1. Bổ sung bảng kết quả 3 nhánh cho 300 QA (kèm tệp dữ liệu nguồn trong gói bằng chứng); hoặc
    2. Nếu chưa hoàn tất chấm 300 QA cho 3 nhánh, ghi nhận trung thực ngay tại Chương V và thu hẹp phạm vi trả lời RQ1 ở Chương I, III, VI cho đúng những gì thực sự đã báo cáo (gợi ý, tóm tắt, độ trễ và holdout).

- [ ] **`#13` `[Agent]` — Xóa mâu thuẫn về chấm đối chiếu A/B 90 mẫu và các chỉ số `κ`, `Faithfulness`, `Citation`, `Δ`, `bootstrap CI`**
  - **Vị trí:** `Mục 1.4.3` (`P0852`), `Mục 3.4.3–3.4.5` (`P1721–P1756`), đối chiếu `Mục 5.3` & `Bảng 6.1` chú thích `*` (`P2632`).
  - **Vấn đề:** `Mục 1.4.3` viết ở thì đã làm rằng nhóm đã chấm đối chiếu độc lập A/B trên 90 mẫu và phân xử bất đồng; Chương III định nghĩa chi tiết công thức `Cohen's κ` `(3.1)`, `Bảng 3.18` (`Faithfulness`, `Citation precision`, `Citation coverage`), `Δ(b - a)` `(3.3)` và `bootstrap CI` `[30]`. Tuy nhiên Chương V không có số liệu nào của các phép đo này cho `Ayo-Noob-1.0`, và `Bảng 6.1` chú thích `*` thừa nhận chưa hoàn tất.
  - **Cách sửa:** Sửa `Mục 1.4.3` thành mô tả quy trình thiết kế (hoặc tách rõ phần đã hoàn tất ở vòng W7 cũ với phần chưa hoàn tất ở vòng W10 mới), đồng thời ghi rõ ở `Mục 3.4` / `Mục 5.3` chỉ số nào đã có số đo cho `Ayo-Noob-1.0` và chỉ số nào đang để mở cho giai đoạn kế tiếp.

### Gate 3 — Cấu trúc & Văn bản (1 mục)

- [ ] **`#19` `[Agent]` — Hoàn chỉnh câu văn bị cắt cụt ở dòng cuối `Bảng 5.5`**
  - **Vị trí:** `Bảng 5.5`, dòng cuối, cột *"Ý nghĩa và giới hạn"* (`P2455`).
  - **Vấn đề:** Câu bị thiếu vị ngữ: *"Luồng mở lại citation từ câu trả lời Ayo sau thu hồi trên giao diện."*
  - **Cách sửa:** Bổ sung đầy đủ vị ngữ cho khớp `Mục 4.4.7` (`P2248`), ví dụ: *"Luồng mở lại citation từ câu trả lời Ayo sau thu hồi trên giao diện người dùng chưa có ảnh chụp kiểm chứng riêng; hành vi chặn đã được kiểm chứng ở tầng API và dịch vụ."*

### Gate 4 — Hình thức & Khổ giấy (1 mục)

- [ ] **`#24` `[Agent]` — Đổi khổ giấy Trang 2 (Bìa phụ) và Trang 3 (Đề cương) từ US Letter sang A4**
  - **Vị trí:** `Section 2`, `Section 3` trong `.docx` (tương ứng PDF tr. 2 và tr. 3).
  - **Vấn đề:** Trang 2 và Trang 3 đang ở khổ **US Letter (`21,59 × 27,94 cm`)** (kế thừa từ tệp mẫu cũ), trong khi Trang 1 và Trang 4–162 là **A4 (`21,0 × 29,7 cm`)**.
  - **Cách sửa:** Trong Word, đặt con trỏ lần lượt ở `Section 2` và `Section 3` → *Layout → Size → A4 (`21,0 × 29,7 cm`)*, đồng thời chỉnh lại lề cho đồng bộ (`#28`), kiểm tra lại không bị đẩy sang trang thừa rồi xuất lại PDF.

---

## Ưu tiên 2 — Mức Vừa (23 mục)

### Gate 1 — Trung thực & Nguồn trích dẫn (7 mục)

- [ ] **`#6` `[Script]` — Khôi phục và hoàn thiện hồ sơ quy trình (`Evidence/claims.csv`, `docs/ai-log.md`, `docs/sign-off.md`)**
  - **Vị trí:** Nhánh làm việc hiện tại (các tệp này từng có ở bản sao lưu `05/12/2026` nhưng đều bỏ trống cột xác nhận và hiện không còn trên nhánh chính).
  - **Cách sửa:** Tạo/khôi phục `Evidence/claims.csv` (điền đủ nguồn số liệu và tự xác nhận), `docs/ai-log.md` (ghi nhận trung thực phần sử dụng công cụ AI và kết quả tự rà), và `docs/sign-off.md` (sinh viên tự đọc, tự điền, tự ký tên trước khi chốt nộp).

- [ ] **`#7` `[Agent]` — Làm rõ phần kiểm thử do công cụ chạy vs phần sinh viên đã tự chạy xác nhận**
  - **Vị trí:** `Mục 5.2.7`, `Bảng 5.5` (`P2426–P2456`), đối chiếu `Evidence/W10/test-results.txt:L2`.
  - **Vấn đề:** Tệp `test-results.txt` ghi rõ bộ kiểm thử do công cụ tự động thực thi và đang chờ sinh viên chạy lại xác nhận, nhưng Chương V không nêu rõ.
  - **Cách sửa:** Sau khi tự chạy lại bộ kiểm thử (`#2`), thêm 1 câu ngắn ở đầu `Mục 5.2.7` ghi rõ điều kiện chạy và xác nhận của nhóm.

- [ ] **`#8` `[Agent]` — Bổ sung nguồn trích dẫn ngay trong chú thích `Hình 2.6`, `Hình 2.7`, `Hình 2.8`**
  - **Vị trí:** `Hình 2.6` (`P0983`, PDF tr. 42), `Hình 2.7` (`P0986`), `Hình 2.8` (`P0989`).
  - **Cách sửa:** Thêm `(Nguồn: [2])` vào chú thích `Hình 2.6`, `(Nguồn: [3])` vào `Hình 2.7` và `(Nguồn: [18])` vào `Hình 2.8`.

- [ ] **`#9` `[Agent]` — Rà lại câu cam kết kho GitHub công khai và tự kiểm tra 31 liên kết tài liệu tham khảo**
  - **Vị trí:** `P2700`, `Danh mục tài liệu tham khảo [1]–[31]` (`P2702–P2732`), đối chiếu `artifacts/OHAYO_BangChung_BaoVe_2026/README_MUC_LUC_BANG_CHUNG.md`.
  - **Vấn đề:** 31 tài liệu tham khảo và liên kết `https://github.com/CuongTT-04/smart-lms-rag` chưa được kiểm chứng trực tuyến trong phiên rà này; ngoài ra `README_MUC_LUC_BANG_CHUNG.md` cho biết 18 sơ đồ thiết kế chưa đẩy lên Git (`02_SoDo_ThietKe_ChuaLenGit/`), hơi lệch câu *"Toàn bộ mã nguồn... và tài liệu triển khai được lưu trữ công khai"* ở `P2700`.
  - **Cách sửa:** Tự mở kiểm tra toàn bộ URL/DOI của `[1]–[31]` và kho GitHub; đẩy đủ các tài liệu cần công khai lên Git hoặc diễn đạt chính xác phạm vi lưu trên GitHub ở `P2700`.

- [ ] **`#10` `[Agent]` — Ghi chính xác cấu hình máy phát triển thực tế trong `Bảng 5.1`**
  - **Vị trí:** `Mục 5.1.1`, `Bảng 5.1` (`P2254`, `P2260`), đối chiếu `nonai-verification-20261206/RESULTS.md:L60`.
  - **Vấn đề:** `Bảng 5.1` ghi chung chung *"Intel Core i5/AMD Ryzen 5; RAM 16GB"*, không khớp máy thực tế ghi trong biên bản kiểm chứng (`Intel Core i5-14400F`, ~32 GB RAM).
  - **Cách sửa:** Ghi đúng thông số phần cứng của máy (hoặc các máy của hai thành viên) đã thực sự dùng khi phát triển và chạy thử.

- [ ] **`#35` `[Agent]` — Cập nhật `Hình 4.13` bổ sung chế độ thứ 4 (`Kiến thức tổng quát`)**
  - **Vị trí:** `Hình 4.13` (PDF tr. 102 / thân bài tr. 84) so với `Mục 4.3` (tr. 83).
  - **Vấn đề:** Sơ đồ chỉ vẽ 3 chế độ (`Hỏi đáp`, `Gợi ý ôn tập`, `Tóm tắt học liệu`), bỏ sót chế độ thứ 4 (`Kiến thức tổng quát`) dù văn bản ngay phía trên nêu *"Ayo hỗ trợ bốn tác vụ..."* và mã nguồn đã cài đặt.
  - **Cách sửa:** Vẽ lại `Hình 4.13` thêm nhánh *Kiến thức tổng quát* để khớp `Mục 4.3` và Chương V.

- [ ] **`#36` `[Agent]` — Cắt sạch mép dưới và ghi `(Nguồn: [14])` cho `Hình 2.4`**
  - **Vị trí:** `Hình 2.4` (PDF tr. 38 / thân bài tr. 20).
  - **Vấn đề:** Hình mượn từ bài báo QLoRA `[14]` nhưng thiếu `(Nguồn: [14])` trong chú thích và mép dưới ảnh vẫn lộ dải chữ bị cắt ngang của chú thích tiếng Anh gốc (`Figure 1: Different finetuning methods...`).
  - **Cách sửa:** Cắt sạch dải chữ thừa phía dưới (hoặc vẽ lại sơ đồ bằng tiếng Việt) và bổ sung `(Nguồn: [14])` vào chú thích hình.

### Gate 2 — Lập luận, Phản biện & Thống nhất số liệu (5 mục)

- [ ] **`#14` `[Agent]` — Bổ sung phân tích nguyên nhân `Base + RAG` tụt xuống `0% / 10%` ở `Hình 5.16`**
  - **Vị trí:** `Mục 5.3.2`, `Hình 5.16` (`P2499–P2501`), `Mục 5.4`, `Mục 6.1` (`P2634`).
  - **Vấn đề:** Trên `Hình 5.16` (tác vụ gợi ý), `Base LLM` đạt `63,3%` (nháp thiếu) và `66,7%` (nháp mâu thuẫn), nhưng `Base + RAG` tụt về `0%` và `10%`, trong khi `Ayo-Noob-1.0 + RAG` đạt `96,7%` và `83,3%`. Văn bản `P2499` bỏ qua hẳn cột `Base LLM` và không giải thích nguyên nhân `Base + RAG` sụp đổ, cũng chưa thảo luận đánh đổi tốc độ chậm hơn và mức chép nguyên văn cao hơn (`55,2%` vs `40,0%` khi tóm tắt) của `Ayo-Noob-1.0`.
  - **Cách sửa:** Thêm 1 đoạn phân tích nguyên nhân kỹ thuật ở `Mục 5.3.2` / `5.4.3` (kiểm tra lại đầu ra mẫu của `Base + RAG` xem có phải do prompt RAG dài làm vỡ định dạng/bỏ sót bước kiểm tra nháp hay không) và nêu rõ sự đánh đổi giữa tuân thủ sư phạm với độ trễ và độ trùng nguồn.

- [ ] **`#15` `[Agent]` — Xóa hoặc bổ sung chỗ dẫn chiếu mồ côi *"giới hạn 90 giây ở Chương III"***
  - **Vị trí:** `Mục 1.2.4` (`P0775`).
  - **Vấn đề:** Câu *"còn giới hạn 90 giây ở Chương III chỉ áp dụng cho bước sinh câu trả lời trong thí nghiệm ngoại tuyến"* trỏ tới một con số không tồn tại trong toàn bộ Chương III.
  - **Cách sửa:** Bỏ vế dẫn chiếu này, hoặc ghi rõ ngưỡng timeout thực tế đã dùng trong `Bảng 3.13` và sửa `P0775` cho khớp.

- [ ] **`#16` `[Agent]` — Khoanh rõ chênh điều kiện đo ở `Bảng 6.1` và dẫn 3 số đo độ trễ vào văn bản `Mục 5.3.3`**
  - **Vị trí:** `Bảng 1.3` (`P0753`, `P0773`), `Bảng 3.9` (`P1434`), `Mục 5.3.3` (`Hình 5.18–5.19`), `Bảng 6.1` (`P2604`, `P2629`).
  - **Vấn đề:** (1) `MT-02` đặt `Correctness ≥ 75%` cho hỏi đáp có truy xuất nhưng `Bảng 6.1` đối chiếu bằng holdout QA `173/200 (86,50%)` (nguồn cấp sẵn); (2) `MT-05` / `NFR-08` đặt `AI p95 ≤ 120 s` trên 50 câu phát triển nhưng Chương V chưa có phép đo 50 câu phát triển; (3) ba số liệu `QA P50 = 15,17 s`, `QA P95 = 41,44 s`, `gợi ý P95 = 8,47 s` ở `Bảng 6.1` chỉ xuất hiện trên hình, chưa được nêu trong văn bản/bảng ở `Mục 5.3.3`.
  - **Cách sửa:** Ghi rõ trong `Bảng 6.1` rằng `86,50%` là trên holdout nguồn cấp sẵn; nêu rõ tình trạng chưa đo 50 câu phát triển (`NFR-08`); và trích đầy đủ các số đo `P50 / P95` của `Hình 5.18–5.19` vào một bảng nhỏ hoặc đoạn văn ở `Mục 5.3.3`.

- [ ] **`#17` `[Agent]` — Giải thích rõ sự khác nhau giữa `1 lượt sinh đồng thời` và `GPU T4 x2 / 2 replicas`**
  - **Vị trí:** `Mục 1.3.5` (`P0836`), `Bảng 3.9` (`P1434`), `Hình 5.13` (`P2424`) vs `Bảng 5.1` (`P2266`), `Bảng 5.5` (`P2448`).
  - **Cách sửa:** Bổ sung 1–2 câu ở `Mục 5.1` hoặc `5.2.6` giải thích: `GenerationGate` ở phía backend LMS khóa mặc định 1 lượt sinh đồng thời (có thể cấu hình), còn phía gateway Kaggle chạy 2 replica trên 2 GPU T4 để dự phòng và sẵn sàng phân phối khi mở rộng giới hạn đồng thời.

- [ ] **`#18` `[Agent]` — Đồng bộ kết quả đo tải API & diễn tập khôi phục ngày `06/12/2026` vào Chương V–VI**
  - **Vị trí:** `Mục 5.4.4` (`P2576`), `Bảng 6.1` (`P2629–P2630`), `Mục 6.2.4` (`P2646`), `Bảng 6.3` (`P2683`), đối chiếu `nonai-verification-20261206/RESULTS.md`.
  - **Vấn đề:** Gói bằng chứng ngày `06/12/2026` đã có kết quả đo tải 5 API đọc (5.000 yêu cầu, 10 người dùng đồng thời, `P95 = 0,107–0,282 s ≤ 2 s`) và diễn tập sao lưu/khôi phục `pg_dump`/`pg_restore` (605 bản ghi, 35 tệp khớp), nhưng quyển đồ án vẫn viết *"chưa có thử tải"* và *"cần diễn tập khôi phục"*.
  - **Cách sửa:** Cập nhật ngắn gọn kết quả kiểm chứng ngày `06/12/2026` vào Chương V và VI, đồng thời giữ thái độ trung thực về giới hạn (mới đo 5 API đọc trên môi trường cục bộ và khôi phục logic trên cùng máy chủ, chưa đo tải đồng thời toàn trình có AI).

### Gate 3 — Cấu trúc & Dẫn chiếu (3 mục)

- [ ] **`#20` `[Agent]` — Bổ sung câu dẫn theo số hiệu cho 16 hình/bảng đang bị bỏ sót**
  - **Vị trí:**
    - **8 hình/bảng chưa từng được nhắc số hiệu ở đâu trong thân bài:** `Hình 3.9`, `Hình 3.10`, `Bảng 3.12`, `Hình 3.11`, `Hình 5.22`, `Hình 5.23`, `Hình 5.24`, `Hình 5.25`.
    - **8 hình/bảng Chương V chưa được nhắc số hiệu trong chính Chương V:** `Bảng 5.6`, `Hình 5.15`, `Hình 5.16`, `Hình 5.17`, `Hình 5.18`, `Hình 5.19`, `Hình 5.20` (`P2516` chỉ viết *"Biểu đồ bên dưới"*), `Hình 5.21`.
  - **Cách sửa:** Thêm câu dẫn đích danh số hiệu (ví dụ *"Như minh họa ở Hình 5.20..."*) ngay trước từng hình/bảng còn giữ lại.

- [ ] **`#21` `[Agent]` — Loại bỏ trùng lặp ở `Hình 5.15` và thay `Hình 5.21` bằng bảng số liệu chuẩn** *(xem cùng `#26`)*
  - **Vị trí:** `Hình 5.15` (`P2468–P2469`) và `Hình 5.21` (`P2526–P2527`).
  - **Vấn đề:** `Hình 5.15` (ảnh chụp JSON) lặp 100% số liệu của `Bảng 5.6` ngay phía dưới; `Hình 5.21` (ảnh chụp JSON) lặp 100% các số liệu vừa liệt kê ở `P2522–P2525`.
  - **Cách sửa:** Xóa `Hình 5.15` (lưu tệp JSON vào gói bằng chứng); thay `Hình 5.21` bằng một bảng Word chuẩn tổng hợp kết quả truy xuất theo môn/loại câu hỏi rồi cập nhật lại đánh số hình.

- [ ] **`#22` `[Agent]` — Hỏi giảng viên hướng dẫn về trang Tóm tắt (Abstract) và Lời cam đoan (Declaration)**
  - **Vị trí:** Phần đầu quyển (`P0001–P0201`).
  - **Vấn đề:** Bản thảo khớp tệp mẫu `Mau_quyen_DATN_Khoa_CNTT1.docx` (không có trang Tóm tắt và Lời cam đoan), nhưng khác hồ sơ cộng đồng `profiles/ptit.md`.
  - **Cách sửa:** Xác nhận trực tiếp với giảng viên hướng dẫn/Khoa CNTT1 xem bản nộp năm 2026 có yêu cầu thêm hai trang này hay giữ nguyên theo mẫu Khoa.

### Gate 4 — Hình thức, Sơ đồ & Font bảng (6 mục)

- [ ] **`#25` `[Agent]` — Làm rõ chữ trên `Hình 4.3` và `Hình 4.4` (hiện ~2–3 pt, không đọc được khi in)**
  - **Vị trí:** `Hình 4.3` (`P1897`, PDF tr. 88 / tr. 70) và `Hình 4.4` (`P1904`, PDF tr. 89 / tr. 71).
  - **Cách sửa:** Xoay ngang trang A4 (landscape) hoặc vẽ bản tổng thể lược bớt thuộc tính (chỉ giữ tên lớp/bảng, khóa chính/ngoại và quan hệ, dẫn người đọc xem chi tiết thuộc tính ở `Hình 4.5–4.7`).

- [ ] **`#26` `[Agent]` — Không dán ảnh chụp JSON nền tối (dark mode) vào quyển in**
  - **Vị trí:** `Hình 5.15` (`P2468`) và `Hình 5.21` (`P2526`).
  - **Cách sửa:** Xử lý đồng thời với `#21` (bỏ `Hình 5.15`, chuyển `Hình 5.21` sang bảng Word nền sáng).

- [ ] **`#27` `[Agent]` — Sửa tiêu đề bên trong biểu đồ `Hình 5.14`**
  - **Vị trí:** `Hình 5.14` (`P2462–P2463`, PDF tr. 128 / tr. 110, `word/media/image57.png`).
  - **Vấn đề:** Tiêu đề trong ảnh ghi `"Ayo-Noob-0.0 · Train loss và validation loss"` dễ gây hiểu nhầm là đường mất mát khi huấn luyện `Ayo-Noob-0.0`, trong khi thực tế là giai đoạn tinh chỉnh tiếp **`Ayo-Noob-0.0 → Ayo-Noob-1.0`** (327 bước).
  - **Cách sửa:** Vẽ lại biểu đồ với tiêu đề rõ giai đoạn (ví dụ: `"Tinh chỉnh Ayo-Noob-0.0 → Ayo-Noob-1.0 · Train loss và validation loss"`), đồng thời đẩy nhẹ vị trí nhãn số màu cam để không đè lên đường răng cưa (`#39`).

- [ ] **`#28` `[Script]` — Chuẩn hóa lề `Section 2–3` và kiểm tra cỡ chữ bảng khi in**
  - **Vị trí:** `Section 2–3` (lề trái `2,84 cm`, phải `1,76 cm`, dưới `1,45 cm` đi kèm lỗi Letter `#24`); `Section 4–6` (`2,5 / 2,5 / 3,0 / 2,0 cm` khớp mẫu Khoa CNTT1, chỉ khác `profiles/ptit.json` lề dưới `0,5 cm`).
  - **Cách sửa:** Khi chuyển `Section 2–3` sang A4 (`#24`), đặt lại lề chuẩn theo mẫu Khoa CNTT1 và kiểm tra bản in thử các bảng (`11 pt`).

- [ ] **`#37` `[Agent]` — Sửa 6 ô bảng bị lỗi font `Caudex`/`Cardo 13 pt` do dán từ Google Docs (`goog_rdk_*`)** *(cụ thể hóa `#30`)*
  - **Vị trí:**
    - `Bảng 1.3`, dòng `MT-02. Truy xuất`, cột 3 *(PDF tr. 27 / tr. 9)*: `"Trung bình ≥ 0,80 trên câu hỏi có bằng chứng chuẩn."`
    - `Bảng 4.2`, các dòng `RB1–RB4` *(PDF tr. 84 / tr. 66)*: `RB1 Trình duyệt → backend`, `RB2 PDF → xử lý học liệu`, `RB3 LMS → gateway Kaggle`, `RB4 Phản hồi mô hình → LMS`.
    - `Bảng B.2`, dòng `NFR-26`, cột 3 *(PDF tr. 162 / tr. 144)*: `"Page Recall@5 trung bình ≥ 0,80 trên các câu có trang chuẩn trong kho học liệu. Ghi rõ cách loại trang trùng và báo cáo kết quả theo môn."`
  - **Cách sửa:** Xóa khung Content Control (`goog_rdk_*`) hoặc dán lại chữ thuần (*Keep Text Only*) và đặt thống nhất `Times New Roman 11 pt` giống các ô xung quanh.

- [ ] **`#38` `[Agent]` — Cải thiện độ dễ đọc của `Hình 4.5`, `Hình 4.7` và `Hình 4.9`** *(mở rộng `#25`)*
  - **Vị trí:** `Hình 4.5` *(PDF tr. 90 / tr. 72, 20 thực thể)*, `Hình 4.7` *(PDF tr. 92 / tr. 74, 19 thực thể)*, `Hình 4.9` *(PDF tr. 97 / tr. 79, 7 đường sinh mạng)*.
  - **Vấn đề:** Đặt trên khổ A4 dọc làm cỡ chữ còn khoảng `4–5 pt`, khá khó đọc khi in.
  - **Cách sửa:** Xoay ngang trang A4 (landscape) cho các sơ đồ nhiều thực thể/nhiều cột hoặc tăng cỡ chữ trong file vẽ nguồn rồi xuất lại ảnh độ phân giải cao.

### Gate 5 — Hành văn & Thuật ngữ (2 mục)

- [ ] **`#31` `[Script]` — Thống nhất 6 cặp thuật ngữ và tên loại hình xuyên suốt quyển**
  - **Vị trí:** Toàn văn (ví dụ `P2006` vs `P2009–P2021`; `P0890–P0895`; `P2024` vs `P2055`; `P1126` vs `P1168`; `P0783` vs `P1839`; `P1455`, `P2505`).
  - **Các cặp cần chọn 1 cách viết duy nhất:**
    1. `sơ đồ tuần tự` vs `biểu đồ tuần tự` (`P2006`)
    2. `vectơ` (13 lần) vs `vector` (11 lần)
    3. `mô-đun` (4 lần) vs `module` (3 lần)
    4. `ca sử dụng` (24 lần) vs `use case` (13 lần)
    5. `dấu chìm` (10 lần) vs `watermark` (13 lần)
    6. *"mô hình fine-tune"* (`P1455`, `P2505`) → đổi thành *"mô hình tinh chỉnh"*.
  - **Cách sửa:** Dùng *Find & Replace* thống nhất toàn văn và lưu quy ước vào `docs/terms.md` / `docs/figures.md`.

- [ ] **`#32` `[Agent]` — Sửa lỗi gõ thiếu chữ trong chú thích `Hình 5.15`**
  - **Vị trí:** Danh sách hình vẽ (`P0532`) và `Mục 5.3.2` (`P2469`).
  - **Vấn đề:** Ghi *"Hình 5.15. Báo kết quả đo holdout..."* (thiếu chữ *"cáo"*).
  - **Cách sửa:** Nếu giữ hình thì sửa thành *"Báo cáo kết quả..."* (và cập nhật lại Danh sách hình vẽ); nếu bỏ `Hình 5.15` theo `#21` thì lỗi này tự hết.

---

## Ưu tiên 3 — Mức Thấp (8 mục)

- [ ] **`#11` `[Agent]` — Xuất lại bản `.pdf` mới trực tiếp từ `.docx` bản chốt cuối**
  - **Vị trí:** `01_QuyenDoAn_BanCuoi/E2_QuyenDoAn2026_Revised.docx` (`15:58:29`) vs `.pdf` (`15:13:08`, ngày `16/12/2026`).
  - **Cách sửa:** Sau khi sửa xong mọi mục trên trong `.docx`, xuất lại `.pdf` mới làm bản chốt duy nhất.

- [ ] **`#23` `[Agent]` — Đồng nhất tên `UC-11` và `UC-17` giữa `Bảng 3.2` và `Phụ lục A`**
  - **Vị trí:** `P1216` vs `P2886` (`UC-11`); `P1240` vs `P2939` (`UC-17`).
  - **Cách sửa:** Chọn một tên gọi duy nhất cho `UC-11` và `UC-17` ở cả hai bảng.

- [ ] **`#29` `[Script]` — Tối ưu tỉ lệ phóng thu ảnh & nén phần đã crop của `Hình 5.1`** *(đã đính chính ở Lần rà 2)*
  - **Vị trí:** `Hình 5.1` (`image44.png`, `2,06 MB`), `Hình 3.16`, `Hình 5.20`, `Hình 5.21`.
  - **Ghi nhận đính chính:** `Hình 5.1` *(PDF tr. 117 / tr. 99)* thực tế **đã crop gọn trong Word** nên ảnh nền thư viện bên phải không hiện khi in; chỉ cần dùng *Picture Format → Compress Pictures → Delete cropped areas of pictures* nếu muốn giảm dung lượng tệp `.docx` và giữ tỉ lệ hiển thị các hình đồng đều hơn.

- [ ] **`#30` `[Agent]` — Đồng nhất giãn dòng thân bài & sửa số thứ tự `[12]`, `[14]` ở trang Đề cương**
  - **Vị trí:** Thân bài `.docx` (giãn dòng xen kẽ `1,2` / `1,15` / `1,05`) và trang Đề cương mục `3/ Tài liệu tham khảo` (`P0064–P0065` nhảy thẳng `[12]`, `[14]`). *(Phần 9 run chữ `Caudex`/`Cardo` đã được chỉ rõ vị trí tại `#37`.)*
  - **Cách sửa:** Chọn thống nhất 1 mức giãn dòng (theo mẫu Khoa CNTT1) cho toàn bộ đoạn văn xuôi và đánh lại số `[1]`, `[2]` ở trang Đề cương (hoặc ghi chú rõ dẫn theo danh mục cuối quyển).

- [ ] **`#33` `[Agent]` — Chỉnh 2 chỗ ngôn ngữ kỹ thuật nội bộ / pha tiếng Anh nhẹ**
  - **Vị trí:** `Bảng 1.7` (`P0860`: *"trong thư mục docs/"*) và `Mục 4.2.3` (`P1941`: *"sau khi giao dịch SQL đã commit"*).
  - **Cách sửa:** Đổi thành *"trong bộ tài liệu kỹ thuật đi kèm"* (hoặc nêu rõ tên tệp) và *"sau khi giao dịch SQL được xác nhận (commit)"*.

- [ ] **`#34` `[Script]` — Tách bớt các đoạn văn xuôi quá dài (> 60–80 từ)**
  - **Vị trí:** Chủ yếu ở Mở đầu và Chương I–II (`P0629–P0634`, `P0644–P0646`, `P0660–P0666`, `P0775–P0788`, `P0871–P0918`).
  - **Cách sửa:** Đọc lướt các đoạn dài nhất và tách câu cho gọn, dễ theo dõi.

- [ ] **`#39` `[Agent]` — Sửa 5 chi tiết trực quan nhỏ trên hình chụp và bảng**
  - **Vị trí & Cách sửa:**
    1. `Hình 2.6` *(PDF tr. 42, NotebookLM)*: thay ảnh chụp tối nền từ workspace dự án ngoài lề (*"Quản lý Đa kho SRS_v1.0"*) bằng ảnh giao diện chính thức/sáng nền rõ chữ.
    2. `Bảng 4.10` *(PDF tr. 105)*: mở nhẹ độ rộng cột mã lỗi để `SUMMARY_GENERATION_FAILED` không bị gãy giữa từ (`FAIL` / `ED;`).
    3. `Hình 5.6` *(PDF tr. 120, Video tương tác)*: thay câu hỏi giữ chỗ (*"Trong video, nụ hoa đang làm gì?"*) bằng câu hỏi đúng nội dung học phần và cắt gọn mép dưới không bị cắt mờ dòng `"Câu hỏi đã trả lời"`.
    4. `Hình 5.13` *(PDF tr. 126, Hạn mức AI)*: chụp rộng thêm mép dưới ~10 px để không cắt mất chữ `"sinh."` ở khung ghi chú xanh.
    5. `Hình 5.14` *(PDF tr. 128, Biểu đồ mất mát)*: dời nhãn số màu cam (`0,3319`, `0,2381`, `0,2313`) tránh đè lên đỉnh răng cưa `Train loss`.

- [ ] **`#40` `[Agent]` — Luôn cập nhật Mục lục và xuất PDF trực tiếp bằng Microsoft Word**
  - **Vị trí:** Toàn tệp `E2_QuyenDoAn2026_Revised.docx`.
  - **Lý do:** Mở/xuất tệp bằng LibreOffice hoặc Google Docs làm vỡ 5 công thức OMML `(2.2)–(2.4), (3.2)–(3.3)` thành ký tự lỗi (`¿`, `~`, `□`), mất họa tiết bìa `-----🙞🙜🕮🙞🙜-----`, và đẩy cuối Chương III sang trang mới làm lệch toàn bộ số trang Mục lục/Danh sách hình/bảng từ Chương IV trở đi.
  - **Cách sửa:** Chỉ dùng **Microsoft Word** khi hoàn thiện, bấm `Ctrl+A → F9` (*Update entire table*) cho Mục lục, Danh sách hình vẽ, Danh sách bảng, kiểm tra nhanh lại công thức và trang bìa rồi xuất PDF.

---

*Sau khi xử lý các mục trên, sinh viên tự cập nhật cột **Quyết định của sinh viên** trong `docs/gate-record.md` và gửi lại bản đã chỉnh sửa nếu muốn chạy thêm một lần rà mới.*
