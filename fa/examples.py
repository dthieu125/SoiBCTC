"""Sinh câu "ví dụ với số liệu thật của công ty đang xem" cho từng thuật ngữ.

Mục đích: khi người dùng mở cửa sổ giải thích một thuật ngữ, ngoài định nghĩa chung
còn thấy ngay ví dụ áp lên chính công ty mình đang phân tích
(ví dụ: "Ví dụ với FPT: ROE 27% nghĩa là cứ 100 đồng vốn cổ đông tạo ra 27 đồng lãi/năm").
"""

from __future__ import annotations

import pandas as pd

from .formatting import change_text, days, money, pct, times, vn
from .metrics import Dataset


def _profit_key(ds: Dataset) -> str:
    return "parent_profit" if ds.vseries("parent_profit").fillna(0).abs().sum() > 0 else "net_profit"


def _rev_key(ds: Dataset) -> str:
    return "toi" if ds.kind == "bank" else "revenue"


def _rev_name(ds: Dataset) -> str:
    return "tổng thu nhập hoạt động" if ds.kind == "bank" else "doanh thu thuần"


def _last_stat(ds: Dataset, col: str) -> float:
    """Giá trị mới nhất của cột `col` trong bảng chỉ số TTM do nguồn tính sẵn."""
    st = ds.ratio_stats
    if st is None or st.empty or col not in st.columns:
        return float("nan")
    row = st.dropna(subset=[col]).tail(1)
    if row.empty:
        return float("nan")
    try:
        return float(row.iloc[0][col])
    except (TypeError, ValueError):
        return float("nan")


