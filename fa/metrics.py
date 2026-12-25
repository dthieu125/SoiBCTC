"""Chuẩn hóa số liệu báo cáo tài chính và tính các chỉ số theo từng quý."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Optional

import numpy as np
import pandas as pd

from .data_source import CompanyInfo, Period, Statement
from .formatting import vn


def vn_pct(v: float) -> str:
    return f"{vn(v, 1)}%"

# --------------------------------------------------------------------------- #
# Ánh xạ mã chỉ tiêu của nguồn dữ liệu -> tên chuẩn. sign = -1: chi phí (nguồn ghi số âm)
# --------------------------------------------------------------------------- #
_NORMAL_ITEMS = {
    "income": {
        "revenue": ("isa3", 1), "cogs": ("isa4", -1), "gross_profit": ("isa5", 1),
        "fin_income": ("isa6", 1), "fin_expense": ("isa7", -1), "interest_expense": ("isa8", -1),
        "selling": ("isa9", -1), "admin": ("isa10", -1), "op_profit": ("isa11", 1),
        "pbt": ("isa16", 1), "tax": ("isa19", -1), "net_profit": ("isa20", 1),
        "minority_profit": ("isa21", 1), "parent_profit": ("isa22", 1), "eps": ("isa23", 1),
    },
    "balance": {
        "total_assets": ("bsa53", 1), "current_assets": ("bsa1", 1), "cash": ("bsa2", 1),
        "st_invest": ("bsa5", 1), "receivables": ("bsa8", 1), "trade_receivables": ("bsa9", 1),
        "inventory": ("bsa15", 1), "fixed_assets": ("bsa29", 1), "total_liabilities": ("bsa54", 1),
        "current_liabilities": ("bsa55", 1), "st_debt": ("bsa56", 1), "payables": ("bsa57", 1),
        "lt_debt": ("bsa71", 1), "equity": ("bsa78", 1), "minority_equity": ("bsa210", 1),
    },
    "cashflow": {
        "cfo": ("cfa18", 1), "cfi": ("cfa26", 1), "cff": ("cfa34", 1), "capex": ("cfa19", 1),
        "dividends_paid": ("cfa32", 1),
    },
}
_SECURITIES_OVERRIDE = {
    "income": {"fin_income": ("iss141", 1), "fin_expense": ("iss146", -1), "interest_expense": ("iss148", -1)},
    "balance": {"margin_loans": ("bss215", 1), "st_invest": ("bsa6", 1)},
}
_INSURANCE_OVERRIDE = {"income": {"revenue": ("isi64", 1)}}
_BANK_ITEMS = {
    "income": {
        "nii": ("isb27", 1), "interest_income": ("isb25", 1), "interest_expense": ("isb26", -1),
        "fee": ("isb30", 1), "fx": ("isb31", 1), "trading": ("isb32", 1), "invest_sec": ("isb33", 1),
        "other_income": ("isb36", 1), "toi": ("isb38", 1), "opex": ("isb39", -1),
        "ppop": ("isb40", 1), "provision": ("isb41", -1), "pbt": ("isa16", 1), "tax": ("isa19", -1),
        "net_profit": ("isa20", 1), "minority_profit": ("isa21", 1), "parent_profit": ("isa22", 1),
    },
    "balance": {
        "total_assets": ("bsa53", 1), "cash": ("bsa2", 1), "loans": ("bsb103", 1),
        "deposits": ("bsb113", 1), "bonds_issued": ("bsb116", 1), "total_liabilities": ("bsa54", 1),
        "equity": ("bsa78", 1),
        "minority_equity": ("bsa210", 1),
    },
    "cashflow": {},
}

KIND_BY_TYPE = {"CT": "normal", "NH": "bank", "CK": "securities", "BH": "insurance"}
KIND_NAMES = {
    "normal": "Doanh nghiệp sản xuất / thương mại / dịch vụ",
    "bank": "Ngân hàng",
    "securities": "Công ty chứng khoán",
    "insurance": "Công ty bảo hiểm",
}


@dataclass
class Metric:
    key: str
    name: str
    unit: str  # "tỷ đồng" | "%" | "lần" | "ngày"
    group: str
    gloss: str = ""


@dataclass
class Dataset:
    symbol: str
    info: CompanyInfo
    kind: str
    periods: list[Period]
    base: pd.DataFrame  # chỉ tiêu x kỳ, đơn vị đồng, chi phí là số dương
    metrics: pd.DataFrame  # chỉ số x kỳ
    specs: dict[str, Metric]
    ratio_stats: pd.DataFrame  # chỉ số do nguồn tính sẵn, index = nhãn kỳ
    statements: dict[str, Statement]
    n_display: int
    notes: list[str] = field(default_factory=list)
    quality_notes: list[str] = field(default_factory=list)  # cảnh báo về độ tin cậy của số liệu

    @property
    def labels(self) -> list[str]:
        return [p.label for p in self.periods]

    @property
    def view_labels(self) -> list[str]:
        return self.labels[-self.n_display:]

    def latest(self) -> str:
        return self.labels[-1]

    def get(self, key: str, label: Optional[str] = None) -> float:
        label = label or self.latest()
        if key in self.metrics.index and label in self.metrics.columns:
            v = self.metrics.at[key, label]
        elif key in self.base.index and label in self.base.columns:
            v = self.base.at[key, label]
        else:
            return float("nan")
        return float(v) if pd.notna(v) else float("nan")

    def series(self, key: str) -> pd.Series:
        """Chuỗi theo kỳ; chỉ số tính sẵn (đơn vị trong `specs`) ưu tiên hơn số liệu gốc."""
        if key in self.metrics.index:
            return self.metrics.loc[key].astype(float)
        if key in self.base.index:
            return self.base.loc[key].astype(float)
        return pd.Series(np.nan, index=self.labels)

    def vseries(self, key: str) -> pd.Series:
        """Chuỗi tiền tệ tính bằng đồng (VND)."""
        if key in self.base.index:
            return self.base.loc[key].astype(float)
        if key in self.metrics.index and self.specs[key].unit == "tỷ đồng":
            return self.metrics.loc[key].astype(float) * 1e9
        return pd.Series(np.nan, index=self.labels)

    def vnd(self, key: str, label: Optional[str] = None) -> float:
        v = self.vseries(key).get(label or self.latest(), np.nan)
        return float(v) if pd.notna(v) else float("nan")

    def nth_back(self, label: str, n: int) -> Optional[str]:
        labels = self.labels
        i = labels.index(label) - n
        return labels[i] if i >= 0 else None


# --------------------------------------------------------------------------- #
# Hàm tính toán trên Series
# --------------------------------------------------------------------------- #
def _div(a: pd.Series, b: pd.Series) -> pd.Series:
    return a / b.replace(0, np.nan)


def _growth(a: pd.Series, lag: int) -> pd.Series:
    prev = a.shift(lag)
    g = (a / prev.where(prev > 0) - 1) * 100
    return g.replace([np.inf, -np.inf], np.nan)


def _ttm(a: pd.Series) -> pd.Series:
    return a.rolling(4, min_periods=4).sum()


def _avg(a: pd.Series, lag: int) -> pd.Series:
    return pd.concat([a, a.shift(lag)], axis=1).mean(axis=1, skipna=True)


def detect_kind(info: CompanyInfo, statements: dict[str, Statement]) -> str:
    if info.type_code in KIND_BY_TYPE and info.name:
        return KIND_BY_TYPE[info.type_code]
    inc = statements["income"]
    for code, kind in (("isb27", "bank"), ("iss115", "securities"), ("isi103", "insurance")):
        if any(v not in (None, 0) for v in inc.series(code)):
            return kind
    return "normal"


def _build_base(kind: str, statements: dict[str, Statement]) -> pd.DataFrame:
    if kind == "bank":
        items = _BANK_ITEMS
    else:
        items = {k: dict(v) for k, v in _NORMAL_ITEMS.items()}
        override = {"securities": _SECURITIES_OVERRIDE, "insurance": _INSURANCE_OVERRIDE}.get(kind, {})
        for section, mapping in override.items():
            items[section].update(mapping)
    labels = [p.label for p in statements["income"].periods]
    rows: dict[str, list[float]] = {}
    for section, mapping in items.items():
        st = statements[section]
        for name, (code, sign) in mapping.items():
            rows[name] = [np.nan if v is None else sign * v for v in st.series(code)]
    return pd.DataFrame(rows, index=labels).T.astype(float)


# --------------------------------------------------------------------------- #
# Tính chỉ số
# --------------------------------------------------------------------------- #
class _Builder:
    def __init__(self, base: pd.DataFrame):
        self.base = base
        self.rows: dict[str, pd.Series] = {}
        self.specs: dict[str, Metric] = {}

    def s(self, key: str) -> pd.Series:
        """Số liệu gốc (đồng) hoặc chỉ số đã tính trước đó; số gốc luôn ưu tiên để không lẫn đơn vị."""
        if key in self.base.index:
            return self.base.loc[key]
        if key in self.rows:
            return self.rows[key]
        return pd.Series(np.nan, index=self.base.columns)

    def add(self, key: str, series: pd.Series, name: str, unit: str, group: str, gloss: str = "") -> pd.Series:
        self.rows[key] = series.astype(float).replace([np.inf, -np.inf], np.nan)
        self.specs[key] = Metric(key, name, unit, group, gloss or key)
        return self.rows[key]

    def money(self, key: str, name: str, group: str, gloss: str = "", series: Optional[pd.Series] = None):
        s = self.s(key) if series is None else series
        self.add(key, s / 1e9, name, "tỷ đồng", group, gloss)


def compute_metrics(kind: str, base: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Metric]]:
    b = _Builder(base)
    s = b.s
    G_RES, G_GRO, G_MAR, G_ROE = "Kết quả kinh doanh", "Tăng trưởng", "Biên lợi nhuận", "Hiệu quả sinh lời"
    G_SAFE, G_ACT, G_CF, G_SIZE = "An toàn tài chính", "Hiệu quả hoạt động", "Dòng tiền", "Quy mô"

    net_profit = s("net_profit")
    parent = s("parent_profit")
    profit_for_roe = parent if parent.fillna(0).abs().sum() > 0 else net_profit
    minority = s("minority_equity").fillna(0)
    equity_parent = s("equity") - minority
    equity_parent = equity_parent.where(equity_parent > 0, s("equity"))
    assets = s("total_assets")
    liabilities = s("total_liabilities")

    # Chỉ số dùng chung mọi loại hình
    def common_returns():
        eq_avg_q = _avg(equity_parent, 1)
        b.add("roe_q", _div(profit_for_roe * 4, eq_avg_q) * 100, "ROE (quy năm theo quý)", "%", G_ROE, "roe")
        b.add("roe_ttm", _div(_ttm(profit_for_roe), _avg(equity_parent, 4)) * 100, "ROE (4 quý gần nhất)", "%", G_ROE, "roe")
        b.add("roa_q", _div(net_profit * 4, _avg(assets, 1)) * 100, "ROA (quy năm theo quý)", "%", G_ROE, "roa")
        b.add("roa_ttm", _div(_ttm(net_profit), _avg(assets, 4)) * 100, "ROA (4 quý gần nhất)", "%", G_ROE, "roa")

    if kind == "bank":
        toi, nii, loans, deposits = s("toi"), s("nii"), s("loans"), s("deposits")
        b.money("nii", "Thu nhập lãi thuần", G_RES, "nii")
        b.money("toi", "Tổng thu nhập hoạt động", G_RES, "toi")
        b.money("opex", "Chi phí hoạt động", G_RES, "opex")
        b.money("ppop", "Lợi nhuận trước dự phòng", G_RES, "ppop")
        b.money("provision", "Chi phí dự phòng rủi ro tín dụng", G_RES, "provision")
        b.money("pbt", "Lợi nhuận trước thuế", G_RES, "pbt")
        b.money("net_profit", "Lợi nhuận sau thuế", G_RES, "net_profit")
        b.add("toi_yoy", _growth(toi, 4), "Tăng trưởng tổng thu nhập (so cùng kỳ)", "%", G_GRO, "yoy")
        b.add("nii_yoy", _growth(nii, 4), "Tăng trưởng thu nhập lãi thuần (so cùng kỳ)", "%", G_GRO, "yoy")
        b.add("profit_yoy", _growth(net_profit, 4), "Tăng trưởng lợi nhuận sau thuế (so cùng kỳ)", "%", G_GRO, "yoy")
        b.add("profit_qoq", _growth(net_profit, 1), "Tăng trưởng lợi nhuận sau thuế (so quý trước)", "%", G_GRO, "qoq")
        b.add("loans_yoy", _growth(loans, 4), "Tăng trưởng dư nợ cho vay (so cùng kỳ)", "%", G_GRO, "loan_growth")
        b.add("deposits_yoy", _growth(deposits, 4), "Tăng trưởng tiền gửi khách hàng (so cùng kỳ)", "%", G_GRO, "yoy")
        common_returns()
        b.add("cir", _div(s("opex"), toi) * 100, "Chi phí / Thu nhập (CIR)", "%", G_MAR, "cir")
        b.add("nonint_share", _div(toi - nii, toi) * 100, "Tỷ trọng thu nhập ngoài lãi", "%", G_MAR, "nonint_share")
        b.add("net_margin", _div(net_profit, toi) * 100, "Lợi nhuận sau thuế / Tổng thu nhập", "%", G_MAR, "net_margin")
        b.add("credit_cost", _div(s("provision") * 4, _avg(loans, 1)) * 100, "Chi phí dự phòng / Dư nợ (quy năm)", "%", G_SAFE, "credit_cost")
        b.add("ldr", _div(loans, deposits + s("bonds_issued").fillna(0)) * 100, "Cho vay / (Tiền gửi KH + giấy tờ có giá) (LDR ước tính)", "%", G_SAFE, "ldr")
        b.add("equity_to_assets", _div(s("equity"), assets) * 100, "Vốn chủ sở hữu / Tổng tài sản", "%", G_SAFE, "equity_to_assets")
        b.add("debt_to_equity", _div(liabilities, s("equity")), "Nợ phải trả / Vốn chủ sở hữu", "lần", G_SAFE, "debt_to_equity")
        b.money("total_assets", "Tổng tài sản", G_SIZE, "total_assets")
        b.money("loans", "Dư nợ cho vay khách hàng", G_SIZE, "loans")
        b.money("deposits", "Tiền gửi của khách hàng", G_SIZE, "deposits")
        b.money("equity", "Vốn chủ sở hữu", G_SIZE, "equity")
    else:
        revenue = s("revenue")
        gross = s("gross_profit")
        b.money("revenue", "Doanh thu thuần", G_RES, "revenue")
        if kind != "insurance":
            b.money("gross_profit", "Lợi nhuận gộp", G_RES, "gross_profit")
        if kind == "normal":
            b.money("op_profit", "Lợi nhuận thuần từ hoạt động kinh doanh", G_RES, "op_profit")
        b.money("pbt", "Lợi nhuận trước thuế", G_RES, "pbt")
        b.money("net_profit", "Lợi nhuận sau thuế", G_RES, "net_profit")
        b.money("parent_profit", "Lợi nhuận sau thuế của cổ đông công ty mẹ", G_RES, "parent_profit")

        b.add("revenue_yoy", _growth(revenue, 4), "Tăng trưởng doanh thu (so cùng kỳ)", "%", G_GRO, "yoy")
        b.add("revenue_qoq", _growth(revenue, 1), "Tăng trưởng doanh thu (so quý trước)", "%", G_GRO, "qoq")
        b.add("profit_yoy", _growth(profit_for_roe, 4), "Tăng trưởng lợi nhuận sau thuế (so cùng kỳ)", "%", G_GRO, "yoy")
        b.add("profit_qoq", _growth(profit_for_roe, 1), "Tăng trưởng lợi nhuận sau thuế (so quý trước)", "%", G_GRO, "qoq")

        if kind != "insurance":
            b.add("gross_margin", _div(gross, revenue) * 100, "Biên lợi nhuận gộp", "%", G_MAR, "gross_margin")
        if kind == "normal":
            b.add("op_margin", _div(s("op_profit"), revenue) * 100, "Biên lợi nhuận hoạt động", "%", G_MAR, "op_margin")
            b.add("sga_ratio", _div(s("selling") + s("admin"), revenue) * 100, "Chi phí bán hàng + quản lý / Doanh thu", "%", G_MAR, "sga_ratio")
        b.add("net_margin", _div(net_profit, revenue) * 100, "Biên lợi nhuận ròng", "%", G_MAR, "net_margin")
        common_returns()

        equity = s("equity")
        debt = s("st_debt").fillna(0) + s("lt_debt").fillna(0)
        cash_total = s("cash").fillna(0) + s("st_invest").fillna(0)
        b.add("debt_to_assets", _div(liabilities, assets) * 100, "Nợ phải trả / Tổng tài sản", "%", G_SAFE, "debt_to_assets")
        b.add("debt_to_equity", _div(liabilities, equity), "Nợ phải trả / Vốn chủ sở hữu", "lần", G_SAFE, "debt_to_equity")
        b.add("borrow_to_equity", _div(debt, equity), "Nợ vay / Vốn chủ sở hữu", "lần", G_SAFE, "borrow_to_equity")
        interest = s("interest_expense")
        ebit = s("pbt") + interest.fillna(0)
        b.add("interest_coverage", _div(ebit, interest), "Khả năng trả lãi vay", "lần", G_SAFE, "interest_coverage")

        if kind == "normal":
            cur_l = s("current_liabilities")
            b.add("current_ratio", _div(s("current_assets"), cur_l), "Hệ số thanh toán hiện hành", "lần", G_SAFE, "current_ratio")
            b.add("quick_ratio", _div(s("current_assets") - s("inventory").fillna(0), cur_l), "Hệ số thanh toán nhanh", "lần", G_SAFE, "quick_ratio")
            b.add("cash_ratio", _div(s("cash"), cur_l), "Hệ số thanh toán tiền mặt", "lần", G_SAFE, "cash_ratio")
            b.add("net_debt", (debt - cash_total) / 1e9, "Nợ vay ròng (nợ vay - tiền & đầu tư ngắn hạn)", "tỷ đồng", G_SAFE, "net_debt")
            b.add("net_debt_to_equity", _div(debt - cash_total, equity), "Nợ vay ròng / Vốn chủ sở hữu", "lần", G_SAFE, "net_debt")
            cogs = s("cogs")
            # Ngành bất động sản/xây dựng có tồn kho rất lớn so với giá vốn -> số ngày vô nghĩa, bỏ qua
            def _days(num: pd.Series, den: pd.Series) -> pd.Series:
                d = _div(num, den) * 90
                return d.where((d >= 0) & (d <= 730))

            b.add("dso", _days(s("trade_receivables"), revenue), "Số ngày thu tiền khách hàng (DSO)", "ngày", G_ACT, "dso")
            b.add("dio", _days(s("inventory"), cogs), "Số ngày tồn kho (DIO)", "ngày", G_ACT, "dio")
            b.add("dpo", _days(s("payables"), cogs), "Số ngày trả tiền nhà cung cấp (DPO)", "ngày", G_ACT, "dpo")
            ccc = b.rows["dso"] + b.rows["dio"].fillna(0) - b.rows["dpo"].fillna(0)
            b.add("ccc", ccc.where(b.rows["dio"].notna() | (s("inventory").fillna(0) == 0)), "Chu kỳ chuyển đổi tiền mặt (CCC)", "ngày", G_ACT, "ccc")
            b.add("asset_turnover", _div(revenue * 4, _avg(assets, 1)), "Vòng quay tổng tài sản (quy năm)", "lần", G_ACT, "asset_turnover")

            cfo, capex = s("cfo"), s("capex")
            b.money("cfo", "Dòng tiền từ hoạt động kinh doanh", G_CF, "cfo")
            b.money("cfi", "Dòng tiền từ hoạt động đầu tư", G_CF, "cfi")
            b.money("cff", "Dòng tiền từ hoạt động tài chính", G_CF, "cff")
            fcf = cfo + capex.fillna(0)  # capex nguồn ghi số âm
            b.money("fcf", "Dòng tiền tự do (CFO - chi đầu tư TSCĐ)", G_CF, "fcf", series=fcf)
            np_ttm = _ttm(net_profit)
            b.add("cfo_to_np_ttm", _div(_ttm(cfo), np_ttm).where(np_ttm > 0), "Dòng tiền kinh doanh / Lợi nhuận sau thuế (4 quý)", "lần", G_CF, "cfo_to_np")
            b.add("fcf_margin_ttm", _div(_ttm(fcf), _ttm(revenue)) * 100, "Dòng tiền tự do / Doanh thu (4 quý)", "%", G_CF, "fcf")
        else:
            b.add("equity_to_assets", _div(equity, assets) * 100, "Vốn chủ sở hữu / Tổng tài sản", "%", G_SAFE, "equity_to_assets")
            if kind == "securities":
                b.add("margin_to_equity", _div(s("margin_loans"), equity) * 100, "Dư nợ cho vay (margin) / Vốn chủ sở hữu", "%", G_SAFE, "margin_loans")

        b.money("total_assets", "Tổng tài sản", G_SIZE, "total_assets")
        b.money("total_liabilities", "Nợ phải trả", G_SIZE, "total_liabilities")
        b.money("equity", "Vốn chủ sở hữu", G_SIZE, "equity")
        if kind == "normal":
            b.add("cash_total", cash_total / 1e9, "Tiền và đầu tư tài chính ngắn hạn", "tỷ đồng", G_SIZE, "cash_total")

    metrics = pd.DataFrame(b.rows).T
    return metrics, b.specs


def build_dataset(
    symbol: str,
    info: CompanyInfo,
    statements: dict[str, Statement],
    ratio_stats: pd.DataFrame,
    n_display: int,
) -> Dataset:
    periods = statements["income"].periods
    kind = detect_kind(info, statements)
    base = _build_base(kind, statements)
    metrics, specs = compute_metrics(kind, base)

    stats = pd.DataFrame()
    if not ratio_stats.empty:
        stats = ratio_stats.copy()
        stats.index = [f"Q{q}/{y}" for y, q in zip(stats["year"], stats["quarter"])]
        stats = stats.reindex([p.label for p in periods])

    ds = Dataset(symbol, info, kind, periods, base, metrics, specs, stats, statements, min(n_display, len(periods)))
    ds.notes = _data_notes(ds, n_display)
    ds.quality_notes = _quality_notes(ds)
    return ds


_REQUIRED = {
    "normal": ["revenue", "net_profit", "total_assets", "equity"],
    "bank": ["toi", "net_profit", "total_assets", "loans", "deposits"],
    "securities": ["revenue", "net_profit", "total_assets", "equity"],
    "insurance": ["revenue", "net_profit", "total_assets", "equity"],
}


def _quality_notes(ds: Dataset) -> list[str]:
    """Phát hiện số liệu thiếu, lệch hoặc biến động bất thường để người dùng biết mà đối chiếu báo cáo gốc."""
    notes: list[str] = []
    L = ds.latest()

    missing = [k for k in _REQUIRED[ds.kind] if ds.base.loc[k].fillna(0).abs().sum() == 0]
    if missing:
        notes.append("Thiếu số liệu của chỉ tiêu quan trọng (" + ", ".join(missing) + "). Có thể cấu trúc dữ liệu của nguồn đã thay đổi hoặc công ty chưa có báo cáo đầy đủ; kết quả phân tích có thể thiếu chính xác.")

    last = ds.periods[-1]
    try:
        age = (date.today() - date.fromisoformat(last.public_date)).days if last.public_date else None
    except ValueError:
        age = None
    if age is not None and age > 135:
        notes.append(f"Báo cáo {last.label} đã công bố cách đây {age} ngày; có thể đã có báo cáo mới hơn mà nguồn dữ liệu chưa cập nhật.")

    assets, liab, eq = ds.base.loc["total_assets"], ds.base.loc["total_liabilities"], ds.base.loc["equity"]
    if pd.notna(assets.get(L)) and assets[L] > 0 and pd.notna(liab.get(L)) and pd.notna(eq.get(L)):
        gap = abs(assets[L] - liab[L] - eq[L]) / assets[L]
        if gap > 0.02:
            notes.append(f"Bảng cân đối quý {L} lệch {vn_pct(gap * 100)} (Tổng tài sản khác Nợ + Vốn chủ sở hữu): số liệu có thể chưa đầy đủ.")
    prev = ds.nth_back(L, 1)
    if prev and pd.notna(assets.get(prev)) and assets[prev] > 0 and pd.notna(assets.get(L)):
        swing = (assets[L] / assets[prev] - 1) * 100
        if abs(swing) > 25:
            notes.append(f"Tổng tài sản quý {L} {'tăng' if swing > 0 else 'giảm'} {vn_pct(abs(swing))} so với quý trước. Biến động lớn như vậy thường do thay đổi phạm vi hợp nhất, mua bán sáp nhập, phát hành vốn hoặc lỗi số liệu; nên đối chiếu báo cáo gốc.")

    rev_key = "toi" if ds.kind == "bank" else "revenue"
    rev, prev_y = ds.base.loc[rev_key], ds.nth_back(L, 4)
    if prev_y and pd.notna(rev.get(L)) and pd.notna(rev.get(prev_y)) and rev[prev_y] > 0:
        g = (rev[L] / rev[prev_y] - 1) * 100
        if g <= -30 or g >= 80:
            notes.append(f"Doanh thu quý {L} {'giảm' if g < 0 else 'tăng'} {vn_pct(abs(g))} so với cùng kỳ: biến động rất mạnh, nên đọc thuyết minh báo cáo để biết nguyên nhân.")
    if ds.kind == "normal":
        nm = ds.metrics.loc["net_margin", L] if "net_margin" in ds.metrics.index else np.nan
        if pd.notna(nm) and nm > 50:
            notes.append(f"Biên lợi nhuận ròng quý {L} là {vn_pct(nm)}, cao bất thường: có thể có khoản thu nhập một lần (bán tài sản, hoàn nhập dự phòng...) không lặp lại.")
    return notes


def _data_notes(ds: Dataset, requested: int) -> list[str]:
    notes = []
    if len(ds.periods) < requested:
        notes.append(f"Nguồn dữ liệu chỉ có {len(ds.periods)} quý báo cáo, ít hơn {requested} quý bạn chọn.")
    if ds.kind == "normal":
        cfo = ds.series("cfo")
        if cfo.fillna(0).abs().sum() == 0:
            notes.append("Nguồn dữ liệu chưa có báo cáo lưu chuyển tiền tệ, phần phân tích dòng tiền bị bỏ qua.")
    last = ds.periods[-1]
    if last.public_date:
        notes.append(f"Báo cáo mới nhất là {last.label}, công bố ngày {last.public_date}.")
    return notes
