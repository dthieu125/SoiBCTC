"""So sánh 2-3 mã cổ phiếu cạnh nhau trên các chỉ số cốt lõi.

Mỗi cột là một mã; mỗi dòng là một chỉ tiêu. Với các chỉ tiêu có hướng "tốt/xấu"
(cao hơn thì tốt, thấp hơn thì tốt), ô ghi thêm nhãn "cao nhất"/"thấp nhất"
giữa chính các mã đang so.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .data_source import fetch_company_info, fetch_ratio_stats, fetch_statements
from .formatting import money, pct, times, vn
from .metrics import KIND_NAMES, Dataset, build_dataset

N_COMPARE_QUARTERS = 12  # đủ để có cùng kỳ năm trước cho các quý đầu


def _fmt(v: float, unit: str) -> str:
    if unit == "money":
        return money(v)
    if unit == "pct":
        return pct(v, 1)
    if unit == "times":
        return times(v, 2)
    if unit == "raw":
        return vn(v, 0)
    return vn(v, 2)


def _cell(v: float, unit: str, direction: int, vals: list[float]) -> str:
    """Nội dung một ô; thêm nhãn cao nhất/thấp nhất nếu có ít nhất 2 mã có số."""
    if pd.isna(v):
        return "n/a"
    text = _fmt(v, unit)
    cs = [c for c in vals if not pd.isna(c)]
    if direction != 0 and len(cs) >= 2 and len(set(np.round(cs, 6))) >= 2:
        best = max(cs) if direction == 1 else min(cs)
        worst = min(cs) if direction == 1 else max(cs)
        if v == best:
            text += " ✓ tốt nhất"
        elif v == worst:
            text += " (thấp nhất)" if direction == 1 else " ⚠ cao nhất"
    return text


def _last_ratio(ds: Dataset, col: str) -> float:
    st = ds.ratio_stats
    if st is None or st.empty or col not in st.columns:
        return float("nan")
    try:
        return float(st.dropna(subset=[col]).tail(1).iloc[0][col])
    except (IndexError, TypeError, ValueError):
        return float("nan")


def _profit(ds: Dataset) -> float:
    return ds.vnd("parent_profit" if ds.vseries("parent_profit").fillna(0).abs().sum() > 0 else "net_profit")


def comparison_table(datasets: list[Dataset]) -> pd.DataFrame:
    """Bảng so sánh: dòng = chỉ tiêu, cột = mã cổ phiếu."""
    rk_name = "Tổng thu nhập hoạt động" if any(ds.kind == "bank" for ds in datasets) else "Doanh thu thuần"
    spec: list[tuple[str, str, str, int]] = [
        ("Loại hình", "kind", "text", 0),
        ("Vốn hóa thị trường", "market_cap", "money", 0),
        ("Kỳ báo cáo mới nhất", "latest", "text", 0),
        (f"{rk_name} (quý mới nhất)", "revenue", "money", 1),
        ("Lợi nhuận sau thuế (quý mới nhất)", "profit", "money", 1),
        (f"Tăng trưởng {'tổng thu nhập' if any(ds.kind == 'bank' for ds in datasets) else 'doanh thu'} (so cùng kỳ)", "rev_yoy", "pct", 1),
        ("Tăng trưởng lợi nhuận (so cùng kỳ)", "profit_yoy", "pct", 1),
        ("Biên lợi nhuận ròng", "net_margin", "pct", 1),
        ("ROE (4 quý gần nhất)", "roe_ttm", "pct", 1),
        ("ROA (4 quý gần nhất)", "roa_ttm", "pct", 1),
        ("Nợ phải trả / Vốn CSH", "debt_to_equity", "times", -1),
        ("Nợ vay / Vốn CSH", "borrow_to_equity", "times", -1),
        ("Thanh toán hiện hành", "current_ratio", "times", 1),
        ("Khả năng trả lãi vay", "interest_coverage", "times", 1),
        ("Dòng tiền kinh doanh 4 quý", "cfo4", "money", 1),
        ("P/E", "pe", "raw", 0),
        ("P/B", "pb", "raw", 0),
    ]

    def collect(ds: Dataset, field: str):
        if field == "kind":
            return KIND_NAMES.get(ds.kind, ds.kind)
        if field == "market_cap":
            return float(ds.info.market_cap) if ds.info.market_cap else float("nan")
        if field == "latest":
            last = ds.periods[-1]
            return f"Q{last.quarter}/{last.year}" + (f" (công bố {last.public_date})" if last.public_date else "")
        if field == "revenue":
            return ds.vnd("toi" if ds.kind == "bank" else "revenue")
        if field == "profit":
            return _profit(ds)
        if field == "rev_yoy":
            return ds.get("toi_yoy" if ds.kind == "bank" else "revenue_yoy")
        if field in ("profit_yoy", "net_margin", "roe_ttm", "roa_ttm", "debt_to_equity",
                     "borrow_to_equity", "current_ratio", "interest_coverage"):
            return ds.get(field)
        if field == "cfo4":
            return float("nan") if ds.kind == "bank" else ds.vseries("cfo").tail(4).sum()
        if field in ("pe", "pb"):
            return _last_ratio(ds, field)
        return float("nan")

    rows, index = [], []
    for label, field, unit, direction in spec:
        vals = [collect(ds, field) for ds in datasets]
        cells = []
        for ds, v in zip(datasets, vals):
            if unit == "text":
                cells.append(str(v))
            else:
                cells.append(_cell(float(v), unit, direction, [float(x) for x in vals]))
        rows.append(cells)
        index.append(label)
    return pd.DataFrame(rows, index=index, columns=[ds.symbol for ds in datasets])


def fetch_for_compare(symbol: str, n_quarters: int = N_COMPARE_QUARTERS, force: bool = False) -> Dataset:
    """Tải và tính chỉ số cho một mã để so sánh (không gắn session Streamlit)."""
    statements = fetch_statements(symbol, n_quarters, force)
    info = fetch_company_info(symbol, force)
    stats = fetch_ratio_stats(symbol, force)
    return build_dataset(symbol, info, statements, stats, n_quarters)
