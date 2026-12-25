"""Diễn giải số liệu thành nhận định bằng tiếng Việt dễ hiểu (dựa trên quy tắc, không dùng AI)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional

import numpy as np
import pandas as pd

from .formatting import change_text, days, is_nan, money, pct, times, vn
from .metrics import KIND_NAMES, Dataset

LEVELS = ("good", "ok", "warn", "bad", "info", "na")
REV_G = (-15.0, 15.0)  # tăng trưởng doanh thu: mức yếu / mức tốt (%)
PROF_G = (-40.0, 25.0)  # tăng trưởng lợi nhuận


@dataclass
class Finding:
    level: str
    title: str
    text: str
    terms: list[str] = field(default_factory=list)
    short: str = ""  # bản rút gọn dùng trong phần tóm tắt


@dataclass
class Card:
    key: str  # khóa trong phụ lục giải thích
    name: str
    value: str
    status: str
    note: str


@dataclass
class Analysis:
    symbol: str
    company_name: str
    kind: str
    sector: str
    latest_label: str
    window_labels: list[str]
    headline: str = ""
    headline_level: str = "info"
    score: Optional[int] = None
    score_label: str = ""
    pillars: dict[str, Optional[int]] = field(default_factory=dict)
    outlook_label: str = ""
    outlook_level: str = "info"
    outlook_text: str = ""
    outlook_reasons: list[str] = field(default_factory=list)
    summary: list[str] = field(default_factory=list)
    sections: list[tuple[str, list[Finding]]] = field(default_factory=list)
    strengths: list[str] = field(default_factory=list)
    risks: list[str] = field(default_factory=list)
    watch: list[str] = field(default_factory=list)
    cards: list[Card] = field(default_factory=list)
    valuation: list[Card] = field(default_factory=list)
    pillar_detail: dict[str, list] = field(default_factory=dict)  # nhóm điểm -> list[Comp]
    score_notes: list[str] = field(default_factory=list)  # các trần điểm đã áp dụng
    caveats: list[str] = field(default_factory=list)


# --------------------------------------------------------------------------- #
# Tiện ích chấm điểm
# --------------------------------------------------------------------------- #
def lin(v: float, bad: float, good: float) -> Optional[float]:
    """Điểm 0-100: `bad` -> 0, `good` -> 100 (nội suy tuyến tính, dùng được cả chiều ngược)."""
    if is_nan(v):
        return None
    t = (v - bad) / (good - bad)
    return 100.0 * min(max(t, 0.0), 1.0)


def status_of(score: Optional[float]) -> str:
    if score is None:
        return "na"
    if score >= 70:
        return "good"
    if score >= 45:
        return "ok"
    if score >= 25:
        return "warn"
    return "bad"


def _mean(values) -> Optional[float]:
    vals = [v for v in values if v is not None and not is_nan(v)]
    return float(np.mean(vals)) if vals else None


def _last_valid(series: pd.Series, n: int) -> list[float]:
    return [float(x) for x in series.dropna().tail(n).tolist()]


# --------------------------------------------------------------------------- #
# Khối nhận định dùng chung
# --------------------------------------------------------------------------- #
def _compare(now: float, ref: float, ref_name: str) -> str:
    if is_nan(now) or is_nan(ref):
        return ""
    if now > 0 and ref > 0:
        return f"{change_text((now / ref - 1) * 100)} so với {ref_name}"
    if now > 0 >= ref:
        return f"chuyển từ lỗ sang lãi so với {ref_name}"
    if ref > 0 >= now:
        return f"chuyển từ lãi sang lỗ so với {ref_name}"
    return f"lỗ {'thu hẹp' if now > ref else 'mở rộng'} so với {ref_name}"


def _trend_phrase(vals: list[float]) -> tuple[str, str]:
    """Từ các mức tăng trưởng so cùng kỳ gần nhất -> (mô tả, mức đánh giá)."""
    if not vals:
        return "", "na"
    recent = float(np.mean(vals[-2:]))
    early = float(np.mean(vals[:-2])) if len(vals) > 2 else None
    pos = sum(1 for v in vals if v > 0)
    flips = sum(1 for a, b in zip(vals, vals[1:]) if (a > 0) != (b > 0))
    if len(vals) >= 4 and flips >= 2 and float(np.std(vals)) >= 8:
        return "biến động thất thường (lúc tăng lúc giảm), chưa có xu hướng rõ ràng", "ok"
    if recent >= 15 and pos == len(vals):
        label, lvl = "tăng trưởng mạnh và đều", "good"
    elif recent >= 15:
        label, lvl = "tăng trưởng mạnh", "good"
    elif recent >= 5:
        label, lvl = "tăng trưởng ổn định", "good"
    elif recent >= 0:
        label, lvl = "đi ngang hoặc tăng nhẹ", "ok"
    elif recent > -10:
        label, lvl = "giảm nhẹ", "warn"
    else:
        label, lvl = "suy giảm rõ rệt", "bad"
    if early is not None:
        if early >= 5 and recent < -5:
            label += " (đảo chiều: những quý trước còn tăng)"
        elif early <= -5 and recent >= 5:
            label += " (đã phục hồi sau giai đoạn giảm)"
        elif recent - early >= 8:
            label += " và đang tăng tốc"
        elif early - recent >= 8:
            label += " nhưng đang yếu đi so với các quý trước"
    return label, lvl


def _profit_findings(ds: Dataset, hp_key: str) -> list[Finding]:
    L = ds.latest()
    hp = ds.vseries(hp_key)
    now = hp.get(L, np.nan)
    prev_q = ds.nth_back(L, 1)
    prev_y = ds.nth_back(L, 4)
    out: list[Finding] = []
    if is_nan(now):
        return out

    parts = [p for p in (
        _compare(now, hp.get(prev_q, np.nan), f"quý trước ({prev_q})") if prev_q else "",
        _compare(now, hp.get(prev_y, np.nan), f"cùng kỳ năm trước ({prev_y})") if prev_y else "",
    ) if p]
    verdict = "LÃI" if now > 0 else "LỖ"
    text = f"Quý {L}, công ty {verdict} {money(abs(now))} sau thuế"
    text += (": " + "; ".join(parts) + ".") if parts else "."
    yoy = ds.get("profit_yoy")
    level = "bad" if now <= 0 else ("good" if (not is_nan(yoy) and yoy > 0) or (is_nan(yoy)) else "warn")
    out.append(Finding(level, "Kết quả quý mới nhất: lời hay lỗ?", text, ["net_profit", "parent_profit", "yoy", "qoq"]))

    view = ds.view_labels
    vals = hp[view].dropna()
    n = len(vals)
    n_profit = int((vals > 0).sum())
    n_loss = n - n_profit
    ttm = hp.tail(4).sum() if hp.tail(4).notna().all() else np.nan
    best = vals.idxmax() if n else None
    worst = vals.idxmin() if n else None
    text = f"Trong {n} quý gần nhất có {n_profit} quý có lãi và {n_loss} quý lỗ."
    if not is_nan(ttm):
        text += f" Tổng lợi nhuận sau thuế 4 quý gần nhất là {money(ttm)}."
    if n >= 3 and best != worst:
        text += f" Quý tốt nhất là {best} ({money(vals[best])}), quý yếu nhất là {worst} ({money(vals[worst])})."
    lvl = "good" if n_loss == 0 else ("warn" if n_loss <= max(1, n // 4) else "bad")
    out.append(Finding(lvl, f"Bức tranh {n} quý gần nhất", text, ["net_profit", "ttm"]))
    return out


def _hp_key(ds: Dataset) -> str:
    """Chỉ tiêu lợi nhuận chính: phần của cổ đông công ty mẹ nếu có, nếu không thì lợi nhuận sau thuế."""
    return "parent_profit" if ds.vseries("parent_profit").fillna(0).abs().sum() > 0 else "net_profit"


def _yoy_items(ds: Dataset, vkey: str, ykey: str, n: int = 4) -> list[tuple[str, Optional[float], str]]:
    """Tăng trưởng so cùng kỳ của n quý gần nhất: (nhãn kỳ, giá trị số để so sánh, chữ hiển thị).

    Chuyển lỗ -> lãi được quy ước +300 và lãi -> lỗ là -100 để vẫn đánh giá được xu hướng.
    """
    s, y = ds.vseries(vkey), ds.series(ykey)
    items = []
    for lb in ds.labels[-n:]:
        now = s.get(lb, np.nan)
        prev_lb = ds.nth_back(lb, 4)
        prev = s.get(prev_lb, np.nan) if prev_lb else np.nan
        g = y.get(lb, np.nan)
        if not is_nan(g) and g >= -100:
            val = min(float(g), 300.0)
            items.append((lb, val, (">+300%" if g > 300 else f"{'+' if g > 0 else ''}{vn(g, 1)}%")))
        elif not is_nan(now) and not is_nan(prev):
            if now > 0 >= prev:
                items.append((lb, 300.0, "từ lỗ sang lãi"))
            elif prev > 0 >= now:
                items.append((lb, -100.0, "từ lãi sang lỗ"))
            else:
                items.append((lb, None, "vẫn lỗ"))
        else:
            items.append((lb, None, "chưa so sánh được"))
    return items


def _recent_yoy(ds: Dataset, vkey: str, ykey: str, n: int = 2) -> float:
    vals = [v for _, v, _ in _yoy_items(ds, vkey, ykey, n) if v is not None]
    return float(np.mean(vals)) if vals else float("nan")


def yoy_summary(ds: Dataset, vkey: str, ykey: str) -> tuple[str, str]:
    """Mức thay đổi so cùng kỳ của quý mới nhất -> (câu ngắn, màu green/red/gray)."""
    _, val, txt = _yoy_items(ds, vkey, ykey, 1)[0]
    if val is None:
        return ("vẫn lỗ như cùng kỳ năm trước", "red") if txt == "vẫn lỗ" else ("", "gray")
    if txt == "từ lỗ sang lãi":
        return "chuyển từ lỗ sang lãi so với cùng kỳ", "green"
    if txt == "từ lãi sang lỗ":
        return "chuyển từ lãi sang lỗ so với cùng kỳ", "red"
    return f"{txt} so với cùng kỳ", ("green" if val > 0 else "red")


def _growth_findings(ds: Dataset, rev_key: str, rev_yoy_key: str, rev_label: str, hp_key: str) -> list[Finding]:
    out: list[Finding] = []
    for name, vkey, ykey in ((rev_label, rev_key, rev_yoy_key), ("Lợi nhuận sau thuế", hp_key, "profit_yoy")):
        items = _yoy_items(ds, vkey, ykey, 4)
        vals = [v for _, v, _ in items if v is not None]
        if not vals:
            if items and items[-1][2] == "vẫn lỗ":
                out.append(Finding("bad", f"{name}: đang đi lên hay đi xuống?", f"{name} vẫn âm (lỗ) cả trong quý gần nhất lẫn cùng kỳ năm trước.", ["yoy"]))
            continue
        label, lvl = _trend_phrase(vals)
        if items[-1][2] == "vẫn lỗ":
            label, lvl = "vẫn đang lỗ", "bad"
        elif items[-1][2] == "từ lỗ sang lãi":
            label, lvl = "vừa chuyển từ lỗ sang lãi so với cùng kỳ năm trước", "good"
        elif items[-1][2] == "từ lãi sang lỗ":
            label, lvl = "vừa chuyển từ lãi sang lỗ so với cùng kỳ năm trước", "bad"
        seq = "; ".join(f"{lb}: {txt}" for lb, _, txt in items)
        text = f"{name} so với cùng kỳ năm trước ở {len(items)} quý gần nhất - {seq}. Xu hướng: {label}."
        out.append(Finding(lvl, f"{name}: đang đi lên hay đi xuống?", text, ["yoy"], short=f"{name} {label}."))

    # TTM so với 4 quý trước đó
    rev, hp = ds.vseries(rev_key), ds.vseries(hp_key)
    if len(rev.dropna()) >= 8:
        r_now, r_prev = rev.tail(4).sum(), rev.iloc[-8:-4].sum()
        h_now, h_prev = hp.tail(4).sum(), hp.iloc[-8:-4].sum()
        if r_prev > 0:
            text = f"Cộng 4 quý gần nhất, {rev_label.lower()} đạt {money(r_now)} ({change_text((r_now / r_prev - 1) * 100)} so với 4 quý liền trước)."
            if not is_nan(h_now) and not is_nan(h_prev):
                text += f" Lợi nhuận sau thuế đạt {money(h_now)} ({_compare(h_now, h_prev, '4 quý liền trước')})."
            out.append(Finding("info", "Tính theo cả năm (4 quý gần nhất)", text, ["ttm"]))

    ry, py = _recent_yoy(ds, rev_key, rev_yoy_key, 1), _recent_yoy(ds, hp_key, "profit_yoy", 1)
    if not is_nan(ry) and not is_nan(py):
        ptxt = "chuyển từ lỗ sang lãi" if py >= 300 else ("chuyển từ lãi sang lỗ" if py <= -100 else change_text(py))
        if py > ry + 5:
            out.append(Finding("good", "Lợi nhuận tốt hơn doanh thu",
                               f"Quý gần nhất, {rev_label.lower()} {change_text(ry)} trong khi lợi nhuận {ptxt}: lợi nhuận tốt hơn doanh thu, dấu hiệu công ty vận hành hiệu quả hơn hoặc kiểm soát chi phí tốt.", ["yoy"]))
        elif py < ry - 5:
            out.append(Finding("warn", "Lợi nhuận kém hơn doanh thu",
                               f"Quý gần nhất, {rev_label.lower()} {change_text(ry)} trong khi lợi nhuận {ptxt}: lợi nhuận kém hơn doanh thu, nghĩa là chi phí (hoặc chi phí dự phòng) đang tăng nhanh hơn hoặc giảm chậm hơn thu nhập.", ["yoy"]))
    return out


# --------------------------------------------------------------------------- #
# Doanh nghiệp thông thường
# --------------------------------------------------------------------------- #
def _core_share(ds: Dataset) -> float:
    """Tỷ trọng lợi nhuận trước thuế (4 quý) đến từ ngoài hoạt động kinh doanh chính."""
    g = ds.vseries("gross_profit").tail(4)
    sell, adm = ds.vseries("selling").tail(4), ds.vseries("admin").tail(4)
    pbt = ds.vseries("pbt").tail(4)
    if g.isna().any() or pbt.isna().any() or pbt.sum() <= 0:
        return float("nan")
    core = g.sum() - sell.fillna(0).sum() - adm.fillna(0).sum()
    return float((pbt.sum() - core) / pbt.sum())


def _margin_findings(ds: Dataset) -> list[Finding]:
    L, Y = ds.latest(), ds.nth_back(ds.latest(), 4)
    out = []
    for key, name, term in (("gross_margin", "Biên lợi nhuận gộp", "gross_margin"), ("net_margin", "Biên lợi nhuận ròng", "net_margin")):
        now = ds.get(key)
        if is_nan(now):
            continue
        ref = ds.get(key, Y) if Y else np.nan
        view = ds.series(key)[ds.view_labels].dropna()
        text = f"{name} quý {L} là {pct(now)}"
        if len(view) >= 3:
            text += f" (trung bình {len(view)} quý: {pct(view.mean())})"
        if not is_nan(ref):
            diff = now - ref
            text += f"; cùng kỳ năm trước là {pct(ref)}, tức {'cải thiện' if diff > 0 else 'giảm'} {vn(abs(diff), 1)} điểm phần trăm."
            lvl = "good" if diff >= 1 else ("warn" if diff <= -2 else "ok")
            if key == "gross_margin" and diff <= -5:
                lvl = "bad"
        else:
            text += "."
            lvl = "ok"
        if key == "net_margin" and now < 0:
            lvl = "bad"
        out.append(Finding(lvl, name, text, [term]))
    sga_now, sga_ref = ds.get("sga_ratio"), (ds.get("sga_ratio", Y) if Y else np.nan)
    if not is_nan(sga_now) and not is_nan(sga_ref):
        diff = sga_now - sga_ref
        out.append(Finding("good" if diff <= -1 else ("warn" if diff >= 2 else "ok"), "Chi phí bán hàng và quản lý",
                           f"Chi phí bán hàng + quản lý chiếm {pct(sga_now)} doanh thu (cùng kỳ năm trước {pct(sga_ref)}): "
                           f"{'công ty đang tiết kiệm chi phí hơn' if diff <= -1 else ('chi phí đang phình ra so với doanh thu' if diff >= 2 else 'gần như không đổi')}.", ["sga_ratio"]))
    return out


def _safety_findings(ds: Dataset) -> list[Finding]:
    L, Y = ds.latest(), ds.nth_back(ds.latest(), 4)
    out = []
    cr, qr, cash_r = ds.get("current_ratio"), ds.get("quick_ratio"), ds.get("cash_ratio")
    if not is_nan(cr):
        lvl = status_of(lin(cr, 0.8, 1.5))
        verdict = ("không đủ tài sản ngắn hạn để trả nợ ngắn hạn - rủi ro thanh khoản" if cr < 1
                   else ("vừa đủ" if cr < 1.2 else "đủ khả năng trả nợ ngắn hạn"))
        if cr >= 1 and not is_nan(qr) and qr < 0.7:
            verdict = ("tài sản ngắn hạn trên giấy đủ trả nợ, nhưng phần lớn là hàng tồn kho (khó bán nhanh) nên thực tế khả năng trả nợ ngay lập tức yếu hơn; "
                       "thường gặp ở ngành bất động sản, xây dựng")
            lvl = "warn" if lvl in ("good", "ok") else lvl
        text = f"Hệ số thanh toán hiện hành là {times(cr)}, thanh toán nhanh {times(qr)}, tiền mặt {times(cash_r)}: {verdict}."
        out.append(Finding(lvl, "Khả năng trả nợ ngắn hạn", text, ["current_ratio", "quick_ratio", "cash_ratio"]))
    de, be = ds.get("debt_to_equity"), ds.get("borrow_to_equity")
    nd, nde = ds.get("net_debt"), ds.get("net_debt_to_equity")
    if not is_nan(de):
        lvl = status_of(lin(de, 3.0, 1.0))
        text = f"Công ty nợ {vn(de, 2)} đồng cho mỗi đồng vốn chủ sở hữu (nợ phải trả/vốn chủ sở hữu); trong đó nợ vay có lãi bằng {vn(be, 2)} lần vốn chủ sở hữu."
        if not is_nan(nd):
            if nd < 0:
                text += f" Lượng tiền và đầu tư ngắn hạn ({money(ds.vnd('cash_total'))}) lớn hơn nợ vay {money(-nd * 1e9)}, tức công ty thuộc diện 'ròng có tiền'."
            else:
                text += f" Sau khi trừ tiền, nợ vay ròng còn {money(nd * 1e9)} ({vn(nde, 2)} lần vốn chủ sở hữu)."
        Yde = ds.get("debt_to_equity", Y) if Y else np.nan
        if not is_nan(Yde):
            text += f" Cùng kỳ năm trước tỷ lệ nợ/vốn là {vn(Yde, 2)} lần."
        out.append(Finding(lvl, "Mức độ nợ", text, ["debt_to_equity", "borrow_to_equity", "net_debt"]))
    ic = ds.get("interest_coverage")
    interest = ds.vnd("interest_expense")
    if not is_nan(ic) and not is_nan(interest) and interest > 0:
        lvl = status_of(lin(ic, 1.5, 5.0))
        verdict = ("lợi nhuận gần như bị tiền lãi vay nuốt hết - rất rủi ro" if ic < 1.5
                   else ("lợi nhuận đủ trả lãi nhưng khá mỏng" if ic < 3 else "lợi nhuận gấp nhiều lần tiền lãi - an toàn"))
        out.append(Finding(lvl, "Khả năng trả lãi vay", f"Lợi nhuận trước lãi vay và thuế gấp {times(ic, 1)} tiền lãi phải trả: {verdict}.", ["interest_coverage"]))
    elif not is_nan(interest) and interest <= 0:
        out.append(Finding("good", "Khả năng trả lãi vay", "Công ty gần như không phát sinh chi phí lãi vay trong quý.", ["interest_coverage"]))
    eq = ds.vnd("equity")
    if not is_nan(eq) and eq <= 0:
        out.append(Finding("bad", "Vốn chủ sở hữu âm", "Vốn chủ sở hữu bằng hoặc nhỏ hơn 0: công ty đã lỗ vượt quá vốn - tình trạng rất nguy hiểm.", ["equity"]))
    return out


def _cash_findings(ds: Dataset) -> list[Finding]:
    out = []
    cfo, cfi, cff = ds.vseries("cfo"), ds.vseries("cfi"), ds.vseries("cff")
    if cfo.tail(4).isna().any() or cfo.fillna(0).abs().sum() == 0:
        return out
    c_o, c_i, c_f = cfo.tail(4).sum(), cfi.tail(4).sum(), cff.tail(4).sum()
    np_ttm = ds.vseries("net_profit").tail(4).sum()
    fcf = ds.vseries("fcf").tail(4).sum()
    ratio = ds.get("cfo_to_np_ttm")

    text = f"Trong 4 quý gần nhất: dòng tiền kinh doanh {money(c_o)}, dòng tiền đầu tư {money(c_i)}, dòng tiền tài chính {money(c_f)}."
    if c_o > 0 and c_i <= 0 and c_f <= 0:
        pattern, lvl = "Mô hình lành mạnh: hoạt động kinh doanh tạo ra tiền, công ty dùng để đầu tư và trả nợ / cổ tức.", "good"
    elif c_o > 0 and c_i <= 0 and c_f > 0:
        pattern, lvl = "Công ty đang mở rộng mạnh: vừa dùng tiền kinh doanh vừa vay / huy động thêm để đầu tư.", "ok"
    elif c_o > 0 and c_i > 0:
        pattern, lvl = "Kinh doanh tạo tiền và công ty đang thu hồi / bán bớt các khoản đầu tư để trả nợ hoặc chia cổ tức.", "ok"
    elif c_o <= 0 and c_f > 0:
        pattern, lvl = "Hoạt động kinh doanh chưa tạo ra tiền mà công ty phải vay / huy động thêm để duy trì - cần cảnh giác.", "bad"
    elif c_o <= 0 and c_i > 0:
        pattern, lvl = "Kinh doanh không tạo ra tiền, công ty đang bán tài sản / thu hồi đầu tư để bù - cần cảnh giác.", "bad"
    else:
        pattern, lvl = "Kinh doanh âm tiền và tiền mặt đang bị rút dần - cần theo dõi sát.", "bad"
    out.append(Finding(lvl, "Tiền vào - tiền ra của công ty", f"{text} {pattern}", ["cfo", "cfi", "cff"]))

    if not is_nan(ratio) and np_ttm > 0:
        lvl = status_of(lin(ratio, 0.0, 1.0))
        verdict = ("lợi nhuận được chuyển thành tiền thật rất tốt" if ratio >= 0.9
                   else ("lợi nhuận chuyển thành tiền ở mức chấp nhận được" if ratio >= 0.6
                         else "lợi nhuận phần lớn đang nằm trên sổ sách (khoản phải thu, hàng tồn kho) chứ chưa về tới két"))
        out.append(Finding(lvl, "Chất lượng lợi nhuận", f"Mỗi 1 đồng lợi nhuận sau thuế (4 quý) tương ứng {vn(ratio, 2)} đồng tiền thu về từ kinh doanh: {verdict}.", ["cfo_to_np"]))
    if not is_nan(fcf):
        out.append(Finding("good" if fcf > 0 else "warn", "Dòng tiền tự do",
                           f"Sau khi trừ chi đầu tư tài sản cố định, dòng tiền tự do 4 quý gần nhất là {money(fcf)}. "
                           f"{'Đây là khoản tiền công ty có thể dùng trả nợ, chia cổ tức hoặc tích lũy.' if fcf > 0 else 'Công ty đang chi nhiều hơn số tiền kinh doanh tạo ra, nên cần nguồn vốn bên ngoài.'}", ["fcf"]))
    return out


def _quality_findings(ds: Dataset) -> list[Finding]:
    L, Y = ds.latest(), ds.nth_back(ds.latest(), 4)
    out = []
    rev = ds.vseries("revenue")
    rev_g = ds.get("revenue_yoy")
    dso, dso_y = ds.get("dso"), (ds.get("dso", Y) if Y else np.nan)
    if not is_nan(dso) and not is_nan(dso_y) and dso_y > 0:
        change = (dso / dso_y - 1) * 100
        if change >= 25 and dso - dso_y >= 10:
            out.append(Finding("warn", "Thu tiền khách hàng chậm lại",
                               f"Số ngày thu tiền khách hàng tăng từ {days(dso_y)} lên {days(dso)}: khách hàng trả tiền chậm hơn, cần theo dõi nguy cơ nợ khó đòi hoặc bán chịu để đẩy doanh thu.", ["dso"]))
        elif change <= -15 and dso_y - dso >= 5:
            out.append(Finding("good", "Thu tiền khách hàng nhanh hơn",
                               f"Số ngày thu tiền khách hàng giảm từ {days(dso_y)} xuống {days(dso)}: công ty thu tiền hiệu quả hơn.", ["dso"]))
    inv, inv_y = ds.vnd("inventory"), (ds.vnd("inventory", Y) if Y else np.nan)
    if not is_nan(inv) and not is_nan(inv_y) and inv_y > 0 and not is_nan(rev_g):
        inv_g = (inv / inv_y - 1) * 100
        if inv_g > rev_g + 25 and inv_g > 20:
            out.append(Finding("warn", "Hàng tồn kho tăng nhanh hơn doanh thu",
                               f"Hàng tồn kho {change_text(inv_g)} so với cùng kỳ trong khi doanh thu {change_text(rev_g)}: có thể hàng bán chậm hoặc công ty đang tích trữ.", ["dio"]))
    share = _core_share(ds)
    if not is_nan(share) and share >= 0.3:
        out.append(Finding("warn", "Lợi nhuận phụ thuộc vào hoạt động ngoài kinh doanh chính",
                           f"Khoảng {vn(share * 100, 0)}% lợi nhuận trước thuế 4 quý gần nhất đến từ hoạt động tài chính, đầu tư hoặc thu nhập khác (không phải bán hàng / dịch vụ chính). Những khoản này thường kém bền vững.", ["pbt"]))
    ccc, ccc_y = ds.get("ccc"), (ds.get("ccc", Y) if Y else np.nan)
    if not is_nan(ccc) and not is_nan(ccc_y) and abs(ccc - ccc_y) >= 10:
        out.append(Finding("good" if ccc < ccc_y else "warn", "Vòng quay vốn lưu động",
                           f"Chu kỳ chuyển đổi tiền mặt {'rút ngắn' if ccc < ccc_y else 'kéo dài'} từ {days(ccc_y)} lên {days(ccc)}: "
                           f"{'vốn quay vòng nhanh hơn, ít bị kẹt trong hàng và công nợ' if ccc < ccc_y else 'nhiều vốn hơn bị kẹt trong hàng tồn kho và công nợ'}.", ["ccc"]))
    return out


# --------------------------------------------------------------------------- #
# Thẻ chỉ số
# --------------------------------------------------------------------------- #
def _card(ds: Dataset, key: str, term: str, name: str, fmt: Callable[[float], str], thresh: Optional[tuple[float, float]],
          note: Callable[[float], str], label: Optional[str] = None) -> Optional[Card]:
    v = ds.get(key, label)
    if is_nan(v):
        return None
    score = lin(v, *thresh) if thresh else None
    return Card(term, name, fmt(v), status_of(score) if thresh else "info", note(v))


def _normal_cards(ds: Dataset) -> list[Card]:
    L = ds.latest()
    cards: list[Optional[Card]] = []
    rev_yoy = ds.get("revenue_yoy")
    cards.append(Card("revenue", f"Doanh thu thuần quý {L}", money(ds.vnd("revenue")),
                      status_of(lin(rev_yoy, *REV_G)) if not is_nan(rev_yoy) else "info",
                      f"{change_text(rev_yoy)} so với cùng kỳ năm trước." if not is_nan(rev_yoy) else "Chưa đủ dữ liệu để so với cùng kỳ."))
    hp_key = _hp_key(ds)
    np_now, p_yoy = ds.vnd(hp_key), ds.get("profit_yoy")
    prev_y = ds.nth_back(L, 4)
    prev_np = ds.vnd(hp_key, prev_y) if prev_y else np.nan
    if not is_nan(np_now) and np_now > 0 and not is_nan(prev_np) and prev_np <= 0:
        p_status, p_note = "good", "Chuyển từ lỗ sang lãi so với cùng kỳ năm trước."
    elif not is_nan(np_now) and np_now <= 0:
        p_status, p_note = "bad", "Công ty đang lỗ."
    elif not is_nan(p_yoy):
        p_status, p_note = status_of(lin(p_yoy, *PROF_G)), f"{change_text(p_yoy)} so với cùng kỳ năm trước."
    else:
        p_status, p_note = "info", "Chưa so sánh được với cùng kỳ."
    cards.append(Card("net_profit", f"Lợi nhuận sau thuế quý {L}", money(np_now), p_status, p_note))
    cards.append(_card(ds, "gross_margin", "gross_margin", "Biên lợi nhuận gộp", pct, None,
                       lambda v: f"Cứ bán 100 đồng hàng, còn {vn(v, 1)} đồng sau khi trừ giá vốn."))
    cards.append(_card(ds, "net_margin", "net_margin", "Biên lợi nhuận ròng", pct, (0, 10),
                       lambda v: f"Cứ 100 đồng doanh thu, công ty giữ lại {vn(v, 1)} đồng lãi ròng." if v > 0 else "Công ty đang lỗ trên mỗi đồng doanh thu."))
    cards.append(_card(ds, "roe_ttm", "roe", "ROE (4 quý gần nhất)", pct, (0, 15),
                       lambda v: f"Mỗi 100 đồng vốn cổ đông tạo ra {vn(v, 1)} đồng lợi nhuận trong một năm."))
    cards.append(_card(ds, "roa_ttm", "roa", "ROA (4 quý gần nhất)", pct, (0, 7),
                       lambda v: f"Mỗi 100 đồng tài sản tạo ra {vn(v, 1)} đồng lợi nhuận trong một năm."))
    cards.append(_card(ds, "current_ratio", "current_ratio", "Thanh toán hiện hành", times, (0.8, 1.5),
                       lambda v: "Tài sản ngắn hạn đủ trả nợ ngắn hạn." if v >= 1 else "Tài sản ngắn hạn KHÔNG đủ trả nợ ngắn hạn."))
    cards.append(_card(ds, "debt_to_equity", "debt_to_equity", "Nợ phải trả / Vốn chủ sở hữu", times, (3.0, 1.0),
                       lambda v: f"Nợ {vn(v, 2)} đồng trên mỗi đồng vốn của cổ đông."))
    interest = ds.vnd("interest_expense")
    if not is_nan(interest) and interest > 0:
        cards.append(_card(ds, "interest_coverage", "interest_coverage", "Khả năng trả lãi vay", times, (1.5, 5.0),
                           lambda v: f"Lợi nhuận gấp {vn(v, 1)} lần tiền lãi vay phải trả."))
    cards.append(_card(ds, "net_debt", "net_debt", "Nợ vay ròng", lambda v: money(v * 1e9), None,
                       lambda v: "Công ty có tiền nhiều hơn nợ vay." if v < 0 else "Nợ vay nhiều hơn tiền đang có."))
    cfo_ratio = ds.get("cfo_to_np_ttm")
    if not is_nan(cfo_ratio):
        cards.append(_card(ds, "cfo_to_np_ttm", "cfo_to_np", "Tiền thu về / Lợi nhuận (4 quý)", times, (0.0, 1.0),
                           lambda v: f"Mỗi đồng lợi nhuận kèm {vn(v, 2)} đồng tiền thật từ kinh doanh."))
        cards.append(_card(ds, "fcf_margin_ttm", "fcf", "Dòng tiền tự do / Doanh thu (4 quý)", pct, (-5, 5),
                           lambda v: "Công ty tạo ra tiền tự do dương." if v > 0 else "Công ty đang tiêu nhiều tiền hơn mức kinh doanh tạo ra."))
    cards.append(_card(ds, "ccc", "ccc", "Chu kỳ chuyển đổi tiền mặt", days, None,
                       lambda v: "Số ngày từ lúc bỏ tiền mua hàng tới khi thu tiền bán hàng; càng ngắn càng tốt."))
    return [c for c in cards if c]


def _valuation_cards(ds: Dataset) -> list[Card]:
    out: list[Card] = []
    stats = ds.ratio_stats
    if stats is None or stats.empty:
        return out
    last = stats.dropna(how="all").tail(1)
    if last.empty:
        return out
    row = last.iloc[0]
    info = ds.info

    def val(k):
        v = row.get(k)
        return float(v) if v is not None and pd.notna(v) else float("nan")

    pe, pb, dy = val("pe"), val("pb"), val("dividendYield")
    if info.market_cap:
        out.append(Card("market_cap", "Vốn hóa thị trường", money(info.market_cap), "info",
                        f"Giá cổ phiếu hiện tại khoảng {vn(info.price, 0)} đồng." if info.price else ""))
    if not is_nan(pe):
        out.append(Card("pe", "P/E", times(pe, 1) if pe > 0 else "Âm (đang lỗ)", "info",
                        (f"Nhà đầu tư đang trả {vn(pe, 1)} đồng cho mỗi đồng lợi nhuận hàng năm; nếu lợi nhuận không đổi, cần khoảng {vn(pe, 0)} năm để hoàn vốn."
                         if pe > 0 else "Công ty đang lỗ nên P/E không có ý nghĩa.")))
    if not is_nan(pb):
        out.append(Card("pb", "P/B", times(pb, 2), "info", f"Giá thị trường bằng {vn(pb, 2)} lần giá trị sổ sách (vốn chủ sở hữu) của cổ phiếu."))
    if not is_nan(dy) and dy > 0:
        out.append(Card("dividend_yield", "Tỷ suất cổ tức", pct(dy * 100, 2), "info", "Tiền cổ tức nhận hằng năm so với giá cổ phiếu."))
    return out


# --------------------------------------------------------------------------- #
# Ngân hàng
# --------------------------------------------------------------------------- #
def _bank_findings(ds: Dataset) -> list[tuple[str, list[Finding]]]:
    L, Y = ds.latest(), ds.nth_back(ds.latest(), 4)
    inc: list[Finding] = []
    toi, nii = ds.vnd("toi"), ds.vnd("nii")
    nis = ds.get("nonint_share")
    cir = ds.get("cir")
    inc.append(Finding("info", "Nguồn thu của ngân hàng",
                       f"Quý {L}, tổng thu nhập hoạt động đạt {money(toi)}, trong đó thu nhập lãi thuần (chênh lệch lãi cho vay và lãi huy động) là {money(nii)}; "
                       f"thu từ dịch vụ, ngoại hối, chứng khoán và khác chiếm {pct(nis, 0)}.", ["toi", "nii", "nonint_share"]))
    if not is_nan(cir):
        ref = ds.get("cir", Y) if Y else np.nan
        text = f"Chi phí vận hành chiếm {pct(cir)} tổng thu nhập"
        text += f" (cùng kỳ năm trước {pct(ref)})" if not is_nan(ref) else ""
        text += ": " + ("rất hiệu quả." if cir < 35 else ("tốt." if cir < 45 else ("trung bình." if cir < 55 else "kém hiệu quả.")))
        inc.append(Finding(status_of(lin(cir, 60, 35)), "Hiệu quả vận hành (CIR)", text, ["cir"]))
    ppop, prov = ds.vnd("ppop"), ds.vnd("provision")
    if not is_nan(ppop) and not is_nan(prov) and ppop > 0:
        share = prov / ppop * 100
        lvl = "good" if share < 20 else ("ok" if share < 35 else ("warn" if share < 50 else "bad"))
        inc.append(Finding(lvl, "Chi phí dự phòng nợ xấu ăn vào lợi nhuận",
                           f"Ngân hàng phải trích {money(prov)} dự phòng rủi ro tín dụng, tương đương {vn(share, 0)}% lợi nhuận trước dự phòng ({money(ppop)}). Tỷ lệ này càng cao thì lợi nhuận bị bào mòn càng nhiều bởi nợ xấu.", ["provision", "ppop"]))

    qual: list[Finding] = []
    st = ds.ratio_stats
    npl = float("nan")
    if st is not None and not st.empty and "npl" in st.columns and pd.notna(st["npl"].iloc[-1]):
        npl = float(st["npl"].iloc[-1]) * 100
    if not is_nan(npl) and npl > 0:
        prev = float(st["npl"].iloc[-5]) * 100 if len(st) >= 5 and pd.notna(st["npl"].iloc[-5]) else np.nan
        text = f"Tỷ lệ nợ xấu (NPL) là {pct(npl, 2)}"
        text += f" (cùng kỳ năm trước {pct(prev, 2)})" if not is_nan(prev) else ""
        text += ": " + ("an toàn." if npl < 2 else ("cần theo dõi." if npl < 3 else "vượt ngưỡng an toàn 3%."))
        qual.append(Finding(status_of(lin(npl, 4, 1)), "Nợ xấu", text, ["npl"]))
    cc = ds.get("credit_cost")
    if not is_nan(cc):
        qual.append(Finding(status_of(lin(cc, 2.5, 0.5)), "Chi phí tín dụng",
                            f"Chi phí dự phòng (quy ra năm) bằng {pct(cc, 2)} dư nợ cho vay: "
                            f"{'nhẹ nhàng' if cc < 1 else ('ở mức bình thường' if cc < 2 else 'áp lực nợ xấu lớn')}.", ["credit_cost"]))
    lg, dg = ds.get("loans_yoy"), ds.get("deposits_yoy")
    ldr = ds.get("ldr")
    scale: list[Finding] = []
    if not is_nan(lg):
        text = f"Dư nợ cho vay đạt {money(ds.vnd('loans'))}, {change_text(lg)} so với cùng kỳ."
        if not is_nan(dg):
            text += f" Tiền gửi khách hàng {change_text(dg)}."
            if lg - dg > 8:
                text += " Cho vay tăng nhanh hơn huy động nhiều: ngân hàng phải tìm thêm nguồn vốn (phát hành giấy tờ có giá, vay liên ngân hàng), có thể làm tăng chi phí vốn."
        lvl = "good" if 8 <= lg <= 25 and (is_nan(dg) or lg - dg <= 8) else ("warn" if lg < 0 or lg > 30 or (not is_nan(dg) and lg - dg > 8) else "ok")
        scale.append(Finding(lvl, "Tăng trưởng cho vay và huy động", text, ["loan_growth", "deposits"]))
    if not is_nan(ldr):
        scale.append(Finding(status_of(lin(ldr, 105, 85)), "Tỷ lệ cho vay / huy động (ước tính)",
                             f"Cho vay bằng khoảng {pct(ldr, 0)} tổng nguồn huy động (tiền gửi khách hàng và giấy tờ có giá phát hành). Đây là số ước tính từ báo cáo tài chính.", ["ldr"]))
    eq_a = ds.get("equity_to_assets")
    if not is_nan(eq_a):
        scale.append(Finding(status_of(lin(eq_a, 6, 10)), "Đệm vốn",
                             f"Vốn chủ sở hữu bằng {pct(eq_a)} tổng tài sản (tức mỗi đồng vốn của cổ đông 'gánh' {vn(100 / eq_a, 1)} đồng tài sản). Tỷ lệ càng cao, ngân hàng càng có đệm đỡ rủi ro. Tỷ lệ an toàn vốn (CAR) không có trong dữ liệu tự động, hãy tra trong báo cáo thường niên.", ["equity_to_assets", "car"]))
    return [("Thu nhập và chi phí", inc), ("Chất lượng tài sản (nợ xấu)", qual), ("Quy mô, huy động và an toàn vốn", scale)]


def _bank_cards(ds: Dataset) -> list[Card]:
    L = ds.latest()
    cards: list[Optional[Card]] = []
    cards.append(Card("toi", f"Tổng thu nhập hoạt động quý {L}", money(ds.vnd("toi")), status_of(lin(ds.get("toi_yoy"), *REV_G)),
                      f"{change_text(ds.get('toi_yoy'))} so với cùng kỳ năm trước."))
    p_yoy = ds.get("profit_yoy")
    cards.append(Card("net_profit", f"Lợi nhuận sau thuế quý {L}", money(ds.vnd("net_profit")),
                      "bad" if ds.vnd("net_profit") <= 0 else status_of(lin(p_yoy, *PROF_G)),
                      f"{change_text(p_yoy)} so với cùng kỳ năm trước."))
    cards.append(_card(ds, "roe_ttm", "roe", "ROE (4 quý gần nhất)", pct, (5, 18), lambda v: f"Mỗi 100 đồng vốn cổ đông tạo ra {vn(v, 1)} đồng lợi nhuận/năm."))
    cards.append(_card(ds, "roa_ttm", "roa", "ROA (4 quý gần nhất)", lambda v: pct(v, 2), (0.3, 1.6), lambda v: f"Mỗi 100 đồng tài sản tạo ra {vn(v, 2)} đồng lợi nhuận/năm."))
    cards.append(_card(ds, "cir", "cir", "Chi phí / Thu nhập (CIR)", pct, (60, 35), lambda v: f"Cứ 100 đồng thu nhập, tốn {vn(v, 1)} đồng chi phí vận hành."))
    cards.append(_card(ds, "credit_cost", "credit_cost", "Chi phí tín dụng", lambda v: pct(v, 2), (2.5, 0.5), lambda v: "Chi phí dự phòng quy năm trên dư nợ."))
    cards.append(_card(ds, "loans_yoy", "loan_growth", "Tăng trưởng tín dụng", pct, None, lambda v: "Dư nợ cho vay so với cùng kỳ năm trước."))
    cards.append(_card(ds, "ldr", "ldr", "Cho vay / huy động (ước tính)", pct, (105, 85), lambda v: "Mức độ sử dụng nguồn huy động để cho vay."))
    cards.append(_card(ds, "equity_to_assets", "equity_to_assets", "Vốn chủ sở hữu / Tổng tài sản", pct, (6, 10), lambda v: "Đệm vốn của cổ đông trên tổng tài sản."))
    st = ds.ratio_stats
    if st is not None and not st.empty:
        def stat(col):
            return float(st[col].iloc[-1]) if col in st.columns and pd.notna(st[col].iloc[-1]) and st[col].iloc[-1] != 0 else float("nan")
        npl, nim, casa = stat("npl") * 100, stat("netInterestMargin") * 100, stat("casaRatio") * 100
        if not is_nan(npl):
            cards.append(Card("npl", "Nợ xấu (NPL)", pct(npl, 2), status_of(lin(npl, 4, 1)), "Tỷ lệ cho vay quá hạn nghiêm trọng (nhóm 3-5)."))
        if not is_nan(nim):
            cards.append(Card("nim", "Biên lãi ròng (NIM)", pct(nim, 2), status_of(lin(nim, 1.5, 3.5)), "Chênh lệch lãi suất trên tài sản sinh lãi (nguồn tính sẵn)."))
        if not is_nan(casa):
            cards.append(Card("casa", "CASA", pct(casa, 1), status_of(lin(casa, 10, 30)), "Tỷ lệ tiền gửi không kỳ hạn, chi phí vốn rẻ (nguồn tính sẵn)."))
    return [c for c in cards if c]


# --------------------------------------------------------------------------- #
# Chứng khoán / bảo hiểm (nhóm tài chính khác)
# --------------------------------------------------------------------------- #
def _other_findings(ds: Dataset) -> list[tuple[str, list[Finding]]]:
    L, Y = ds.latest(), ds.nth_back(ds.latest(), 4)
    out: list[Finding] = []
    nm = ds.get("net_margin")
    if not is_nan(nm):
        ref = ds.get("net_margin", Y) if Y else np.nan
        text = f"Biên lợi nhuận ròng quý {L} là {pct(nm)}"
        text += f" (cùng kỳ năm trước {pct(ref)})." if not is_nan(ref) else "."
        out.append(Finding(status_of(lin(nm, 0, 25 if ds.kind == "securities" else 8)), "Mức sinh lời trên doanh thu", text, ["net_margin"]))
    de = ds.get("debt_to_equity")
    if not is_nan(de):
        limit = (4, 1.5) if ds.kind == "securities" else (12, 7)
        out.append(Finding(status_of(lin(de, *limit)), "Đòn bẩy tài chính",
                           f"Nợ phải trả bằng {vn(de, 2)} lần vốn chủ sở hữu. Công ty chứng khoán và bảo hiểm vốn dĩ dùng đòn bẩy cao hơn doanh nghiệp thông thường, nên hãy so với chính công ty ở các quý trước và với các công ty cùng ngành.", ["debt_to_equity"]))
    if ds.kind == "securities":
        m = ds.get("margin_to_equity")
        if not is_nan(m):
            out.append(Finding(status_of(lin(m, 200, 80)), "Cho vay margin",
                               f"Dư nợ cho vay ký quỹ (margin) bằng khoảng {pct(m, 0)} vốn chủ sở hữu. Tăng cao giúp thu nhập lãi tốt khi thị trường đi lên nhưng rủi ro khi thị trường giảm mạnh.", ["margin_loans"]))
    return [("Mức sinh lời và an toàn", out)]


def _other_cards(ds: Dataset) -> list[Card]:
    L = ds.latest()
    cards: list[Optional[Card]] = []
    rev_yoy = ds.get("revenue_yoy")
    cards.append(Card("revenue", f"Doanh thu quý {L}", money(ds.vnd("revenue")), status_of(lin(rev_yoy, *REV_G)),
                      f"{change_text(rev_yoy)} so với cùng kỳ năm trước."))
    p_yoy = ds.get("profit_yoy")
    cards.append(Card("net_profit", f"Lợi nhuận sau thuế quý {L}", money(ds.vnd("net_profit")),
                      "bad" if ds.vnd("net_profit") <= 0 else status_of(lin(p_yoy, *PROF_G)), f"{change_text(p_yoy)} so với cùng kỳ năm trước."))
    cards.append(_card(ds, "net_margin", "net_margin", "Biên lợi nhuận ròng", pct, (0, 25 if ds.kind == "securities" else 8), lambda v: f"Giữ lại {vn(v, 1)} đồng lãi ròng trên mỗi 100 đồng doanh thu."))
    cards.append(_card(ds, "roe_ttm", "roe", "ROE (4 quý gần nhất)", pct, (3, 15), lambda v: f"Mỗi 100 đồng vốn cổ đông tạo ra {vn(v, 1)} đồng lợi nhuận/năm."))
    cards.append(_card(ds, "roa_ttm", "roa", "ROA (4 quý gần nhất)", lambda v: pct(v, 2), (0.3, 3 if ds.kind == "securities" else 1.5), lambda v: f"Mỗi 100 đồng tài sản tạo ra {vn(v, 2)} đồng lợi nhuận/năm."))
    cards.append(_card(ds, "debt_to_equity", "debt_to_equity", "Nợ phải trả / Vốn chủ sở hữu", times,
                       (4, 1.5) if ds.kind == "securities" else (12, 7), lambda v: f"Nợ {vn(v, 2)} đồng trên mỗi đồng vốn cổ đông."))
    return [c for c in cards if c]


# --------------------------------------------------------------------------- #
# Điểm số, rủi ro, điểm mạnh, triển vọng
# --------------------------------------------------------------------------- #
@dataclass
class Comp:
    """Một chỉ số thành phần của nhóm điểm: giá trị, mốc 0 điểm, mốc 100 điểm."""

    name: str
    value: str
    bad: str
    good: str
    score: float
    term: str


def _pillars(ds: Dataset) -> dict[str, list[Comp]]:
    g = ds.get
    hp_key = _hp_key(ds)
    yoy_key = {"revenue_yoy": "revenue", "toi_yoy": "toi"}

    def avg_yoy(key: str) -> float:
        return _recent_yoy(ds, yoy_key.get(key, hp_key), key, 2)

    def comp(name: str, value: float, bad: float, good: float, fmt: Callable[[float], str], term: str) -> Optional[Comp]:
        s = lin(value, bad, good)
        return None if s is None else Comp(name, fmt(value), fmt(bad), fmt(good), s, term)

    def pct2(v: float) -> str:
        return pct(v, 2)

    def growth(v: float) -> str:
        return "chuyển từ lỗ sang lãi" if v >= 300 else pct(v)

    def clean(items: list[Optional[Comp]]) -> list[Comp]:
        return [c for c in items if c]

    if ds.kind == "bank":
        npl = float("nan")
        if not ds.ratio_stats.empty and "npl" in ds.ratio_stats.columns and pd.notna(ds.ratio_stats["npl"].iloc[-1]):
            npl = float(ds.ratio_stats["npl"].iloc[-1]) * 100
        return {
            "Khả năng sinh lời": clean([comp("ROE (4 quý)", g("roe_ttm"), 5, 18, pct, "roe"), comp("ROA (4 quý)", g("roa_ttm"), 0.3, 1.6, pct2, "roa")]),
            "Tăng trưởng": clean([comp("Tăng trưởng tổng thu nhập (TB 2 quý gần nhất)", avg_yoy("toi_yoy"), *REV_G, growth, "yoy"),
                                    comp("Tăng trưởng lợi nhuận (TB 2 quý gần nhất)", avg_yoy("profit_yoy"), *PROF_G, growth, "yoy"),
                                    comp("Tăng trưởng tín dụng", g("loans_yoy"), 0, 15, pct, "loan_growth")]),
            "Hiệu quả vận hành": clean([comp("Chi phí / Thu nhập (CIR)", g("cir"), 60, 35, pct, "cir")]),
            "Chất lượng tài sản": clean([comp("Nợ xấu (NPL)", npl, 4, 1, pct2, "npl") if not is_nan(npl) and npl > 0 else None,
                                       comp("Chi phí tín dụng", g("credit_cost"), 2.5, 0.5, pct2, "credit_cost")]),
            "An toàn vốn và thanh khoản": clean([comp("Vốn chủ sở hữu / Tổng tài sản", g("equity_to_assets"), 6, 10, pct, "equity_to_assets"),
                                           comp("Cho vay / huy động (ước tính)", g("ldr"), 105, 85, pct, "ldr")]),
        }
    if ds.kind in ("securities", "insurance"):
        lev = (4, 1.5) if ds.kind == "securities" else (12, 7)
        return {
            "Khả năng sinh lời": clean([comp("ROE (4 quý)", g("roe_ttm"), 3, 15, pct, "roe"),
                                     comp("Biên lợi nhuận ròng", g("net_margin"), 0, 25 if ds.kind == "securities" else 8, pct, "net_margin")]),
            "Tăng trưởng": clean([comp("Tăng trưởng doanh thu (TB 2 quý gần nhất)", avg_yoy("revenue_yoy"), *REV_G, growth, "yoy"),
                                    comp("Tăng trưởng lợi nhuận (TB 2 quý gần nhất)", avg_yoy("profit_yoy"), *PROF_G, growth, "yoy")]),
            "An toàn tài chính": clean([comp("Nợ phải trả / Vốn chủ sở hữu", g("debt_to_equity"), *lev, times, "debt_to_equity")]),
        }
    interest = ds.vnd("interest_expense")
    Y = ds.nth_back(ds.latest(), 4)
    ccc_change = g("ccc") - g("ccc", Y) if Y else float("nan")
    return {
        "Khả năng sinh lời": clean([comp("Biên lợi nhuận ròng", g("net_margin"), 0, 10, pct, "net_margin"),
                                 comp("ROE (4 quý)", g("roe_ttm"), 0, 15, pct, "roe"),
                                 comp("ROA (4 quý)", g("roa_ttm"), 0, 7, pct, "roa")]),
        "Tăng trưởng": clean([comp("Tăng trưởng doanh thu (TB 2 quý gần nhất)", avg_yoy("revenue_yoy"), *REV_G, growth, "yoy"),
                                comp("Tăng trưởng lợi nhuận (TB 2 quý gần nhất)", avg_yoy("profit_yoy"), *PROF_G, growth, "yoy")]),
        "An toàn tài chính": clean([comp("Thanh toán hiện hành", g("current_ratio"), 0.8, 1.5, times, "current_ratio"),
                                    comp("Nợ phải trả / Vốn chủ sở hữu", g("debt_to_equity"), 3, 1, times, "debt_to_equity"),
                                    comp("Khả năng trả lãi vay", g("interest_coverage"), 1.5, 5, times, "interest_coverage") if not is_nan(interest) and interest > 0 else None,
                                    comp("Nợ vay ròng / Vốn chủ sở hữu", g("net_debt_to_equity"), 1.5, 0, times, "net_debt")]),
        "Dòng tiền": clean([comp("Tiền thu về / Lợi nhuận (4 quý)", g("cfo_to_np_ttm"), 0, 1, times, "cfo_to_np"),
                               comp("Dòng tiền tự do / Doanh thu (4 quý)", g("fcf_margin_ttm"), -5, 5, pct, "fcf")]),
        "Hiệu quả hoạt động": clean([comp("Thay đổi chu kỳ tiền mặt so với cùng kỳ (ngày)", ccc_change, 20, -10, days, "ccc")]),
    }


def _pillar_scores(pillars: dict[str, list[Comp]]) -> dict[str, Optional[float]]:
    return {k: _mean([c.score for c in comps]) for k, comps in pillars.items()}


WEIGHTS = {"Khả năng sinh lời": 0.25, "Tăng trưởng": 0.25, "An toàn tài chính": 0.25, "Dòng tiền": 0.15, "Hiệu quả hoạt động": 0.10,
           "Hiệu quả vận hành": 0.15, "Chất lượng tài sản": 0.20, "An toàn vốn và thanh khoản": 0.15}


def _overall(ds: Dataset, pillars: dict[str, Optional[float]]) -> tuple[Optional[int], str, list[str]]:
    valid = {k: v for k, v in pillars.items() if v is not None}
    if not valid:
        return None, "Chưa đủ dữ liệu", []
    total_w = sum(WEIGHTS.get(k, 0.2) for k in valid)
    score = sum(v * WEIGHTS.get(k, 0.2) for k, v in valid.items()) / total_w
    caps: list[tuple[float, str]] = []
    hp = ds.vseries("net_profit")
    if len(hp.dropna()) >= 4 and hp.tail(4).sum() < 0:
        caps.append((40, "Tổng lợi nhuận 4 quý gần nhất bị lỗ: điểm tối đa 40."))
    if int((hp.tail(4).dropna() <= 0).sum()) >= 2:
        caps.append((55, "Có từ 2/4 quý gần nhất bị lỗ: điểm tối đa 55."))
    if ds.kind == "normal":
        cfo4 = ds.vseries("cfo").tail(4)
        if cfo4.notna().all() and cfo4.sum() < 0:
            caps.append((59, "Dòng tiền kinh doanh 4 quý gần nhất âm: điểm tối đa 59."))
    if ds.vnd("equity") <= 0:
        caps.append((20, "Vốn chủ sở hữu âm: điểm tối đa 20."))
    notes = []
    for limit, text in caps:
        if score > limit:
            notes.append(text)
        score = min(score, limit)
    s = int(round(score))
    label = "Rất tốt" if s >= 80 else "Tốt" if s >= 65 else "Trung bình" if s >= 45 else "Yếu" if s >= 30 else "Rất yếu"
    return s, label, notes


def _outlook(ds: Dataset, pillars: dict[str, Optional[float]]) -> tuple[str, str, str, list[str]]:
    g = ds.get
    rev_key = "toi_yoy" if ds.kind == "bank" else "revenue_yoy"
    rev_m = lin(_recent_yoy(ds, "toi" if ds.kind == "bank" else "revenue", rev_key, 2), -10, 15)
    prof_m = lin(_recent_yoy(ds, _hp_key(ds), "profit_yoy", 2), -20, 20)
    Y = ds.nth_back(ds.latest(), 4)
    margin_m = None
    if Y:
        nm, nm_y = g("net_margin"), g("net_margin", Y)
        if not is_nan(nm) and not is_nan(nm_y):
            margin_m = lin(nm - nm_y, -3, 3)
    safety_key = "An toàn tài chính" if "An toàn tài chính" in pillars else "An toàn vốn và thanh khoản"
    comps = {"rev": (rev_m, 0.3), "prof": (prof_m, 0.3), "margin": (margin_m, 0.15), "safe": (pillars.get(safety_key), 0.15), "cash": (pillars.get("Dòng tiền") if ds.kind == "normal" else pillars.get("Chất lượng tài sản"), 0.1)}
    valid = {k: v for k, v in comps.items() if v[0] is not None}
    if not valid:
        return "Chưa đủ dữ liệu", "info", "Chưa đủ dữ liệu để đánh giá xu hướng.", []
    score = sum(v * w for v, w in valid.values()) / sum(w for _, w in valid.values())

    # Xu hướng chỉ được xếp "tích cực" khi kết quả đủ ổn định và có tiền thật về
    caps: list[str] = []
    hp_view = ds.vseries(_hp_key(ds))[ds.view_labels].dropna()
    n_loss = int((hp_view <= 0).sum())
    if ds.vnd(_hp_key(ds)) <= 0:
        caps.append("Quý gần nhất công ty đang lỗ nên chưa thể đánh giá tích cực.")
    elif len(hp_view) >= 4 and n_loss >= max(2, len(hp_view) // 3):
        caps.append(f"Có {n_loss}/{len(hp_view)} quý lỗ trong giai đoạn đang xét nên kết quả kinh doanh chưa ổn định.")
    if ds.kind == "normal":
        cfo4 = ds.vseries("cfo").tail(4)
        if cfo4.notna().all() and cfo4.sum() < 0:
            caps.append("Dòng tiền từ hoạt động kinh doanh 4 quý gần nhất đang âm.")
    if caps:
        score = min(score, 49)

    if score >= 65:
        label, lvl = "Tích cực", "good"
    elif score >= 50:
        label, lvl = "Khá ổn định", "ok"
    elif score >= 35:
        label, lvl = "Cần thận trọng", "warn"
    else:
        label, lvl = "Tiêu cực", "bad"

    names = {"rev": "doanh thu", "prof": "lợi nhuận", "margin": "biên lợi nhuận ròng", "safe": "mức độ an toàn tài chính", "cash": "dòng tiền / chất lượng tài sản"}
    pos = [names[k] for k, (v, _) in valid.items() if v >= 65]
    neg = [names[k] for k, (v, _) in valid.items() if v < 35]
    reasons = []
    if pos:
        reasons.append("Điểm sáng: " + ", ".join(pos) + " đang đi theo hướng tốt.")
    if neg:
        reasons.append("Điểm yếu: " + ", ".join(neg) + " đang đi theo hướng xấu.")
    reasons += caps
    text = {
        "good": "Các xu hướng gần đây trong báo cáo tài chính nghiêng về phía tích cực: nếu các xu hướng này được duy trì, kết quả kinh doanh các quý tới nhiều khả năng tiếp tục tốt.",
        "ok": "Các xu hướng gần đây khá cân bằng, không có tín hiệu xấu rõ rệt nhưng cũng chưa có đà bứt phá mạnh.",
        "warn": "Có một số tín hiệu suy yếu trong xu hướng gần đây. Nên theo dõi sát báo cáo các quý tới trước khi kết luận.",
        "bad": "Xu hướng gần đây của báo cáo tài chính đang xấu đi. Rủi ro kết quả kinh doanh tiếp tục kém ở các quý tới là đáng kể.",
    }[lvl]
    return label, lvl, text, reasons


def _highlights(ds: Dataset, pillars) -> tuple[list[str], list[str], list[str]]:
    g, v = ds.get, ds.vnd
    strengths, risks, watch = [], [], []
    Y = ds.nth_back(ds.latest(), 4)
    hp_key = _hp_key(ds)
    hp = ds.vseries(hp_key)
    L = ds.latest()
    n_loss_recent = int((hp.tail(4).dropna() <= 0).sum())
    py = g("profit_yoy")
    ry = g("toi_yoy") if ds.kind == "bank" else g("revenue_yoy")
    roe = g("roe_ttm")

    if v(hp_key) <= 0:
        risks.append(f"Quý {L} công ty đang lỗ {money(abs(v(hp_key)))}.")
        watch.append("Công ty có quay lại có lãi ở quý tới không, và mức lỗ thu hẹp hay mở rộng.")
    elif n_loss_recent >= 2:
        risks.append(f"Có {n_loss_recent}/4 quý gần nhất bị lỗ - kết quả kinh doanh chưa ổn định.")
    elif len(hp.dropna()) >= 4:
        strengths.append("Lợi nhuận dương ở cả 4 quý gần nhất.")
    prev_hp = v(hp_key, Y) if Y else np.nan
    if v(hp_key) > 0 and not is_nan(prev_hp) and prev_hp <= 0:
        strengths.append(f"Quý {L} công ty đã có lãi trở lại so với cùng kỳ năm trước (khi đó đang lỗ).")
        watch.append("Lợi nhuận có duy trì được hay chỉ là khoản thu nhập bất thường (bán tài sản, hoàn nhập dự phòng...) - hãy đọc thời gian thuyết minh báo cáo.")
    if not is_nan(py):
        if py >= 15:
            strengths.append(f"Lợi nhuận sau thuế quý {L} {change_text(py)} so với cùng kỳ.")
        elif py <= -20:
            risks.append(f"Lợi nhuận sau thuế quý {L} {change_text(py)} so với cùng kỳ.")
            watch.append("Nguyên nhân lợi nhuận giảm (doanh thu giảm hay chi phí tăng) và có phải yếu tố tạm thời không - xem thuyết minh / báo cáo của ban lãnh đạo.")
    if not is_nan(ry):
        if ry >= 15:
            strengths.append(f"{'Tổng thu nhập hoạt động' if ds.kind == 'bank' else 'Doanh thu'} {change_text(ry)} so với cùng kỳ.")
        elif ry <= -10:
            risks.append(f"{'Tổng thu nhập hoạt động' if ds.kind == 'bank' else 'Doanh thu'} {change_text(ry)} so với cùng kỳ.")
    if not is_nan(roe):
        if roe >= 15:
            strengths.append(f"ROE {pct(roe)} - sinh lời trên vốn cổ đông ở mức tốt.")
        elif roe < 5:
            risks.append(f"ROE chỉ {pct(roe)} - hiệu quả sử dụng vốn cổ đông thấp.")
    if v("equity") <= 0:
        risks.append("Vốn chủ sở hữu âm: công ty đã lỗ vượt quá vốn.")

    if ds.kind == "normal":
        cr, de, ic = g("current_ratio"), g("debt_to_equity"), g("interest_coverage")
        interest = v("interest_expense")
        nd = g("net_debt")
        ratio = g("cfo_to_np_ttm")
        gm, gm_y = g("gross_margin"), (g("gross_margin", Y) if Y else np.nan)
        if not is_nan(cr):
            if cr >= 1.5:
                strengths.append(f"Khả năng trả nợ ngắn hạn tốt (hệ số hiện hành {times(cr)}).")
            elif cr < 1:
                risks.append(f"Hệ số thanh toán hiện hành chỉ {times(cr)} (dưới 1): tài sản ngắn hạn không đủ trả nợ ngắn hạn.")
                watch.append("Kế hoạch trả nợ ngắn hạn: công ty có được gia hạn vay hoặc huy động vốn mới không.")
        if not is_nan(nd) and nd < 0:
            strengths.append(f"Công ty 'ròng có tiền': tiền và đầu tư ngắn hạn nhiều hơn nợ vay {money(-nd * 1e9)}.")
        if not is_nan(de) and de > 3:
            risks.append(f"Nợ phải trả gấp {vn(de, 1)} lần vốn chủ sở hữu - đòn bẩy cao (cần so với ngành).")
        if not is_nan(ic) and not is_nan(interest) and interest > 0 and ic < 2:
            risks.append(f"Lợi nhuận chỉ gấp {vn(ic, 1)} lần tiền lãi vay - gánh nặng lãi vay lớn.")
            watch.append("Xu hướng lãi suất và kế hoạch giảm nợ vay của công ty.")
        if not is_nan(ratio):
            np_ttm = ds.vseries("net_profit").tail(4).sum()
            if np_ttm > 0 and ratio < 0.5:
                risks.append(f"Dòng tiền kinh doanh chỉ bằng {vn(ratio, 2)} lần lợi nhuận (4 quý): lãi trên sổ sách chưa thành tiền thật.")
                watch.append("Các khoản phải thu và hàng tồn kho - có được chuyển thành tiền ở các quý tới không.")
            elif ratio >= 0.9 and np_ttm > 0:
                strengths.append("Lợi nhuận được chuyển thành tiền thật tốt (dòng tiền kinh doanh gần bằng hoặc lớn hơn lợi nhuận).")
        if not is_nan(gm) and not is_nan(gm_y):
            if gm - gm_y <= -3:
                risks.append(f"Biên lợi nhuận gộp giảm {vn(gm_y - gm, 1)} điểm phần trăm so với cùng kỳ (từ {pct(gm_y)} xuống {pct(gm)}).")
                watch.append("Biên lợi nhuận gộp: giá vốn đầu vào hoặc cạnh tranh về giá có đang gây sức ép không.")
            elif gm - gm_y >= 2:
                strengths.append(f"Biên lợi nhuận gộp cải thiện từ {pct(gm_y)} lên {pct(gm)}.")
        share = _core_share(ds)
        if not is_nan(share) and share >= 0.3:
            risks.append("Một phần lớn lợi nhuận đến từ hoạt động ngoài kinh doanh chính - kém bền vững.")
        fcf = ds.vseries("fcf").tail(4).sum()
        if ds.vseries("cfo").tail(4).notna().all() and fcf > 0:
            strengths.append("Dòng tiền tự do dương trong 4 quý gần nhất.")
    elif ds.kind == "bank":
        cir, cc, ldr = g("cir"), g("credit_cost"), g("ldr")
        st = ds.ratio_stats
        npl = float(st["npl"].iloc[-1]) * 100 if st is not None and not st.empty and "npl" in st.columns and pd.notna(st["npl"].iloc[-1]) else np.nan
        if not is_nan(cir):
            (strengths if cir < 35 else risks if cir > 55 else []).append(f"Chi phí vận hành/thu nhập (CIR) {pct(cir)}" + (" - bộ máy rất hiệu quả." if cir < 35 else " - bộ máy kém hiệu quả."))
        if not is_nan(npl) and npl > 0:
            if npl < 1.5:
                strengths.append(f"Nợ xấu thấp ({pct(npl, 2)}).")
            elif npl >= 3:
                risks.append(f"Nợ xấu {pct(npl, 2)} - vượt ngưỡng an toàn 3%.")
            watch.append("Tỷ lệ nợ xấu và chi phí dự phòng ở các quý tới.")
        if not is_nan(cc) and cc >= 2:
            risks.append(f"Chi phí tín dụng cao ({pct(cc, 2)}) làm giảm lợi nhuận.")
        if not is_nan(ldr) and ldr > 100:
            risks.append("Dư nợ cho vay lớn hơn nguồn huy động (ước tính) - áp lực thanh khoản.")
        lg, dg = g("loans_yoy"), g("deposits_yoy")
        if not is_nan(lg) and not is_nan(dg) and lg - dg > 10:
            watch.append("Chênh lệch giữa tăng trưởng tín dụng và huy động - ngân hàng có phải trả lãi cao hơn để huy động vốn không.")
    if not watch:
        watch.append("Báo cáo tài chính quý tiếp theo: doanh thu, lợi nhuận và biên lợi nhuận có tiếp tục giữ xu hướng hiện tại không.")
    return strengths, risks, watch


# --------------------------------------------------------------------------- #
# Hàm chính
# --------------------------------------------------------------------------- #
def analyze(ds: Dataset) -> Analysis:
    L = ds.latest()
    a = Analysis(ds.symbol, ds.info.name, ds.kind, ds.info.sector, L, ds.view_labels)
    hp_key = _hp_key(ds)

    # 1. Bức tranh lãi / lỗ + tăng trưởng
    profit = _profit_findings(ds, hp_key)
    if ds.kind == "bank":
        growth = _growth_findings(ds, "toi", "toi_yoy", "Tổng thu nhập hoạt động", hp_key)
        a.sections.append(("Công ty đang lãi hay lỗ?", profit))
        a.sections.append(("Doanh thu và lợi nhuận đang đi về đâu?", growth))
        a.sections.extend(_bank_findings(ds))
        a.cards = _bank_cards(ds)
    elif ds.kind == "normal":
        growth = _growth_findings(ds, "revenue", "revenue_yoy", "Doanh thu thuần", hp_key)
        a.sections.append(("Công ty đang lãi hay lỗ?", profit))
        a.sections.append(("Doanh thu và lợi nhuận đang đi về đâu?", growth))
        a.sections.append(("Biên lợi nhuận và chi phí", _margin_findings(ds)))
        a.sections.append(("Nợ và khả năng thanh toán", _safety_findings(ds)))
        a.sections.append(("Dòng tiền", _cash_findings(ds)))
        a.sections.append(("Chất lượng lợi nhuận và vốn lưu động", _quality_findings(ds)))
        a.cards = _normal_cards(ds)
    else:
        growth = _growth_findings(ds, "revenue", "revenue_yoy", "Doanh thu", hp_key)
        a.sections.append(("Công ty đang lãi hay lỗ?", profit))
        a.sections.append(("Doanh thu và lợi nhuận đang đi về đâu?", growth))
        a.sections.extend(_other_findings(ds))
        a.cards = _other_cards(ds)
        a.caveats.append(f"{KIND_NAMES[ds.kind]} có cấu trúc báo cáo đặc thù nên một số chỉ số phổ biến (hàng tồn kho, thanh toán hiện hành, dòng tiền kinh doanh...) không áp dụng và được bỏ qua.")
    a.sections = [(t, f) for t, f in a.sections if f]
    a.valuation = _valuation_cards(ds)

    # 2. Điểm số, triển vọng
    pillars = _pillars(ds)
    scores = _pillar_scores(pillars)
    a.pillar_detail = pillars
    a.pillars = {k: (None if v is None else int(round(v))) for k, v in scores.items()}
    a.score, a.score_label, a.score_notes = _overall(ds, scores)
    a.outlook_label, a.outlook_level, a.outlook_text, a.outlook_reasons = _outlook(ds, scores)
    a.strengths, a.risks, a.watch = _highlights(ds, scores)

    # 3. Tóm tắt và tiêu đề
    now = ds.vnd(hp_key)
    py = ds.get("profit_yoy")
    verdict = "đang có lãi" if now > 0 else "đang bị lỗ"
    if now > 0 and not is_nan(py):
        verdict += f", lợi nhuận quý {L} {change_text(py)} so với cùng kỳ"
    a.headline = f"{ds.symbol}: công ty {verdict}; sức khỏe tài chính ở mức '{a.score_label.lower()}', xu hướng '{a.outlook_label.lower()}'."
    a.headline_level = status_of(a.score) if a.score is not None else "info"
    if now <= 0:
        a.headline_level = "bad"
    a.summary = [profit[0].text] if profit else []
    order = {"bad": 0, "warn": 1, "ok": 2, "good": 3, "info": 4, "na": 5}
    for sec_title, findings in a.sections[1:]:
        if sec_title.startswith("Doanh thu"):
            trend = " ".join(f.short for f in findings if f.short)
            if trend:
                a.summary.append(trend)
        elif sec_title.startswith(("Nợ", "Dòng tiền", "Thu nhập", "Chất lượng tài sản", "Biên lợi nhuận")):
            worst = sorted(findings, key=lambda f: order.get(f.level, 5))
            if worst and worst[0].level != "info":
                a.summary.append(worst[0].text)

    # 4. Lưu ý chung
    a.caveats += [
        "Nhận định được tạo tự động bằng các quy tắc đơn giản dựa trên số liệu báo cáo tài chính; ngưỡng đánh giá mang tính tham khảo chung và có thể không phù hợp với từng ngành.",
        "'Triển vọng' chỉ phản ánh xu hướng của số liệu trong quá khứ, không phải dự báo giá cổ phiếu hay khuyến nghị mua / bán.",
        "Hãy đối chiếu với báo cáo gốc công bố trên website công ty / sở giao dịch và tìm hiểu thêm về ngành, ban lãnh đạo trước khi ra quyết định đầu tư.",
    ]
    return a
