"""Câu hỏi trắc nghiệm nhanh tạo từ số liệu của chính công ty đang xem, để người dùng tự kiểm tra kiến thức."""

from __future__ import annotations

import random
from dataclasses import dataclass

from .formatting import is_nan, money, pct, times, vn
from .metrics import Dataset


@dataclass
class Question:
    text: str
    options: list[str]
    answer: int  # chỉ số đáp án đúng trong `options`
    explain: str
    term: str  # khóa trong phụ lục giải thích


def _make(ds: Dataset, idx: int, text: str, correct: str, wrong: list[str], explain: str, term: str) -> Question:
    options = [correct] + wrong
    random.Random(f"{ds.symbol}-{ds.latest()}-{idx}").shuffle(options)
    return Question(text, options, options.index(correct), explain, term)


def _direction(diff: float, tol: float) -> str:
    return "Tăng" if diff > tol else ("Giảm" if diff < -tol else "Gần như không đổi")


def build_quiz(ds: Dataset) -> list[Question]:
    L, Y = ds.latest(), ds.nth_back(ds.latest(), 4)
    g = ds.get
    qs: list[Question] = []
    hp_key = "parent_profit" if ds.vseries("parent_profit").fillna(0).abs().sum() > 0 else "net_profit"
    profit = ds.vnd(hp_key)

    if not is_nan(profit):
        qs.append(_make(ds, 0, f"Quý {L}, {ds.symbol} lãi hay lỗ (lợi nhuận sau thuế)?",
                        "Lãi" if profit > 0 else "Lỗ", ["Lỗ" if profit > 0 else "Lãi"],
                        f"Lợi nhuận sau thuế quý {L} là {money(profit)}: số dương là lãi, số âm là lỗ.", "net_profit"))

    prev = ds.vnd(hp_key, Y) if Y else float("nan")
    if not is_nan(profit) and not is_nan(prev) and profit > 0 and prev > 0:
        diff = (profit / prev - 1) * 100
        qs.append(_make(ds, 1, f"Lợi nhuận quý {L} so với cùng kỳ năm trước ({Y}) thay đổi thế nào?",
                        _direction(diff, 2), [o for o in ("Tăng", "Giảm", "Gần như không đổi") if o != _direction(diff, 2)],
                        f"{money(profit)} so với {money(prev)} của {Y}, tức thay đổi {vn(diff, 1)}%. So cùng kỳ (YoY) loại bỏ ảnh hưởng mùa vụ.", "yoy"))

    gm, gm_y = g("gross_margin"), (g("gross_margin", Y) if Y else float("nan"))
    if not is_nan(gm) and not is_nan(gm_y):
        d = gm - gm_y
        right = _direction(d, 1)
        qs.append(_make(ds, 2, f"Biên lợi nhuận gộp quý {L} so với cùng kỳ năm trước ({Y})?", right,
                        [o for o in ("Tăng", "Giảm", "Gần như không đổi") if o != right],
                        f"Biên lợi nhuận gộp là {pct(gm)} so với {pct(gm_y)} của {Y} (chênh {vn(d, 1)} điểm phần trăm; lệch trong 1 điểm xem là gần như không đổi).", "gross_margin"))

    cr = g("current_ratio")
    if not is_nan(cr):
        enough = cr >= 1
        qs.append(_make(ds, 3, f"Hệ số thanh toán hiện hành của {ds.symbol} là {times(cr)}. Điều này nghĩa là?",
                        "Tài sản ngắn hạn đủ để trả nợ ngắn hạn" if enough else "Tài sản ngắn hạn không đủ để trả nợ ngắn hạn",
                        ["Tài sản ngắn hạn không đủ để trả nợ ngắn hạn" if enough else "Tài sản ngắn hạn đủ để trả nợ ngắn hạn",
                         "Công ty có lãi gấp nhiều lần chi phí"],
                        "Hệ số hiện hành = Tài sản ngắn hạn / Nợ ngắn hạn. Từ 1 trở lên là đủ trả nợ ngắn hạn (về mặt sổ sách).", "current_ratio"))

    cfo4 = ds.vseries("cfo").tail(4)
    if ds.kind == "normal" and cfo4.notna().all() and cfo4.abs().sum() > 0:
        pos = cfo4.sum() > 0
        qs.append(_make(ds, 4, "Tổng dòng tiền từ hoạt động kinh doanh của 4 quý gần nhất là dương hay âm?",
                        "Dương" if pos else "Âm", ["Âm" if pos else "Dương"],
                        f"Tổng 4 quý là {money(cfo4.sum())}. Dòng tiền kinh doanh dương nghĩa là hoạt động chính tạo ra tiền thật.", "cfo"))

    nd = g("net_debt")
    if ds.kind == "normal" and not is_nan(nd):
        net_cash = nd < 0
        qs.append(_make(ds, 5, f"{ds.symbol} đang ở trạng thái 'ròng có tiền' hay 'ròng nợ vay'?",
                        "Ròng có tiền (tiền nhiều hơn nợ vay)" if net_cash else "Ròng nợ vay (nợ vay nhiều hơn tiền)",
                        ["Ròng nợ vay (nợ vay nhiều hơn tiền)" if net_cash else "Ròng có tiền (tiền nhiều hơn nợ vay)"],
                        f"Nợ vay ròng = Nợ vay - (Tiền + đầu tư ngắn hạn) = {money(nd * 1e9)}. Số âm nghĩa là ròng có tiền.", "net_debt"))

    if ds.kind == "bank":
        cir = g("cir")
        if not is_nan(cir):
            qs.append(_make(ds, 6, f"CIR của {ds.symbol} là {pct(cir)}. Điều này nghĩa là?",
                            f"Cứ 100 đồng thu nhập, ngân hàng tốn khoảng {vn(cir, 0)} đồng chi phí vận hành",
                            [f"Ngân hàng cho vay {vn(cir, 0)}% tiền gửi", f"Nợ xấu chiếm {vn(cir, 0)}% dư nợ"],
                            "CIR = Chi phí hoạt động / Tổng thu nhập hoạt động. CIR càng thấp, ngân hàng càng hiệu quả.", "cir"))
        lg, dg = g("loans_yoy"), g("deposits_yoy")
        if not is_nan(lg) and not is_nan(dg):
            faster = lg > dg
            qs.append(_make(ds, 7, f"Tín dụng của {ds.symbol} tăng nhanh hơn hay chậm hơn tiền gửi khách hàng (so cùng kỳ)?",
                            "Nhanh hơn" if faster else "Chậm hơn hoặc bằng", ["Chậm hơn hoặc bằng" if faster else "Nhanh hơn"],
                            f"Dư nợ cho vay tăng {vn(lg, 1)}%, tiền gửi tăng {vn(dg, 1)}%. Cho vay tăng nhanh hơn huy động có thể làm tăng chi phí vốn.", "loan_growth"))

    roe = g("roe_ttm")
    if not is_nan(roe):
        qs.append(_make(ds, 8, f"ROE của {ds.symbol} (4 quý gần nhất) là {pct(roe)}. Điều này nghĩa là?",
                        f"Mỗi 100 đồng vốn của cổ đông tạo ra khoảng {vn(roe, 1)} đồng lợi nhuận trong một năm",
                        [f"Cổ phiếu tăng giá {vn(roe, 1)}% mỗi năm", f"Công ty nợ {vn(roe, 1)}% tổng tài sản",
                         f"Doanh thu tăng {vn(roe, 1)}% mỗi năm"],
                        "ROE = Lợi nhuận sau thuế (4 quý) / Vốn chủ sở hữu bình quân. Đây là thước đo mức sinh lời trên vốn của cổ đông, không phải mức tăng giá cổ phiếu.", "roe"))
    return qs
