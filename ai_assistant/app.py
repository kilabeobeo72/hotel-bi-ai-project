import sys
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from ai_assistant.db_context import (
    fetch_diagnostic_breakdowns,
    fetch_etl_batch_logs,
    fetch_kpi_overview,
    fetch_yearly_and_monthly_trends,
)
from ai_assistant.prompts import (
    DEFAULT_GEMINI_MODEL,
    chat_with_hotel_copilot,
    explain_anomaly_and_trends,
    generate_executive_summary,
    inspect_etl_health,
)
from ai_assistant.validate_ai import run_validation_suite

st.set_page_config(
    page_title="Hotel BI & AI Analytics",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
        html, body, [class*="css"] {
            font-family: "Segoe UI", -apple-system, BlinkMacSystemFont, Roboto, sans-serif;
            color: #0f172a;
        }
        .stApp {
            background-color: #f8fafc;
        }
        section[data-testid="stSidebar"] {
            background-color: #ffffff;
            border-right: 1px solid #e2e8f0;
        }
        .stDeployButton, footer, #MainMenu {
            visibility: hidden;
        }
        .main-header {
            background-color: #ffffff;
            padding: 18px 24px;
            border-radius: 8px;
            border: 1px solid #e2e8f0;
            border-left: 5px solid #1e3a8a;
            margin-bottom: 14px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 16px;
        }
        .main-header h1 {
            font-size: 22px;
            font-weight: 700;
            color: #0f172a;
            margin: 0 0 4px 0;
            padding: 0;
        }
        .main-header p {
            font-size: 13px;
            color: #475569;
            margin: 0;
        }
        .status-badge {
            display: inline-block;
            padding: 5px 12px;
            border-radius: 999px;
            font-size: 12px;
            font-weight: 600;
            white-space: nowrap;
        }
        .status-ok {
            background-color: #dcfce7;
            color: #166534;
            border: 1px solid #bbf7d0;
        }
        .status-err {
            background-color: #fee2e2;
            color: #991b1b;
            border: 1px solid #fecaca;
        }
        div[data-testid="stMetric"] {
            background-color: #ffffff;
            border: 1px solid #e2e8f0;
            border-top: 3px solid #1e3a8a;
            border-radius: 6px;
            padding: 12px 14px;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
        }
        div[data-testid="stMetricLabel"] {
            font-size: 11.5px !important;
            font-weight: 600 !important;
            color: #64748b !important;
            text-transform: uppercase;
            letter-spacing: 0.03em;
        }
        div[data-testid="stMetricValue"] {
            font-size: 22px !important;
            font-weight: 700 !important;
            color: #0f172a !important;
        }
        button[data-baseweb="tab"] {
            font-size: 14px !important;
            font-weight: 600 !important;
            color: #475569 !important;
            padding: 10px 18px !important;
        }
        button[data-baseweb="tab"][aria-selected="true"] {
            color: #1e3a8a !important;
            border-bottom-color: #1e3a8a !important;
        }
        .stButton > button[kind="primary"],
        .stFormSubmitButton > button[kind="primary"] {
            background-color: #1e3a8a;
            color: #ffffff;
            border: 1px solid #1e3a8a;
            border-radius: 5px;
            font-weight: 600;
        }
        .stButton > button[kind="primary"]:hover,
        .stFormSubmitButton > button[kind="primary"]:hover {
            background-color: #172554;
            border-color: #172554;
            color: #ffffff;
        }
        .stButton > button[kind="secondary"] {
            background-color: #ffffff;
            color: #0f172a;
            border: 1px solid #cbd5e1;
            border-radius: 5px;
            font-weight: 500;
            text-align: left;
        }
        .stButton > button[kind="secondary"]:hover {
            border-color: #1e3a8a;
            color: #1e3a8a;
            background-color: #f1f5f9;
        }
        .scope-box {
            background-color: #f1f5f9;
            border: 1px solid #cbd5e1;
            border-radius: 6px;
            padding: 12px 14px;
            font-size: 12.5px;
            color: #334155;
            line-height: 1.5;
        }
    </style>
    """,
    unsafe_allow_html=True,
)

with st.sidebar:
    st.subheader("Cấu hình hệ thống")
    api_key_input = st.text_input(
        "Google Gemini API Key",
        type="password",
        placeholder="Nhập API Key (hoặc dùng từ .env)",
    )
    st.caption(f"Model mặc định: {DEFAULT_GEMINI_MODEL}")
    st.divider()

    st.subheader("Bộ lọc dữ liệu (dds)")
    selected_year_label = st.selectbox(
        "Năm lưu trú (Year)",
        options=["Tất cả", "2015", "2016", "2017"],
        index=0,
    )
    selected_hotel_label = st.selectbox(
        "Loại khách sạn (Hotel)",
        options=["Tất cả", "City Hotel", "Resort Hotel"],
        index=0,
    )
    selected_segment_label = st.selectbox(
        "Phân khúc thị trường (Market Segment)",
        options=[
            "Tất cả",
            "Online TA",
            "Offline TA/TO",
            "Groups",
            "Direct",
            "Corporate",
            "Complementary",
            "Aviation",
        ],
        index=0,
    )

    year_filter = None if selected_year_label == "Tất cả" else int(selected_year_label)
    hotel_filter = None if selected_hotel_label == "Tất cả" else selected_hotel_label
    segment_filter = None if selected_segment_label == "Tất cả" else selected_segment_label
    effective_api_key = api_key_input.strip() if api_key_input.strip() else None

    st.divider()
    st.caption(
        f"Phạm vi lọc: Năm = {selected_year_label} | "
        f"Khách sạn = {selected_hotel_label} | Phân khúc = {selected_segment_label}"
    )

try:
    kpis = fetch_kpi_overview(
        year=year_filter,
        hotel_name=hotel_filter,
        market_segment=segment_filter,
    )
    db_connected = True
except Exception as db_err:
    db_connected = False
    kpis = {}
    db_error_msg = str(db_err)

badge_html = (
    '<span class="status-badge status-ok">PostgreSQL Connected (dds & control)</span>'
    if db_connected
    else '<span class="status-badge status-err">PostgreSQL Disconnected</span>'
)

st.markdown(
    f"""
    <div class="main-header">
        <div>
            <h1>Hotel Booking BI &amp; AI-Assisted Analytics</h1>
            <p>Hệ thống Business Intelligence tích hợp Generative AI (Retrieval-Grounded Analytics trên PostgreSQL Data Warehouse)</p>
        </div>
        <div>{badge_html}</div>
    </div>
    """,
    unsafe_allow_html=True,
)

if not db_connected:
    st.error(f"Không thể kết nối PostgreSQL Data Warehouse: {db_error_msg}")

if db_connected and kpis:
    c1, c2, c3, c4, c5, c6 = st.columns(6)
    c1.metric("Total Bookings", f"{int(kpis.get('total_bookings', 0)):,}")
    c2.metric("Cancellation Rate", f"{kpis.get('cancellation_rate_pct', 0)}%")
    c3.metric("Actual Revenue", f"${float(kpis.get('actual_revenue', 0)):,.0f}")
    c4.metric("Revenue Loss", f"${float(kpis.get('revenue_loss', 0)):,.0f}")
    c5.metric("ADR (Avg Daily Rate)", f"${kpis.get('avg_adr', 0)}")
    c6.metric("Avg Lead Time", f"{kpis.get('avg_lead_time_days', 0)} ngày")

st.write("")

tab1, tab2, tab3, tab4 = st.tabs([
    "Tổng quan & Chẩn đoán AI",
    "AI Chat Box (Hỏi đáp & NL2SQL)",
    "Giám sát & Chẩn đoán ETL",
    "Kiểm chứng AI & Hướng dẫn",
])

with tab1:
    if not db_connected:
        st.warning("Vui lòng khởi chạy container PostgreSQL (docker compose up -d) để tải dữ liệu.")
    else:
        trends = fetch_yearly_and_monthly_trends(
            year=year_filter,
            hotel_name=hotel_filter,
            market_segment=segment_filter,
        )
        diag = fetch_diagnostic_breakdowns(
            year=year_filter,
            hotel_name=hotel_filter,
            market_segment=segment_filter,
        )

        df_monthly = pd.DataFrame(trends["monthly"])
        df_segment = pd.DataFrame(diag["by_market_segment"])
        df_lead = pd.DataFrame(diag["by_lead_time_group"])
        df_deposit = pd.DataFrame(diag["by_deposit_type"])

        st.markdown("#### Trực quan hóa dữ liệu tổng quan & chẩn đoán hủy phòng (dds)")

        row1_col1, row1_col2 = st.columns(2, gap="medium")

        with row1_col1:
            with st.container(border=True):
                st.markdown("**1. Xu hướng Doanh thu thực thu, Thất thoát và Tỷ lệ hủy theo Tháng**")
                if not df_monthly.empty:
                    df_monthly["actual_revenue"] = pd.to_numeric(df_monthly["actual_revenue"])
                    df_monthly["revenue_loss"] = pd.to_numeric(df_monthly["revenue_loss"])
                    df_monthly["cancellation_rate_pct"] = pd.to_numeric(df_monthly["cancellation_rate_pct"])

                    rev_melted = df_monthly.melt(
                        id_vars=["month", "month_name"],
                        value_vars=["actual_revenue", "revenue_loss"],
                        var_name="metric",
                        value_name="amount",
                    )
                    rev_melted["Loại doanh thu"] = rev_melted["metric"].map({
                        "actual_revenue": "Doanh thu thực thu ($)",
                        "revenue_loss": "Doanh thu mất do hủy ($)",
                    })

                    bars = (
                        alt.Chart(rev_melted)
                        .mark_bar()
                        .encode(
                            x=alt.X("month_name:N", sort=alt.EncodingSortField(field="month", order="ascending"), title="Tháng"),
                            y=alt.Y("amount:Q", title="Doanh thu ($)"),
                            color=alt.Color(
                                "Loại doanh thu:N",
                                scale=alt.Scale(
                                    domain=["Doanh thu thực thu ($)", "Doanh thu mất do hủy ($)"],
                                    range=["#1e3a8a", "#dc2626"],
                                ),
                                legend=alt.Legend(orient="top"),
                            ),
                            xOffset="Loại doanh thu:N",
                            tooltip=["month_name", "Loại doanh thu", alt.Tooltip("amount:Q", format=",.0f")],
                        )
                    )
                    line = (
                        alt.Chart(df_monthly)
                        .mark_line(color="#d97706", strokeWidth=2.5, point=True)
                        .encode(
                            x=alt.X("month_name:N", sort=alt.EncodingSortField(field="month", order="ascending")),
                            y=alt.Y("cancellation_rate_pct:Q", title="Tỷ lệ hủy (%)"),
                            tooltip=["month_name", alt.Tooltip("cancellation_rate_pct:Q", title="Tỷ lệ hủy (%)")],
                        )
                    )
                    chart_monthly = alt.layer(bars, line).resolve_scale(y="independent").properties(height=270)
                    st.altair_chart(chart_monthly, use_container_width=True)

        with row1_col2:
            with st.container(border=True):
                st.markdown("**2. Doanh thu thực thu vs Doanh thu mất do hủy theo Phân khúc kênh bán**")
                if not df_segment.empty:
                    seg_agg = (
                        df_segment.groupby("market_segment", as_index=False)
                        .agg(
                            total_bookings=("total_bookings", "sum"),
                            canceled_bookings=("canceled_bookings", "sum"),
                            actual_revenue=("actual_revenue", "sum"),
                            revenue_loss=("revenue_loss", "sum"),
                        )
                    )
                    seg_agg["actual_revenue"] = pd.to_numeric(seg_agg["actual_revenue"])
                    seg_agg["revenue_loss"] = pd.to_numeric(seg_agg["revenue_loss"])
                    seg_melted = seg_agg.melt(
                        id_vars=["market_segment"],
                        value_vars=["actual_revenue", "revenue_loss"],
                        var_name="metric",
                        value_name="amount",
                    )
                    seg_melted["Loại doanh thu"] = seg_melted["metric"].map({
                        "actual_revenue": "Doanh thu thực thu ($)",
                        "revenue_loss": "Doanh thu mất do hủy ($)",
                    })
                    chart_seg = (
                        alt.Chart(seg_melted)
                        .mark_bar()
                        .encode(
                            y=alt.Y("market_segment:N", sort="-x", title="Phân khúc"),
                            x=alt.X("amount:Q", title="Doanh thu ($)"),
                            color=alt.Color(
                                "Loại doanh thu:N",
                                scale=alt.Scale(
                                    domain=["Doanh thu thực thu ($)", "Doanh thu mất do hủy ($)"],
                                    range=["#1e3a8a", "#dc2626"],
                                ),
                                legend=alt.Legend(orient="top"),
                            ),
                            tooltip=["market_segment", "Loại doanh thu", alt.Tooltip("amount:Q", format=",.0f")],
                        )
                        .properties(height=270)
                    )
                    st.altair_chart(chart_seg, use_container_width=True)

        row2_col1, row2_col2 = st.columns(2, gap="medium")

        with row2_col1:
            with st.container(border=True):
                st.markdown("**3. Chẩn đoán Tỷ lệ hủy phòng (%) và Thất thoát theo Nhóm Lead Time**")
                if not df_lead.empty:
                    df_lead["cancellation_rate_pct"] = pd.to_numeric(df_lead["cancellation_rate_pct"])
                    df_lead["revenue_loss"] = pd.to_numeric(df_lead["revenue_loss"])

                    lead_bars = (
                        alt.Chart(df_lead)
                        .mark_bar(color="#3b82f6")
                        .encode(
                            x=alt.X("lead_time_group:N", sort=None, title="Nhóm thời gian đặt trước"),
                            y=alt.Y("revenue_loss:Q", title="Doanh thu thất thoát ($)"),
                            tooltip=[
                                "lead_time_group",
                                alt.Tooltip("total_bookings:Q", title="Tổng đơn", format=","),
                                alt.Tooltip("cancellation_rate_pct:Q", title="Tỷ lệ hủy (%)"),
                                alt.Tooltip("revenue_loss:Q", title="Doanh thu mất ($)", format=",.0f"),
                            ],
                        )
                    )
                    lead_line = (
                        alt.Chart(df_lead)
                        .mark_line(color="#dc2626", strokeWidth=2.5, point=True)
                        .encode(
                            x=alt.X("lead_time_group:N", sort=None),
                            y=alt.Y("cancellation_rate_pct:Q", title="Tỷ lệ hủy (%)"),
                        )
                    )
                    chart_lead = alt.layer(lead_bars, lead_line).resolve_scale(y="independent").properties(height=250)
                    st.altair_chart(chart_lead, use_container_width=True)

        with row2_col2:
            with st.container(border=True):
                st.markdown("**4. Tỷ lệ hủy phòng (%) theo Chính sách đặt cọc (deposit_type)**")
                if not df_deposit.empty:
                    df_deposit["cancellation_rate_pct"] = pd.to_numeric(df_deposit["cancellation_rate_pct"])
                    df_deposit["total_bookings"] = pd.to_numeric(df_deposit["total_bookings"])

                    chart_dep = (
                        alt.Chart(df_deposit)
                        .mark_bar(color="#1e3a8a")
                        .encode(
                            x=alt.X("deposit_type:N", title="Loại đặt cọc"),
                            y=alt.Y("cancellation_rate_pct:Q", title="Tỷ lệ hủy phòng (%)"),
                            tooltip=[
                                "deposit_type",
                                alt.Tooltip("total_bookings:Q", title="Tổng số đơn", format=","),
                                alt.Tooltip("canceled_bookings:Q", title="Số đơn hủy", format=","),
                                alt.Tooltip("cancellation_rate_pct:Q", title="Tỷ lệ hủy (%)"),
                            ],
                        )
                        .properties(height=250)
                    )
                    st.altair_chart(chart_dep, use_container_width=True)

        with st.expander("Xem bảng dữ liệu chi tiết Grounded Context từ Data Warehouse (dds)", expanded=False):
            col_a, col_b = st.columns(2)
            with col_a:
                st.markdown("**1. Xu hướng theo Năm (dim_date.year)**")
                st.dataframe(pd.DataFrame(trends["yearly"]), use_container_width=True, hide_index=True)
                st.markdown("**2. Phân rã theo Chính sách Đặt cọc (deposit_type)**")
                st.dataframe(df_deposit, use_container_width=True, hide_index=True)
            with col_b:
                st.markdown("**3. Phân rã theo Nhóm Thời gian Đặt trước (lead_time_group)**")
                st.dataframe(df_lead, use_container_width=True, hide_index=True)
                st.markdown("**4. Phân rã theo Kênh bán (market_segment)**")
                st.dataframe(df_segment, use_container_width=True, hide_index=True)

        st.divider()
        left_col, right_col = st.columns(2, gap="large")

        with left_col:
            st.markdown("#### 1. Bản tóm tắt điều hành (AI Executive Summary)")
            st.caption(
                "Tổng hợp bức tranh kinh doanh khách sạn từ các chỉ số KPIs thực tế "
                "trong tầng dds và trạng thái vận hành pipeline ETL mới nhất."
            )
            if st.button("Tạo bản tóm tắt điều hành", type="primary", use_container_width=True):
                with st.spinner("Đang truy xuất Grounded Context và tổng hợp báo cáo..."):
                    try:
                        summary_md = generate_executive_summary(
                            year=year_filter,
                            hotel_name=hotel_filter,
                            market_segment=segment_filter,
                            api_key=effective_api_key,
                        )
                        st.session_state["ai_exec_summary"] = summary_md
                    except Exception as exc:
                        st.error(f"Lỗi khi gọi Gemini API: {exc}")

            if "ai_exec_summary" in st.session_state:
                with st.container(border=True):
                    st.markdown(st.session_state["ai_exec_summary"])
                st.download_button(
                    label="Tải bản tóm tắt (.md)",
                    data=st.session_state["ai_exec_summary"],
                    file_name="AI_Executive_Summary.md",
                    mime="text/markdown",
                )

        with right_col:
            st.markdown("#### 2. Giải thích biến động & Chẩn đoán hủy phòng")
            focus_slice = st.selectbox(
                "Chọn nội dung cần phân tích nguyên nhân",
                options=[
                    "Toàn hệ thống: Nguyên nhân tỷ lệ hủy phòng 37.19% và thất thoát $16.78M",
                    "Tác động của Thời gian đặt trước (Lead Time Group) đến rủi ro hủy phòng",
                    "Nghịch lý kênh Online TA và phân khúc khách đoàn (Groups)",
                    "Hiệu quả của Chính sách đặt cọc (No Deposit vs Non Refund)",
                    "Biến động mùa vụ cao điểm Hè (Tháng 7-8) vs giao mùa (Tháng 4-6)",
                    "Tác động của Yêu cầu đặc biệt & Nâng hạng phòng đến tỷ lệ giữ chân khách",
                ],
            )
            custom_focus_q = st.text_input(
                "Yêu cầu phân tích chi tiết (tùy chọn)",
                placeholder="Ví dụ: Đề xuất ngưỡng lead_time để áp dụng đặt cọc cho kênh Online TA",
            )
            if st.button("Phân tích nguyên nhân & Đề xuất giải pháp", type="primary", use_container_width=True):
                with st.spinner("Đang phân tích dữ liệu đa chiều..."):
                    try:
                        diag_md = explain_anomaly_and_trends(
                            focus_slice=focus_slice,
                            year=year_filter,
                            hotel_name=hotel_filter,
                            market_segment=segment_filter,
                            user_question=custom_focus_q.strip() or None,
                            api_key=effective_api_key,
                        )
                        st.session_state["ai_diag_explanation"] = diag_md
                    except Exception as exc:
                        st.error(f"Lỗi khi gọi Gemini API: {exc}")

            if "ai_diag_explanation" in st.session_state:
                with st.container(border=True):
                    st.markdown(st.session_state["ai_diag_explanation"])
                st.download_button(
                    label="Tải báo cáo chẩn đoán (.md)",
                    data=st.session_state["ai_diag_explanation"],
                    file_name="AI_Diagnostic_Analysis.md",
                    mime="text/markdown",
                )

with tab2:
    if "chat_messages" not in st.session_state:
        st.session_state["chat_messages"] = [
            {
                "role": "assistant",
                "content": (
                    "Xin chào, tôi là **AI BI Copilot** kết nối trực tiếp với Kho dữ liệu Khách sạn (`dds` & `control`). "
                    "Bạn có thể hỏi bất kỳ câu hỏi nào về doanh thu, tỷ lệ hủy phòng, kênh bán, chính sách đặt cọc hoặc trạng thái ETL."
                ),
                "sql": "",
                "dataframe": None,
                "meta": "Hệ thống sẵn sàng (Grounded Mode)",
            }
        ]

    chat_left, chat_right = st.columns([1, 2.4], gap="large")

    with chat_left:
        st.markdown("#### Gợi ý câu hỏi nhanh")
        st.caption("Bấm để gửi trực tiếp vào khung chat AI:")

        quick_prompts = [
            "Top 5 quốc gia có doanh thu thực tế cao nhất ở Resort Hotel năm 2017?",
            "So sánh tỷ lệ hủy phòng và doanh thu mất giữa các nhóm lead_time_group?",
            "Phân khúc thị trường (market_segment) nào có tỷ lệ hủy phòng cao nhất?",
            "So sánh doanh thu, ADR và tỷ lệ hủy giữa City Hotel và Resort Hotel qua từng năm?",
            "Thống kê 10 lần chạy ETL gần nhất từ bảng control.etl_batch_log?",
            "Dự báo thời tiết và giá cổ phiếu ngày mai tại Hà Nội?",
        ]

        selected_quick_prompt = None
        for idx, qp in enumerate(quick_prompts):
            if st.button(qp, key=f"quick_chat_{idx}", use_container_width=True):
                selected_quick_prompt = qp

        st.write("")
        st.markdown(
            """
            <div class="scope-box">
                <strong>Phạm vi &amp; Bảo mật (Guardrails)</strong><br/>
                • Chỉ trả lời trên dữ liệu <code>dds</code> &amp; <code>control</code>.<br/>
                • Từ chối câu hỏi ngoài phạm vi.<br/>
                • Chỉ cho phép SQL <code>SELECT</code> / <code>WITH</code>.<br/>
                • Luôn đính kèm câu SQL &amp; bảng số liệu kiểm chứng.
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.write("")
        if st.button("Xóa lịch sử trò chuyện", use_container_width=True):
            st.session_state["chat_messages"] = [st.session_state["chat_messages"][0]]
            st.rerun()

    with chat_right:
        st.markdown("#### Khung trò chuyện AI Copilot (Chat Box & NL2SQL)")

        chat_container = st.container(height=470, border=True)
        with chat_container:
            for msg_idx, msg in enumerate(st.session_state["chat_messages"]):
                with st.chat_message(msg["role"]):
                    st.markdown(msg["content"])
                    if msg.get("meta"):
                        st.caption(msg["meta"])
                    if msg.get("sql") and msg.get("dataframe") is not None:
                        df_msg: pd.DataFrame = msg["dataframe"]
                        with st.expander("Kiểm chứng SQL & Bảng dữ liệu thực từ PostgreSQL", expanded=False):
                            st.code(msg["sql"], language="sql")
                            st.dataframe(df_msg, use_container_width=True, hide_index=True)
                            if not df_msg.empty and len(df_msg.columns) >= 2:
                                cat_cols = [c for c in df_msg.columns if df_msg[c].dtype == "object" or "year" in c.lower()]
                                num_cols = [
                                    c for c in df_msg.columns
                                    if pd.api.types.is_numeric_dtype(df_msg[c]) and c not in cat_cols
                                ]
                                if cat_cols and num_cols:
                                    auto_chart = (
                                        alt.Chart(df_msg)
                                        .mark_bar(color="#1e3a8a")
                                        .encode(
                                            x=alt.X(f"{cat_cols[0]}:N", sort=None, title=cat_cols[0]),
                                            y=alt.Y(f"{num_cols[0]}:Q", title=num_cols[0]),
                                            tooltip=list(df_msg.columns),
                                        )
                                        .properties(height=210)
                                    )
                                    st.altair_chart(auto_chart, use_container_width=True, key=f"chat_chart_{msg_idx}")

        with st.form("ai_chat_form", clear_on_submit=True):
            inp_col, btn_col = st.columns([5, 1])
            with inp_col:
                typed_msg = st.text_input(
                    "Nhập câu hỏi",
                    placeholder="Nhập câu hỏi tiếng Việt về doanh thu, hủy phòng, hoặc nhật ký ETL...",
                    label_visibility="collapsed",
                )
            with btn_col:
                submitted = st.form_submit_button("Gửi", type="primary", use_container_width=True)

        pending_question = selected_quick_prompt or (typed_msg.strip() if submitted and typed_msg.strip() else None)
        if pending_question:
            st.session_state["chat_messages"].append({
                "role": "user",
                "content": pending_question,
            })
            if not db_connected:
                st.session_state["chat_messages"].append({
                    "role": "assistant",
                    "content": "Chưa kết nối được PostgreSQL Data Warehouse. Vui lòng chạy `docker compose up -d`.",
                    "sql": "",
                    "dataframe": None,
                    "meta": "Lỗi kết nối DB",
                })
            else:
                with st.spinner("AI Copilot đang truy vấn Data Warehouse và tổng hợp câu trả lời..."):
                    try:
                        res = chat_with_hotel_copilot(
                            user_message=pending_question,
                            chat_history=st.session_state["chat_messages"][:-1],
                            year=year_filter,
                            hotel_name=hotel_filter,
                            market_segment=segment_filter,
                            api_key=effective_api_key,
                        )
                        source_label = {
                            "gemini": f"Nguồn: Gemini API ({res['model']})",
                            "sql_fallback": f"Nguồn: SQL Grounded Engine ({res['model']})",
                            "out_of_scope": "Nguồn: Scope Guardrail (Từ chối ngoài phạm vi)",
                        }.get(res["source"], res["model"])
                        st.session_state["chat_messages"].append({
                            "role": "assistant",
                            "content": res["reply"],
                            "sql": res.get("sql", ""),
                            "dataframe": res.get("dataframe"),
                            "meta": source_label,
                        })
                    except Exception as exc:
                        st.session_state["chat_messages"].append({
                            "role": "assistant",
                            "content": f"Không thể xử lý câu hỏi: {exc}",
                            "sql": "",
                            "dataframe": None,
                            "meta": "Lỗi xử lý",
                        })
            st.rerun()

