"""Lấy dữ liệu báo cáo tài chính theo quý từ API công khai của Vietcap IQ.

Không dùng thư viện vnstock (bản trên PyPI đang bị PyPI cách ly) mà gọi trực tiếp các
endpoint công khai. Danh sách mã/tên công ty lấy từ API công khai của KB Securities.
"""

from __future__ import annotations

import hashlib
import json
import random
import re
import threading
import time
import unicodedata
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

import pandas as pd
import requests

IQ_URL = "https://iq.vietcap.com.vn/api/iq-insight-service/v1"
LIST_URL = "https://kbbuddywts.kbsec.com.vn/iis-server/investment/stock/search/data"
CACHE_DIR = Path(__file__).resolve().parent.parent / ".cache"

DATA_TTL = 6 * 3600
LIST_TTL = 7 * 24 * 3600

SECTIONS = {
    "income": "INCOME_STATEMENT",
    "balance": "BALANCE_SHEET",
    "cashflow": "CASH_FLOW",
}
STATEMENT_TITLES = {
    "income": "Kết quả kinh doanh",
    "balance": "Cân đối kế toán",
    "cashflow": "Lưu chuyển tiền tệ",
}

_IQ_HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Accept": "application/json",
    "Origin": "https://trading.vietcap.com.vn",
    "Referer": "https://trading.vietcap.com.vn/",
}
_throttle_lock = threading.Lock()
_call_times: deque[float] = deque()
_MIN_INTERVAL = 0.05
MAX_CALLS_PER_MINUTE = 90  # tự giới hạn để không gây tải cho nguồn dữ liệu công khai


class DataSourceError(Exception):
    """Lỗi khi lấy dữ liệu; thông điệp đã viết sẵn bằng tiếng Việt."""


# --------------------------------------------------------------------------- #
# Tiện ích chuỗi
# --------------------------------------------------------------------------- #
def strip_accents(text: str) -> str:
    text = text.replace("đ", "d").replace("Đ", "D")
    text = unicodedata.normalize("NFD", text)
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


