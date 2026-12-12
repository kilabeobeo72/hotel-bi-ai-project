import os
from datetime import datetime

import pandas as pd

from lab_project.utils.etl_log import utcnow, write_log

if 'transformer' not in globals():
    from mage_ai.data_preparation.decorators import transformer
if 'test' not in globals():
    from mage_ai.data_preparation.decorators import test

DATA_DIR = os.environ.get('HOTEL_DATA_DIR', '/home/src/data')
REJECT_DIR = os.path.join(DATA_DIR, 'rejected')

REQUIRED_COLUMNS = [
    'hotel', 'is_canceled', 'lead_time', 'arrival_date_year', 'arrival_date_month',
    'arrival_date_week_number', 'arrival_date_day_of_month', 'stays_in_weekend_nights',
    'stays_in_week_nights', 'adults', 'children', 'babies', 'meal', 'country',
    'market_segment', 'distribution_channel', 'is_repeated_guest', 'previous_cancellations',
    'previous_bookings_not_canceled', 'reserved_room_type', 'assigned_room_type',
    'booking_changes', 'deposit_type', 'agent', 'company', 'days_in_waiting_list',
    'customer_type', 'adr', 'required_car_parking_spaces', 'total_of_special_requests',
    'reservation_status', 'reservation_status_date',
]
METADATA_COLUMNS = ['batch_file', 'ingested_at', 'record_hash', 'booking_uid']
ORCHESTRATION_COLUMNS = ['load_mode_meta', 'run_started_meta']


def _append_dq_metadata(batch_file: str, rules: list) -> None:
    """Lưu bảng Metadata Data Quality Rules (rule_id, rule_name, status, rows_checked, rows_failed, impact)."""
    os.makedirs(REJECT_DIR, exist_ok=True)
    meta_path = os.path.join(REJECT_DIR, 'dq_metadata_rules.csv')
    ts = utcnow().strftime('%Y-%m-%d %H:%M:%S')
    rows = [
        {
            'checked_at': ts,
            'batch_file': batch_file,
            'rule_id': r[0],
            'rule_name': r[1],
            'status': r[2],
            'rows_checked': r[3],
            'rows_failed': r[4],
            'impact': r[5],
        }
        for r in rules
    ]
    new_df = pd.DataFrame(rows)
    header = not os.path.exists(meta_path)
    new_df.to_csv(meta_path, mode='a', header=header, index=False)


def _log_failed(df: pd.DataFrame, batch_file: str, message: str) -> None:
    """Lỗi cấu trúc / không còn dòng hợp lệ xảy ra TRƯỚC block exporter => tự ghi FAILED vào control.etl_batch_log."""
    load_mode = str(df['load_mode_meta'].iloc[0]) if 'load_mode_meta' in df.columns and len(df) else 'INCREMENTAL'
    try:
        started = datetime.fromisoformat(str(df['run_started_meta'].iloc[0]))
    except Exception:
        started = utcnow()
    write_log(batch_file, load_mode, len(df), 0, len(df), 'FAILED', message, started)


