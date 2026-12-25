"""Ứng dụng web phân tích báo cáo tài chính công ty niêm yết Việt Nam.

Chạy:  streamlit run app.py
"""

from __future__ import annotations

import re
from datetime import date

import pandas as pd
import streamlit as st

from fa.analysis import Analysis, Card, Finding, analyze, yoy_summary
from fa.compare import N_COMPARE_QUARTERS, comparison_table, fetch_for_compare
from fa.data_source import (
    STATEMENT_TITLES,
    Company,
    DataSourceError,
    fetch_company_info,
    fetch_peer_stats,
    fetch_peer_symbols,
    fetch_price_history,
    fetch_ratio_stats,
    fetch_statements,
    load_companies,
    search_companies,
    strip_accents,
)
from fa.examples import term_example
from fa.formatting import money, pct, vn
from fa.glossary import QUICK_GUIDE, TERMS, Term, get_term, related_terms
from fa.lessons import guided_steps, lesson_intro
from fa.metrics import KIND_NAMES, Dataset, build_dataset
from fa.peers import compare_with_peers
from fa.pdf_export import build_pdf
from fa.quiz import build_quiz
from fa.report import build_excel, build_markdown, chart_label, metric_groups, statement_frames, terms_for
from fa.ui import render_logo
from fa.watchlist import add as watch_add
from fa.watchlist import load as watch_load
from fa.watchlist import remove as watch_remove

st.set_page_config(page_title="Phân tích báo cáo tài chính", page_icon=":material/analytics:", layout="wide")

# trạng thái -> (nhãn, màu, biểu tượng)
STATUS_UI = {
    "good": ("Tốt", "green", "check_circle"),
    "ok": ("Ổn", "blue", "info"),
    "warn": ("Cần chú ý", "orange", "warning"),
    "bad": ("Yếu / rủi ro", "red", "error"),
    "info": ("Tham khảo", "gray", "info"),
    "na": ("Chưa đủ dữ liệu", "gray", "help"),
}
EXAMPLES = "FPT, Vinamilk, Hòa Phát, ACB, SSI"
MAX_QUARTERS = 32
EXTRA_QUARTERS = 4  # lấy thêm 4 quý trước để tính tăng trưởng so cùng kỳ cho các quý đầu

