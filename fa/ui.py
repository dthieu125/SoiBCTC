"""Thành phần hiển thị dùng chung: logo mã cổ phiếu.

Ưu tiên logo thật của công ty lấy từ Vietstock (``finance.vietstock.vn/image/{MÃ}``),
tải về một lần, chuẩn hoá kích thước bằng Pillow rồi lưu vào ``.cache/logos/real``.
Nhiều logo là chữ ký ngang (HPG, VNM, VCB...) nên giao diện đặt trong một khung
bo góc có tỷ lệ đúng bằng logo, nằm gọn trong khoảng trống cố định của từng vị trí.

Nếu không tải được (mất mạng, mã không có logo, nguồn đổi địa chỉ...) thì tự động
quay về avatar SVG cũ: ô vuông bo góc với màu gradient theo mã và chữ mã ở giữa.
"""

from __future__ import annotations

import base64
import hashlib
import io
import time
from pathlib import Path

import requests
import streamlit as st
from PIL import Image

LOGO_DIR = Path(__file__).resolve().parent.parent / ".cache" / "logos"
REAL_DIR = LOGO_DIR / "real"
LOGO_URL = "https://finance.vietstock.vn/image/{symbol}"
LOGO_TIMEOUT = 5
LOGO_MAX_SIDE = 240  # cạnh dài tối đa sau khi thu nhỏ (đủ nét cho màn hình 2x)
MISSING_TTL = 6 * 3600  # thử lại logo đã thiếu sau 6 giờ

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


def _clean_symbol(symbol: str) -> str:
    return "".join(ch for ch in symbol.upper()[:6] if ch.isalnum()) or "CO"


def make_logo_path(symbol: str) -> Path:
    """Đến (và tạo nếu thiếu) tệp SVG logo chữ cái dự phòng của mã."""
    sym = _clean_symbol(symbol)
    path = LOGO_DIR / f"{sym}.svg"
    if path.is_file():
        return path
    c1, c2 = PALETTE[int(hashlib.md5(sym.encode("utf-8")).hexdigest(), 16) % len(PALETTE)]
    fs = _font_size(sym)
    svg = _SVG.format(c1=c1, c2=c2, sym=sym, fs=fs, ty=int(64 + fs * 0.35))
    LOGO_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(svg, encoding="utf-8")
    return path


def _normalize_logo(raw: bytes) -> bytes | None:
    """Kiểm tra ảnh tải về và thu nhỏ thành PNG; trả None với ảnh lỗi/placeholder."""
    try:
        with Image.open(io.BytesIO(raw)) as im:
            im.load()
            w, h = im.size
            # Vietstock trả GIF 1x1 cho mã không có logo
            if max(w, h) < 24 or min(w, h) < 8:
                return None
            if im.mode == "RGBA" or (im.mode == "P" and "transparency" in im.info):
                im = im.convert("RGBA")
                bbox = im.getchannel("A").getbbox()
                if bbox:
                    im = im.crop(bbox)
            else:
                im = im.convert("RGB")
            if max(im.size) < 24:
                return None
            im.thumbnail((LOGO_MAX_SIDE, LOGO_MAX_SIDE), Image.Resampling.LANCZOS)
            out = io.BytesIO()
            im.save(out, format="PNG", optimize=True)
            data = out.getvalue()
            return data if len(data) >= 60 else None
    except Exception:  # noqa: BLE001 - ảnh hỏng/định dạng lạ thì coi như không có logo
        return None


def _mark_missing(path: Path) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(str(int(time.time())), encoding="utf-8")
    except OSError:
        pass


def _recently_missing(path: Path) -> bool:
    try:
        return path.is_file() and time.time() - path.stat().st_mtime < MISSING_TTL
    except OSError:
        return False


def fetch_real_logo(symbol: str) -> bytes | None:
    """Trả bytes PNG logo thật của mã (cache trên đĩa), hoặc None nếu không có."""
    sym = _clean_symbol(symbol)
    cached = REAL_DIR / f"{sym}.png"
    try:
        if cached.is_file() and cached.stat().st_size > 0:
            return cached.read_bytes()
    except OSError:
        pass

    missing = REAL_DIR / f"{sym}.missing"
    if _recently_missing(missing):
        return None

    try:
        resp = requests.get(
            LOGO_URL.format(symbol=sym),
            timeout=LOGO_TIMEOUT,
            headers={"User-Agent": "Mozilla/5.0", "Referer": "https://finance.vietstock.vn/"},
        )
        if resp.status_code != 200:
            _mark_missing(missing)
            return None
        data = _normalize_logo(resp.content)
    except (requests.RequestException, OSError, ValueError):
        data = None

    if not data:
        _mark_missing(missing)
        return None

    try:
        REAL_DIR.mkdir(parents=True, exist_ok=True)
        cached.write_bytes(data)
    except OSError:
        pass
    try:
        missing.unlink(missing_ok=True)
    except OSError:
        pass
    return data


def render_logo(symbol: str, width: int = 44) -> None:
    """Hiển thị logo công ty trong khoảng trống cố định (cao ``width`` px).

    Khung bo góc có tỷ lệ đúng bằng ảnh logo (logo vuông -> khung vuông, logo chữ
    ngang -> khung chữ nhật) và nằm gọn trong khoảng trống rộng tối đa ~1.8 lần
    chiều cao. Thiếu logo thật thì dùng avatar chữ cái như cũ.
    """
    sym = _clean_symbol(symbol)
    height = max(int(width), 24)
    max_width = max(int(round(height * 1.8)), 44)
    style = f"--logo-h:{height}px;--logo-w:{max_width}px"
    raw = fetch_real_logo(sym)
    try:
        if raw:
            b64 = base64.b64encode(raw).decode("ascii")
            html = (
                f'<div class="logo-slot" style="{style}">'
                f'<span class="logo-frame"><img class="logo-real" '
                f'src="data:image/png;base64,{b64}" alt="Logo {sym}"></span></div>'
            )
        else:
            svg = make_logo_path(sym).read_bytes()
            b64 = base64.b64encode(svg).decode("ascii")
            html = (
                f'<div class="logo-slot" style="{style}">'
                f'<img class="logo-initials" src="data:image/svg+xml;base64,{b64}" '
                f'alt="{sym}"></div>'
            )
        st.markdown(html, unsafe_allow_html=True)
    except Exception:  # noqa: BLE001 - hiển thị không quan trọng bằng tính năng chính
        st.caption(sym)
