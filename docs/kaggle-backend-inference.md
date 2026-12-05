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