# Giao diện điện thoại: Streamlit tự xếp cột dọc dưới 640px nhưng trang sẽ rất dài,
# thanh tab bị cuộn khuất và các nút thuật ngữ chiếm hết chiều ngang. Đoạn CSS dưới
# chỉ tác động trong màn hình <= 640px (giữ nguyên giao diện máy tính), gồm:
# - thu gọn khoảng trắng, cỡ tiêu đề và khoảng cách giữa các phần;
# - cho danh sách tab xuống dòng để thấy đủ 7 tab;
# - đưa logo về cùng hàng tiêu đề, xếp 4 ô số liệu thành lưới 2x2, nút thử nhanh 3 cột;
# - hiện ô tìm kiếm ngay trên đầu trang (thay vì phải mở thanh bên đang thu gọn).
MOBILE_CSS = """
<style>
/* Logo thật: khung bo góc co theo đúng tỷ lệ ảnh, nằm trong khoảng trống cố định */
.logo-slot {
  display: flex;
  align-items: center;
  height: var(--logo-h, 44px);
}
.logo-frame {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  box-sizing: border-box;
  max-height: 100%;
  max-width: var(--logo-w, 80px);
  padding: 4px;
  background: #FFFFFF;
  border: 1px solid #D5E0E8;
  border-radius: 10px;
  box-shadow: 0 1px 2px rgba(22, 48, 58, 0.06);
}
.logo-real {
  display: block;
  width: auto;
  height: auto;
  max-height: calc(var(--logo-h, 44px) - 10px);
  max-width: calc(var(--logo-w, 80px) - 10px);
}
.logo-initials {
  display: block;
  height: var(--logo-h, 44px);
  width: auto;
  aspect-ratio: 1 / 1;
}
@media (min-width: 641px) {
  .st-key-mobile_search { display: none !important; }
}
@media (max-width: 640px) {
  [data-testid="stMainBlockContainer"] {
    padding: 3.25rem 0.7rem 2.5rem !important;
    max-width: 100% !important;
  }
  /* Lưu ý: các đề mục dùng margin âm -15px của Streamlit, nên phải giữ padding đáy 15px
     để chữ không đè lên nội dung phía sau khi thu gọn khoảng cách. */
  h1 { font-size: 1.55rem !important; line-height: 1.25 !important; padding: 0.3rem 0 15px !important; }
  h2 { font-size: 1.28rem !important; line-height: 1.3 !important; padding: 0.35rem 0 15px !important; }
  h3 { font-size: 1.12rem !important; line-height: 1.3 !important; padding: 0.2rem 0 15px !important; }
  h4 { font-size: 1.02rem !important; line-height: 1.3 !important; padding: 0.15rem 0 15px !important; }
  h5 { font-size: 0.95rem !important; line-height: 1.3 !important; padding: 0.1rem 0 15px !important; }
  [data-testid="stVerticalBlock"] { gap: 0.8rem !important; }
  [data-testid="stMarkdownContainer"] p { line-height: 1.5; }
  [data-testid="stCaptionContainer"] { line-height: 1.4; }

  /* Các nút thuật ngữ (popover) xếp sát nhau, tự xuống dòng */
  [data-testid="stHorizontalBlock"]:has(> [data-testid="stLayoutWrapper"] > [data-testid="stPopover"]) {
    gap: 0.4rem !important;
  }
  [data-testid="stHorizontalBlock"] > [data-testid="stLayoutWrapper"] > [data-testid="stPopover"] button {
    padding: 0.25rem 0.5rem !important;
    min-height: 2rem !important;
  }
  [data-testid="stHorizontalBlock"] > [data-testid="stLayoutWrapper"] > [data-testid="stPopover"] button p {
    font-size: 0.8rem !important;
    line-height: 1.3 !important;
  }

  /* Danh sách tab xuống dòng để thấy đủ 7 mục */
  [data-testid="stTabs"] [role="tablist"] {
    flex-wrap: wrap !important;
    overflow: visible !important;
    height: auto !important;
    column-gap: 0.85rem !important;
    row-gap: 0 !important;
  }
  [data-testid="stTabs"] [data-testid="stTab"] {
    padding: 0.32rem 0 !important;
    flex: 0 0 auto !important;
  }
  [data-testid="stTabs"] [data-testid="stTab"] p { font-size: 0.85rem !important; }
  [data-testid="stTabs"] [data-testid^="stTabsScroll"] { display: none !important; }
  [data-testid="stTabPanel"] { padding-top: 0.65rem !important; }

  /* Ô tìm kiếm nhanh trên đầu trang */
  .st-key-mobile_search { margin-bottom: 0.25rem; }
  .st-key-mobile_search [data-testid="stHorizontalBlock"] {
    flex-wrap: nowrap !important;
    gap: 0.4rem !important;
    align-items: end !important;
  }
  .st-key-mobile_search [data-testid="stColumn"]:first-child {
    flex: 1 1 0 !important;
    width: 0 !important;
    min-width: 0 !important;
  }
  .st-key-mobile_search [data-testid="stColumn"]:last-child {
    flex: 0 0 112px !important;
    width: 112px !important;
    min-width: 0 !important;
  }
  .st-key-mobile_search [data-testid="stForm"] { padding: 0.6rem !important; }

  /* Logo và tên công ty cùng một hàng */
  .st-key-company_header [data-testid="stHorizontalBlock"] {
    flex-wrap: nowrap !important;
    align-items: flex-start !important;
    gap: 0.6rem !important;
  }
  .st-key-company_header [data-testid="stColumn"]:first-child {
    flex: 0 0 98px !important;
    width: 98px !important;
    min-width: 0 !important;
    margin-block: 0 !important;
  }
  .st-key-company_header [data-testid="stColumn"]:last-child {
    flex: 1 1 0 !important;
    width: auto !important;
    min-width: 0 !important;
  }
  .st-key-company_header .logo-slot { --logo-h: 46px !important; --logo-w: 96px !important; }
  .st-key-company_header h3 { font-size: 1.08rem !important; padding-top: 0 !important; }

  /* 4 ô số liệu chính thành lưới 2x2 */
  .st-key-kpi_tiles [data-testid="stHorizontalBlock"] {
    gap: 0.5rem !important;
    row-gap: 0.5rem !important;
  }
  .st-key-kpi_tiles [data-testid="stColumn"] {
    flex: 1 1 calc(50% - 0.5rem) !important;
    width: calc(50% - 0.5rem) !important;
    min-width: 0 !important;
  }
  .st-key-kpi_tiles [data-testid="stColumn"] > [data-testid="stVerticalBlock"] > [data-testid="stLayoutWrapper"] > [data-testid="stVerticalBlock"] {
    padding: 0.6rem 0.7rem !important;
    gap: 0.3rem !important;
  }
  .st-key-kpi_tiles [data-testid="stCaptionContainer"] p {
    font-size: 0.76rem !important;
    line-height: 1.3 !important;
  }
  .st-key-kpi_tiles h4 {
    font-size: 1.04rem !important;
    line-height: 1.25 !important;
    padding: 0.1rem 0 15px !important;
  }
  .st-key-kpi_tiles p { font-size: 0.82rem !important; line-height: 1.3 !important; }

  /* Nút thử nhanh trên trang chủ: 3 nút một hàng */
  .st-key-quick_row [data-testid="stHorizontalBlock"] {
    gap: 0.45rem !important;
    row-gap: 0.45rem !important;
  }
  .st-key-quick_row [data-testid="stColumn"] {
    flex: 1 1 calc(33.333% - 0.45rem) !important;
    width: auto !important;
    min-width: 0 !important;
  }

  /* Logo nhỏ cạnh tên mã ở tab cùng ngành và bảng so sánh */
  .st-key-peer_header [data-testid="stHorizontalBlock"],
  .st-key-compare_cards [data-testid="stColumn"] [data-testid="stHorizontalBlock"] {
    flex-wrap: nowrap !important;
    align-items: center !important;
    gap: 0.55rem !important;
  }
  .st-key-peer_header [data-testid="stColumn"]:first-child,
  .st-key-compare_cards [data-testid="stColumn"] [data-testid="stColumn"]:first-child {
    flex: 0 0 68px !important;
    width: 68px !important;
    min-width: 0 !important;
  }
  .st-key-peer_header [data-testid="stColumn"]:last-child,
  .st-key-compare_cards [data-testid="stColumn"] [data-testid="stColumn"]:last-child {
    flex: 1 1 0 !important;
    width: auto !important;
    min-width: 0 !important;
  }
  .st-key-peer_header .logo-slot { --logo-h: 36px !important; --logo-w: 66px !important; }
  .st-key-compare_cards .logo-slot { --logo-h: 34px !important; --logo-w: 64px !important; }

  /* Hai nút Bước trước / Bước sau nằm cạnh nhau */
  .st-key-lesson_nav [data-testid="stHorizontalBlock"] {
    flex-wrap: nowrap !important;
    gap: 0.5rem !important;
  }
  .st-key-lesson_nav [data-testid="stColumn"]:nth-child(1),
  .st-key-lesson_nav [data-testid="stColumn"]:nth-child(2) {
    flex: 1 1 0 !important;
    width: auto !important;
    min-width: 0 !important;
  }
  .st-key-lesson_nav [data-testid="stColumn"]:nth-child(3) { display: none !important; }
}
</style>
"""
st.html(MOBILE_CSS)


# --------------------------------------------------------------------------- #
# Dữ liệu
# --------------------------------------------------------------------------- #
@st.cache_data(ttl=24 * 3600, show_spinner=False)
def get_companies() -> list[Company]:
    return load_companies()


@st.cache_data(ttl=3600, show_spinner=False)
def get_price_history(symbol: str) -> pd.DataFrame:
    return fetch_price_history(symbol, 260)


def run_analysis(symbol: str, fallback_name: str, n_quarters: int, force: bool) -> None:
    with st.spinner(f"Đang tải báo cáo tài chính của {symbol}..."):
        statements = fetch_statements(symbol, n_quarters + EXTRA_QUARTERS, force)
        info = fetch_company_info(symbol, force)
        stats = fetch_ratio_stats(symbol, force)
    if not info.name:
        info.name = fallback_name
    ds = build_dataset(symbol, info, statements, stats, n_quarters)
    st.session_state["result"] = {"ds": ds, "an": analyze(ds), "date": date.today()}
    st.session_state.pop("pending", None)
    st.session_state.pop("quiz_done", None)


def handle_search(query: str, n_quarters: int, force: bool) -> None:
    st.session_state.pop("result", None)
    st.session_state.pop("pending", None)
    query = query.strip()
    if not query:
        st.warning("Hãy nhập mã chứng khoán hoặc tên công ty.")
        return
    try:
        companies = get_companies()
        matches = search_companies(query, companies)
        if not matches and re.fullmatch(r"[A-Za-z0-9]{2,5}", query):
            info = fetch_company_info(query.upper())
            if info.name:
                matches = [Company(info.symbol, info.name, "", info.exchange)]
        if not matches:
            st.error(f"Không tìm thấy công ty nào khớp với '{query}'. Hãy thử nhập mã chứng khoán (ví dụ FPT) hoặc một phần tên công ty.")
            return
        exact = matches[0].symbol == query.upper().replace(" ", "")
        if len(matches) == 1 or exact:
            run_analysis(matches[0].symbol, matches[0].name, n_quarters, force)
        else:
            st.session_state["pending"] = {"matches": matches, "n": n_quarters, "force": force, "query": query}
    except DataSourceError as exc:
        st.error(str(exc))


