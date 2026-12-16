# Backend quản lý prompt, Kaggle chỉ chạy suy luận

Backend thực hiện kiểm quyền, retrieval/rerank, memory, tạo messages/prompt, chọn model, repair/retry, đọc đầu ra và kiểm citation. Backend dùng lại `RAGPipeline` và `rag.summary.step`, với `RemoteModelProvider` thay cho provider CUDA.

Kaggle giữ tokenizer/chat template Qwen, checkpoint NF4 và hai replica GPU. Nó nhận `/completion` để đếm token hoặc sinh raw `ModelOutput`; không tạo prompt học thuật, không xử lý nguồn, không tự dựng memory hay citation. Hai profile `base_rag`/`tuned_rag` dùng cùng trọng số nền; Base tắt LoRA trong request, Noob bật LoRA. Khóa riêng mỗi GPU ngăn trộn trạng thái adapter. Đây chưa phải kết quả so sánh logits với Base nạp độc lập.

## Chuyển phiên đang chạy

1. Giữ phiên Noob T4 x2 và hai Secrets hiện có. Chạy riêng cell `OHAYO_BACKEND_INFERENCE_V1` cuối notebook cập nhật; không restart hoặc Run All khi model đã nạp. Cell này thay cell model-profiles cũ.
2. Không gửi câu hỏi khác lúc cập nhật. Cell dừng nhận yêu cầu cũ và chờ chúng kết thúc trước khi chuyển adapter; URL và hai model được giữ lại. Nếu drain chưa xong, cell đóng listener và giữ config/model để chạy lại sau; không đọc health của server đã dừng.
3. Đợi `COMPLETION_GATEWAY_READY` và `COMPLETION_GPU_SMOKE_PASSED`. JSON cuối cell là dữ liệu riêng tư, không đưa lên Git. `READY` không thay thế kiểm nghiệm RAG, memory, summary hoặc citation.
4. Chuyển backend sau khi health xác nhận đúng giao thức, dùng Python ở môi trường có python-dotenv:

```powershell
.\.venv\Scripts\python.exe scripts/configure_kaggle_inference.py --url https://TEN-MIEN-NGROK --use-env-token --dual-gpu --backend-pipeline --chat-memory --qa-rerank 1 --expected-adapter-sha256 0fddb2bcad2dc49fc20c49c4154f2d8b91c98e3aabec976d168587ba7d5554da
docker compose up -d --no-deps --force-recreate backend
```

Lệnh kiểm health/identity trước khi ghi `.env`. Nó đặt `AI_GENERATOR=apps.ai.backend_inference.generate_answer`, giữ token riêng tư, URL và các cấu hình truy xuất khác. Gateway cũ không có `completion_v1` bị từ chối; không fallback sang pipeline/prompt cũ trên Kaggle.

## Giao thức

`POST /completion` xác thực Bearer token, body giới hạn 1 MiB:

- `protocol=completion_v1`, `action=count_tokens|generate`.
- `model_profile=base_rag|tuned_rag`, khớp header `X-OHAYO-Model-Profile`.
- `messages` do BE tạo và SHA-256 canonical JSON; gateway không thay messages.
- `config`: model, revision, max input/output tokens, timeout, temperature. Không có `prompt_version` vì thuộc BE.
- `options` chỉ cho phép max_new_tokens, timeout_seconds, json_schema, output_regex. Các giới hạn được kiểm lại tại gateway; không nhận tùy ý tham số sinh model.

Receipt gắn protocol, prompt hash, profile, model/revision và GPU với mỗi câu trả lời. Backend kiểm receipt, usage, completion và output trước khi đưa qua parser/citation; lỗi không trả raw text hoặc thông tin kết nối ra giao diện. Không gửi trực tiếp token/giao thức này cho trình duyệt.

## Model, tác vụ và quyền

Combobox trên web gửi `model_profile` qua API LMS. Lượt chat lưu profile để mã lượt gửi lại không bị dùng cho model khác. Summary lưu profile trong task; tiếp tục task luôn dùng profile ban đầu. Các lượt cũ chưa có thông tin model giữ giá trị trống, không tự suy đoán lịch sử huấn luyện.

Backend kiểm lại quyền và phiên bản học liệu trước mỗi RPC bên trong pipeline, gồm bước sinh sau đếm token; kiểm kết quả/phạm vi lần cuối vẫn giữ ở service LMS. TEST, hint, thu hồi quyền và citation dùng các quy tắc hiện có.

Sửa câu chữ prompt tại BE không cần cập nhật cell. Đổi model/tokenizer, cách dùng adapter, giao thức hoặc giới hạn suy luận vẫn phải cập nhật dịch vụ Kaggle. Các thay đổi prompt cần được đánh giá lại; chuyển vị trí chạy không tự cải thiện chất lượng model.


## Gợi ý tự nhiên với gateway tương thích

Notebook hai mô hình giữ các đường /generate và /summary đang dùng, đồng thời mở
/completion có xác thực trên cùng dịch vụ. Các đường gọi dùng chung giới hạn yêu cầu
và khóa GPU, không nạp thêm bản Qwen.

Với AI_GENERATOR=apps.ai.remote.generate_answer, luồng gợi ý có tutoring được chuyển
sang natural_hints tại backend. Không cần chuyển toàn bộ hệ thống sang compute-only
hoặc thay .env. Backend tạo prompt, gửi đề công khai, câu hỏi/bản nháp, tối đa ba lượt
gợi ý và các đoạn nguồn đã kiểm quyền. Model tự viết phần hướng dẫn; backend kiểm
cấu trúc, giới hạn sinh, model/profile, citation và quyền hiện hành trước khi lưu.

