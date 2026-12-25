"""Danh sách theo dõi: lưu các mã hay xem để mở lại nhanh.

Lưu vào tệp JSON cạnh ứng dụng nên giữ lại khi đóng trình duyệt (khác với session state).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

FILE = Path(__file__).resolve().parent.parent / "watchlist.json"
MAX_ITEMS = 20


@dataclass(frozen=True)
class Watched:
    symbol: str
    name: str


def load() -> list[Watched]:
    try:
        raw = json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if isinstance(raw, list):
        out = []
        for x in raw:
            if isinstance(x, dict) and x.get("symbol"):
                out.append(Watched(str(x["symbol"]).upper(), str(x.get("name") or "")))
        return out
    return []


def save(items: list[Watched]) -> None:
    data = [{"symbol": w.symbol, "name": w.name} for w in items[:MAX_ITEMS]]
    try:  # không ghi được (ổ chỉ đọc) thì bỏ qua, không làm hỏng giao diện
        FILE.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


def add(symbol: str, name: str = "") -> None:
    sym = symbol.upper()
    items = load()
    if not any(w.symbol == sym for w in items):
        items = [Watched(sym, name)] + items
        save(items)


def remove(symbol: str) -> None:
    items = [w for w in load() if w.symbol != symbol.upper()]
    save(items)
