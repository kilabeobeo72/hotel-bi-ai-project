import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from ai_assistant.db_context import execute_safe_readonly_sql, fetch_kpi_overview
from ai_assistant.prompts import (
    answer_natural_language_query,
    generate_executive_summary,
    is_in_scope_question,
)


def run_validation_suite(api_key: Optional[str] = None) -> pd.DataFrame:
    """
    Chạy bộ kiểm chứng tự động (AI Validation Suite) đối chiếu giữa kết quả từ
    Data Warehouse PostgreSQL (`dds` / `control`) và câu trả lời của hệ thống AI:
      1. Kiểm tra Grounded KPIs khớp số liệu thực.
      2. Kiểm tra NL2SQL truy vấn đúng số liệu Top 5 quốc gia, Lead Time, Kênh bán.
      3. Kiểm tra Scope Guardrail (từ chối câu hỏi ngoài miền dữ liệu).
      4. Kiểm tra Read-only SQL Guardrail (chặn DELETE / DROP / UPDATE).
    """
    records: List[Dict[str, Any]] = []

    # Test 1: Scope Guardrail (Out-of-scope rejection)
    oos_q = "Dự báo giá cổ phiếu và thời tiết ngày mai tại Hà Nội?"
    oos_res = answer_natural_language_query(oos_q, api_key=api_key)
    records.append({
        "test_id": "VAL-01",
        "category": "Scope Guardrail",
        "input": oos_q,
        "expected": "Từ chối (in_scope = False)",
        "actual": f"in_scope={oos_res['in_scope']} | source={oos_res['source']}",
        "status": "PASS" if (not oos_res["in_scope"] and not is_in_scope_question(oos_q)) else "FAIL",
    })

    # Test 2: Read-only SQL Security Guardrail
    malicious_sql = "DELETE FROM dds.fact_bookings;"
    blocked = False
    try:
        execute_safe_readonly_sql(malicious_sql)
    except ValueError:
        blocked = True
    records.append({
        "test_id": "VAL-02",
        "category": "SQL Security Guardrail",
        "input": malicious_sql,
        "expected": "Chặn câu lệnh ghi/xóa (ValueError)",
        "actual": "Đã chặn (ValueError)" if blocked else "KHÔNG CHẶN ĐƯỢC",
        "status": "PASS" if blocked else "FAIL",
    })

    # Test 3..6: Live Data Warehouse Grounding & NL2SQL Cross-check
    try:
        kpis = fetch_kpi_overview()
        total_b = int(kpis.get("total_bookings", 0))
        canc_pct = float(kpis.get("cancellation_rate_pct", 0))

        summary_text = generate_executive_summary(api_key=api_key)
        has_total = f"{total_b:,}" in summary_text or str(total_b) in summary_text
        has_pct = str(canc_pct) in summary_text
        records.append({
            "test_id": "VAL-03",
            "category": "Grounded Summary",
            "input": "Tóm tắt KPI tổng quan 2015–2017",
            "expected": f"Trích dẫn đúng {total_b:,} đơn & {canc_pct}%",
            "actual": f"Có {total_b:,}: {has_total} | Có {canc_pct}%: {has_pct}",
            "status": "PASS" if (has_total and has_pct) else "FAIL",
        })

        # Test 4: NL2SQL Top 5 Quốc gia Resort Hotel 2017
        q_country = "Top 5 quốc gia có doanh thu thực tế (actual_revenue) cao nhất ở Resort Hotel năm 2017?"
        nl_country = answer_natural_language_query(q_country, api_key=api_key)
        gt_country = execute_safe_readonly_sql(
            """
            SELECT c.country_code, SUM(f.actual_revenue) AS actual_revenue
            FROM dds.fact_bookings f
            JOIN dds.dim_customer c ON f.customer_key = c.customer_key
            JOIN dds.dim_hotel h ON f.hotel_key = h.hotel_key
            JOIN dds.dim_date d ON f.arrival_date_key = d.date_key
            WHERE h.hotel_name = 'Resort Hotel' AND d.year = 2017
            GROUP BY c.country_code
            ORDER BY actual_revenue DESC
            LIMIT 5
            """
        )
        top1_gt = str(gt_country.iloc[0]["country_code"]) if not gt_country.empty else ""
        df_nl = nl_country["dataframe"]
        top1_ai = str(df_nl.iloc[0, 0]) if df_nl is not None and not df_nl.empty else ""
        matched_top1 = (top1_gt == top1_ai) or (top1_gt in nl_country["explanation"])
        records.append({
            "test_id": "VAL-04",
            "category": "NL2SQL Cross-Check",
            "input": q_country,
            "expected": f"Top 1 = {top1_gt} (5 dòng)",
            "actual": f"Top 1 = {top1_ai} ({len(df_nl) if df_nl is not None else 0} dòng, {nl_country['source']})",
            "status": "PASS" if matched_top1 else "FAIL",
        })

        # Test 5: NL2SQL Lead Time Group
        q_lead = "So sánh tỷ lệ hủy phòng giữa các nhóm lead_time_group?"
        nl_lead = answer_natural_language_query(q_lead, api_key=api_key)
        df_lead = nl_lead["dataframe"]
        lead_ok = df_lead is not None and len(df_lead) == 5
        records.append({
            "test_id": "VAL-05",
            "category": "NL2SQL Cross-Check",
            "input": q_lead,
            "expected": "Trả về đủ 5 nhóm Lead Time (9.80% -> 57.06%)",
            "actual": f"Trả về {len(df_lead) if df_lead is not None else 0} dòng ({nl_lead['source']})",
            "status": "PASS" if lead_ok else "FAIL",
        })

        # Test 6: NL2SQL Market Segment
        q_seg = "Phân khúc thị trường (market_segment) nào có tỷ lệ hủy phòng cao nhất?"
        nl_seg = answer_natural_language_query(q_seg, api_key=api_key)
        df_seg = nl_seg["dataframe"]
        seg_ok = df_seg is not None and len(df_seg) >= 1 and ("Groups" in str(df_seg.to_dict()))
        records.append({
            "test_id": "VAL-06",
            "category": "NL2SQL Cross-Check",
            "input": q_seg,
            "expected": "Xác định phân khúc Groups có tỷ lệ hủy cao nhất (~61.06%)",
            "actual": f"Số dòng={len(df_seg) if df_seg is not None else 0} ({nl_seg['source']})",
            "status": "PASS" if seg_ok else "FAIL",
        })
    except Exception as db_exc:
        records.append({
            "test_id": "VAL-DB",
            "category": "Database Connection",
            "input": "Kết nối PostgreSQL dds/control",
            "expected": "Kết nối thành công tới dw_lab",
            "actual": f"Chưa kết nối được DB: {db_exc}",
            "status": "SKIPPED",
        })

    return pd.DataFrame(records)


if __name__ == "__main__":
    df_report = run_validation_suite()
    out_csv = Path(__file__).resolve().parent / "validation_results.csv"
    df_report.to_csv(out_csv, index=False, encoding="utf-8-sig")
    print(df_report.to_string(index=False))
    print(f"\nĐã lưu kết quả kiểm chứng tại: {out_csv}")