# --------------------------------------------------------------------------- #
# Thành phần giao diện
# --------------------------------------------------------------------------- #
def tile(label: str, value: str, sub: str = "", color: str = "gray", help: str | None = None) -> None:
    """Ô số liệu lớn; dùng markdown nên chữ dài sẽ xuống dòng thay vì bị cắt."""
    with st.container(border=True):
        st.caption(label, help=help)
        st.markdown(f"#### {value}")
        if sub:
            st.markdown(f":{color}[{sub}]")


def term_links(keys: list[str], ds: Dataset | None) -> None:
    """Các nút bấm sang thuật ngữ liên quan trong phụ lục giải thích."""
    terms = [t for t in (get_term(k) for k in dict.fromkeys(keys)) if t]
    if not terms:
        return
    st.caption("Thuật ngữ liên quan (bấm để xem nghĩa):")
    with st.container(horizontal=True, wrap=True, gap="small"):
        for t in terms:
            with st.popover(t.name, icon=":material/help:", width="content"):
                render_term(t, ds)


def render_term(t: Term, ds: Dataset | None = None, nested: bool = False) -> None:
    """Hiển thị một thuật ngữ. `nested=True` khi đang bên trong cửa sổ giải thích khác:
    khi đó không lồng popover / liên kết nữa để tránh đệ quy (liên kết hai chiều trong phụ lục)."""
    st.markdown(f"**{t.name}**")
    st.write(t.meaning)
    if t.formula:
        st.markdown(f"**Cách tính:** `{t.formula}`")
    if t.read:
        st.markdown(f"**Cách đọc:** {t.read}")
    if ds is not None:  # ví dụ áp lên số liệu thật của công ty đang xem
        ex = term_example(ds, t.key)
        if ex:
            st.markdown(f"💡 {ex}")
    if t.caution:
        st.caption(f"Lưu ý: {t.caution}")
    if nested or ds is None:
        rel = related_terms(t.key)
        if rel:
            st.caption("Xem thêm trong phụ lục giải thích: " + ", ".join(r.name for r in rel))
        return
    links = related_terms(t.key)
    if links:
        st.caption("Xem thêm:")
        with st.container(horizontal=True, wrap=True, gap="small"):
            for r in links:
                with st.popover(f":material/arrow_outward: {r.name}", width="content"):
                    render_term(r, ds, nested=True)


def render_card(c: Card, ds: Dataset | None = None) -> None:
    label, color, icon = STATUS_UI.get(c.status, STATUS_UI["info"])
    with st.container(border=True):
        st.caption(c.name)
        st.markdown(f"### {c.value}")
        st.badge(label, color=color, icon=f":material/{icon}:")
        st.write(c.note)
        term = get_term(c.key)
        if term:
            with st.popover("Giải thích", icon=":material/help:"):
                render_term(term, ds)


def render_cards(cards: list[Card], ds: Dataset | None = None, per_row: int = 3) -> None:
    for i in range(0, len(cards), per_row):
        cols = st.columns(per_row)
        for col, card in zip(cols, cards[i:i + per_row]):
            with col:
                render_card(card, ds)


def render_findings(findings: list[Finding], ds: Dataset | None = None) -> None:
    for f in findings:
        _, color, icon = STATUS_UI.get(f.level, STATUS_UI["info"])
        with st.container(border=True):
            st.markdown(f":{color}[:material/{icon}:] **{f.title}**")
            st.write(f.text)
            keys = list(dict.fromkeys(f.terms))
            if keys:
                term_links(keys, ds)


def level_box(level: str, text: str) -> None:
    {"good": st.success, "ok": st.info, "warn": st.warning, "bad": st.error}.get(level, st.info)(text)


def bullets(title: str, items: list[str], icon: str, color: str) -> None:
    st.markdown(f":{color}[:material/{icon}:] **{title}**")
    for item in items or ["Không có nội dung nổi bật."]:
        st.markdown(f"- {item}")