@transformer
def validate_hotel_data(data: pd.DataFrame, *args, **kwargs):
    """
    Block 2 (Transformer): Kiểm tra cấu trúc và chất lượng dữ liệu cơ bản trước khi nạp vào stage.

    1. Lỗi CẤU TRÚC (thiếu cột bắt buộc) -> raise ValueError, dừng cả pipeline (status FAILED).
    2. Lỗi GIÁ TRỊ -> chỉ loại các dòng vi phạm, phần còn lại vẫn được nạp (status WARNING):
         - lead_time không phải số hoặc < 0
         - adr không phải số hoặc < 0
         - is_canceled không thuộc {0, 1}
         - record_hash rỗng
       Dòng bị loại được ghi vào <data>/rejected/<batch>_rejected.csv kèm cột reject_reason.
    Số dòng đọc / bị loại được truyền cho block sau qua cột rows_extracted_meta / rows_rejected_meta
    (block load_stage_hotel dùng để ghi control.etl_batch_log rồi bỏ hai cột này).
    """
    if len(data) == 0:
        # AUTO không có batch mới: bỏ qua kiểm tra, block exporter sẽ ghi nhận "không có batch mới".
        print('[validate_hotel_data] Không có dữ liệu mới, bỏ qua.')
        return data

    df = data.copy()
    batch_file = str(df['batch_file'].iloc[0]) if 'batch_file' in df.columns and len(df) else 'unknown'
    batch_stem = os.path.splitext(os.path.basename(batch_file))[0]
    rows_extracted = len(df)

    # 1. Kiểm tra cấu trúc
    missing = [c for c in REQUIRED_COLUMNS + METADATA_COLUMNS if c not in df.columns]
    if missing:
        n_data_cols = len([c for c in df.columns if c not in METADATA_COLUMNS + ORCHESTRATION_COLUMNS])
        message = (
            f'[validate_hotel_data] {batch_file}: thiếu cột bắt buộc {missing}. '
            f'File có {n_data_cols} cột dữ liệu, yêu cầu {len(REQUIRED_COLUMNS)} cột.'
        )
        _append_dq_metadata(
            batch_file,
            [
                ('R01_schema_columns', 'Kiểm tra đủ 32 cột nguồn + 4 cột metadata', 'FAILED', rows_extracted, rows_extracted, f'Thiếu cột: {missing}'),
            ],
        )
        _log_failed(df, batch_file, message)
        raise ValueError(message)

    # 2. Ép kiểu số (giá trị không chuyển được -> NaN và bị bắt ở bước 3)
    lead_time = pd.to_numeric(df['lead_time'], errors='coerce')
    adr = pd.to_numeric(df['adr'], errors='coerce')
    is_canceled = pd.to_numeric(df['is_canceled'], errors='coerce')

    # 3. Gom lý do vi phạm theo từng dòng & thống kê Metadata Rules
    reasons = pd.Series('', index=df.index)
    rule_records = [
        ('R01_schema_columns', 'Kiểm tra đủ 32 cột nguồn + 4 cột metadata', 'PASS', rows_extracted, 0, 'Đủ cấu trúc cột bắt buộc'),
    ]

    def flag(mask, rule_id: str, rule_name: str, text: str):
        nonlocal reasons
        failed_cnt = int(mask.sum())
        status = 'WARNING' if failed_cnt > 0 else 'PASS'
        impact = f'Loại {failed_cnt} dòng sang rejected.csv' if failed_cnt > 0 else 'Không có dòng vi phạm'
        rule_records.append((rule_id, rule_name, status, rows_extracted, failed_cnt, impact))
        reasons = reasons.where(~mask, reasons + text + '; ')

    flag(lead_time.isna() | (lead_time < 0), 'R02_lead_time_non_negative', 'lead_time là số >= 0', 'lead_time không hợp lệ')
    flag(adr.isna() | (adr < 0), 'R03_adr_non_negative', 'adr là số >= 0', 'adr không hợp lệ (NaN hoặc < 0)')
    flag(~is_canceled.isin([0, 1]), 'R04_is_canceled_binary', 'is_canceled thuộc {0, 1}', 'is_canceled ngoài {0,1}')
    flag(df['record_hash'].isna() | (df['record_hash'].astype(str) == ''), 'R05_record_hash_not_null', 'record_hash không rỗng', 'thiếu record_hash')

    _append_dq_metadata(batch_file, rule_records)

    bad_mask = reasons != ''
    rejected = df[bad_mask].copy()
    rejected['reject_reason'] = reasons[bad_mask].str.rstrip('; ')

    valid = df[~bad_mask].copy()
    valid['lead_time'] = lead_time[~bad_mask].astype('int64')
    valid['adr'] = adr[~bad_mask].astype('float64')
    valid['is_canceled'] = is_canceled[~bad_mask].astype('int64')

    # 4. Lưu vết dòng bị loại
    if len(rejected) > 0:
        os.makedirs(REJECT_DIR, exist_ok=True)
        rejected.to_csv(os.path.join(REJECT_DIR, f'{batch_stem}_rejected.csv'), index=False)

    print(f'[validate_hotel_data] {batch_file}: đọc {rows_extracted:,} | '
          f'hợp lệ {len(valid):,} | loại {len(rejected):,}')

    if len(valid) == 0:
        message = f'[validate_hotel_data] {batch_file}: không còn dòng hợp lệ nào để nạp.'
        _log_failed(df, batch_file, message)
        raise ValueError(message)

    valid['rows_extracted_meta'] = rows_extracted
    valid['rows_rejected_meta'] = int(len(rejected))
    return valid


@test
def test_valid_data(output, *args) -> None:
    assert output is not None, 'Output không được None'
    if len(output) == 0:  # AUTO không có batch mới
        return
    assert (output['adr'] >= 0).all(), 'ADR cannot be negative'
    assert output['is_canceled'].isin([0, 1]).all(), 'is_canceled phải thuộc {0, 1}'
    assert output['record_hash'].notna().all(), 'record_hash không được rỗng'
    assert output['record_hash'].is_unique, 'record_hash bị trùng trong cùng một batch'
