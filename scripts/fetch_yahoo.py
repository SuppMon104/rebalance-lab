#!/usr/bin/env python3
"""
fetch_yahoo.py
--------------
Yahoo Finance 에서 자산별 일별 시세(Adj Close 포함)를 내려받아 raw/{TICKER}.csv 에 저장한다.
배당·주식분할이 반영된 Adj Close 가 포함되므로 장기 총수익 백테스트에 적합.

사용:
    pip install yfinance
    python3 scripts/fetch_yahoo.py                # 기본 티커 전체
    python3 scripts/fetch_yahoo.py SPY VNQ         # 일부만

기본 티커: SPY, IEF, GLD, VNQ
KODEX200 은 069500.KS 로 받을 수 있지만 국내 세션의 KRX 원본(이미 raw/KODEX200_raw.csv)이 더 신뢰도 있어 기본에서 제외.
KTB10Y 는 Yahoo 에 없음 — Investing.com 에서 수동 수급.
"""

from __future__ import annotations
import sys
from pathlib import Path

try:
    import yfinance as yf
except ImportError:
    print("yfinance 미설치 — pip install yfinance", file=sys.stderr)
    sys.exit(1)

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RAW = ROOT / "raw"

DEFAULT_TICKERS = ["SPY", "IEF", "GLD", "VNQ"]


def fetch_one(ticker: str) -> bool:
    RAW.mkdir(parents=True, exist_ok=True)
    dst = RAW / f"{ticker}.csv"
    print(f"[...] {ticker} 다운로드 중...", flush=True)
    df = yf.download(
        ticker,
        period="max",
        interval="1d",
        auto_adjust=False,     # Adj Close 와 Close 둘 다 받는다
        progress=False,
        threads=False,
    )
    if df is None or df.empty:
        print(f"[err] {ticker}: 결과 비어있음")
        return False
    # 컬럼 멀티인덱스 정리 (yfinance 1.x 스타일)
    if hasattr(df.columns, "get_level_values") and df.columns.nlevels > 1:
        df.columns = df.columns.get_level_values(0)
    df = df.reset_index()
    # 날짜 컬럼 이름 통일
    date_col = "Date" if "Date" in df.columns else df.columns[0]
    cols = [date_col]
    for c in ("Adj Close", "Close", "Open", "High", "Low", "Volume"):
        if c in df.columns:
            cols.append(c)
    df = df[cols]
    # ISO 날짜로 저장 (convert_real_data.py 의 parse_date 도 처리하지만 통일)
    df[date_col] = df[date_col].dt.strftime("%Y-%m-%d")
    df.to_csv(dst, index=False)
    n = len(df)
    first = df[date_col].iloc[0]
    last = df[date_col].iloc[-1]
    has_adj = "Adj Close" in df.columns
    print(f"[ok]  {ticker}: {n} rows  {first} → {last}  -> raw/{ticker}.csv  (Adj Close {'포함' if has_adj else '없음'})")
    return True


def main() -> int:
    tickers = sys.argv[1:] or DEFAULT_TICKERS
    fails = 0
    for t in tickers:
        try:
            if not fetch_one(t):
                fails += 1
        except Exception as e:
            print(f"[err] {t}: {e}")
            fails += 1
    if fails:
        print(f"\n{fails}개 실패.")
        return 1
    print("\n완료. 이어서 실행:  python3 scripts/convert_real_data.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
