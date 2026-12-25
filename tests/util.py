# -*- coding: utf-8 -*-
"""Tiện ích dùng chung của bộ kiểm thử: dựng công ty mẫu không cần mạng."""

from __future__ import annotations

import numpy as np
import pandas as pd

from fa.data_source import CompanyInfo, Period, Statement
from fa.metrics import Dataset, build_dataset


def make_periods(n: int, year: int = 2023, quarter: int = 4) -> list[Period]:
    """Tạo `n` quý liên tiếp kết thúc ở năm-quý cho trước (cũ -> mới)."""
    out: list[Period] = []
    y, q = year, quarter
    for _ in range(n):
        out.insert(0, Period(y, q, ""))
        q = q - 1 if q > 1 else 4
        if q == 4:
            y -= 1
    return out


def make_statement(kind: str, periods: list[Period], values: dict[str, list[float | None]]) -> Statement:
    assert all(len(v) == len(periods) for v in values.values()), "dữ liệu mẫu lệch độ dài"
    order = list(values)
    return Statement(kind, periods, values, {c: c for c in order}, {c: 1 for c in order}, order)


def make_normal_statements(
    periods: list[Period],
    revenue: list[float] | None = None,
    profit: list[float] | None = None,
    gross_margin: float = 0.30,
) -> dict[str, Statement]:
    """Doanh nghiệp thông thường với số phẳng ổn định (lãi đều 10% doanh thu)."""
    rev = revenue or [1000e9] * len(periods)
    prof = profit or [100e9] * len(periods)
    cogs = [-(1 - gross_margin) * r for r in rev]
    gross = [r + c for r, c in zip(rev, cogs)]
    pbt = [p * 1.25 for p in prof]
    tax = [-(0.25 * p) for p in pbt]
    income = {
        "isa3": rev, "isa4": cogs, "isa5": gross, "isa6": [5e9] * len(periods), "isa7": [-10e9] * len(periods),
        "isa8": [-5e9] * len(periods), "isa9": [-60e9] * len(periods), "isa10": [-40e9] * len(periods),
        "isa11": [r * 0.12 for r in rev], "isa16": pbt, "isa19": tax, "isa20": prof, "isa21": [0.0] * len(periods),
        "isa22": prof, "isa23": [2000.0] * len(periods),
    }
    cash, debt, rec, inv, pay = 200e9, 300e9, 150e9, 150e9, 150e9
    equity, assets = 1000e9, 2000e9
    balance = {
        "bsa53": [assets] * len(periods),
        "bsa1": [cash + rec + inv] * len(periods),
        "bsa2": [cash] * len(periods), "bsa5": [0.0] * len(periods),
        "bsa8": [rec] * len(periods), "bsa9": [rec] * len(periods),
        "bsa15": [inv] * len(periods), "bsa29": [800e9] * len(periods),
        "bsa54": [assets - equity] * len(periods), "bsa55": [debt + pay] * len(periods),
        "bsa56": [debt] * len(periods), "bsa57": [pay] * len(periods),
        "bsa71": [debt] * len(periods), "bsa78": [equity] * len(periods), "bsa210": [0.0] * len(periods),
    }
    cashflow = {
        "cfa18": [p * 1.02 for p in prof],
        "cfa26": [-500e9] * len(periods), "cfa34": [-100e9] * len(periods),
        "cfa19": [-150e9] * len(periods), "cfa32": [-40e9] * len(periods),
    }
    return {
        "income": make_statement("income", periods, income),
        "balance": make_statement("balance", periods, balance),
        "cashflow": make_statement("cashflow", periods, cashflow),
    }


def make_info(symbol: str = "SYN", name: str = "Công ty mẫu") -> CompanyInfo:
    return CompanyInfo(symbol=symbol, name=name, sector="Sản xuất", type_code="CT", exchange="HSX",
                       price=25000.0, market_cap=500e9)


def make_ratio_frame(periods: list[Period], **columns) -> pd.DataFrame:
    """Bảng chỉ số TTM do nguồn tính sẵn (dùng để so sánh cùng ngành, P/E...)."""
    if not columns:
        columns = {"roe": 0.10, "roa": 0.05, "pe": 12.0, "pb": 1.2, "dividendYield": 0.03}
    rows = []
    for p in periods:
        row = {"year": p.year, "yearReport": p.year, "quarter": p.quarter, "ratioType": "RATIO_TTM"}
        row.update(columns)
        rows.append(row)
    return pd.DataFrame(rows)


def make_dataset(symbol: str = "SYN", n: int = 12, revenue: list[float] | None = None,
                 profit: list[float] | None = None) -> Dataset:
    periods = make_periods(n)
    info = make_info(symbol)
    stats = make_ratio_frame(periods)
    return build_dataset(symbol, info, make_normal_statements(periods, revenue=revenue, profit=profit), stats, n)
