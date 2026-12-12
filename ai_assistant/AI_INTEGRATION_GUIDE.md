# TÀI LIỆU HƯỚNG DẪN TÍCH HỢP GENERATIVE AI VÀO HỆ THỐNG BI
**Đề tài:** Hotel Booking Demand Analytics & AI Copilot  
**Kiến trúc:** PostgreSQL Data Warehouse (`dds` & `control`) + Google Gemini API (`google-genai`) + Streamlit

---

## 1. Kiến trúc Tích hợp (Retrieval-Grounded Analytics)

Hệ thống không cho phép LLM tự trả lời theo trí nhớ mà bắt buộc đi qua quy trình 3 bước khép kín để đảm bảo **0% Hallucination**:

1. **Truy xuất Ngữ cảnh Thực (`ai_assistant/db_context.py`):**
   - Khi người dùng đặt câu hỏi hoặc chọn bộ lọc (`Year`, `Hotel`, `Market Segment`), backend chạy các truy vấn SQL tổng hợp trực tiếp trên PostgreSQL schema `dds` (6 bảng Star Schema) và `control.etl_batch_log`.
   - Đóng gói dữ liệu thực tế thành tài liệu Markdown có cấu trúc (`build_grounded_context_markdown()`).
2. **Tạo phân tích có ràng buộc (`ai_assistant/prompts.py`):**
   - Gắn `GROUNDED_SYSTEM_INSTRUCTION` cùng tài liệu ngữ cảnh và gửi tới Google Gemini API qua SDK chính thức `google-genai`.
   - Đối với câu hỏi truy vấn chi tiết (NL2SQL), hệ thống truyền `DW_SCHEMA_REFERENCE` để sinh câu lệnh `SELECT` hợp lệ, thực thi qua chốt chặn bảo mật chỉ đọc và đưa bảng kết quả thật về cho AI diễn giải.
3. **Giao diện tương tác & Đối chiếu (`ai_assistant/app.py`):**
   - Cung cấp 4 phân hệ: Dashboard & Phân tích AI, AI Chat Box (NL2SQL), Giám sát nhật ký ETL, và Kiểm chứng AI.

---

## 2. Cấu hình Tham số Mô hình (Parameters)

| Tham số | Giá trị cấu hình | Mục đích kỹ thuật |
| :--- | :--- | :--- |
| **SDK** | `google-genai >= 2.30.1` | Sử dụng phương thức `client.interactions.create()`. |
| **Model mặc định** | `gemini-3.5-flash-lite` | Tốc độ phản hồi nhanh (2–3 giây), chi phí thấp, hỗ trợ tốt tiếng Việt & SQL. |
| **Failover Models** | `gemini-3.8-flash`, `gemini-3.1-flash-lite` | Tự động chuyển đổi nếu model chính gặp lỗi quá tải tạm thời (`503` / `429`). |
| **`temperature` (Tóm tắt / Chat)** | `0.1` | Giảm thiểu tính sáng tạo ngẫu nhiên, bám sát số liệu trong Grounded Context. |
| **`temperature` (Sinh SQL - NL2SQL)** | `0.0` | Sinh câu lệnh PostgreSQL `SELECT` xác định (deterministic). |
| **`thinking_level`** | `minimal` | Giảm độ trễ suy luận cho tác vụ truy xuất và diễn giải số liệu BI. |
| **`store`** | `False` | Không lưu trữ lịch sử prompt lên máy chủ API ngoài phiên xử lý. |

---

## 3. Quy tắc, Phạm vi và Chốt chặn Bảo mật (Rules, Scope & Guardrails)

### 3.1. Rules (Quy tắc sinh câu trả lời)
- Mọi nhận định, so sánh và đề xuất giải pháp bắt buộc phải trích dẫn con số cụ thể từ dữ liệu `dds` / `control` đã truy vấn.
- Mọi kết quả truy vấn NL2SQL đều hiển thị công khai **câu lệnh SQL đã chạy** và **bảng dữ liệu gốc** ngay bên dưới câu trả lời để người dùng kiểm chứng chéo.

### 3.2. Scope (Phạm vi hỗ trợ)
- **Trong phạm vi (`In-Scope`):** Các câu hỏi phân tích kinh doanh khách sạn (*City Hotel*, *Resort Hotel*, giai đoạn 2015–2017: lượng đặt phòng, doanh thu thực thu, thất thoát hủy phòng, ADR, Lead Time, kênh bán, chính sách đặt cọc, quốc tịch, nâng hạng phòng) và tình trạng vận hành pipeline ETL (`control.etl_batch_log`).
- **Ngoài phạm vi (`Out-of-Scope`):** Hàm `is_in_scope_question()` và System Prompt từ chối thẳng các câu hỏi không liên quan (thời tiết, chứng khoán, nhân sự, dữ liệu ngoài bảng `dds`/`control`).

### 3.3. Security Guardrail (Bảo mật Cơ sở dữ liệu)
- Hàm `execute_safe_readonly_sql()` kiểm tra biểu thức chính quy trước khi thực thi:
  - Chỉ chấp nhận câu lệnh bắt đầu bằng `SELECT` hoặc `WITH`.
  - Chặn tuyệt đối mọi từ khóa thay đổi dữ liệu hoặc cấu trúc: `INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `TRUNCATE`, `CREATE`, `GRANT`, `REVOKE`, `COPY`, `EXECUTE`.

---

## 4. Hạn chế của Giải pháp (Limitations)

1. **Độ tươi của dữ liệu (Data Freshness):** AI đọc trực tiếp từ tầng `dds` và `control`; do đó nếu batch CSV mới chưa được Mage.ai + dbt nạp và biến đổi xong, AI sẽ phản ánh trạng thái của lần nạp hoàn tất gần nhất.
2. **Độ phức tạp của truy vấn NL2SQL:** Các câu hỏi đòi hỏi nhiều phép tính cửa sổ phức tạp hoặc lồng ghép nhiều tầng điều kiện nghiệp vụ không có sẵn trong `DW_SCHEMA_REFERENCE` có thể cần đặt câu hỏi tách nhỏ theo từng bước trong AI Chat Box.
3. **Phụ thuộc hạ tầng API bên ngoài:** Khi sử dụng gói miễn phí (Free Tier) của Google AI Studio vào giờ cao điểm, API có thể trả về mã `503` hoặc giới hạn tốc độ `429`; hệ thống đã cài đặt cơ chế chuyển model dự phòng và bộ tổng hợp SQL nội bộ để đảm bảo không gián đoạn dịch vụ.

---

## 5. Kiểm chứng Độ chính xác (Validation)

Chạy script kiểm chứng tự động để xuất file kết quả `ai_assistant/validation_results.csv`:

```bash
python ai_assistant/validate_ai.py
```

Bộ kiểm chứng tự động rà soát 6 kịch bản: từ chối câu hỏi ngoài phạm vi (`VAL-01`), chặn SQL phá hoại `DELETE` (`VAL-02`), kiểm tra khớp KPI tổng quan (`VAL-03`), và đối chiếu kết quả NL2SQL với truy vấn gốc PostgreSQL (`VAL-04`, `VAL-05`, `VAL-06`).