def strip_html(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = re.sub(r"&nbsp;|&#160;", " ", text)
    text = re.sub(r"&amp;", "&", text)
    return re.sub(r"\s+", " ", text).strip()


# --------------------------------------------------------------------------- #
# Mô hình dữ liệu
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Company:
    symbol: str
    name: str
    name_en: str
    exchange: str

    @property
    def display(self) -> str:
        return f"{self.symbol} - {self.name} ({self.exchange})"


@dataclass(frozen=True)
class Period:
    year: int
    quarter: int
    public_date: str = ""

    @property
    def label(self) -> str:
        return f"Q{self.quarter}/{self.year}"

    @property
    def key(self) -> tuple[int, int]:
        return (self.year, self.quarter)


@dataclass
class Statement:
    kind: str
    periods: list[Period]  # cũ -> mới
    values: dict[str, list[Optional[float]]]  # mã chỉ tiêu -> giá trị theo từng kỳ
    titles: dict[str, str] = field(default_factory=dict)
    levels: dict[str, int] = field(default_factory=dict)
    order: list[str] = field(default_factory=list)

    def series(self, code: str) -> list[Optional[float]]:
        return self.values.get(code, [None] * len(self.periods))

    def to_frame(self, scale: float = 1e9) -> pd.DataFrame:
        """Bảng hiển thị: dòng = chỉ tiêu (theo thứ tự báo cáo), cột = kỳ; đơn vị tỷ đồng."""
        labels = [p.label for p in self.periods]
        rows, index, seen = [], [], set()
        for code in self.order:
            if code in seen or code not in self.values:
                continue
            seen.add(code)
            vals = self.values[code]
            if all(v in (None, 0) for v in vals):
                continue
            indent = "    " * max(self.levels.get(code, 1) - 1, 0)
            index.append(indent + self.titles.get(code, code))
            rows.append([None if v is None else v / scale for v in vals])
        return pd.DataFrame(rows, index=index, columns=labels)


@dataclass
class CompanyInfo:
    symbol: str
    name: str = ""
    sector: str = ""
    type_code: str = "CT"  # CT: doanh nghiệp, NH: ngân hàng, CK: chứng khoán, BH: bảo hiểm
    exchange: str = ""
    price: Optional[float] = None
    market_cap: Optional[float] = None
    listing_date: str = ""
    profile: str = ""
    icb2: str = ""  # mã ngành ICB cấp 2, dùng để tìm công ty cùng ngành
    high_1y: Optional[float] = None
    low_1y: Optional[float] = None


# --------------------------------------------------------------------------- #
# HTTP + cache đĩa
# --------------------------------------------------------------------------- #
def _cache_path(url: str, params: dict, body: Optional[dict] = None) -> Path:
    raw = url + json.dumps(params, sort_keys=True) + (json.dumps(body, sort_keys=True) if body else "")
    return CACHE_DIR / (hashlib.sha1(raw.encode()).hexdigest() + ".json")


def _throttle() -> None:
    """Giãn cách các lệnh gọi và chặn vượt MAX_CALLS_PER_MINUTE trong 60 giây trượt."""
    with _throttle_lock:
        now = time.monotonic()
        while _call_times and now - _call_times[0] > 60:
            _call_times.popleft()
        if len(_call_times) >= MAX_CALLS_PER_MINUTE:
            time.sleep(max(60 - (now - _call_times[0]), 0) + 0.05)
            now = time.monotonic()
            while _call_times and now - _call_times[0] > 60:
                _call_times.popleft()
        if _call_times:
            wait = _MIN_INTERVAL - (now - _call_times[-1])
            if wait > 0:
                time.sleep(wait)
        _call_times.append(time.monotonic())


def _get_json(url: str, params: Optional[dict], ttl: int, force: bool = False,
              headers: Optional[dict] = None, body: Optional[dict] = None):
    """GET (hoặc POST nếu có `body`) trả về JSON, có cache đĩa; lỗi mạng thì dùng tạm bản cache cũ."""
    params = params or {}
    path = _cache_path(url, params, body)
    if not force and path.exists() and time.time() - path.stat().st_mtime < ttl:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass

    last_error: Optional[Exception] = None
    for attempt in range(3):
        _throttle()
        try:
            if body is None:
                resp = requests.get(url, params=params, headers=headers or _IQ_HEADERS, timeout=30)
            else:
                resp = requests.post(url, params=params, json=body, headers=headers or _IQ_HEADERS, timeout=30)
            if resp.status_code == 404:
                return None
            if resp.status_code in (429, 500, 502, 503, 504):
                raise requests.HTTPError(f"HTTP {resp.status_code}")
            resp.raise_for_status()
            data = resp.json()
            try:  # cache đĩa chỉ là tối ưu; không ghi được (ổ chỉ đọc) vẫn trả dữ liệu
                CACHE_DIR.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            except OSError:
                pass
            return data
        except (requests.RequestException, ValueError) as exc:
            last_error = exc
            time.sleep(1.5 * (attempt + 1))
    if path.exists():  # mất mạng thì dùng tạm bản cache cũ
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
    raise DataSourceError(
        "Không kết nối được tới nguồn dữ liệu. Hãy kiểm tra kết nối mạng rồi thử lại "
        f"(chi tiết: {last_error})."
    )


def _iq_data(path: str, params: Optional[dict] = None, force: bool = False):
    payload = _get_json(f"{IQ_URL}{path}", params, DATA_TTL, force)
    if not isinstance(payload, dict) or not payload.get("successful", False):
        return None
    return payload.get("data")


# --------------------------------------------------------------------------- #
# Tìm kiếm công ty
# --------------------------------------------------------------------------- #
# Tên thương hiệu quen thuộc khác với tên pháp nhân trong danh sách niêm yết
_ALIASES = {
    "vinamilk": "VNM", "sua viet nam": "VNM", "vingroup": "VIC", "vinhomes": "VHM",
    "vinfast": "VFS", "masan": "MSN", "techcombank": "TCB", "vietcombank": "VCB",
    "vietinbank": "CTG", "bidv": "BID", "agribank": "AGR", "sacombank": "STB",
    "mb bank": "MBB", "mbbank": "MBB", "vpbank": "VPB", "tpbank": "TPB",
    "hdbank": "HDB", "vib": "VIB", "shb": "SHB", "petrolimex": "PLX",
    "pv gas": "GAS", "pvgas": "GAS", "hoa phat": "HPG", "the gioi di dong": "MWG",
    "mobile world": "MWG", "fpt": "FPT", "bao viet": "BVH", "vietjet": "VJC",
    "vietnam airlines": "HVN", "sabeco": "SAB", "habeco": "BHN",
}
_STOP_WORDS = {"ctcp", "cong", "ty", "co", "phan", "tap", "doan", "tong", "tnhh", "cp", "joint", "stock", "company"}


def load_companies(force: bool = False) -> list[Company]:
    data = _get_json(LIST_URL, {}, LIST_TTL, force, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
    companies = [
        Company(
            symbol=str(x.get("symbol", "")).upper(),
            name=(x.get("name") or x.get("nameEn") or "").strip(),
            name_en=(x.get("nameEn") or "").strip(),
            exchange=x.get("exchange") or "",
        )
        for x in (data or [])
        if x.get("type") == "stock" and x.get("symbol")
    ]
    if not companies:
        raise DataSourceError("Không tải được danh sách công ty niêm yết.")
    return companies


def search_companies(query: str, companies: list[Company], limit: int = 12) -> list[Company]:
    """Tìm theo mã (ưu tiên) hoặc theo tên công ty, không phân biệt dấu/hoa thường."""
    q = re.sub(r"\s+", " ", strip_accents(query).lower().strip())
    if not q:
        return []
    by_symbol = {c.symbol: c for c in companies}
    q_upper = q.upper().replace(" ", "")
    tokens = [t for t in re.split(r"\W+", q) if t]
    scored: list[tuple[float, Company]] = []
    alias_symbol = _ALIASES.get(q)
    for c in companies:
        name = strip_accents(c.name).lower()
        name_en = strip_accents(c.name_en).lower()
        score = 0.0
        if alias_symbol and c.symbol == alias_symbol:
            score = 110
        elif c.symbol == q_upper:
            score = 100
        elif c.symbol.startswith(q_upper):
            score = 80 - len(c.symbol)
        elif q in name or q in name_en:
            score = 60 - len(name) / 100
        elif tokens and all(t in name or t in name_en for t in tokens):
            score = 40
        elif tokens:
            meaningful = [t for t in tokens if t not in _STOP_WORDS]
            if meaningful and all(t in name or t in name_en for t in meaningful):
                score = 30
        if score:
            scored.append((score, c))
    scored.sort(key=lambda s: (-s[0], s[1].symbol))
    results = [c for _, c in scored[:limit]]
    if alias_symbol and alias_symbol in by_symbol and by_symbol[alias_symbol] not in results:
        results.insert(0, by_symbol[alias_symbol])
    return results


# --------------------------------------------------------------------------- #
# Báo cáo tài chính
# --------------------------------------------------------------------------- #
def _require_structure(payload, section: str, symbol: str) -> dict:
    """Phát hiện sớm khi nguồn thay đổi cấu trúc phản hồi để báo lỗi rõ cho người dùng."""
    if payload is None:
        return {}
    if not isinstance(payload, dict) or "quarters" not in payload:
        raise DataSourceError(
            f"Nguồn dữ liệu trả về cấu trúc bất thường cho {SECTIONS.get(section, section)} của {symbol} "
            "(thiếu mục 'quarters'). API chưa có tài liệu chính thức, có thể nguồn đã thay đổi cấu trúc; "
            "hãy thử 'Tải lại dữ liệu mới nhất' hoặc dùng lại sau."
        )
    rows = payload.get("quarters")
    if not isinstance(rows, list):
        raise DataSourceError(
            f"Nguồn dữ liệu trả về cấu trúc bất thường cho {SECTIONS.get(section, section)} của {symbol} "
            "('quarters' không phải danh sách). Có thể nguồn đã thay đổi cấu trúc API; hãy báo lại lỗi này."
        )
    dropped = sum(1 for r in rows if not isinstance(r, dict) or "yearReport" not in r or "lengthReport" not in r)
    kept = [r for r in rows if isinstance(r, dict) and r.get("yearReport") and r.get("lengthReport") in (1, 2, 3, 4)]
    if kept and dropped >= len(rows) * 0.9:
        raise DataSourceError(
            f"Nguồn dữ liệu trả về {len(rows)} dòng nhưng gần như tất cả thiếu 'yearReport'/'lengthReport' "
            f"({SECTIONS.get(section, section)} của {symbol}). Cấu trúc API có thể đã thay đổi; hãy báo lại lỗi này."
        )
    return payload


def _quarter_rows(section_data: Optional[dict]) -> list[dict]:
    rows = (section_data or {}).get("quarters") or []
    rows = [r for r in rows if r.get("yearReport") and r.get("lengthReport") in (1, 2, 3, 4)]
    return sorted(rows, key=lambda r: (r["yearReport"], r["lengthReport"]))


def _build_statement(kind: str, rows: list[dict], periods: list[Period], meta: list[dict]) -> Statement:
    by_key = {(r["yearReport"], r["lengthReport"]): r for r in rows}
    titles, levels, order = {}, {}, []
    for it in meta or []:
        code = it.get("field")
        if not code:
            continue
        if code not in titles:
            order.append(code)
        titles[code] = it.get("titleVi") or it.get("titleEn") or code
        levels[code] = int(it.get("level") or 1)
    values: dict[str, list[Optional[float]]] = {}
    for code in order:
        series = []
        for p in periods:
            r = by_key.get(p.key)
            v = r.get(code) if r else None
            series.append(float(v) if isinstance(v, (int, float)) else None)
        values[code] = series
    return Statement(kind, periods, values, titles, levels, order)


ProgressFn = Callable[[int, int], None]


def fetch_statements(
    symbol: str,
    n_quarters: int,
    force: bool = False,
    progress: Optional[ProgressFn] = None,
) -> dict[str, Statement]:
    """Tải KQKD, CĐKT, LCTT theo quý (giá trị từng quý riêng lẻ) cho `n_quarters` quý gần nhất."""
    symbol = symbol.upper()
    jobs = {kind: (f"/company/{symbol}/financial-statement", {"section": sec}) for kind, sec in SECTIONS.items()}
    meta_path = f"/company/{symbol}/financial-statement/metrics"
    total = len(jobs) + 1
    counter = {"done": 0}
    lock = threading.Lock()

    def run(path: str, params: Optional[dict]):
        data = _iq_data(path, params, force)
        with lock:
            counter["done"] += 1
            if progress:
                progress(counter["done"], total)
        return data

    with ThreadPoolExecutor(max_workers=4) as pool:
        futs = {k: pool.submit(run, p, q) for k, (p, q) in jobs.items()}
        meta_fut = pool.submit(run, meta_path, None)
        raw = {k: f.result() for k, f in futs.items()}
        meta = meta_fut.result() or {}

    if not any(raw.values()):
        raise DataSourceError(f"Không tìm thấy dữ liệu báo cáo tài chính cho mã {symbol}.")

    # Phát hiện sớm khi nguồn thay đổi cấu trúc phản hồi (API không có tài liệu chính thức)
    for kind, sec in SECTIONS.items():
        data = raw.get(kind)
        if data is not None:
            _require_structure(data, sec, symbol)

    rows = {kind: _quarter_rows(raw[kind]) for kind in SECTIONS}
    income_rows = rows["income"] or rows["balance"]
    if not income_rows:
        raise DataSourceError(f"Mã {symbol} chưa có báo cáo tài chính theo quý.")
    keys = sorted({(r["yearReport"], r["lengthReport"]) for r in income_rows})[-n_quarters:]
    date_by_key = {(r["yearReport"], r["lengthReport"]): str(r.get("publicDate") or "")[:10] for r in income_rows}
    periods = [Period(y, q, date_by_key.get((y, q), "")) for y, q in keys]

    return {
        kind: _build_statement(kind, rows[kind], periods, meta.get(sec, []))
        for kind, sec in SECTIONS.items()
    }


def fetch_company_info(symbol: str, force: bool = False) -> CompanyInfo:
    d = _iq_data(f"/company/{symbol.upper()}", None, force) or {}

    def num(key):
        try:
            return float(d[key]) if d.get(key) is not None else None
        except (TypeError, ValueError):
            return None

    return CompanyInfo(
        symbol=symbol.upper(),
        name=d.get("viOrganName") or d.get("enOrganName") or "",
        sector=d.get("sectorVn") or "",
        type_code=d.get("comTypeCode") or ("NH" if d.get("isBank") else "CT"),
        exchange=d.get("comGroupCode") or "",
        price=num("currentPrice"),
        market_cap=num("marketCap"),
        listing_date=str(d.get("listingDate") or "")[:10],
        profile=strip_html(d.get("profile") or "")[:700],
        icb2=str(d.get("icbCodeLv2") or ""),
        high_1y=num("highestPrice1Year"),
        low_1y=num("lowestPrice1Year"),
    )


def fetch_ratio_stats(symbol: str, force: bool = False) -> pd.DataFrame:
    """Chỉ số TTM do nguồn tính sẵn (P/E, P/B, NPL, CAR...) theo quý; cột gồm year, quarter."""
    data = _iq_data(f"/company/{symbol.upper()}/statistics-financial", None, force) or []
    if not isinstance(data, list):  # cấu trúc bất thường -> coi như không có, để phần khác báo cảnh báo
        return pd.DataFrame()
    rows = [r for r in data if isinstance(r, dict) and r.get("ratioType") == "RATIO_TTM" and r.get("yearReport") and r.get("quarter") in (1, 2, 3, 4)]
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows).drop(columns=["year"], errors="ignore").rename(columns={"yearReport": "year"})
    df["year"] = df["year"].astype(int)
    df["quarter"] = df["quarter"].astype(int)
    return df.sort_values(["year", "quarter"]).drop_duplicates(["year", "quarter"], keep="last").reset_index(drop=True)


# --------------------------------------------------------------------------- #
# Giá cổ phiếu và công ty cùng ngành
# --------------------------------------------------------------------------- #
SYMBOLS_URL = "https://trading.vietcap.com.vn/api/price/symbols/getAll"
CHART_URL = "https://trading.vietcap.com.vn/api/chart/OHLCChart/gap-chart"
MAX_PEERS = 40
PEER_COLUMNS = ["roe", "roa", "grossMargin", "afterTaxProfitMargin", "debtToEquity", "currentRatio", "pe", "pb",
                "netInterestMargin", "costToIncome", "npl", "casaRatio"]


def fetch_price_history(symbol: str, days: int = 260, force: bool = False) -> pd.DataFrame:
    """Giá đóng cửa và khối lượng theo ngày (index = ngày). Lỗi hoặc không có dữ liệu -> bảng rỗng."""
    day = int(time.time()) // 86400 * 86400 + 86400  # làm tròn theo ngày để dùng được cache
    body = {"timeFrame": "ONE_DAY", "symbols": [symbol.upper()], "countBack": days, "to": day}
    try:
        data = _get_json(CHART_URL, None, 3600, force, body=body, headers=_IQ_HEADERS)
    except DataSourceError:
        return pd.DataFrame()
    if not isinstance(data, list) or not data or not data[0].get("c"):
        return pd.DataFrame()
    d = data[0]
    idx = pd.to_datetime([int(t) for t in d["t"]], unit="s").normalize()
    return pd.DataFrame({"close": d["c"], "volume": d.get("v", [None] * len(idx))}, index=idx)


def fetch_peer_symbols(symbol: str, icb2: str, limit: int = MAX_PEERS, force: bool = False) -> list[str]:
    """Các mã đang niêm yết (HOSE, HNX) cùng ngành ICB cấp 2; chọn ngẫu nhiên cố định nếu quá nhiều."""
    data = _get_json(SYMBOLS_URL, None, LIST_TTL, force, headers=_IQ_HEADERS) or []
    peers = sorted(
        x["symbol"] for x in data
        if isinstance(x, dict) and x.get("type") == "STOCK" and x.get("board") in ("HSX", "HNX")
        and str(x.get("icbCode2")) == str(icb2) and x.get("symbol") != symbol.upper()
    )
    if len(peers) > limit:
        peers = sorted(random.Random(icb2).sample(peers, limit))
    return peers


def fetch_peer_stats(symbols: list[str], force: bool = False) -> pd.DataFrame:
    """Chỉ số TTM mới nhất của từng mã (dòng = mã). Mã lỗi hoặc thiếu dữ liệu bị bỏ qua."""

    def one(sym: str):
        try:
            df = fetch_ratio_stats(sym, force)
        except DataSourceError:
            return sym, None
        if df.empty:
            return sym, None
        row = df.iloc[-1]
        return sym, {c: row.get(c) for c in PEER_COLUMNS} | {"year": int(row["year"]), "quarter": int(row["quarter"])}

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = dict(pool.map(one, symbols))
    rows = {s: r for s, r in results.items() if r}
    return pd.DataFrame.from_dict(rows, orient="index") if rows else pd.DataFrame()
