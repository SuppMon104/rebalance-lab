#!/usr/bin/env python3
"""
convert_real_data.py
--------------------
raw/ 폴더의 원본 CSV들을 시뮬레이터가 읽는 표준 포맷(date,close)으로 변환해
data/ 폴더에 저장한다. manifest.json 도 자동 생성.

지원하는 입력 (xlsx 또는 csv 모두 허용 — xlsx 는 openpyxl 필요):
  - raw/SPY.{xlsx,csv}, raw/GLD.{xlsx,csv}, raw/IEF.{xlsx,csv}, raw/VNQ.{xlsx,csv}
      : Yahoo Finance 다운로드 (Date, Adj Close, ...) 또는 한국어 datetime 포맷 허용
  - raw/KODEX200.{xlsx,csv}                        : Yahoo Finance (069500.KS)
  - raw/KODEX200_raw.csv                           : KRX-style (일자, 종가, ..., M/D/YY)
  - raw/USDKRW.csv                                 : Yahoo Finance (KRW=X)
  - raw/USDKRW_raw.csv                             : 한은 KRW-per-USD (날짜, 원/미국달러)
  - raw/KTB10Y_yield.csv                           : Investing.com (Date, Price, ...) — yield(%)

출력:
  - data/SPY.csv, data/GLD.csv, data/IEF.csv, data/VNQ.csv, data/KODEX200.csv, data/KTB10Y.csv
  - data/USDKRW.csv
  - data/manifest.json

KTB10Y: 수익률 시계열을 듀레이션 기반으로 가격지수로 환산.
  일별 수익률 ≈ -MD × dY + (이전 yield / 252)
  누적 가격지수 = 이전 지수 × (1 + 일별 수익률)
  기본 MD = 8.2 (10년물 수정 듀레이션 근사) — 필요 시 아래 DURATION 상수 수정.
"""

from __future__ import annotations
import csv
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

try:
    from openpyxl import load_workbook
except ImportError:
    load_workbook = None

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RAW = ROOT / "raw"
DATA = ROOT / "data"

DURATION = 8.2  # 한국 10년 국채 수정 듀레이션 근사

MANIFEST = [
    {
        "ticker": "SPY",
        "name": "미국 주식",
        "description": "미국 대표 대형주 500개 지수 (S&P 500). 배당이 반영된 주가.",
        "currency": "USD",
        "color": "#e8c547",
    },
    {
        "ticker": "KOSPI200",
        "name": "한국 주식",
        "description": "한국 대표 대형주 200개 지수 (KOSPI 200). 배당이 반영된 주가.",
        "currency": "KRW",
        "color": "#5ac8fa",
    },
    {
        "ticker": "VFITX",
        "name": "미국 중기 국채",
        "description": "미국 중기 만기 국채 펀드 (평균 만기 약 5.5년).",
        "currency": "USD",
        "color": "#a78bfa",
    },
    {
        "ticker": "XAU",
        "name": "금",
        "description": "금 자체의 시세 (실물 거래 가격).",
        "currency": "USD",
        "color": "#d4af37",
    },
]


# ------------------------- date utilities -------------------------

_DATE_PATTERNS = [
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%Y.%m.%d",
    "%m/%d/%Y",
    "%m/%d/%y",
    "%d/%m/%Y",
    "%d/%m/%y",
    "%b %d, %Y",   # Investing.com "Apr 17, 2024"
    "%d-%b-%Y",
    "%Y%m%d",
]


def parse_date(s: str) -> str | None:
    """Return ISO yyyy-mm-dd or None if unparseable."""
    if s is None:
        return None
    s = s.strip().strip('"')
    if not s:
        return None
    # Korean locale datetime: "2004. 9. 29 오후 4:00:00" → keep date only
    m = re.match(
        r"^(\d{4})\.\s*(\d{1,2})\.\s*(\d{1,2})(?:\s+(?:오전|오후)\s+\d{1,2}:\d{2}(?::\d{2})?)?\s*$",
        s,
    )
    if m:
        return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    for fmt in _DATE_PATTERNS:
        try:
            d = datetime.strptime(s, fmt)
            # M/D/YY ambiguity: strptime %y treats 00-68 as 2000-2068, 69-99 as 1969-1999
            return d.strftime("%Y-%m-%d")
        except ValueError:
            continue
    # last resort: try fromisoformat
    try:
        return datetime.fromisoformat(s).strftime("%Y-%m-%d")
    except Exception:
        return None


