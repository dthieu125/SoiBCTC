"""Xuất kết quả: bảng chỉ số, báo cáo Markdown và file Excel."""

from __future__ import annotations

import io
from datetime import date

import pandas as pd

from .analysis import Analysis, Card, Finding
from .data_source import STATEMENT_TITLES
from .formatting import vn
from .glossary import QUICK_GUIDE, TERMS, Term
from .metrics import KIND_NAMES, Dataset

STATUS_TEXT = {"good": "Tốt", "ok": "Ổn", "warn": "Cần chú ý", "bad": "Yếu / rủi ro", "info": "Tham khảo", "na": "Chưa đủ dữ liệu"}


def format_value(v: float, unit: str) -> str:
    if pd.isna(v):
        return "n/a"
    if unit == "tỷ đồng":
        return vn(v, 1)
    if unit == "%":
        return vn(v, 1)
    if unit == "lần":
        return vn(v, 2)
    if unit == "ngày":
        return vn(v, 0)
    return vn(v, 2)


def chart_label(label: str) -> str:
    """'Q2/2026' -> '2026-Q2' để biểu đồ sắp xếp đúng thứ tự thời gian."""
    q, y = label.split("/")
    return f"{y}-{q}"


def metric_groups(ds: Dataset, formatted: bool = True) -> dict[str, pd.DataFrame]:
    """Các chỉ số tính theo quý, gom theo nhóm (dòng = chỉ số, cột = quý)."""
    labels = ds.view_labels
    groups: dict[str, list[str]] = {}
    for key, spec in ds.specs.items():
        if ds.metrics.loc[key, labels].notna().any():
            groups.setdefault(spec.group, []).append(key)
    out = {}
    for group, keys in groups.items():
        rows, index = [], []
        for k in keys:
            spec = ds.specs[k]
            vals = ds.metrics.loc[k, labels]
            index.append(f"{spec.name} ({spec.unit})")
            rows.append([format_value(v, spec.unit) for v in vals] if formatted else vals.tolist())
        out[group] = pd.DataFrame(rows, index=index, columns=labels)
    return out


def statement_frames(ds: Dataset) -> dict[str, pd.DataFrame]:
    labels = ds.view_labels
    frames = {}
    for kind, st in ds.statements.items():
        df = st.to_frame()
        frames[kind] = df[[c for c in labels if c in df.columns]]
    return frames


# --------------------------------------------------------------------------- #
# Excel
# --------------------------------------------------------------------------- #
def build_excel(ds: Dataset) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        for group, df in metric_groups(ds, formatted=False).items():
            df.to_excel(writer, sheet_name=group[:31])
        for kind, df in statement_frames(ds).items():
            df.to_excel(writer, sheet_name=f"BC {STATEMENT_TITLES[kind]}"[:31])
        for sheet in writer.sheets.values():
            sheet.column_dimensions["A"].width = 70
            for col in "BCDEFGHIJKLMNOPQRSTUVWXYZ":
                sheet.column_dimensions[col].width = 13
    return buf.getvalue()


# --------------------------------------------------------------------------- #
# Markdown
# --------------------------------------------------------------------------- #
def _table(headers: list[str], rows: list[list[str]]) -> str:
    esc = lambda s: str(s).replace("|", "/").replace("\n", " ")  # noqa: E731
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    lines += ["| " + " | ".join(esc(c) for c in r) + " |" for r in rows]
    return "\n".join(lines)


def _cards_md(cards: list[Card]) -> str:
    return _table(["Chỉ số", "Giá trị", "Đánh giá", "Ý nghĩa"],
                  [[c.name, c.value, STATUS_TEXT.get(c.status, ""), c.note] for c in cards])


def _finding_md(f: Finding) -> str:
    return f"- **{f.title}** ({STATUS_TEXT.get(f.level, '')}): {f.text}"


def terms_for(ds: Dataset) -> list[Term]:
    bank_group = "10. Riêng ngân hàng"
    return [t for t in TERMS if ds.kind == "bank" or t.group != bank_group]


def build_markdown(ds: Dataset, a: Analysis) -> str:
    L = a.latest_label
    md = [f"# Phân tích báo cáo tài chính: {a.symbol} - {a.company_name}", ""]
    meta = [f"Loại hình: {KIND_NAMES.get(a.kind, a.kind)}"]
    if a.sector:
        meta.append(f"Ngành: {a.sector}")
    meta.append(f"Kỳ mới nhất: {L}")
    meta.append(f"Các quý được xét: {a.window_labels[0]} đến {a.window_labels[-1]} ({len(a.window_labels)} quý)")
    meta.append(f"Ngày lập báo cáo: {date.today().strftime('%d/%m/%Y')}")
    md += ["_" + " | ".join(meta) + "_", ""]

    md += ["## 1. Kết luận nhanh", "", f"**{a.headline}**", ""]
    if a.score is not None:
        md += [f"- Điểm sức khỏe tài chính: **{a.score}/100** ({a.score_label})"]
    md += [f"- Xu hướng (triển vọng theo số liệu): **{a.outlook_label}**", f"  - {a.outlook_text}"]
    md += [f"  - {r}" for r in a.outlook_reasons]
    md += [""]
    if a.pillars:
        md += [_table(["Nhóm đánh giá", "Điểm (0-100)"], [[k, "n/a" if v is None else str(v)] for k, v in a.pillars.items()]), ""]
    if a.summary:
        md += ["### Tóm tắt", ""] + [f"- {s}" for s in a.summary] + [""]

    md += ["## 2. Các chỉ số quan trọng", "", _cards_md(a.cards), ""]
    if a.valuation:
        md += ["### Định giá tham khảo", "", _cards_md(a.valuation), ""]

    md += ["## 3. Phân tích chi tiết", ""]
    for title, findings in a.sections:
        md += [f"### {title}", ""] + [_finding_md(f) for f in findings] + [""]

    md += ["## 4. Điểm mạnh, rủi ro và việc cần theo dõi", ""]
    for title, items in (("Điểm mạnh", a.strengths), ("Rủi ro / cần lưu ý", a.risks), ("Nên theo dõi ở các quý tới", a.watch)):
        md += [f"### {title}", ""] + ([f"- {i}" for i in items] or ["- (không có)"]) + [""]

    md += ["## 5. Số liệu theo quý", "", "_Đơn vị: tỷ đồng, %, lần hoặc ngày như ghi ở từng dòng._", ""]
    for group, df in metric_groups(ds).items():
        md += [f"### {group}", "", _table([""] + list(df.columns), [[idx] + list(row) for idx, row in zip(df.index, df.values.tolist())]), ""]

    md += ["## 6. Lưu ý quan trọng", ""] + [f"- {c}" for c in a.caveats] + [""]

    md += ["## Phụ lục: Giải thích các chỉ số", "", "### Đọc báo cáo tài chính trong 6 bước", ""]
    md += [f"- **{t}**: {d}" for t, d in QUICK_GUIDE] + [""]
    current = ""
    for t in terms_for(ds):
        if t.group != current:
            current = t.group
            md += [f"### {current}", ""]
        md += [f"**{t.name}**", "", f"- Là gì: {t.meaning}"]
        if t.formula:
            md += [f"- Cách tính: {t.formula}"]
        if t.read:
            md += [f"- Cách đọc: {t.read}"]
        if t.caution:
            md += [f"- Lưu ý: {t.caution}"]
        md += [""]
    md += ["---", "_Nguồn dữ liệu: Vietcap IQ (báo cáo tài chính hợp nhất theo quý). Nội dung chỉ mang tính tham khảo, không phải khuyến nghị đầu tư._"]
    return "\n".join(md)
