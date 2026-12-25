"""Bài học 5 bước đọc báo cáo tài chính + chế độ "đọc cùng tôi".

"Đọc cùng tôi" đi từng bước qua chính báo cáo của công ty đang xem:
mỗi bước kèm bài học (giống với mọi công ty) và phần nhận xét viết riêng
từ số liệu thật của công ty đó, giúp người dùng học ngay trên ví dụ sống.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from .analysis import _hp_key, _yoy_items
from .formatting import is_nan, money, pct, times, vn
from .metrics import Dataset


@dataclass
class LessonStep:
    title: str       # tiêu đề bước
    lesson: str      # bài học (cách nhìn số liệu như thế nào) - giống nhau với mọi công ty
    observation: str  # nhận xét dựa trên số liệu thật của công ty đang xem
    terms: list[str] = field(default_factory=list)  # khóa thuật ngữ liên quan trong phụ lục
    level: str = "info"  # good | ok | warn | bad | info | na


# --- Bài học tĩnh 5 bước (cho doanh nghiệp thông thường) --------------------- #
LESSON_STEPS: list[tuple[str, str, list[str]]] = [
    ("Bước 1 - Công ty lãi hay lỗ?",
     "Đọc 'Lợi nhuận sau thuế' của quý mới nhất trước tiên: số dương là lãi, số âm là lỗ. "
     "Sau đó nhìn cả 4 quý gần nhất: lãi đều đặn là tốt; lỗ liên tục hoặc lỗ lớn là dấu hiệu nghiêm trọng.",
     ["net_profit", "yoy"]),
    ("Bước 2 - Doanh thu và lợi nhuận đang tăng hay giảm?",
     "So từng quý với cùng kỳ năm trước (YoY) để loại trừ mùa vụ. Doanh thu và lợi nhuận cùng tăng là tín hiệu tốt nhất. "
     "Doanh thu tăng mà lợi nhuận giảm nghĩa là chi phí đang ăn mòn lãi.",
     ["yoy", "qoq", "revenue"]),
    ("Bước 3 - Biên lợi nhuận có ổn định không?",
     "Biên gộp cho biết còn bao nhiêu đồng sau giá vốn; biên ròng cho biết cuối cùng giữ lại bao nhiêu. "
     "Biên thu hẹp liên tục cho thấy cạnh tranh gay gắt hoặc chi phí đầu vào đang tăng.",
     ["gross_margin", "net_margin"]),
    ("Bước 4 - Công ty nợ nhiều và có trả nổi không?",
     "Nợ / Vốn chủ sở hữu nói về tổng gánh nợ; Khả năng trả lãi vay nói về lợi nhuận có gánh nổi tiền lãi không; "
     "Hệ số thanh toán hiện hành nói về nợ ngắn hạn có chỗ trả chưa.",
     ["debt_to_equity", "current_ratio", "interest_coverage"]),
    ("Bước 5 - Lợi nhuận có biến thành tiền thật không?",
     "Dòng tiền từ hoạt động kinh doanh (CFO) so với lợi nhuận: lãi trên giấy mà tiền không về là rủi ro lớn. "
     "Về lâu dài, mỗi đồng lãi nên đi kèm khoảng 0,8 đồng tiền hoặc hơn.",
     ["cfo", "cfo_to_np", "fcf"]),
]

BANK_STEPS: list[tuple[str, str, list[str]]] = [
    ("Bước 4 (ngân hàng) - Nợ xấu và hiệu quả vận hành",
     "Với ngân hàng, thay vì xem nợ doanh nghiệp, hãy xem Nợ xấu (NPL), Chi phí tín dụng "
     "(dự phòng phải rút hằng năm) và CIR - chi phí vận hành trên tổng thu nhập.",
     ["npl", "credit_cost", "cir"]),
    ("Bước 5 (ngân hàng) - Huy động và quy mô",
     "Dư nợ cho vay tăng nhanh hơn tiền gửi có thể khiến chi phí vốn tăng. "
     "Vốn chủ sở hữu / Tổng tài sản cao giúp ngân hàng đỡ được nhiều rủi ro hơn.",
     ["loan_growth", "deposits", "equity_to_assets"]),
]


def lesson_intro(kind: str) -> list[tuple[str, str, list[str]]]:
    """Bài học tĩnh cho loại hình công ty đang xem (bước 4-5 riêng cho ngân hàng)."""
    if kind == "bank":
        return LESSON_STEPS[:3] + BANK_STEPS
    return LESSON_STEPS


# --- Các bước "đọc cùng tôi" ------------------------------------------------ #
def _guided_profit(ds: Dataset) -> LessonStep:
    hp_key = _hp_key(ds)
    L = ds.latest()
    now = ds.vnd(hp_key)
    view = ds.vseries(hp_key)[ds.view_labels].dropna()
    n_loss = int((view <= 0).sum())
    verdict = "LÃI" if now > 0 else ("LỖ" if now < 0 else "hòa vốn")
    text = f"Quý {L}, công ty {verdict} {money(abs(now))} sau thuế."
    if len(view):
        text += f" Trong {len(view)} quý đang xét, có {len(view) - n_loss} quý lãi và {n_loss} quý lỗ."
    if n_loss == 0 and now > 0:
        lvl = "good"
    elif now <= 0:
        lvl = "bad"
    elif n_loss >= max(2, len(view) // 2):
        lvl = "bad"
    else:
        lvl = "warn"
    return LessonStep(lesson_intro(ds.kind)[0][0], lesson_intro(ds.kind)[0][1], text,
                      ["net_profit", "parent_profit"], lvl)


def _guided_growth(ds: Dataset) -> LessonStep:
    rk, ry = ("toi", "toi_yoy") if ds.kind == "bank" else ("revenue", "revenue_yoy")
    ritems = _yoy_items(ds, rk, ry, 4)
    pitems = _yoy_items(ds, _hp_key(ds), "profit_yoy", 4)
    rev_txt = "; ".join(f"{lb}: {txt}" for lb, _, txt in ritems)
    prof_txt = "; ".join(f"{lb}: {txt}" for lb, _, txt in pitems)
    rvals = [v for _, v, _ in ritems if v is not None]
    pvals = [v for _, v, _ in pitems if v is not None]
    avg_r = sum(rvals) / len(rvals) if rvals else float("nan")
    avg_p = sum(pvals) / len(pvals) if pvals else float("nan")
    name = "Tổng thu nhập" if ds.kind == "bank" else "Doanh thu"
    text = f"{name} 4 quý gần nhất (so cùng kỳ) - {rev_txt}."
    if not is_nan(avg_r):
        text += f" Trung bình ≈ {('+' if avg_r >= 0 else '')}{vn(avg_r, 1)}%/năm."
    text += f" Lợi nhuận - {prof_txt}."
    if not is_nan(avg_r) and not is_nan(avg_p):
        if avg_p > avg_r + 5:
            text += " Lợi nhuận tăng nhanh hơn doanh thu: hiệu quả đang cải thiện."
            lvl = "good" if avg_p >= 0 else "ok"
        elif avg_p < avg_r - 5:
            text += " Lợi nhuận tăng chậm hơn doanh thu: chi phí đang đè lên lãi."
            lvl = "warn" if avg_p >= 0 else "bad"
        else:
            lvl = "good" if avg_r >= 5 else ("ok" if avg_r >= 0 else "warn")
    else:
        lvl = "info"
    return LessonStep(lesson_intro(ds.kind)[1][0], lesson_intro(ds.kind)[1][1], text,
                      ["yoy", "revenue_yoy"], lvl)


def _guided_margin(ds: Dataset) -> LessonStep:
    L = ds.latest()
    Y = ds.nth_back(L, 4)
    keys = ["gross_margin", "net_margin"] if ds.kind == "normal" else ["net_margin"]
    parts: list[str] = []
    worst: list[float] = []
    for key in keys:
        m = ds.get(key)
        if is_nan(m):
            continue
        y = ds.get(key, Y) if Y else float("nan")
        text = f"Biên {'gộp' if key == 'gross_margin' else 'ròng'} tham chiếu {pct(m)}"
        if not is_nan(y):
            d = m - y
            text += (f" (cùng kỳ năm trước {pct(y)}, "
                     f"{'cải thiện' if d > 0.5 else ('giảm' if d < -0.5 else 'gần như không đổi')} "
                     f"{vn(abs(d), 1)} điểm phần trăm)")
            if abs(d) > 1:
                worst.append(d)
        parts.append(text)
    title, lesson, terms = lesson_intro(ds.kind)[2]
    if not parts:
        return LessonStep(title, lesson, "Nguồn chưa đủ dữ liệu cho biên lợi nhuận của loại hình này.",
                          terms, "na")
    lvl = "info"
    if worst:
        lvl = "bad" if min(worst) <= -3 else ("warn" if min(worst) < -1 else ("good" if max(worst) > 1 else "ok"))
    return LessonStep(title, lesson, ". ".join(parts).rstrip(".") + ".", terms, lvl)


def _guided_safety(ds: Dataset) -> LessonStep:
    parts: list[str] = []
    lvl = "info"
    if ds.kind == "bank":
        st = ds.ratio_stats
        npl = float("nan")
        if st is not None and not st.empty and "npl" in st.columns and pd.notna(st["npl"].iloc[-1]):
            npl = float(st["npl"].iloc[-1]) * 100
        if not is_nan(npl) and npl > 0:
            parts.append(f"Nợ xấu (NPL) = {pct(npl, 2)}" +
                         (" - VƯỢT ngưỡng an toàn 3%!" if npl >= 3 else " - dưới ngưỡng an toàn" if npl < 2 else " - cần theo dõi (2-3%)"))
            lvl = "good" if npl < 2 else ("warn" if npl < 3 else "bad")
        cir = ds.get("cir")
        if not is_nan(cir):
            parts.append(f"CIR = {pct(cir)} ({'rất hiệu quả' if cir < 35 else 'tốt' if cir < 45 else 'trung bình' if cir < 55 else 'kém hiệu quả'})")
            if lvl not in ("bad",) and cir > 55:
                lvl = "warn"
        ldr = ds.get("ldr")
        if not is_nan(ldr):
            parts.append(f"Cho vay ≈ {pct(ldr, 0)} tổng huy động")
            if ldr > 100 and lvl not in ("bad",):
                lvl = "warn"
        title, lesson, terms = BANK_STEPS[0]
    else:
        de = ds.get("debt_to_equity")
        if not is_nan(de):
            parts.append(f"Nợ / Vốn CSH = {times(de)} (mỗi đồng vốn gánh {vn(de, 2)} đồng nợ)")
            if de >= 3:
                lvl = "warn"
        ic = ds.get("interest_coverage")
        interest = ds.vnd("interest_expense")
        if not is_nan(ic) and not is_nan(interest) and interest > 0:
            parts.append(f"Trả lãi: lợi nhuận gấp {times(ic, 1)} tiền lãi "
                         f"({'an toàn' if ic >= 3 else 'mỏng' if ic >= 1.5 else 'CỰC RỦI RO'})")
            if ic < 1.5:
                lvl = "bad"
            elif ic < 3 and lvl == "info":
                lvl = "warn"
        cr = ds.get("current_ratio")
        if not is_nan(cr):
            parts.append(f"Thanh toán hiện hành = {times(cr)} ({'đủ' if cr >= 1 else 'KHÔNG đủ'} trả nợ ngắn hạn)")
            if cr < 1 and lvl != "bad":
                lvl = "warn"
        title, lesson, terms = LESSON_STEPS[3]
    text = ". ".join(parts).rstrip(".") + "." if parts else "Chưa đủ dữ liệu."
    return LessonStep(title, lesson, text, terms, lvl)


def _guided_cash(ds: Dataset) -> LessonStep:
    parts: list[str] = []
    lvl = "info"
    if ds.kind == "bank":
        lg, dg = ds.get("loans_yoy"), ds.get("deposits_yoy")
        if not is_nan(lg) and not is_nan(dg):
            parts.append(f"Cho vay {('+' if lg >= 0 else '')}{vn(lg, 1)}% so với tiền gửi {('+' if dg >= 0 else '')}{vn(dg, 1)}% so với cùng kỳ")
            if lg - dg > 8:
                parts.append("cho vay tăng nhanh hơn huy động nhiều - chi phí vốn có thể tăng")
                lvl = "warn"
        vcea = ds.get("equity_to_assets")
        if not is_nan(vcea):
            parts.append(f"Vốn CSH / Tổng tài sản = {pct(vcea, 1)}")
        title, lesson, terms = BANK_STEPS[1]
    else:
        cfo4 = ds.vseries("cfo").tail(4)
        if cfo4.notna().all() and cfo4.abs().sum() > 0:
            tot = cfo4.sum()
            parts.append(f"Dòng tiền kinh doanh 4 quý = {money(tot)} "
                         f"({'tiền thật về công ty' if tot > 0 else 'âm - kinh doanh chưa tạo ra tiền'})")
            lvl = "good" if tot > 0 else "bad"
            ratio = ds.get("cfo_to_np_ttm")
            np4 = ds.vseries("net_profit").tail(4).sum()
            if not is_nan(ratio) and not is_nan(np4) and np4 > 0:
                parts.append(f"mỗi đồng lãi đi kèm {vn(ratio, 2)} đồng tiền "
                             f"({'chất lượng tốt' if ratio >= 0.8 else 'lãi trên sổ lớn hơn tiền thật'})")
                if ratio < 0.5:
                    lvl = "bad"
                    parts.append("chú ý: lãi trên sổ vượt xa tiền thật")
            fcf = ds.vseries("fcf").tail(4).sum()
            if not is_nan(fcf):
                parts.append(f"dòng tiền tự do 4 quý = {money(fcf)}")
        else:
            title, lesson, terms = LESSON_STEPS[4]
            return LessonStep(title, lesson,
                              "Nguồn dữ liệu không có báo cáo lưu chuyển tiền tệ nên bước này chưa kiểm tra được với công ty này.",
                              terms, "na")
        title, lesson, terms = LESSON_STEPS[4]
    text = ". ".join(parts).rstrip(".") + "." if parts else "Chưa đủ dữ liệu."
    return LessonStep(title, lesson, text, terms, lvl)


def guided_steps(ds: Dataset) -> list[LessonStep]:
    """5 bước "đọc cùng tôi" áp với chính công ty đang xem."""
    return [_guided_profit(ds), _guided_growth(ds), _guided_margin(ds), _guided_safety(ds), _guided_cash(ds)]