def parse_number(s) -> float | None:
    if s is None:
        return None
    if isinstance(s, (int, float)):
        return float(s)
    s = str(s).strip().replace(",", "")
    # Investing.com sometimes uses thousands separators or trailing %
    s = s.rstrip("%").strip()
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


# ------------------------- CSV readers -------------------------

def read_rows(path: Path) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        # sniff delimiter; fallback to comma
        sample = f.read(4096)
        f.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",\t;|")
        except csv.Error:
            dialect = csv.excel
        reader = csv.DictReader(f, dialect=dialect)
        return [row for row in reader]


def read_xlsx_rows(path: Path) -> list[dict]:
    """Read first sheet of an xlsx as a list of dict rows (header-keyed)."""
    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb.active
    it = ws.iter_rows(values_only=True)
    try:
        header_row = next(it)
    except StopIteration:
        return []
    header = [str(c).strip() if c is not None else "" for c in header_row]
    out: list[dict] = []
    for row in it:
        if not any(c is not None for c in row):
            continue
        rec: dict = {}
        for k, v in zip(header, row):
            if isinstance(v, datetime):
                rec[k] = v.strftime("%Y-%m-%d")
            else:
                rec[k] = v
        out.append(rec)
    return out


def find_col(row: dict, candidates: list[str]) -> str | None:
    # case-insensitive; allow substring match
    keys = {k.lower(): k for k in row.keys() if k is not None}
    for c in candidates:
        c_low = c.lower()
        if c_low in keys:
            return keys[c_low]
    for c in candidates:
        c_low = c.lower()
        for k_low, k in keys.items():
            if c_low in k_low:
                return k
    return None


def canonical(rows: list[dict], date_cols: list[str], value_cols: list[str]) -> list[tuple[str, float]]:
    """Return sorted [(iso_date, value)] pairs."""
    if not rows:
        return []
    first = rows[0]
    date_col = find_col(first, date_cols)
    val_col = find_col(first, value_cols)
    if date_col is None or val_col is None:
        raise RuntimeError(
            f"Column not found. Columns present: {list(first.keys())}"
            f"  (need date in {date_cols}, value in {value_cols})"
        )
    out: list[tuple[str, float]] = []
    for r in rows:
        d = parse_date(r.get(date_col, ""))
        v = parse_number(r.get(val_col, ""))
        if d and v is not None:
            out.append((d, v))
    # Dedupe by date (keep last occurrence to be safe)
    by_date: dict[str, float] = {}
    for d, v in out:
        by_date[d] = v
    return sorted(by_date.items())


# ------------------------- writers -------------------------

def write_close(path: Path, series: list[tuple[str, float]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "close"])
        for d, v in series:
            w.writerow([d, f"{v:.6f}"])


def write_rate(path: Path, series: list[tuple[str, float]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "rate"])
        for d, v in series:
            w.writerow([d, f"{v:.4f}"])


# ------------------------- converters per asset -------------------------

def convert_user_pretrade(src: Path, dst: Path, label: str, date_col: str, value_col: str, is_rate: bool = False) -> bool:
    """사용자가 직접 가공해서 data/ 에 둔 원본(csv 또는 xlsx)을 표준 포맷(date,close 또는 date,rate)으로 변환.

    예) data/SPY_yf_미국주식.csv (날짜, Adj Close_USD, 환율, Adj Close_KRW)
        → data/SPY.csv (date, close — USD 단가)
    """
    if not src.exists():
        return False
    if src.suffix.lower() == ".xlsx":
        if load_workbook is None:
            print(f"[err]  {label}: openpyxl 미설치 — pip install openpyxl ({src.name})")
            return False
        rows = read_xlsx_rows(src)
    else:
        rows = read_rows(src)
    series = canonical(rows, date_cols=[date_col], value_cols=[value_col])
    if not series:
        print(f"[warn] {label}: no rows parsed from {src.name}")
        return False
    if is_rate:
        write_rate(dst, series)
    else:
        write_close(dst, series)
    print(f"[ok]   {label}: {len(series)} rows  {series[0][0]} → {series[-1][0]}  -> {dst.relative_to(ROOT)}  (from {src.name})")
    return True