# --------------------------------------------------------------------------- #
# Các tab
# --------------------------------------------------------------------------- #
def tab_conclusion(ds: Dataset, an: Analysis) -> None:
    L = an.latest_label
    with st.container(key="company_header"):
        head, rest = st.columns([0.17, 0.83], vertical_alignment="center")
        with head:
            render_logo(an.symbol, 74)
        with rest:
            st.subheader(f"{an.symbol} - {an.company_name}")
            score_color = STATUS_UI.get({"Rất tốt": "good", "Tốt": "good", "Trung bình": "ok",
                                         "Yếu": "warn", "Rất yếu": "bad"}.get(an.score_label, "info"))[1]
            ocolor = STATUS_UI.get(an.outlook_level, STATUS_UI["info"])[1]
            badges = []
            if an.score is not None:
                badges.append(f":{score_color}-badge[Điểm {an.score}/100 - {an.score_label}]")
            badges.append(f":{ocolor}-badge[Xu hướng {an.outlook_label}]")
            if KIND_NAMES.get(an.kind):
                badges.append(f":gray-badge[{KIND_NAMES[an.kind]}]")
            if ds.info.exchange:
                badges.append(f":blue-badge[{ds.info.exchange if ds.info.exchange != 'HSX' else 'HOSE'}]")
            st.markdown(" ".join(badges))
            meta = [f"Các quý xét: {an.window_labels[0]} → {an.window_labels[-1]}"]
            if ds.info.sector:
                meta.append(f"Ngành: {ds.info.sector}")
            last = ds.periods[-1]
            if last.public_date:
                meta.append(f"Báo cáo {L} công bố ngày {last.public_date}")
            st.caption(" | ".join(m for m in meta if m))
    for note in [n for n in ds.notes if not n.startswith("Báo cáo mới nhất")]:
        st.warning(note)
    for note in ds.quality_notes:  # cảnh báo chất lượng dữ liệu (thiếu, lệch, biến động bất thường)
        st.markdown(f":orange[:material/report:] **Cảnh báo chất lượng dữ liệu:** {note}")

    hp_key = "parent_profit" if ds.vseries("parent_profit").fillna(0).abs().sum() > 0 else "net_profit"
    rev_key, rev_yoy_key, rev_name = ("toi", "toi_yoy", "Tổng thu nhập hoạt động") if an.kind == "bank" else ("revenue", "revenue_yoy", "Doanh thu thuần")

    with st.container(key="kpi_tiles"):
        m1, m2, m3, m4 = st.columns(4)
        with m1:
            _, color, icon = STATUS_UI.get({"Rất tốt": "good", "Tốt": "good", "Trung bình": "ok", "Yếu": "warn", "Rất yếu": "bad"}.get(an.score_label, "info"))
            tile("Điểm sức khỏe tài chính", f"{an.score}/100" if an.score is not None else "n/a", f"{an.score_label}", color,
                 help="Điểm tổng hợp 0-100 từ các nhóm: sinh lời, tăng trưởng, an toàn tài chính, dòng tiền... Chỉ mang tính tham khảo.")
        with m2:
            _, ocolor, _ = STATUS_UI.get(an.outlook_level, STATUS_UI["info"])
            tile("Xu hướng theo số liệu", an.outlook_label, "không phải dự báo giá", ocolor,
                 help="Dựa trên xu hướng doanh thu, lợi nhuận, biên lợi nhuận, an toàn tài chính và dòng tiền.")
        with m3:
            text, c = yoy_summary(ds, hp_key, "profit_yoy")
            tile(f"Lợi nhuận sau thuế quý {L}", money(ds.vnd(hp_key)), text, c)
        with m4:
            text, c = yoy_summary(ds, rev_key, rev_yoy_key)
            tile(f"{rev_name} quý {L}", money(ds.vnd(rev_key)), text, c)

    level_box(an.headline_level, an.headline)

    left, right = st.columns([3, 2])
    with left:
        st.markdown("#### Tóm tắt nhanh")
        for s in an.summary:
            st.markdown(f"- {s}")
    with right:
        with st.container(border=True):
            st.markdown("#### Điểm theo từng nhóm")
            for name, score in an.pillars.items():
                st.progress((score or 0) / 100, text=f"{name}: {score}/100" if score is not None else f"{name}: chưa đủ dữ liệu")
            with st.expander(f"Vì sao điểm này như vậy?", icon=":material/help:"):
                st.caption("Mỗi nhóm điểm đóng góp từ hơn một chỉ số. Ứng dụng chấm từng chỉ số 0-100 theo ngưỡng "
                           "(xấu → 0 điểm, tốt → 100 điểm, giá trị ở giữa được nội suy), rồi lấy bình quân theo trọng số cho cả nhóm.")
                for name, comps in an.pillar_detail.items():
                    if not comps:
                        continue
                    st.markdown(f"**{name}: {an.pillars.get(name)}/100**")
                    rows = [[c.name, c.value, c.bad, c.good, f"{c.score:.0f}/100"] for c in comps]
                    st.dataframe(
                        pd.DataFrame(rows, columns=["Chỉ số", "Giá trị hiện tại", "0 điểm khi (thấp hơn ảnh hưởng xấu)", "100 điểm khi", "Điểm chỉ số này"]),
                        column_config={
                            "Chỉ số": st.column_config.TextColumn(width="medium"),
                            "Giá trị hiện tại": st.column_config.TextColumn(width="small"),
                            "0 điểm khi (thấp hơn ảnh hưởng xấu)": st.column_config.TextColumn(width="medium", help="Mốc mà tại đó chỉ số được chấm 0 điểm; giá trị xa hơn về phía xấu cũng chỉ 0."),
                            "100 điểm khi": st.column_config.TextColumn(width="medium", help="Từ mốc này trở về phía tốt, chỉ số được tròn 100 điểm."),
                            "Điểm chỉ số này": st.column_config.TextColumn(width="small"),
                        },
                        hide_index=True, width="stretch", alt=f"Thành phần điểm nhóm {name}")
                    term_links(list(dict.fromkeys(c.term for c in comps if c.term)), ds)
                if an.score_notes:
                    st.markdown("**Trần điểm đã áp dụng:**")
                    for note in an.score_notes:
                        st.markdown(f"- {note}")
                st.caption("Ngưỡng mang tính tham khảo chung, chưa điều chỉnh theo đặc thù từng ngành; hãy xem tab 'So sánh cùng ngành' để có mặt bằng ngành.")

    with st.container(border=True):
        _, ocolor, oicon = STATUS_UI.get(an.outlook_level, STATUS_UI["info"])
        st.markdown(f"#### Triển vọng theo xu hướng số liệu: :{ocolor}[{an.outlook_label}]")
        st.write(an.outlook_text)
        for r in an.outlook_reasons:
            st.markdown(f"- {r}")
        st.caption("Đây là đánh giá xu hướng của các báo cáo đã công bố, không phải dự báo giá cổ phiếu hay khuyến nghị mua bán.")

    st.markdown("#### Các chỉ số quan trọng")
    render_cards(an.cards, ds)
    if an.valuation:
        st.markdown("#### Định giá tham khảo")
        st.caption("Chỉ số về giá cổ phiếu, thay đổi hằng ngày; nên so với các công ty cùng ngành.")
        render_cards(an.valuation, ds, per_row=min(3, len(an.valuation)))

    st.markdown("#### Phân tích chi tiết")
    for title, findings in an.sections:
        st.markdown(f"##### {title}")
        render_findings(findings, ds)

    st.markdown("#### Tổng hợp")
    c1, c2, c3 = st.columns(3)
    with c1:
        bullets("Điểm mạnh", an.strengths, "thumb_up", "green")
    with c2:
        bullets("Rủi ro cần lưu ý", an.risks, "warning", "red")
    with c3:
        bullets("Nên theo dõi ở các quý tới", an.watch, "visibility", "blue")

    with st.expander("Lưu ý quan trọng khi đọc kết quả", icon=":material/info:"):
        for c in an.caveats:
            st.markdown(f"- {c}")


SHORT = {
    "revenue": "Doanh thu thuần", "net_profit": "Lợi nhuận sau thuế", "gross_margin": "Biên LN gộp", "net_margin": "Biên LN ròng",
    "revenue_yoy": "Doanh thu", "profit_yoy": "Lợi nhuận", "roe_ttm": "ROE", "roa_ttm": "ROA",
    "debt_to_equity": "Nợ / Vốn chủ sở hữu (lần)", "current_ratio": "Thanh toán hiện hành (lần)",
    "cfo": "Kinh doanh", "cfi": "Đầu tư", "cff": "Tài chính", "dso": "Thu tiền KH", "dio": "Tồn kho", "dpo": "Trả NCC", "ccc": "Chu kỳ tiền mặt",
    "toi": "Tổng thu nhập hoạt động", "nii": "Thu nhập lãi thuần", "toi_yoy": "Tổng thu nhập", "cir": "CIR", "nonint_share": "Thu nhập ngoài lãi",
    "loans_yoy": "Tín dụng", "deposits_yoy": "Tiền gửi", "credit_cost": "Chi phí tín dụng", "ldr": "Cho vay / huy động",
    "equity_to_assets": "Vốn CSH / Tổng tài sản", "margin_to_equity": "Dư nợ margin / Vốn CSH", "sga_ratio": "Chi phí BH+QL / Doanh thu",
}

