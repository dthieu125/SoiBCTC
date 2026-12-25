"""Xuất báo cáo phân tích ra file PDF (dễ chia sẻ hơn Markdown).

Dùng fpdf2 (gọn, không phụ thuộc lớn) và phông có sẵn hỗ trợ tiếng Việt:
ưu tiên phông Noto Sans đi kèm repo (assets/fonts, chạy được cả trên Linux /
Streamlit Community Cloud), sau đó tới phông hệ thống Windows / Linux nếu có.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from .analysis import Analysis
from .formatting import vn
from .glossary import QUICK_GUIDE
from .metrics import KIND_NAMES, Dataset
from .report import STATUS_TEXT, metric_groups, terms_for

FONT_DIRS = [
    Path(__file__).resolve().parent.parent / "assets" / "fonts",  # phông đi kèm repo
    Path("C:/Windows/Fonts"),
    Path("D:/Windows/Fonts"),
    Path("/usr/share/fonts/truetype/noto"),
    Path("/usr/share/fonts/truetype/dejavu"),
    Path("/usr/share/fonts/truetype/liberation"),
    Path("/usr/share/fonts/truetype/liberation2"),
]
FONT_CANDIDATES = [
    ("NotoSans-Regular.ttf", "NotoSans-Bold.ttf"),
    ("segoeui.ttf", "segoeuib.ttf"),
    ("arial.ttf", "arialbd.ttf"),
    ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf"),
    ("LiberationSans-Regular.ttf", "LiberationSans-Bold.ttf"),
    ("times.ttf", "timesbd.ttf"),
]


class PDFError(Exception):
    """Không tạo được PDF (thường do không tìm thấy phông tiếng Việt)."""


def _find_font() -> tuple[Path, Path]:
    for base in FONT_DIRS:
        if not base.is_dir():
            continue
        for reg, bold in FONT_CANDIDATES:
            rp, bp = base / reg, base / bold
            if rp.is_file() and bp.is_file():
                return rp, bp
    raise PDFError(
        "Không tìm thấy phông hỗ trợ tiếng Việt để tạo PDF (thiếu assets/fonts/NotoSans-Regular.ttf "
        "và phông hệ thống). Bạn vẫn có thể tải báo cáo dạng Markdown."
    )


def _clean(text: str) -> str:
    """Bỏ ký hiệu không có trong phông thường, giữ chữ tiếng Việt."""
    s = ("" if text is None else str(text))
    for a, b in (("→", "->"), ("✓", "[dấu tốt]"), ("⚠", "[!]"), ("\u00a0", " ")):
        s = s.replace(a, b)
    return s


class _PDF:
    """FPDF nhỏ gói sẵn phông tiếng Việt và các hàm chặn văn bản."""

    def __init__(self):
        from fpdf import FPDF

        reg, bold = _find_font()

        class _Base(FPDF):
            def footer(self):
                self.set_font("vn", "", 7.5)
                self.set_y(-12)
                self.cell(0, 6, f"Trang {self.page_no()}", align="C")

        self.pdf = _Base(orientation="P", unit="mm", format="A4")
        self.pdf.set_auto_page_break(True, margin=18)
        self.pdf.set_margins(15, 12, 15)
        self.pdf.add_page()
        self.pdf.add_font("vn", "", str(reg))
        self.pdf.add_font("vn", "B", str(bold))
        self.w = self.pdf.w - self.pdf.l_margin - self.pdf.r_margin

    def _font(self, size: float, bold: bool = False) -> None:
        self.pdf.set_font("vn", "B" if bold else "", size)

    def lh(self, size: float) -> float:
        return size * 0.42 + 1.3

    def title(self, text: str) -> None:
        self._font(15.5, True)
        self.pdf.multi_cell(self.w, 7.5, _clean(text), align="L")
        self.pdf.ln(1)

    def meta(self, text: str) -> None:
        self._font(8.5)
        self.pdf.multi_cell(self.w, 4.6, _clean(text), align="L")
        self.pdf.ln(1.5)

    def h2(self, text: str) -> None:
        self.pdf.ln(2.5)
        self._font(12, True)
        self.pdf.set_fill_color(230, 239, 248)
        self.pdf.multi_cell(self.w, 7.4, _clean(text), fill=True, align="L")
        self.pdf.ln(1.5)

    def h3(self, text: str) -> None:
        self.pdf.ln(1)
        self._font(10.5, True)
        self.pdf.multi_cell(self.w, 5.6, _clean(text), align="L")
        self.pdf.ln(0.4)

    def para(self, text: str, size: float = 9.5, bold: bool = False) -> None:
        if not text:
            return
        self._font(size, bold)
        self.pdf.multi_cell(self.w, self.lh(size), _clean(text), align="L")
        self.pdf.ln(0.6)

    def bullet(self, text: str, size: float = 9) -> None:
        self._font(size)
        self.pdf.multi_cell(self.w, self.lh(size), _clean("•  " + text), align="L")
        self.pdf.ln(0.5)

    def out(self) -> bytes:
        return bytes(self.pdf.output())


# --------------------------------------------------------------------------- #
def build_pdf(ds: Dataset, a: Analysis) -> bytes:
    """PDF đầy đủ: kết luận, chỉ số quan trọng, phân tích chi tiết, số liệu theo quý, phụ lục."""
    g = _PDF()
    p = g.pdf
    a_latest = a.latest_label

    g.title(f"Phân tích báo cáo tài chính: {a.symbol} - {a.company_name}")
    meta = [f"Loại hình: {KIND_NAMES.get(a.kind, a.kind)}"]
    if a.sector:
        meta.append(f"Ngành: {a.sector}")
    meta.append(f"Kỳ mới nhất: {a_latest}")
    meta.append(f"Các quý xét: {a.window_labels[0]} → {a.window_labels[-1]}")
    last = ds.periods[-1]
    if last.public_date:
        meta.append(f"Báo cáo {last.label} công bố ngày {last.public_date}")
    g.meta(" | ".join(meta))
    g.meta("Tạo tự động theo quy tắc - chỉ mang tính tham khảo, không phải khuyến nghị đầu tư.")

    g.h2("1. Kết luận nhanh")
    g.para(a.headline, bold=True)
    if a.score is not None:
        notes = f" Ghi chú: {'; '.join(a.score_notes)}" if a.score_notes else ""
        g.para(f"Điểm sức khỏe tài chính: {a.score}/100 ({a.score_label}).{notes}")
    g.para(f"Xu hướng theo số liệu: {a.outlook_label}. {a.outlook_text}", 9)
    for r in a.outlook_reasons or []:
        g.bullet(r, 8.5)
    if a.summary:
        g.h3("Tóm tắt")
        for s in a.summary:
            g.bullet(s, 9)
    if a.pillars:
        _table(g, ["Nhóm đánh giá", "Điểm (0-100)"],
               [[k, "n/a" if v is None else str(v)] for k, v in a.pillars.items()],
               [70, 30])

    g.h2("2. Các chỉ số quan trọng")
    _cards_table(g, a.cards)
    if a.valuation:
        g.h3("Định giá tham khảo")
        _cards_table(g, a.valuation)

    g.h2("3. Phân tích chi tiết")
    for title, findings in a.sections:
        g.h3(title)
        for f in findings:
            g.bullet(f"{f.title} ({STATUS_TEXT.get(f.level, '')}): {f.text}", 8.5)

    g.h2("4. Điểm mạnh, rủi ro và việc cần theo dõi")
    for h, items in (("Điểm mạnh", a.strengths), ("Rủi ro / cần lưu ý", a.risks), ("Nên theo dõi ở các quý tới", a.watch)):
        g.h3(h)
        for it in items or ["(không có nội dung)"]:
            g.bullet(it, 9)

    g.h2("5. Số liệu theo quý")
    g.meta("Đơn vị theo từng dòng (tỷ đồng / % / lần / ngày). Hiển thị tối đa 12 quý gần nhất.")
    for group, df in metric_groups(ds).items():
        cols = list(df.columns)[-12:]
        g.h3(group)
        widths = [46] + [round((g.w - 46) / max(len(cols), 1), 1)] * len(cols)
        rows = [[str(idx)] + [str(df.loc[idx].at[c]) for c in cols] for idx in df.index]
        _table(g, ["Chỉ số"] + [c.replace("Q", "").replace("/", "-") for c in cols], rows, widths)

    g.h2("6. Lưu ý quan trọng")
    for c in a.caveats:
        g.bullet(c, 9)

    g.h2("Phụ lục: Giải thích các chỉ số")
    for t, d in QUICK_GUIDE:
        g.bullet(f"{t}: {d}", 9)
    current = ""
    for t in terms_for(ds):
        if t.group != current:
            current = t.group
            g.h3(current)
        g.para(t.name, 9, bold=True)
        g.para(f"Là gì: {t.meaning}", 8.5)
        if t.formula:
            g.para(f"Cách tính: {t.formula}", 8.5)
        if t.read:
            g.para(f"Cách đọc: {t.read}", 8.5)

    return g.out()


def _table(g: _PDF, headers: list[str], rows: list[list[str]], col_widths: Optional[list[float]] = None) -> None:
    """Vẽ một bảng bằng API bảng của fpdf2 (tự xuống dòng, tự sang trang mới)."""
    from fpdf.enums import TextEmphasis
    from fpdf.fonts import FontFace

    g._font(8.5)
    with g.pdf.table(col_widths=col_widths, text_align="LEFT", line_height=4.6,
                     headings_style=FontFace(emphasis=TextEmphasis.B)) as table:
        head = table.row()
        for h in headers:
            head.cell(_clean(h))
        for row in rows:
            r = table.row()
            for cell in row:
                r.cell(_clean(cell))
    g.pdf.ln(1)


def _cards_table(g: _PDF, cards) -> None:
    _table(g, ["Chỉ số", "Giá trị", "Đánh giá", "Ý nghĩa"],
           [[c.name, c.value, STATUS_TEXT.get(c.status, ""), c.note] for c in cards],
           [34, 22, 18, g.w - 34 - 22 - 18])