def convert_yahoo_style(src_base: Path, dst: Path, label: str) -> bool:
    """SPY/GLD/IEF/VNQ/KODEX200: accept .csv or .xlsx input (Date + Adj Close/Close).

    CSV 가 우선 — Yahoo Finance 다운로드(Adj Close 포함)를 정식 소스로 취급.
    xlsx 는 fallback (Google Finance 등 Adj Close 없는 원본용).
    """
    xlsx = src_base.with_suffix(".xlsx")
    csv_p = src_base.with_suffix(".csv")
    if csv_p.exists():
        rows = read_rows(csv_p)
        src_name = csv_p.name
    elif xlsx.exists():
        if load_workbook is None:
            print(f"[err]  {label}: {xlsx.name} 발견했지만 openpyxl 미설치 — pip install openpyxl")
            return False
        rows = read_xlsx_rows(xlsx)
        src_name = xlsx.name
    else:
        return False
    series = canonical(
        rows,
        date_cols=["date", "날짜", "일자"],
        value_cols=["adj close", "close", "종가", "price"],
    )
    if not series:
        print(f"[warn] {label}: no rows parsed from {src_name}")
        return False
    write_close(dst, series)
    print(f"[ok]   {label}: {len(series)} rows  {series[0][0]} → {series[-1][0]}  -> {dst.relative_to(ROOT)}  (from {src_name})")
    return True


def convert_kodex200_krx(src: Path, dst: Path) -> bool:
    """KRX-style KODEX200: 일자, 종가, ..."""
    if not src.exists():
        return False
    rows = read_rows(src)
    series = canonical(
        rows,
        date_cols=["date", "일자", "날짜"],
        value_cols=["close", "종가", "adj close", "price"],
    )
    if not series:
        print(f"[warn] KODEX200 (KRX): no rows parsed from {src.name}")
        return False
    write_close(dst, series)
    print(f"[ok]   KODEX200 (KRX): {len(series)} rows  {series[0][0]} → {series[-1][0]}  -> {dst.relative_to(ROOT)}")
    return True


def convert_usdkrw(raw_dir: Path, dst: Path) -> bool:
    """USD/KRW — prefer Yahoo-style (KRW=X), fall back to Korean rate CSV."""
    candidates = [
        (raw_dir / "USDKRW.csv", ["date"], ["adj close", "close", "price"]),
        (raw_dir / "USDKRW_raw.csv", ["date", "날짜", "일자"], ["rate", "close", "매매기준율", "원/미국달러(매매기준율)", "원/미국달러"]),
    ]
    for src, date_cols, val_cols in candidates:
        if not src.exists():
            continue
        rows = read_rows(src)
        series = canonical(rows, date_cols=date_cols, value_cols=val_cols)
        if series:
            write_rate(dst, series)
            print(f"[ok]   USDKRW: {len(series)} rows  {series[0][0]} → {series[-1][0]}  -> {dst.relative_to(ROOT)}  (from {src.name})")
            return True
    print("[warn] USDKRW: no source file found")
    return False


def convert_ktb10y(raw_dir: Path, dst: Path) -> bool:
    """
    Investing.com 10Y KTB yield -> price index via duration.

    r_t ≈ -MD * (y_t - y_{t-1}) + y_{t-1} / 252
    index_t = index_{t-1} * (1 + r_t),  index_0 = 100
    """
    src = raw_dir / "KTB10Y_yield.csv"
    if not src.exists():
        return False
    rows = read_rows(src)
    series = canonical(
        rows,
        date_cols=["date", "날짜", "일자"],
        value_cols=["price", "close", "종가", "yield", "수익률"],
    )
    if not series:
        print("[warn] KTB10Y: yield CSV had no rows")
        return False
    # Treat value as yield in percent (Investing.com uses e.g. 3.254)
    # Convert to decimal
    decimals = [(d, y / 100.0) for d, y in series]
    index = 100.0
    idx_series: list[tuple[str, float]] = [(decimals[0][0], index)]
    for i in range(1, len(decimals)):
        d_prev, y_prev = decimals[i - 1]
        d_cur, y_cur = decimals[i]
        dy = y_cur - y_prev
        r = -DURATION * dy + y_prev / 252.0
        index *= (1.0 + r)
        idx_series.append((d_cur, index))
    write_close(dst, idx_series)
    print(f"[ok]   KTB10Y: {len(idx_series)} rows  {idx_series[0][0]} → {idx_series[-1][0]}  -> {dst.relative_to(ROOT)}  (MD={DURATION})")
    return True