CHARTS = {
    "normal": [
        ("Doanh thu thuần (tỷ đồng)", "bar", ["revenue"], "Tỷ đồng"),
        ("Lợi nhuận sau thuế (tỷ đồng)", "bar", ["net_profit"], "Tỷ đồng"),
        ("Biên lợi nhuận (%)", "line", ["gross_margin", "net_margin"], "%"),
        ("Tăng trưởng so với cùng kỳ năm trước (%)", "bar", ["revenue_yoy", "profit_yoy"], "%"),
        ("ROE và ROA (4 quý gần nhất, %)", "line", ["roe_ttm", "roa_ttm"], "%"),
        ("Nợ và khả năng thanh toán (lần)", "line", ["debt_to_equity", "current_ratio"], "Lần"),
        ("Dòng tiền từng quý (tỷ đồng)", "bar", ["cfo", "cfi", "cff"], "Tỷ đồng"),
        ("Số ngày thu tiền, tồn kho, trả tiền (ngày)", "line", ["dso", "dio", "dpo", "ccc"], "Ngày"),
    ],
    "bank": [
        ("Tổng thu nhập hoạt động và thu nhập lãi thuần (tỷ đồng)", "bar", ["toi", "nii"], "Tỷ đồng"),
        ("Lợi nhuận sau thuế (tỷ đồng)", "bar", ["net_profit"], "Tỷ đồng"),
        ("Tăng trưởng so với cùng kỳ năm trước (%)", "bar", ["toi_yoy", "profit_yoy"], "%"),
        ("ROE và ROA (4 quý gần nhất, %)", "line", ["roe_ttm", "roa_ttm"], "%"),
        ("Hiệu quả: CIR và thu nhập ngoài lãi (%)", "line", ["cir", "nonint_share"], "%"),
        ("Tăng trưởng tín dụng và tiền gửi (%)", "line", ["loans_yoy", "deposits_yoy"], "%"),
        ("Chi phí tín dụng (%)", "line", ["credit_cost"], "%"),
        ("Cho vay / huy động và Vốn CSH / Tổng tài sản (%)", "line", ["ldr", "equity_to_assets"], "%"),
    ],
    "other": [
        ("Doanh thu (tỷ đồng)", "bar", ["revenue"], "Tỷ đồng"),
        ("Lợi nhuận sau thuế (tỷ đồng)", "bar", ["net_profit"], "Tỷ đồng"),
        ("Biên lợi nhuận ròng (%)", "line", ["net_margin"], "%"),
        ("Tăng trưởng so với cùng kỳ năm trước (%)", "bar", ["revenue_yoy", "profit_yoy"], "%"),
        ("ROE và ROA (4 quý gần nhất, %)", "line", ["roe_ttm", "roa_ttm"], "%"),
        ("Nợ phải trả / Vốn chủ sở hữu (lần)", "line", ["debt_to_equity"], "Lần"),
    ],
}


def price_block(ds: Dataset) -> None:
    """Giá cổ phiếu 1 năm gần nhất + thông tin 52 tuần + cổ tức."""
    with st.container(border=True):
        col1, col2 = st.columns([3, 2])
        with col1:
            st.markdown("**Giá cổ phiếu đóng cửa ~1 năm gần nhất**")
            px = get_price_history(ds.symbol)
            if px.empty:
                st.info("Nguồn giá chưa có dữ liệu cho mã này.")
            else:
                st.line_chart(px["close"], x_label="Ngày", y_label="Giá (đồng)", height=280, alt="Giá cổ phiếu 1 năm")
        with col2:
            info = ds.info
            rows = []
            if info.price:
                rows.append(("Giá hiện tại", f"{vn(info.price, 0)} đồng"))
            if info.high_1y:
                rows.append(("Đỉnh 52 tuần", f"{vn(info.high_1y, 0)} đồng"))
            if info.low_1y:
                rows.append(("Đáy 52 tuần", f"{vn(info.low_1y, 0)} đồng"))
            st_n = ds.ratio_stats
            dy = None
            if st_n is not None and not st_n.empty and "dividendYield" in st_n.columns:
                try:
                    dy = float(st_n.dropna(subset=["dividendYield"]).tail(1).iloc[0]["dividendYield"])
                except (IndexError, TypeError, ValueError):
                    dy = None
            if dy and dy > 0:
                rows.append(("Tỷ suất cổ tức (TTM, nguồn)", pct(dy * 100, 2)))
            if info.market_cap:
                rows.append(("Vốn hóa", money(info.market_cap)))
            if rows:
                for k, v in rows:
                    st.markdown(f"**{k}:** {v}")
            else:
                st.info("Chưa có thông tin giá / cổ tức.")
            st.caption("Giá thay đổi hằng ngày; cổ tức là số theo nguồn dữ liệu, chỉ mang tính tham khảo. "
                       "Chi tiết từng đợt chia cổ tức hãy tra câu thông tin của mã trên sàn / cổng công bố.")


def tab_charts(ds: Dataset) -> None:
    price_block(ds)
    st.caption("Các biểu đồ theo từng quý. Nhãn thời gian dạng 'năm-quý' (ví dụ 2026-Q2).")
    labels = ds.view_labels
    specs = CHARTS["bank" if ds.kind == "bank" else ("normal" if ds.kind == "normal" else "other")]
    for i in range(0, len(specs), 2):
        cols = st.columns(2)
        for col, (title, kind, keys, ylabel) in zip(cols, specs[i:i + 2]):
            keys = [k for k in keys if k in ds.metrics.index and ds.metrics.loc[k, labels].notna().any()]
            if not keys:
                continue
            df = ds.metrics.loc[keys, labels].T.astype(float)
            df.index = [chart_label(x) for x in df.index]
            df.columns = [SHORT.get(k, ds.specs[k].name) for k in keys]
            with col, st.container(border=True):
                st.markdown(f"**{title}**")
                if kind == "bar":
                    st.bar_chart(df, y_label=ylabel, stack=False, sort=False, alt=title)
                else:
                    st.line_chart(df, y_label=ylabel, alt=title)

    st.markdown("#### Bảng chỉ số theo quý")
    for group, df in metric_groups(ds).items():
        with st.expander(group, expanded=group in ("Kết quả kinh doanh", "Biên lợi nhuận")):
            st.dataframe(df, alt=f"Bảng {group}")


def tab_statements(ds: Dataset) -> None:
    st.caption("Số liệu báo cáo tài chính hợp nhất theo từng quý (đơn vị: tỷ đồng). Dòng tiền là số phát sinh riêng từng quý.")
    for kind, df in statement_frames(ds).items():
        with st.expander(STATEMENT_TITLES[kind], expanded=(kind == "income")):
            if df.empty:
                st.info("Nguồn dữ liệu chưa có số liệu cho báo cáo này.")
            else:
                st.dataframe(df, column_config={c: st.column_config.NumberColumn(format="%.1f") for c in df.columns},
                             height=min(600, 38 + 35 * len(df)), alt=STATEMENT_TITLES[kind])