with tab3:
    st.markdown("#### Giám sát & Chẩn đoán nhật ký thực thi ETL (control.etl_batch_log)")
    if not db_connected:
        st.warning("Không thể đọc bảng control.etl_batch_log khi chưa kết nối PostgreSQL.")
    else:
        etl_info = fetch_etl_batch_logs(limit=20)
        summary = etl_info.get("summary", {})
        logs = etl_info.get("recent_logs", [])

        e1, e2, e3, e4, e5 = st.columns(5)
        e1.metric("Total ETL Runs", f"{int(summary.get('total_runs', 0))}")
        e2.metric("Success Rate", f"{summary.get('success_rate_pct', 0)}%")
        e3.metric("Total Valid Rows", f"{int(summary.get('total_rows_valid', 0)):,}")
        e4.metric("Rejected Rows", f"{int(summary.get('total_rows_rejected', 0)):,}")
        e5.metric("Avg Duration", f"{summary.get('avg_duration_seconds', 0)}s")

        st.write("")
        if logs:
            df_logs = pd.DataFrame(logs).sort_values("run_id")
            df_logs["rows_valid"] = pd.to_numeric(df_logs["rows_valid"])
            df_logs["rows_rejected"] = pd.to_numeric(df_logs["rows_rejected"])
            df_logs["duration_seconds"] = pd.to_numeric(df_logs["duration_seconds"])

            etl_col1, etl_col2 = st.columns([2, 1], gap="medium")
            with etl_col1:
                with st.container(border=True):
                    st.markdown("**1. Số dòng hợp lệ vs Bị loại và Thời gian chạy qua từng lần thực thi (run_id)**")
                    etl_melted = df_logs.melt(
                        id_vars=["run_id", "batch_file", "status"],
                        value_vars=["rows_valid", "rows_rejected"],
                        var_name="metric",
                        value_name="row_count",
                    )
                    etl_melted["Loại bản ghi"] = etl_melted["metric"].map({
                        "rows_valid": "Số dòng hợp lệ (Valid)",
                        "rows_rejected": "Số dòng bị loại (Rejected)",
                    })
                    etl_bars = (
                        alt.Chart(etl_melted)
                        .mark_bar()
                        .encode(
                            x=alt.X("run_id:O", title="Mã lần chạy (run_id)"),
                            y=alt.Y("row_count:Q", title="Số lượng bản ghi"),
                            color=alt.Color(
                                "Loại bản ghi:N",
                                scale=alt.Scale(
                                    domain=["Số dòng hợp lệ (Valid)", "Số dòng bị loại (Rejected)"],
                                    range=["#16a34a", "#dc2626"],
                                ),
                                legend=alt.Legend(orient="top"),
                            ),
                            tooltip=["run_id", "batch_file", "status", "Loại bản ghi", alt.Tooltip("row_count:Q", format=",")],
                        )
                    )
                    etl_line = (
                        alt.Chart(df_logs)
                        .mark_line(color="#d97706", strokeWidth=2.5, point=True)
                        .encode(
                            x=alt.X("run_id:O"),
                            y=alt.Y("duration_seconds:Q", title="Thời gian thực thi (s)"),
                            tooltip=["run_id", "batch_file", alt.Tooltip("duration_seconds:Q", title="Thời gian (s)")],
                        )
                    )
                    st.altair_chart(
                        alt.layer(etl_bars, etl_line).resolve_scale(y="independent").properties(height=250),
                        use_container_width=True,
                    )

            with etl_col2:
                with st.container(border=True):
                    st.markdown("**2. Phân bổ trạng thái các lần chạy ETL**")
                    status_counts = df_logs.groupby("status", as_index=False).agg(runs=("run_id", "count"))
                    status_chart = (
                        alt.Chart(status_counts)
                        .mark_arc(innerRadius=50)
                        .encode(
                            theta=alt.Theta("runs:Q", title="Số lần chạy"),
                            color=alt.Color(
                                "status:N",
                                scale=alt.Scale(
                                    domain=["SUCCESS", "RETRY_SUCCESS", "WARNING", "FAILED"],
                                    range=["#16a34a", "#2563eb", "#d97706", "#dc2626"],
                                ),
                                legend=alt.Legend(orient="top"),
                            ),
                            tooltip=["status", "runs"],
                        )
                        .properties(height=250)
                    )
                    st.altair_chart(status_chart, use_container_width=True)

            st.markdown("**Bảng nhật ký chi tiết các lần chạy Pipeline (control.etl_batch_log)**")
            st.dataframe(pd.DataFrame(logs), use_container_width=True, hide_index=True)
        else:
            st.info("Bảng control.etl_batch_log hiện chưa có bản ghi nào.")

        if st.button("Phân tích nhật ký ETL & Chẩn đoán sự cố", type="primary"):
            with st.spinner("Đang phân tích nhật ký control.etl_batch_log..."):
                try:
                    etl_report = inspect_etl_health(api_key=effective_api_key)
                    st.session_state["ai_etl_report"] = etl_report
                except Exception as exc:
                    st.error(f"Lỗi khi gọi Gemini API: {exc}")

        if "ai_etl_report" in st.session_state:
            with st.container(border=True):
                st.markdown(st.session_state["ai_etl_report"])

