"""So sánh một công ty với các công ty cùng ngành (trung vị, vị trí xếp hạng)."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class PeerMetric:
    column: str  # cột trong chỉ số TTM của nguồn
    name: str
    unit: str  # "%" hoặc "lần"
    scale: float  # nhân để ra đơn vị hiển thị (tỷ lệ -> %)
    direction: int  # 1: cao hơn là tốt, -1: thấp hơn là tốt, 0: trung tính (định giá)
    term: str


_COMMON = [
    PeerMetric("roe", "ROE (4 quý gần nhất)", "%", 100, 1, "roe"),
    PeerMetric("roa", "ROA (4 quý gần nhất)", "%", 100, 1, "roa"),
]
_NORMAL = _COMMON + [
    PeerMetric("grossMargin", "Biên lợi nhuận gộp", "%", 100, 1, "gross_margin"),
    PeerMetric("afterTaxProfitMargin", "Biên lợi nhuận ròng", "%", 100, 1, "net_margin"),
    PeerMetric("debtToEquity", "Nợ phải trả / Vốn chủ sở hữu", "lần", 1, -1, "debt_to_equity"),
    PeerMetric("currentRatio", "Thanh toán hiện hành", "lần", 1, 1, "current_ratio"),
]
_BANK = _COMMON + [
    PeerMetric("netInterestMargin", "Biên lãi ròng (NIM)", "%", 100, 1, "nim"),
    PeerMetric("costToIncome", "Chi phí / Thu nhập (CIR)", "%", -100, -1, "cir"),  # nguồn ghi số âm
    PeerMetric("npl", "Nợ xấu (NPL)", "%", 100, -1, "npl"),
    PeerMetric("casaRatio", "CASA", "%", 100, 1, "casa"),
]
_VALUATION = [
    PeerMetric("pe", "P/E", "lần", 1, 0, "pe"),
    PeerMetric("pb", "P/B", "lần", 1, 0, "pb"),
]


def peer_metrics(kind: str) -> list[PeerMetric]:
    base = _BANK if kind == "bank" else (_NORMAL if kind == "normal" else _COMMON)
    return base + _VALUATION


def _num(v) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return float("nan")
    return f


def compare_with_peers(company_row: pd.Series, peers: pd.DataFrame, kind: str) -> pd.DataFrame:
    """Bảng: chỉ số, công ty, trung vị ngành, khoảng phổ biến (25%-75%), vị trí, nhận xét."""
    rows = []
    for m in peer_metrics(kind):
        own = _num(company_row.get(m.column)) * m.scale
        if np.isnan(own) or (own == 0 and m.column in ("npl", "casaRatio", "netInterestMargin", "costToIncome")):
            continue
        if m.column in ("pe", "pb") and own <= 0:  # đang lỗ -> P/E, P/B vô nghĩa
            continue
        vals = pd.to_numeric(peers[m.column], errors="coerce") * m.scale if m.column in peers else pd.Series(dtype=float)
        vals = vals[vals.notna() & (vals != 0)]
        if m.column in ("pe", "pb"):
            vals = vals[vals > 0]
        if len(vals) < 5:
            continue
        median = float(vals.median())
        q1, q3 = float(vals.quantile(0.25)), float(vals.quantile(0.75))
        pct_below = float((vals < own).mean() * 100)
        fmt = (lambda v: f"{v:,.1f}%") if m.unit == "%" else (lambda v: f"{v:,.2f}")
        if m.direction == 0:
            note = "Cao hơn mặt bằng ngành" if own > q3 else ("Thấp hơn mặt bằng ngành" if own < q1 else "Quanh mặt bằng ngành")
            rank = ""
        else:
            better = pct_below if m.direction == 1 else 100 - pct_below
            rank = f"Tốt hơn {better:.0f}% công ty cùng ngành"
            note = "Nổi trội" if better >= 75 else ("Khá hơn trung bình" if better >= 55 else ("Quanh trung bình" if better >= 45 else ("Kém hơn trung bình" if better >= 25 else "Thuộc nhóm yếu nhất")))
        rows.append({
            "Chỉ số": m.name, "Công ty": fmt(own), "Trung vị ngành": fmt(median),
            "Khoảng phổ biến (25%-75%)": f"{fmt(q1)} đến {fmt(q3)}", "Vị trí": rank, "Nhận xét": note, "_term": m.term,
        })
    return pd.DataFrame(rows)