PEER_CACHE_KEY = "peer_frame"


def tab_peers(ds: Dataset) -> None:
    """So sánh với trung vị công ty cùng ngành (ICB cấp 2)."""
    st.markdown("So sánh chỉ số của công ty với mặt bằng các công ty cùng nhóm ngành ICB cấp 2 "
                "(ngưỡng đánh giá chung chưa tính đặc thù từng ngành, nên phần này để biết bạn đang cao hay thấp hơn so với anh em cùng ngành).")
    info = ds.info
    with st.container(key="peer_header"):
        lh, lbody = st.columns([0.11, 0.89], vertical_alignment="center")
        with lh:
            render_logo(ds.symbol, 48)
        with lbody:
            st.markdown(f"**{ds.symbol}** - nhóm ngành ICB cấp 2: `{info.icb2 or '(không rõ)'}`"
                        + (f" ({info.sector})" if info.sector else ""))
    if not info.icb2:
        st.info("Nguồn không cho biết nhóm ngành (ICB cấp 2) của mã này nên chưa lọc được công ty cùng ngành.")
        return
    if st.button("Lấy số liệu các công ty cùng ngành", type="primary", icon=":material/groups:"):
        st.session_state.pop(PEER_CACHE_KEY, None)
        try:
            with st.spinner("Đang lấy trung vị ngành... (tự giới hạn tốc độ, có thể mất một chút)"):
                peers_syms = fetch_peer_symbols(ds.symbol, info.icb2)
                if not peers_syms:
                    st.info("Không tìm thấy mã niêm yết nào cùng nhóm ngành để so sánh.")
                    return
                peers = fetch_peer_stats(peers_syms)
            if peers.empty:
                st.info("Không tải được chỉ số của các công ty cùng ngành. Có thể nguồn API đã thay đổi; thử lại sau.")
                return
            company_row = None
            if ds.ratio_stats is not None and not ds.ratio_stats.empty:
                company_row = ds.ratio_stats.dropna(how="all").tail(1).iloc[0]
            if company_row is None:
                st.info("Mã này chưa có bảng chỉ số TTM do nguồn tính sẵn nên chưa so sánh được.")
                return
            tbl = compare_with_peers(company_row, peers, ds.kind)
            st.session_state[PEER_CACHE_KEY] = {"table": tbl, "count": len(peers)}
        except DataSourceError as exc:
            st.error(str(exc))

    cached = st.session_state.get(PEER_CACHE_KEY)
    if cached:
        tbl: pd.DataFrame = cached["table"]
        st.caption(f"Đối chiếu với {cached['count']} mã cùng nhóm (có chỉ số TTM mới nhất từ nguồn; bỏ qua mã không có số). "
                   "'Vị trí' xếp bạn theo phương vị của chỉ số trong nhóm.")
        if tbl.empty:
            st.info("Không đủ mã cùng ngành có dữ liệu để tính trung vị. Thử bấm lại n单位和 tải lại.")
            return
        show = tbl.drop(columns=["_term"], errors="ignore")
        st.dataframe(show, hide_index=True, width="stretch", alt="Bảng so sánh cùng ngành")
        for _, row in tbl.iterrows():
            t = get_term(row.get("_term"))
            if t:
                with st.popover(f"Giải thích: {t.name}", icon=":material/help:"):
                    render_term(t, ds)
        st.caption("Bảng chỉ phản ánh mặt bằng số liệu tại thời điểm gần nhất của từng công ty (kỳ công bố không trùng nhau).")

def tab_compare() -> None:
    """So sánh 2-3 mã cạnh nhau."""
    st.markdown("So sánh trực tiếp 2-3 mã trên các chỉ số cốt lõi. Nhập mã cách nhau bằng dấu phẩy (ví dụ `FPT, CMG`).")
    txt = st.text_input("Các mã cần so sánh", placeholder="FPT, CMG, ELC", key="compare_input")
    do = st.button("So sánh", type="primary", icon=":material/compare_arrows:")
    if do:
        syms = [s.strip().upper() for s in re.split(r"[,;\s]+", txt or "") if s.strip()]
        if len(syms) < 2:
            st.warning("Hãy nhập ít nhất 2 mã.")
            return
        if len(syms) > 3:
            syms = syms[:3]
            st.caption("Ứng dụng so 3 mã đầu tiên.")
        datasets, failed = [], []
        for sym in syms:
            try:
                with st.spinner(f"Tải và tính chỉ số cho {sym}... (tự giới hạn ~90 lệnh/phút khi tra nhiều mã)"):
                    datasets.append(fetch_for_compare(sym, N_COMPARE_QUARTERS))
            except DataSourceError as exc:
                failed.append(f"{sym}: {exc}")
        if failed:
            for f in failed:
                st.warning(f)
        if len(datasets) >= 2:
            with st.container(key="compare_cards"):
                cols = st.columns(len(datasets))
                for col, d in zip(cols, datasets):
                    with col, st.container(border=True):
                        lg, info_c = st.columns([0.32, 0.68], vertical_alignment="center")
                        with lg:
                            render_logo(d.symbol, 40)
                        with info_c:
                            st.markdown(f"**{d.symbol}**")
                            st.caption(f"{KIND_NAMES.get(d.kind, d.kind)} • kỳ mới nhất {d.latest()}")
            tbl = comparison_table(datasets)
            st.dataframe(tbl, width="stretch", alt="Bảng so sánh các mã")
            st.caption("✓ = tốt nhất trong nhóm đang so. Hãy nhớ: mức 'tốt' khác nhau theo ngành, "
                       "hãy dùng tab 'So sánh cùng ngành' cho từng mã để có mặt bằng ngành chính xác.")