with tab4:
    st.markdown("#### Kiểm chứng Độ chính xác AI (Validation) & Tài liệu Tích hợp")
    col_val, col_doc = st.columns([1.3, 1], gap="large")

    with col_val:
        st.markdown("**1. Bộ kiểm chứng tự động (AI vs Data Warehouse SQL)**")
        st.caption(
            "Chạy kiểm thử trực tiếp Scope Guardrail, SQL Security Guardrail và đối chiếu kết quả NL2SQL với truy vấn gốc."
        )
        if st.button("Chạy Kiểm chứng AI (Run Validation Suite)", type="primary"):
            with st.spinner("Đang chạy 6 kịch bản kiểm chứng..."):
                df_val = run_validation_suite(api_key=effective_api_key)
                st.session_state["ai_validation_df"] = df_val
                out_csv = Path(__file__).resolve().parent / "validation_results.csv"
                df_val.to_csv(out_csv, index=False, encoding="utf-8-sig")

        saved_csv = Path(__file__).resolve().parent / "validation_results.csv"
        display_val_df = st.session_state.get("ai_validation_df")
        if display_val_df is None and saved_csv.exists():
            display_val_df = pd.read_csv(saved_csv)

        if display_val_df is not None:
            st.dataframe(display_val_df, use_container_width=True, hide_index=True)
            st.download_button(
                label="Tải file kiểm chứng (.csv)",
                data=display_val_df.to_csv(index=False).encode("utf-8-sig"),
                file_name="ai_validation_results.csv",
                mime="text/csv",
            )
        else:
            st.info("Bấm nút 'Chạy Kiểm chứng AI' để sinh báo cáo kiểm chứng trực tiếp.")

        dq_meta_csv = ROOT_DIR / "data" / "rejected" / "dq_metadata_rules.csv"
        if dq_meta_csv.exists():
            st.markdown("**2. Bảng Metadata Data Quality Rules (`dq_metadata_rules.csv`)**")
            st.dataframe(pd.read_csv(dq_meta_csv), use_container_width=True, hide_index=True)

    with col_doc:
        guide_path = Path(__file__).resolve().parent / "AI_INTEGRATION_GUIDE.md"
        if guide_path.exists():
            with st.container(border=True):
                st.markdown(guide_path.read_text(encoding="utf-8"))
