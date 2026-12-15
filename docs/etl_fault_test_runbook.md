# Runbook test lỗi ETL giữa chừng (phần của Dương)

Mục tiêu: chứng minh (1) stage nạp theo transaction, (2) checkpoint LS không đánh dấu sai khi dbt lỗi,
(3) chạy lại cho kết quả sạch, không nhân đôi (idempotency). Mỗi bước chạy `postgres/verify/verify_etl_state.sql`
và chép kết quả vào bảng ở cuối file.

Chạy kiểm thử logic checkpoint (không cần Mage/dbt, cần một PostgreSQL trống):
`python tests/test_checkpoint_ls.py`  → mong đợi 5/5 kịch bản PASS.

## 0. Chuẩn bị
```bash
git pull origin main
docker compose up -d --build
python data/split_batches.py                 # cần data/hotel_bookings.csv
docker exec -i lab-postgres psql -U postgres -d dw_lab -c "TRUNCATE control.etl_batch_log RESTART IDENTITY;"
rm -f data/rejected/dq_metadata_rules.csv    # tránh dòng DQ trùng của các lần chạy thử trước
```
Không chạy `seed_etl_history.sql` trong lúc test (nó nạp log giả).

Lệnh chạy một batch (thay tên file và chế độ):
```bash
docker exec lab-mage mage run lab_project hotel_ingestion_pipeline \
  --runtime-vars '{"batch_file":"batch_01_full_2015_2016.csv","load_mode":"FULL"}'
```

## 1. Nền: nạp sạch
1. batch_01 (FULL) → chạy verify (V1). 2. batch_02 (INCREMENTAL) → verify (V2).

## 2. Kịch bản lỗi: stage đã nạp nhưng dbt fail
1. Cố ý làm dbt lỗi:
   `docker exec lab-mage bash -c "cd /home/src/lab_project/dbt/hotel_dw/models/marts && cp fact_bookings.sql /tmp/fact_bookings.bak && echo 'SELECT 1/0 FROM nowhere_table' >> fact_bookings.sql"`
2. Chạy batch_03 (INCREMENTAL). Mong đợi: block `load_stage_hotel` SUCCESS, block `run_dbt_build` FAILED. Verify (V3):
   - mục 2: có dòng ingestion batch_03 = SUCCESS/WARNING và dòng `hotel_dbt_build` = FAILED;
   - mục 3: **không** có batch_03;
   - mục 1: stage_rows đã tăng, fact_rows vẫn như sau V2.
3. Chạy trigger AUTO trong khi lỗi còn đó (`batch_file=AUTO`): mong đợi batch_03 vẫn được chọn lại (chưa hoàn tất).
4. Khôi phục: `docker exec lab-mage bash -c "cp /tmp/fact_bookings.bak /home/src/lab_project/dbt/hotel_dw/models/marts/fact_bookings.sql"` hoặc `git checkout -- lab_project/dbt/hotel_dw/models/marts/fact_bookings.sql`.

## 3. Rerun (idempotency)
1. Chạy AUTO. Mong đợi: chọn batch_03, status ingestion = RETRY_SUCCESS, dbt SUCCESS. Verify (V4): batch_03 có trong mục 3; mục 4 = 0.
2. Chạy lại batch_03 thủ công lần nữa: stage_rows và fact_rows không đổi (V5).
3. Chạy các batch còn lại / AUTO tới khi trả "không có batch mới". Kết quả cuối mong đợi: fact_rows = **119.209** (kế hoạch nhóm); `rows_not_in_fact` = số dòng bị lọc ở stg (adults+children+babies = 0).

## 4. Batch lỗi để lấy dq_metadata_rules.csv
Chạy `batch_04_corrupted_test.csv` (mong đợi WARNING, 13/40 dòng bị loại) và `batch_05_bad_schema.csv` (mong đợi FAILED, R01). Mở `data/rejected/dq_metadata_rules.csv`.

## 5. Bảng ghi kết quả (điền từ output thật)
| Bước | stage_rows | fact_rows | Log ingestion | Log dbt | Có trong checkpoint LS? | Hash trùng |
|---|---|---|---|---|---|---|
| V1 batch_01 FULL | | | | | | |
| V2 batch_02 INC | | | | | | |
| V3 batch_03, dbt lỗi | | | | | không | |
| V4 rerun AUTO | | | | | có | 0 |
| V5 rerun batch_03 lần 2 | | | | | có | 0 |
| V6 batch_04 corrupted | | | | | | |
| V7 batch_05 bad schema | | | | | | |
