"""
Kiểm thử checkpoint LS (loaded_batches) trên PostgreSQL thật, không cần Mage/dbt.

Chạy (cần một PostgreSQL trống; mặc định dùng biến môi trường POSTGRES_* như etl_log.py):
    python tests/test_checkpoint_ls.py

Script tự tạo schema control + bảng control.etl_batch_log từ postgres/init/01_init.sql,
TRUNCATE bảng rồi mô phỏng 5 kịch bản. Thoát với mã 1 nếu có kịch bản sai.
KHÔNG chạy trên database đang chứa log ETL thật (script sẽ TRUNCATE bảng log).
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from lab_project.utils import etl_log  # noqa: E402
from lab_project.utils.etl_log import get_connection, loaded_batches  # noqa: E402


def reset():
    sql = (ROOT / 'postgres' / 'init' / '01_init.sql').read_text(encoding='utf-8')
    conn = get_connection()
    with conn, conn.cursor() as cur:
        cur.execute(sql)
        cur.execute('TRUNCATE control.etl_batch_log RESTART IDENTITY;')
    conn.close()


def log(batch, pipeline, status, mode='INCREMENTAL'):
    conn = get_connection()
    with conn, conn.cursor() as cur:
        cur.execute(
            'INSERT INTO control.etl_batch_log (pipeline_name, batch_file, load_mode, status, completed_at) '
            'VALUES (%s,%s,%s,%s,NOW())', (pipeline, batch, mode, status))
    conn.close()


ING, DBT = 'hotel_ingestion_pipeline', 'hotel_dbt_build'

CASES = []


def case(name, expect_done):
    def deco(fn):
        CASES.append((name, expect_done, fn))
        return fn
    return deco


@case('K1 chạy trọn vẹn: ingestion SUCCESS -> dbt SUCCESS', True)
def k1():
    log('b1.csv', ING, 'SUCCESS'); log('b1.csv', DBT, 'SUCCESS')
    return 'b1.csv'


@case('K2 stage đã nạp nhưng dbt FAILED (dbt run lỗi)', False)
def k2():
    log('b2.csv', ING, 'SUCCESS'); log('b2.csv', DBT, 'FAILED')
    return 'b2.csv'


@case('K3 stage đã nạp rồi tiến trình chết trước khi dbt kịp ghi log (lần đầu)', False)
def k3():
    log('b3.csv', ING, 'SUCCESS')
    return 'b3.csv'


@case('K4 chạy lại batch đã hoàn tất: ingestion mới SUCCESS, dbt chết không kịp log (timeout/kill)', False)
def k4():
    log('b4.csv', ING, 'SUCCESS'); log('b4.csv', DBT, 'SUCCESS')   # lần 1 hoàn tất
    log('b4.csv', ING, 'SUCCESS')                                   # lần 2: stage nạp lại, dbt không ghi log
    return 'b4.csv'


@case('K5 sau K2 chạy lại thành công: ingestion RETRY_SUCCESS -> dbt SUCCESS', True)
def k5():
    log('b5.csv', ING, 'SUCCESS'); log('b5.csv', DBT, 'FAILED')
    log('b5.csv', ING, 'RETRY_SUCCESS'); log('b5.csv', DBT, 'SUCCESS')
    return 'b5.csv'


if __name__ == '__main__':
    reset()
    batches = {}
    for name, expect, fn in CASES:
        batches[name] = (fn(), expect)
    done = loaded_batches()
    bad = 0
    print(f'loaded_batches() = {sorted(done)}')
    for name, (b, expect) in batches.items():
        got = b in done
        ok = got == expect
        bad += not ok
        print(f"[{'PASS' if ok else 'FAIL'}] {name} | mong đợi đã-hoàn-tất={expect} | thực tế={got}")
    print(f'\nTổng: {len(batches) - bad}/{len(batches)} kịch bản đúng')
    sys.exit(1 if bad else 0)