def _quiz_render(ds: Dataset) -> None:
    qs = build_quiz(ds)
    if not qs:
        st.info("Dữ liệu của mã này chưa đủ để ra câu hỏi. Hãy thử mã khác có số liệu đầy đủ hơn.")
        return
    st.markdown("Để ý số liệu của công ty bạn đang xem (nên xem trước tab 'Kết luận' hoặc 'Biểu đồ') rồi chọn đáp án.")
    st.session_state.setdefault("quiz_answers", {})
    answers = st.session_state["quiz_answers"]
    if st.session_state.get("quiz_done"):
        # giới thiệu kết quả
        correct = sum(1 for i, q in enumerate(qs) if q.answer == answers.get(i))
        st.success(f"Bạn đúng {correct}/{len(qs)} câu. Xem lại giải thích phía dưới; sai câu nào đọc lại phần giải thích của câu đó nhé!")
        for i, q in enumerate(qs):
            chosen = answers.get(i)
            ok = chosen == q.answer
            icon = ":material/check_circle:" if ok else ":material/cancel:"
            color = "green" if ok else "red"
            with st.container(border=True):
                st.markdown(f":{color}[:material/{icon}:] **Câu {i + 1}. {q.text}**")
                st.markdown(f"- Đáp án đúng: **{q.options[q.answer]}**")
                if chosen is not None and not ok:
                    st.markdown(f"- Bạn đã chọn: {q.options[chosen]}")
                st.markdown(f"Giải thích: {q.explain}")
                term_links([q.term], ds)
        if st.button("Làm lại bài kiểm tra", icon=":material/refresh:"):
            st.session_state["quiz_answers"] = {}
            st.session_state["quiz_done"] = False
            st.rerun()
        return
    for i, q in enumerate(qs):
        with st.container(border=True):
            st.markdown(f"**Câu {i + 1}. {q.text}**")
            sel = st.radio("Đáp án", q.options, index=None, key=f"quiz_{i}", label_visibility="collapsed")
            if sel is not None:
                answers[i] = q.options.index(sel)
    done = st.button("Chốt đáp án, xem kết quả", type="primary", icon=":material/fact_check:")
    if done:
        unanswered = [i for i, q in enumerate(qs) if answers.get(i) is None]
        if unanswered:
            st.warning(f"Còn {len(unanswered)} câu chưa chọn đáp án.")
            return
        st.session_state["quiz_done"] = True
        st.rerun()


def tab_lesson(ds: Dataset) -> None:
    """Bài học ngắn 5 bước + chế độ 'đọc cùng tôi' + bài kiểm tra nhanh."""
    intro = lesson_intro(ds.kind)
    steps = guided_steps(ds)

    with st.container(border=True):
        st.markdown("### Bài học ngắn: đọc báo cáo tài chính trong 5 bước")
        st.caption("Các bước sau đây áp cho doanh nghiệp thông thường; nếu bạn đang xem ngân hàng, bước 4-5 đã thay bằng cách nhìn riêng cho ngân hàng.")
        for i, (title, lesson, _terms) in enumerate(intro):
            with st.expander(title, expanded=(i == 0)):
                st.write(lesson)
                term_links(_terms, ds)

    with st.container(border=True):
        st.markdown("### 'Đọc cùng tôi': đi từng bước qua báo cáo của chính công ty này")
        st.caption(f"Ví dụ thực tế trên {ds.symbol}. Bài học ở trên, số liệu thật ở dưới: mỗi bước vừa giải thích phương pháp vừa kết luận ngay trên công ty bạn đang xem.")
        i = st.session_state.get("guided_i", 0)
        st.progress((i + 1) / len(steps), text=f"Bước {i + 1}/{len(steps)}")
        s = steps[i]
        _, color, icon = STATUS_UI.get(s.level, STATUS_UI["info"])
        st.markdown(f"**{s.title}**")
        st.info(s.lesson, icon=f":material/{icon}:")
        st.markdown(f":{color}[:material/{icon}:] {s.observation}")
        if s.terms:
            term_links(s.terms, ds)
        with st.container(key="lesson_nav"):
            c1, c2, _ = st.columns([1, 1, 4])
            if c1.button("Bước trước", disabled=(i == 0), icon=":material/arrow_back:"):
                st.session_state["guided_i"] = max(i - 1, 0)
                st.rerun()
            if c2.button("Bước sau", disabled=(i >= len(steps) - 1), icon=":material/arrow_forward:", type="primary"):
                st.session_state["guided_i"] = min(i + 1, len(steps) - 1)
                st.rerun()

    st.markdown("### Bài kiểm tra nhanh theo công ty đang xem")
    _quiz_render(ds)


def tab_glossary(ds: Dataset) -> None:
    st.markdown("Tra cứu ý nghĩa các chỉ tiêu và chỉ số xuất hiện trong báo cáo. Không cần kiến thức tài chính kế toán.")
    with st.container(border=True):
        st.markdown("#### Đọc báo cáo tài chính trong 6 bước")
        for title, desc in QUICK_GUIDE:
            st.markdown(f"**{title}**: {desc}")

    c1, c2 = st.columns([3, 1])
    keyword = c1.text_input("Tìm chỉ số", placeholder="Ví dụ: ROE, nợ, dòng tiền, biên lợi nhuận...", label_visibility="collapsed")
    show_all = c2.toggle("Hiện cả mục không liên quan", value=False)
    terms = TERMS if show_all else terms_for(ds)
    if keyword.strip():
        q = strip_accents(keyword).lower()
        terms = [t for t in TERMS if q in strip_accents(t.name + " " + t.meaning + " " + t.key).lower()]
    if not terms:
        st.info("Không tìm thấy mục phù hợp.")
        return
    groups: dict[str, list[Term]] = {}
    for t in terms:
        groups.setdefault(t.group, []).append(t)
    for group, items in groups.items():
        st.markdown(f"##### {group}")
        for t in items:
            with st.expander(t.name, expanded=bool(keyword.strip())):
                st.write(t.meaning)
                if t.formula:
                    st.markdown(f"**Cách tính:** `{t.formula}`")
                if t.read:
                    st.markdown(f"**Cách đọc:** {t.read}")
                if ds is not None:
                    ex = term_example(ds, t.key)
                    if ex:
                        st.markdown(f"💡 {ex}")
                if t.caution:
                    st.caption(f"Lưu ý: {t.caution}")
                if ds is not None and related_terms(t.key):
                    st.caption("Xem thêm:")
                    with st.container(horizontal=True, wrap=True, gap="small"):
                        for r in related_terms(t.key):
                            with st.popover(f":material/arrow_outward: {r.name}", width="content"):
                                render_term(r, ds, nested=True)


# --------------------------------------------------------------------------- #
# Trang chính
# --------------------------------------------------------------------------- #
st.title("Phân tích báo cáo tài chính", icon=":material/analytics:")
st.caption("Nhập mã hoặc tên công ty để nhận kết quả bằng tiếng Việt dễ hiểu. "
           "Dữ liệu công khai, tự giới hạn ~90 lệnh/phút để không gây tải cho nguồn.")

# Trên điện thoại thanh bên bị thu gọn nên đặt sẵn ô tìm kiếm ngay đầu trang;
# trên máy tính khối này bị ẩn bằng CSS (dùng thanh bên trái như trước).
with st.container(key="mobile_search"):
    with st.form("mobile_search_form"):
        mc1, mc2 = st.columns([0.7, 0.3], vertical_alignment="bottom")
        with mc1:
            mobile_query = st.text_input("Mã chứng khoán hoặc tên công ty", placeholder="Ví dụ: FPT, Vinamilk, ACB",
                                         label_visibility="collapsed")
        with mc2:
            mobile_submitted = st.form_submit_button("Phân tích", type="primary", icon=":material/search:", width="stretch")

