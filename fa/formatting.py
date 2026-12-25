"""Định dạng số theo kiểu Việt Nam (dấu chấm ngăn nghìn, dấu phẩy thập phân)."""

from __future__ import annotations

import math
from typing import Optional


def is_nan(v) -> bool:
    return v is None or (isinstance(v, float) and math.isnan(v))


def vn(v: Optional[float], digits: int = 1) -> str:
    if is_nan(v):
        return "n/a"
    s = f"{v:,.{digits}f}"
    return s.replace(",", "§").replace(".", ",").replace("§", ".")


def money(v: Optional[float]) -> str:
    """Số tiền VND -> chuỗi dễ đọc (nghìn tỷ / tỷ / triệu đồng)."""
    if is_nan(v):
        return "n/a"
    a = abs(v)
    sign = "-" if v < 0 else ""
    if a >= 1e12:
        return f"{sign}{vn(a / 1e12, 2)} nghìn tỷ đồng"
    if a >= 1e9:
        return f"{sign}{vn(a / 1e9, 1)} tỷ đồng"
    if a >= 1e6:
        return f"{sign}{vn(a / 1e6, 1)} triệu đồng"
    return f"{sign}{vn(a, 0)} đồng"


def pct(v: Optional[float], digits: int = 1) -> str:
    return "n/a" if is_nan(v) else f"{vn(v, digits)}%"


def times(v: Optional[float], digits: int = 2) -> str:
    return "n/a" if is_nan(v) else f"{vn(v, digits)} lần"


def days(v: Optional[float]) -> str:
    return "n/a" if is_nan(v) else f"{vn(v, 0)} ngày"


def change_text(v: Optional[float], digits: int = 1) -> str:
    """Phần trăm thay đổi -> 'tăng 12,3%' / 'giảm 5,2%'."""
    if is_nan(v):
        return "chưa so sánh được"
    if v >= 300:
        return f"tăng gấp {vn(1 + v / 100, 1)} lần"
    if v <= -90:
        return "giảm hơn 90%"
    if abs(v) < 0.05:
        return "gần như không đổi"
    return f"{'tăng' if v > 0 else 'giảm'} {vn(abs(v), digits)}%"