Câu hỏi cụ thể trong lượt practice được dùng làm truy vấn chính, thay vì luôn ghép
toàn bộ đề. Mục đánh số được giải theo đề giáo viên đã lưu. Câu hỏi tìm trang được
hiển thị bằng metadata citation thực tế. Các kiểm tra không thay thế đánh giá ngữ nghĩa:
citation hợp lệ chưa chứng minh mọi ý đều được nguồn hỗ trợ, và chỉ dẫn không giải hộ
không bảo đảm phát hiện mọi cách yêu cầu lời giải.

Chạy riêng cell cap-nhat-goi-y-tu-nhien.py trong session hai model đang chạy,
chờ NATURAL_HINT_READY rồi gửi câu hỏi mới trên OHAYO. Không restart, không Run All,
không thay dataset. Với phiên mới, dùng notebook bốn cell đã cập nhật; cell cuối cài dịch vụ
trước khi kiểm thử và xuất kết quả. Kiểm thử notebook xác nhận đường truyền hai profile;
nghiệm thu chất lượng gợi ý cần thực hiện qua backend khi Kaggle kết nối.

Đáp án và tiêu chí chấm riêng của giáo viên không được đưa vào prompt. Quy tắc TEST,
quyền truy cập, kiểm phiên bản nguồn và trạng thái vận hành tiếp tục áp dụng.
Không train hoặc cập nhật trọng số trong thay đổi này.


## Hỏi đáp được điều phối tại backend

Với AI_GENERATOR=apps.ai.remote.generate_answer, mode qa dùng pipeline
backend_inference và gọi /completion có xác thực. Prompt, lịch sử, chọn nguồn và
kiểm định câu trả lời chạy tại backend; notebook hai model chỉ thực thi mô hình.
Không dùng /generate cũ làm đường dự phòng nếu /completion không tương thích.
Không cần nạp lại model khi chỉ sửa prompt hoặc bộ kiểm định phía backend.

Hỏi đáp ưu tiên câu trả lời trực tiếp, diễn giải tự nhiên và citation theo từng ý.
Khi sai gán nguồn, mô hình có một lần sửa trong thời hạn còn lại, thay vì mặc định
chuyển thành chép nguyên văn. Câu hỏi định nghĩa ưu tiên đoạn định nghĩa thực sự nếu
truy xuất có đoạn đó; phần lịch sử hoặc phân loại không thay thế định nghĩa.
Các quy trình đầy đủ cần giữ đúng bước vẫn dùng nhánh bảo toàn thứ tự nguồn.

FAISS và trọng số BM25 giữ nguyên. Với câu hỏi định nghĩa, ưu tiên đoạn định nghĩa trong\ntập 20 ứng viên đã kiểm quyền trước khi chọn nguồn gửi mô hình.\nThay đổi không huấn luyện adapter, không đổi hint hay summary, không bỏ kiểm
quyền, phiên bản, citation hoặc giới hạn sinh. Kiểm tra ID nguồn và vài mẫu lỗi xác định
không chứng minh toàn bộ ý diễn giải đều đúng; chất lượng vẫn cần đối chiếu nguồn.


### Chặn câu hỏi ngoài học liệu

Mode qa kiểm tra liên quan giữa câu hỏi và các đoạn truy xuất trước khi cấp lượt sinh.
Câu hỏi rõ ràng không có điểm neo nội dung trả về INSUFFICIENT_EVIDENCE, không có citation
và không gọi mô hình. Chế độ general vẫn dùng luồng kiến thức tổng quát riêng.
Sau sinh, backend kiểm thêm điểm neo từ vựng giữa mỗi ý và đoạn được dẫn; đầu ra không
đạt bị chặn, không được ghi hoàn tất như một câu trả lời hợp lệ. Các kiểm tra này dùng
chung cho mọi chủ đề, không dùng danh sách cấm tên người hay câu hỏi cụ thể. Đây là
kiểm tra bảo thủ về liên quan, chưa thay thế kiểm chứng ngữ nghĩa đầy đủ và có thể từ
chối các câu diễn đạt rất khác từ ngữ của nguồn.


## Chu kỳ hạn mức AI

Hạn mức của từng tài khoản tính theo chu kỳ cố định 60 phút, bắt đầu từ bước sinh AI
đầu tiên được hệ thống nhận. Dùng hết trước khi đủ 60 phút sẽ bị chặn đến cuối chu kỳ.
Toàn bộ hạn mức được làm mới cùng lúc; lần dùng đầu tiên tiếp theo bắt đầu chu kỳ mới.
Chỉ mở bảng hạn mức hoặc gửi yêu cầu bị từ chối chưa bắt đầu chu kỳ.

Bộ đếm nằm trong AIUsageWindow và được khóa chung với cấp lượt sinh, dùng chung cho
mọi phiên chat, model và tiến trình HTTP. Giới hạn lượt đồng thời và hàng đợi vẫn riêng.
Entrypoint Docker gọi reset_ai_quotas sau migrate mỗi khi backend khởi động: đổi epoch
dùng chung và làm mới hạn mức mọi tài khoản, không xóa GenerationEvent hoặc lịch sử chat.
Chạy manage.py shell/test/check hoặc restart riêng worker không làm mới hạn mức.
