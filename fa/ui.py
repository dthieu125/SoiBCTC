"""Thành phần hiển thị dùng chung: logo mã cổ phiếu.

Nguồn logo công khai (CDN sàn / cổng tài chính) không ổn định cho danh mục Việt Nam,
nên ứng dụng tự sinh logo dạng "avatar" SVG: ô vuông bo góc với màu gradient
lấy theo mã (ổn định giữa các lần mở) và chữ mã ở giữa. Tệp ghi vào .cache/logos
nên tạo một lần rồi dùng lại.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import streamlit as st

LOGO_DIR = Path(__file__).resolve().parent.parent / ".cache" / "logos"

# Cặp màu gradient (tối -> sáng) - chọn theo hash mã nên luôn hiện như nhau
PALETTE: tuple[tuple[str, str], ...] = (
    ("#0E7490", "#38BDF8"),
    ("#1D4ED8", "#60A5FA"),
    ("#166534", "#4ADE80"),
    ("#B45309", "#FBBF24"),
    ("#BE185D", "#F472B6"),
    ("#7C3AED", "#A78BFA"),
    ("#0F766E", "#2DD4BF"),
    ("#9A3412", "#FB923C"),
    ("#4338CA", "#818CF8"),
    ("#157F5C", "#6EE7B7"),
    ("#B91C1C", "#F87171"),
    ("#155E75", "#67E8F9"),
)

_SVG = """<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 128 128">
<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
<stop offset="0" stop-color="{c1}"/><stop offset="1" stop-color="{c2}"/></linearGradient></defs>
<rect x="3" y="3" width="122" height="122" rx="30" fill="url(#g)"
 stroke="#FFFFFF" stroke-opacity="0.55" stroke-width="2"/>
<text x="64" y="{ty}" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif"
 font-size="{fs}" font-weight="700" fill="#FFFFFF" letter-spacing="1">{sym}</text>
</svg>"""


def _font_size(sym: str) -> int:
    return {1: 52, 2: 46, 3: 38, 4: 30}.get(len(sym), 24)


def make_logo_path(symbol: str) -> Path:
    """Đến (và tạo nếu thiếu) tệp SVG logo của mã."""
    sym = "".join(ch for ch in symbol.upper()[:6] if ch.isalnum()) or "CO"
    path = LOGO_DIR / f"{sym}.svg"
    if path.is_file():
        return path
    c1, c2 = PALETTE[int(hashlib.md5(sym.encode("utf-8")).hexdigest(), 16) % len(PALETTE)]
    fs = _font_size(sym)
    svg = _SVG.format(c1=c1, c2=c2, sym=sym, fs=fs, ty=int(64 + fs * 0.35))
    LOGO_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(svg, encoding="utf-8")
    return path


def render_logo(symbol: str, width: int = 44) -> None:
    """Logo của mã với chiều rộng `width` pixel; lỗi im lặng (chỉ hiện chữ mã)."""
    try:
        st.image(str(make_logo_path(symbol)), width=width)
    except Exception:  # noqa: BLE001 - hiển thị không quan trọng bằng tính năng chính
        st.caption(symbol.upper())