def term_example(ds: Dataset, key: str) -> str:
    """Ví dụ về thuật ngữ `key` áp với số liệu thực tế của công ty đang xem. Trả '' nếu không đủ dữ liệu."""
    g = ds.get
    L = ds.latest()
    sym = ds.symbol
    hp, rk = _profit_key(ds), _rev_key(ds)
    Y = ds.nth_back(L, 4)

    if key == "quarter":
        return f"Quý đang xét là {L}: các con số dưới đây là số riêng của {L} (cân đối kế toán là số tại ngày cuối quý)."
    if key == "ttm":
        tot = ds.vseries(hp).tail(4).sum()
        return f"Ví dụ với {sym}: cộng 4 quý gần nhất ({' + '.join(ds.labels[-4:])}), lợi nhuận sau thuế TTM = {money(tot)}."
    if key == "yoy":
        text = f"Ví dụ với {sym}: lợi nhuận quý {L} {change_text(g('profit_yoy'))} so với cùng kỳ năm trước"
        return text + (f" ({Y})." if Y else ".") + " So cùng kỳ công bằng hơn so quý liền trước vì cùng mùa vụ."
    if key == "qoq":
        q = ds.nth_back(L, 1)
        return f"Ví dụ với {sym}: quý {L} nên so quý liền trước ({q}) nhưng đừng quên mùa vụ (nhiều ngành mạnh quý 4, yếu quý 1)."
    if key == "consolidated":
        return f"Số liệu của {sym} trong ứng dụng là báo cáo hợp nhất (công ty mẹ + các công ty con) theo từng quý."
    if key == "minority":
        mp = ds.vnd("minority_profit")
        if pd.isna(mp) or mp <= 0:
            return f"Ví dụ với {sym}: quý {L} gần như không có lợi nhuận thuộc cổ đông thiểu số."
        return f"Ví dụ với {sym}: lãi ròng quý {L} là {money(ds.vnd('net_profit'))}, trong đó {money(mp)} thuộc cổ đông thiểu số ở công ty con."
    if key in ("revenue", "toi"):
        ykey = "toi_yoy" if ds.kind == "bank" else "revenue_yoy"
        prev = ds.vnd(rk, Y) if Y else float("nan")
        text = f"Ví dụ với {sym}: {_rev_name(ds)} quý {L} là {money(ds.vnd(rk))}"
        if not pd.isna(prev):
            text += f", {change_text(g(ykey))} so với cùng kỳ ({money(prev)})."
        return text + "."
    if key == "net_profit":
        p = ds.vnd(hp)
        if pd.isna(p):
            return ""
        verb = "thu về" if p > 0 else "bị lỗ"
        return f"Ví dụ với {sym}: quý {L} công ty {verb} {money(abs(p))} sau thuế - số dương là lãi, số âm là lỗ."
    if key in ("parent_profit", "eps"):
        tmp = ds.vnd(hp)
        if pd.isna(tmp):
            return ""
        return f"Ví dụ với {sym}: phần lãi ròng quý {L} thuộc cổ đông công ty mẹ là {money(tmp)} (đã loại phần của cổ đông thiểu số); đây là số dùng để tính EPS và ROE."
    if key == "gross_profit":
        gp = ds.vnd("gross_profit")
        return f"Ví dụ với {sym}: lợi nhuận gộp quý {L} là {money(gp)} - 'lãi thô' sau khi trừ giá vốn hàng bán." if not pd.isna(gp) else ""
    if key == "sga_ratio":
        s = g("sga_ratio")
        if pd.isna(s):
            return ""
        rev = ds.vnd(rk, L)
        val = s / 100 * rev if not pd.isna(rev) else float("nan")
        return f"Ví dụ với {sym}: tiền bán hàng + quản lý quý {L} ≈ {money(val)}, tương đương {pct(s)} {_rev_name(ds)}." if not pd.isna(val) else ""
    if key == "gross_margin":
        gm = g("gross_margin")
        if pd.isna(gm):
            return ""
        rev = ds.vnd(rk, L)
        val = gm / 100 * rev if not pd.isna(rev) else float("nan")
        return f"Ví dụ với {sym}, quý {L}: biên gộp {pct(gm)} nghĩa là bán {money(rev)} hàng thì sau giá vốn còn lại ≈ {money(val)}."
    if key == "op_margin":
        om = g("op_margin")
        return f"Ví dụ với {sym}: cứ 100 đồng doanh thu quý {L}, còn {vn(om, 1)} đồng sau khi trừ mọi chi phí kinh doanh chính." if not pd.isna(om) else ""
    if key == "net_margin":
        m = g("net_margin")
        if pd.isna(m):
            return ""
        denom = "tổng thu nhập" if ds.kind == "bank" else "doanh thu"
        return f"Ví dụ với {sym}: cứ 100 đồng {denom} quý {L}, công ty giữ lại {vn(m, 1)} đồng lãi ròng sau thuế."
    if key == "roe":
        roe = g("roe_ttm")
        if pd.isna(roe):
            return ""
        return f"Ví dụ với {sym}: ROE 4 quý gần nhất là {pct(roe)} - cứ 100 đồng vốn cổ đông tạo ra {vn(roe, 1)} đồng lãi/năm."
    if key == "roa":
        roa = g("roa_ttm")
        if pd.isna(roa):
            return ""
        return f"Ví dụ với {sym}: ROA 4 quý gần nhất là {pct(roa)} - mỗi 100 đồng tài sản tạo ra {vn(roa, 1)} đồng lãi/năm."
    if key == "current_ratio":
        cr = g("current_ratio")
        if pd.isna(cr):
            return ""
        ca, cl = ds.vnd("current_assets"), ds.vnd("current_liabilities")
        return f"Ví dụ với {sym}: tài sản ngắn hạn {money(ca)} / nợ ngắn hạn {money(cl)} = {times(cr)} - tức {'đủ' if cr >= 1 else 'KHÔNG đủ'} trả nợ ngắn hạn trên sổ sách."
    if key == "quick_ratio":
        qr = g("quick_ratio")
        return f"Ví dụ với {sym}: nếu không bán được hàng tồn kho, tài sản có ngay (tiền + phải thu) trả được khoảng {vn(qr * 100, 0)}% nợ ngắn hạn." if not pd.isna(qr) else ""
    if key == "cash_ratio":
        v = g("cash_ratio")
        return f"Ví dụ với {sym}: tiền mặt hiện {money(ds.vnd('cash'))}, tương đương {times(v)} nợ ngắn hạn." if not pd.isna(v) else ""
    if key == "debt_to_equity":
        de = g("debt_to_equity")
        if pd.isna(de):
            return ""
        return f"Ví dụ với {sym}: mỗi 1 đồng vốn cổ đông đang gánh {vn(de, 2)} đồng nợ phải trả (vốn CSH {money(ds.vnd('equity'))})."
    if key == "borrow_to_equity":
        be = g("borrow_to_equity")
        debt = None
        for k in ("st_debt", "lt_debt"):
            vk = ds.vnd(k)
            if not pd.isna(vk):
                debt = (debt or 0) + vk
        if pd.isna(be) or debt is None:
            return ""
        return f"Ví dụ với {sym}: nợ vay có lãi ≈ {money(debt)} = {times(be)} vốn CSH."
    if key == "debt_to_assets":
        da = g("debt_to_assets")
        return f"Ví dụ với {sym}: {pct(da, 1)} tổng tài sản {money(ds.vnd('total_assets'))} được tài trợ bằng nợ." if not pd.isna(da) else ""
    if key == "interest_coverage":
        ic, ie = g("interest_coverage"), ds.vnd("interest_expense")
        if pd.isna(ic) or pd.isna(ie) or ie <= 0:
            return ""
        return f"Ví dụ với {sym}: lãi vay quý {L} là {money(ie)} trong khi lợi nhuận trước lãi và thuế ≈ {money(ds.vnd('pbt'))} = gấp {times(ic, 1)} lần."
    if key == "net_debt":
        nd = g("net_debt")
        if pd.isna(nd):
            return ""
        cash_tot = ds.vnd("cash_total")
        debt = None
        for k in ("st_debt", "lt_debt"):
            vk = ds.vnd(k)
            if not pd.isna(vk):
                debt = (debt or 0) + vk
        if debt is None or pd.isna(cash_tot):
            return ""
        return (f"Ví dụ với {sym}: nợ vay ≈ {money(debt)} - (tiền + đầu tư ngắn hạn) {money(cash_tot)} "
                f"= {'ròng CÓ TIỀN' if nd < 0 else 'ròng NỢ VAY'} {money(abs(nd) * 1e9)}.")
    if key == "net_debt_to_equity":
        v = g("net_debt_to_equity")
        if pd.isna(v):
            return ""
        return f"Ví dụ với {sym}: nợ vay ròng bằng {times(v)} vốn CSH ({'công ty ròng có tiền' if v < 0 else 'công ty ròng nợ vay'})."
    if key == "dso":
        d, ar = g("dso"), ds.vnd("trade_receivables")
        if pd.isna(d):
            return ""
        return f"Ví dụ với {sym}: khách hàng đang nợ {money(ar)}, mất trung bình {days(d)} ngày để thu tiền bán chịu về."
    if key == "dio":
        d, inv = g("dio"), ds.vnd("inventory")
        if pd.isna(d) or pd.isna(inv):
            return ""
        return f"Ví dụ với {sym}: hàng tồn kho {money(inv)}, mất khoảng {days(d)} ngày để bán hết một lô hàng (theo giá vốn)."
    if key == "dpo":
        d = g("dpo")
        return f"Ví dụ với {sym}: công ty được nhà cung cấp chờ {days(d)} ngày trước khi phải trả tiền." if not pd.isna(d) else ""
    if key == "ccc":
        ccc, dso, dio, dpo = g("ccc"), g("dso"), g("dio"), g("dpo")
        if pd.isna(ccc):
            return ""
        return (f"Ví dụ với {sym}: {vn(dso, 0)} ngày thu tiền + {vn(dio, 0)} ngày bán hàng - {vn(dpo, 0)} ngày trả NCC "
                f"= chu kỳ tiền mặt {days(ccc)}.")
    if key == "asset_turnover":
        v = g("asset_turnover")
        if pd.isna(v):
            return ""
        return f"Ví dụ với {sym}: tổng tài sản {money(ds.vnd('total_assets'))}, doanh thu 4 quý gần nhất ≈ {times(v, 2)} vòng/năm trên tài sản."
    if key == "cfo":
        cfo, p = ds.vnd("cfo"), ds.vnd(hp)
        if pd.isna(cfo):
            return ""
        text = f"Ví dụ với {sym}: quý {L} kinh doanh {'thu về' if cfo > 0 else 'tiêu hết'} {money(abs(cfo))}"
        if not pd.isna(p):
            text += f" (quý này {'lãi' if p > 0 else 'lỗ'} {money(abs(p))} trên sổ)."
        return text
    if key in ("cfi", "cff"):
        v = ds.vnd(key)
        if pd.isna(v):
            return ""
        label = "đầu tư (mua máy, xây dựng, mua chứng khoán...)" if key == "cfi" else "tài chính (trả nợ / vay mới / trả cổ tức...)"
        return f"Ví dụ với {sym}: dòng tiền {label} quý {L} là {money(v)} (âm = ra, dương = về)."
    if key == "fcf":
        fcf = ds.vseries("fcf").tail(4).sum()
        return f"Ví dụ với {sym}: sau khi trừ chi đầu tư tài sản cố định, dòng tiền tự do 4 quý gần nhất = {money(fcf)}." if not pd.isna(fcf) else ""
    if key == "cfo_to_np":
        v = g("cfo_to_np_ttm")
        cfo4 = ds.vseries("cfo").tail(4).sum()
        np4 = ds.vseries(hp).tail(4).sum()
        if pd.isna(v) or pd.isna(np4) or np4 <= 0:
            return ""
        return f"Ví dụ với {sym}: lãi trên sổ 4 quý {money(np4)}, tiền kinh doanh thật thu về {money(cfo4)} → {times(v, 2)} đồng tiền cho mỗi đồng lãi."
    if key == "equity":
        eq = ds.vnd("equity")
        if pd.isna(eq):
            return ""
        return f"Ví dụ với {sym}: vốn CSH hiện {money(eq)} = tổng tài sản {money(ds.vnd('total_assets'))} - nợ phải trả {money(ds.vnd('total_liabilities'))}."
    if key == "total_assets":
        a = ds.vnd("total_assets")
        return f"Ví dụ với {sym}: công ty đang điều hành {money(a)} tổng tài sản ở cuối quý {L}." if not pd.isna(a) else ""
    if key == "total_liabilities":
        t = ds.vnd("total_liabilities")
        da = g("debt_to_assets")
        text = f"Ví dụ với {sym}: nợ phải trả {money(t)}"
        return text + (f" = {pct(da, 1)} tổng tài sản." if not pd.isna(da) else ".")
    if key == "cash_total":
        c = ds.vnd("cash_total")
        return f"Ví dụ với {sym}: có {money(c)} tiền + đầu tư tài chính ngắn hạn sẵn trong tay ở cuối quý {L}." if not pd.isna(c) else ""
    if key == "pe":
        pe = _last_stat(ds, "pe")
        return f"Ví dụ với {sym}: P/E ≈ {times(pe, 1)} - tức trả {times(pe, 1)} đồng để mua 1 đồng lãi/năm của công ty (nếu lãi giữ nguyên)." if not pd.isna(pe) and pe > 0 else ""
    if key == "pb":
        pb = _last_stat(ds, "pb")
        return f"Ví dụ với {sym}: P/B ≈ {times(pb, 2)} - giá cổ phiếu hiện ≈ {times(pb, 2)} lần giá trị sổ sách mỗi cổ phiếu." if not pd.isna(pb) and pb > 0 else ""
    if key == "market_cap":
        mc = ds.info.market_cap
        return f"Ví dụ với {sym}: thị trường định giá toàn bộ công ty ≈ {money(mc)}." if mc else ""
    if key == "dividend_yield":
        dy = _last_stat(ds, "dividendYield")
        if pd.isna(dy) or dy <= 0:
            return ""
        price = ds.info.price
        tail = f" giá hiện {vn(price, 0)} đồng" if price else ""
        return f"Ví dụ với {sym}: mức cổ tức ≈ {pct(dy * 100, 2)} giá cổ phiếu{tail} (nguồn tính sẵn)."
    # ---- ngân hàng ----
    if key == "nii":
        n = ds.vnd("nii")
        return f"Ví dụ với {sym}: quý {L}, chênh lệch tiền lãi cho vay và lãi huy động mang về {money(n)} thu nhập lãi thuần." if not pd.isna(n) else ""
    if key in ("nii_yoy", "toi_yoy"):
        gy = g(key)
        name = "thu nhập lãi thuần" if key == "nii_yoy" else "tổng thu nhập hoạt động"
        return f"Ví dụ với {sym}: {name} quý {L} {change_text(gy)} so với cùng kỳ." if not pd.isna(gy) else ""
    if key == "nonint_share":
        v = g("nonint_share")
        if pd.isna(v):
            return ""
        toi, nii = ds.vnd("toi"), ds.vnd("nii")
        extra = "n/a" if (pd.isna(toi) or pd.isna(nii)) else money(toi - nii)
        return f"Ví dụ với {sym}: ngoài tiền lãi, dịch vụ/ngoại hối/khác mang về {extra}, chiếm {pct(v, 0)} tổng thu nhập."
    if key == "cir":
        c = g("cir")
        if pd.isna(c):
            return ""
        toi = ds.vnd("toi")
        opex = c / 100 * toi if not pd.isna(toi) else ds.vnd("opex")
        return f"Ví dụ với {sym}: tổng thu nhập {money(toi)} nhưng chi phí vận hành ≈ {money(opex)}, tức {pct(c, 1)}."
    if key == "ppop":
        ppop, prov = ds.vnd("ppop"), ds.vnd("provision")
        if pd.isna(ppop) or pd.isna(prov):
            return ""
        return f"Ví dụ với {sym}: lãi trước dự phòng {money(ppop)}, trừ dự phòng {money(prov)} còn {money(ppop - prov)}."
    if key == "provision":
        v = ds.vnd("provision")
        return f"Ví dụ với {sym}: quý {L} trích {money(v)} dự phòng rủi ro tín dụng." if not pd.isna(v) else ""
    if key == "npl":
        v = _last_stat(ds, "npl")
        return f"Ví dụ với {sym}: NPL (nguồn tính sẵn) = {pct(v * 100, 2)} dư nợ." if not pd.isna(v) and v > 0 else ""
    if key == "casa":
        v = _last_stat(ds, "casaRatio")
        return f"Ví dụ với {sym}: CASA = {pct(v * 100, 1)} tiền gửi khách hàng là tiền gửi không kỳ hạn (chi phí vốn rẻ)." if not pd.isna(v) and v > 0 else ""
    if key == "nim":
        v = _last_stat(ds, "netInterestMargin")
        return f"Ví dụ với {sym}: NIM (nguồn tính sẵn) = {pct(v * 100, 2)}." if not pd.isna(v) and v > 0 else ""
    if key == "loan_growth":
        lg = g("loans_yoy")
        return f"Ví dụ với {sym}: dư nợ cho vay quý {L} là {money(ds.vnd('loans'))}, {change_text(lg)} so với cùng kỳ." if not pd.isna(lg) else ""
    if key == "deposits":
        d = ds.vnd("deposits")
        return f"Ví dụ với {sym}: ở cuối quý {L}, ngân hàng đang nắm {money(d)} tiền gửi khách hàng." if not pd.isna(d) else ""
    if key == "ldr":
        v = g("ldr")
        return f"Ví dụ với {sym}: cho vay ≈ {pct(v, 0)} tổng nguồn (tiền gửi KH + giấy tờ có giá)." if not pd.isna(v) else ""
    if key == "equity_to_assets":
        v = g("equity_to_assets")
        if pd.isna(v) or v <= 0:
            return ""
        return (f"Ví dụ với {sym}: vốn CSH {money(ds.vnd('equity'))} / tổng tài sản {money(ds.vnd('total_assets'))} = {pct(v, 1)} "
                f"- mỗi đồng vốn cổ đông đỡ rủi ro cho {vn(100 / v, 1)} đồng tài sản.")
    if key == "car":
        return f"Ví dụ với {sym}: CAR không có trong dữ liệu tự động - tra trong báo cáo thường niên hoặc cổng thông tin của ngân hàng."
    # ---- chứng khoán / bảo hiểm ----
    if key == "margin_loans":
        m, eq = ds.vnd("margin_loans"), ds.vnd("equity")
        me = g("margin_to_equity")
        if pd.isna(m) or pd.isna(eq) or eq <= 0:
            return ""
        return f"Ví dụ với {sym}: dư nợ margin {money(m)} ≈ {pct(me, 0)} vốn CSH {money(eq)}."
    if key == "opex":
        v = ds.vnd("opex")
        return f"Ví dụ với {sym}: chi phí vận hành quý {L} = {money(v)}." if not pd.isna(v) else ""
    return ""
