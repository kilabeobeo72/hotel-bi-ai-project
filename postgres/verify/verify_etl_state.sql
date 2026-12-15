-- Kiểm tra trạng thái ETL sau mỗi bước test lỗi giữa chừng.
-- Chạy: docker exec -i lab-postgres psql -U postgres -d dw_lab < postgres/verify/verify_etl_state.sql

\echo '=== 1. Số dòng stage vs dds ==='
SELECT (SELECT COUNT(*) FROM stage.raw_hotel_bookings)            AS stage_rows,
       (SELECT COUNT(DISTINCT record_hash) FROM stage.raw_hotel_bookings) AS stage_distinct_hash,
       (SELECT COUNT(*) FROM dds.fact_bookings)                    AS fact_rows,
       (SELECT COUNT(DISTINCT booking_key) FROM dds.fact_bookings) AS fact_distinct_key;

\echo '=== 2. 12 dòng log gần nhất ==='
SELECT run_id, pipeline_name, batch_file, load_mode, status,
       rows_extracted, rows_valid, rows_rejected, LEFT(error_message, 80) AS error_message
FROM control.etl_batch_log ORDER BY run_id DESC LIMIT 12;

\echo '=== 3. Batch được checkpoint LS coi là đã hoàn tất (bản sao logic loaded_batches) ==='
WITH latest_ing AS (
    SELECT DISTINCT ON (batch_file) batch_file, status, run_id
    FROM control.etl_batch_log WHERE pipeline_name = 'hotel_ingestion_pipeline'
    ORDER BY batch_file, run_id DESC),
latest_dbt AS (
    SELECT DISTINCT ON (batch_file) batch_file, status, run_id
    FROM control.etl_batch_log WHERE pipeline_name = 'hotel_dbt_build'
    ORDER BY batch_file, run_id DESC)
SELECT i.batch_file, i.status AS ingestion_status, d.status AS dbt_status
FROM latest_ing i JOIN latest_dbt d ON i.batch_file = d.batch_file
WHERE i.status IN ('SUCCESS','WARNING','RETRY_SUCCESS')
  AND d.status IN ('SUCCESS','WARNING','RETRY_SUCCESS')
  AND d.run_id > i.run_id
ORDER BY i.batch_file;

\echo '=== 4. Idempotency: không được có record_hash trùng trong stage ==='
SELECT COUNT(*) AS duplicate_hash_groups FROM (
    SELECT record_hash FROM stage.raw_hotel_bookings GROUP BY record_hash HAVING COUNT(*) > 1) t;

\echo '=== 5. Đối soát stage -> fact (dòng bị loại bởi bộ lọc stg / INNER JOIN dim) ==='
SELECT (SELECT COUNT(*) FROM stage.raw_hotel_bookings) - (SELECT COUNT(*) FROM dds.fact_bookings) AS rows_not_in_fact;