# ------------------------- manifest -------------------------

def write_manifest(available: set[str]) -> None:
    entries = [m for m in MANIFEST if m["ticker"] in available]
    with open(DATA / "manifest.json", "w", encoding="utf-8") as f:
        json.dump(entries, f, ensure_ascii=False, indent=2)
    print(f"[ok]   manifest.json: {[m['ticker'] for m in entries]}")


# ------------------------- main -------------------------

def main() -> int:
    DATA.mkdir(parents=True, exist_ok=True)
    available: set[str] = set()

    # 1) 사용자가 직접 가공한 데이터 (data/ 에 한국어 파일명) — 우선
    user_sources = [
        ("SPY",      "SPY_yf_미국주식.csv",            "날짜", "Adj Close_USD"),
        ("VFITX",    "VFITX_yf_미국국채.csv",          "날짜", "Adj Close_USD"),
        ("XAU",      "Gold-XAU_USD_Investing.com.csv", "날짜", "USD_종가"),
        ("KOSPI200", "KRX_Kospi200 배당수익률.xlsx",   "날짜", "수정 주가"),
    ]
    for ticker, fname, date_col, val_col in user_sources:
        src = DATA / fname
        dst = DATA / f"{ticker}.csv"
        if convert_user_pretrade(src, dst, ticker, date_col, val_col):
            available.add(ticker)

    # USDKRW — 사용자 xlsx 우선, 없으면 raw/ 폴백
    fx_dst = DATA / "USDKRW.csv"
    fx_src_user = DATA / "환율_ FX(USDKRW).xlsx"
    if not convert_user_pretrade(fx_src_user, fx_dst, "USDKRW", "날짜", "환율", is_rate=True):
        if RAW.exists():
            convert_usdkrw(RAW, fx_dst)

    # 2) raw/ 폴백 — 사용자 데이터가 없는 경우만
    if RAW.exists():
        if "SPY" not in available and convert_yahoo_style(RAW / "SPY", DATA / "SPY.csv", "SPY"):
            available.add("SPY")
        if "KOSPI200" not in available:
            if convert_kodex200_krx(RAW / "KODEX200_raw.csv", DATA / "KOSPI200.csv"):
                available.add("KOSPI200")
            elif convert_yahoo_style(RAW / "KODEX200", DATA / "KOSPI200.csv", "KODEX200 (Yahoo)"):
                available.add("KOSPI200")
        # VFITX, XAU 는 raw/ 폴백 없음 — 사용자가 직접 가공한 data/ 파일로만

    write_manifest(available)

    missing = [m["ticker"] for m in MANIFEST if m["ticker"] not in available]
    if missing:
        print()
        print("⚠  누락된 자산: " + ", ".join(missing))
        print("   data/ 에 다음 원본 파일을 넣고 다시 실행:")
        hints = {
            "SPY":      "data/SPY_yf_미국주식.csv            (Yahoo Finance Adj Close + 환율)",
            "KOSPI200": "data/KRX_Kospi200 배당수익률.xlsx   (KRX 정보데이터시스템 — 배당 재투자 반영)",
            "VFITX":    "data/VFITX_yf_미국국채.csv          (Yahoo Finance Adj Close + 환율)",
            "XAU":      "data/Gold-XAU_USD_Investing.com.csv (Investing.com XAU/USD)",
        }
        for t in missing:
            print(f"     {hints.get(t, t)}")
    if not (DATA / "USDKRW.csv").exists():
        print()
        print("⚠  USDKRW.csv 미생성 — data/환율_ FX(USDKRW).xlsx (서울외국환중개) 필요")
    return 0


if __name__ == "__main__":
    sys.exit(main())