with st.sidebar:
    st.header("Chọn công ty")
    with st.form("search_form"):
        query = st.text_input("Mã chứng khoán hoặc tên công ty", placeholder=f"Ví dụ: {EXAMPLES}")
        n_quarters = st.number_input("Số quý gần nhất cần phân tích", min_value=4, max_value=MAX_QUARTERS, value=8, step=1,
                                     help="Nên chọn từ 8 quý trở lên để thấy rõ xu hướng và so sánh cùng kỳ năm trước.")
        force = st.checkbox("Tải lại dữ liệu mới nhất", value=False, help="Bỏ qua bộ nhớ đệm trên máy (dữ liệu được lưu tạm 6 giờ).")
        submitted = st.form_submit_button("Phân tích", type="primary", icon=":material/search:")

    watched = watch_load()
    if watched:
        st.caption("Danh sách theo dõi")
        for w in watched:
            c_l, c_b, c_x = st.columns([0.18, 0.64, 0.18], vertical_alignment="center")
            with c_l:
                render_logo(w.symbol, 26)
            with c_b:
                if st.button(w.symbol, key=f"watch_{w.symbol}",
                             help=w.name or w.symbol, width="stretch"):
                    handle_search(w.symbol, int(n_quarters), force)
                    st.rerun()
            with c_x:
                if st.button(":material/close:", key=f"unwatch_{w.symbol}", help=f"Bỏ {w.symbol} khỏi danh sách"):
                    watch_remove(w.symbol)
                    st.rerun()

    st.divider()
    st.caption("Nguồn: báo cáo tài chính hợp nhất theo quý từ Vietcap IQ; danh sách công ty từ KB Securities; "
               "logo công ty từ Vietstock. Nội dung chỉ mang tính tham khảo, không phải khuyến nghị đầu tư.")

if mobile_submitted:
    handle_search(mobile_query, 8, False)
elif submitted:
    handle_search(query, int(n_quarters), force)

pending = st.session_state.get("pending")
if pending and not st.session_state.get("result"):
    st.info(f"Có nhiều công ty khớp với '{pending['query']}'. Hãy chọn đúng công ty rồi bấm Phân tích.")
    choice = st.selectbox("Công ty", pending["matches"], format_func=lambda c: c.display)
    if st.button("Phân tích công ty đã chọn", type="primary", icon=":material/analytics:"):
        try:
            run_analysis(choice.symbol, choice.name, pending["n"], pending["force"])
            st.rerun()
        except DataSourceError as exc:
            st.error(str(exc))

result = st.session_state.get("result")
if result:
    ds: Dataset = result["ds"]
    an: Analysis = result["an"]
    with st.sidebar:
        st.subheader("Tải về")
        st.download_button("Báo cáo phân tích (Markdown)", build_markdown(ds, an).encode("utf-8"),
                           file_name=f"{ds.symbol}_phan_tich_{ds.latest().replace('/', '_')}.md", mime="text/markdown",
                           icon=":material/description:")
        try:
            pdf_bytes = build_pdf(ds, an)
        except Exception as exc:  # PDF cần fpdf2 + phông hệ thống; lỗi thì chỉ ẩn nút
            pdf_bytes = None
            if not st.session_state.get("pdf_hint_shown"):
                st.session_state["pdf_hint_shown"] = True
                st.caption(f"PDF khả dụng: cài thư viện fpdf2 rồi tải lại (chi tiết: {exc})")
        if pdf_bytes:
            st.download_button("Báo cáo phân tích (PDF)", pdf_bytes,
                               file_name=f"{ds.symbol}_phan_tich_{ds.latest().replace('/', '_')}.pdf",
                               mime="application/pdf", icon=":material/picture_as_pdf:")
        st.download_button("Số liệu báo cáo tài chính (Excel)", build_excel(ds),
                           file_name=f"{ds.symbol}_bao_cao_tai_chinh.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           icon=":material/download:")
        st.divider()
        cur = [w for w in watch_load() if w.symbol == ds.symbol]
        if cur:
            if st.button("Bỏ khỏi danh sách theo dõi", icon=":material/star_half:"):
                watch_remove(ds.symbol)
                st.rerun()
        elif st.button("★ Thêm vào danh sách theo dõi", icon=":material/star:"):
            watch_add(ds.symbol, ds.info.name or an.company_name)
            st.rerun()

    t1, t2, t3, t4, t5, t6, t7 = st.tabs([
        ":material/summarize: Kết luận",
        ":material/monitoring: Biểu đồ và chỉ số",
        ":material/query_stats: So sánh cùng ngành",
        ":material/compare_arrows: So sánh 2-3 mã",
        ":material/school: Học cùng tôi",
        ":material/table_chart: Báo cáo gốc",
        ":material/menu_book: Phụ lục giải thích",
    ])
    with t1:
        tab_conclusion(ds, an)
    with t2:
        tab_charts(ds)
    with t3:
        tab_peers(ds)
    with t4:
        tab_compare()
    with t5:
        tab_lesson(ds)
    with t6:
        tab_statements(ds)
    with t7:
        tab_glossary(ds)
elif not pending:
    quick = ["FPT", "HPG", "VCB", "ACB", "SSI"]
    feats = [
        (":material/query_stats:", "Nhận định tự động", "Điểm sức khỏe 0-100, điểm mạnh, rủi ro, việc cần theo dõi"),
        (":material/school:", "Học cùng tôi", "5 bước đọc báo cáo bằng chính số liệu công ty đang xem, kèm quiz"),
        (":material/groups:", "So sánh cùng ngành", "Trung vị ngành ICB cấp 2 và vị trí xếp hạng của từng chỉ số"),
        (":material/compare_arrows:", "So sánh 2-3 mã", "Đặt các mã cạnh nhau trên các chỉ số cốt lõi"),
        (":material/warning:", "Cảnh báo chất lượng dữ liệu", "Quá lâu chưa công bố, cân đối lệch, biến động bất thường"),
        (":material/download:", "Xuất dễ chia sẻ", "Markdown, PDF, Excel — một nút bấm cho cả họ"),
    ]
    with st.container(border=True):
        st.markdown("#### Bắt đầu")
        st.caption("Nhập mã hoặc tên công ty rồi bấm **Phân tích** — hoặc thử ngay một mã mẫu bên dưới. "
                   "Phân tích đủ 4-32 quý, hỗ trợ doanh nghiệp thông thường, ngân hàng, chứng khoán, bảo hiểm.")
        st.caption("Thử nhanh")
        with st.container(key="quick_row"):
            bcols = st.columns(len(quick))
            for col, sym in zip(bcols, quick):
                with col:
                    if st.button(sym, key=f"quick_{sym}", width="stretch"):
                        handle_search(sym, int(n_quarters), force)
    st.markdown("##### Ứng dụng làm được gì")
    for i in range(0, len(feats), 2):
        fcols = st.columns(2)
        for col, (icon, title, desc) in zip(fcols, feats[i:i + 2]):
            with col, st.container(border=True):
                st.markdown(f"{icon} **{title}**")
                st.caption(desc)
