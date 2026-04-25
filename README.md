# Rebalance Lab

포트폴리오 리밸런싱 전략을 다양하게 실험·비교할 수 있는 정적 웹앱.
서버 없이 `index.html` 하나 + `data/` CSV 만으로 동작하므로 GitHub Pages 무료 호스팅도 가능하다.

🌐 **데모: https://suppmon104.github.io/rebalance-lab/**

## 폴더 구조

```
rebalancer/
├── index.html                  # 앱 본체 (CSS/JS 인라인)
├── README.md                   # 이 문서
├── data/                       # 시뮬레이터가 읽는 CSV (scripts 실행 시 자동 생성)
│   ├── manifest.json           # 현재 사용 가능한 자산 목록
│   ├── KODEX200.csv
│   ├── USDKRW.csv
│   └── (SPY.csv, IEF.csv, GLD.csv, VNQ.csv, KTB10Y.csv — 데이터 준비 후)
├── raw/                        # 외부에서 받은 원본 CSV/XLSX (사용자가 채움)
│   ├── KODEX200_raw.csv        # KRX 1998-
│   ├── USDKRW_raw.csv          # 한은 1996-
│   ├── SPY.{xlsx,csv}          # Yahoo Finance
│   ├── IEF.{xlsx,csv}          # Yahoo Finance
│   ├── GLD.{xlsx,csv}          # Yahoo Finance
│   ├── VNQ.{xlsx,csv}          # Yahoo Finance
│   └── KTB10Y_yield.csv        # Investing.com (yield %)
└── scripts/
    ├── fetch_yahoo.py          # Yahoo Finance 에서 Adj Close 포함 CSV 자동 다운로드
    └── convert_real_data.py    # raw/ → data/ 변환 (날짜 정규화, 듀레이션 환산)
```

## 기본 프리셋

페이지가 열리면 세 개의 비교 전략이 자동으로 얹혀진다:

1. **3분법 · 연간 리밸런싱** — KOSPI200 / SPY / VFITX 각 33.3%, 1년(≈252 영업일)마다 정기 리밸런싱
2. **4분법 · 연간 리밸런싱** — KOSPI200 / SPY / VFITX / XAU 각 25%, 1년(≈252 영업일)마다 정기 리밸런싱
3. **SPY 매수 후 보유 (벤치마크)** — 환오픈 기준 SPY 100%

"단일 자산(미국 주식) vs 3자산 분산 vs 4자산 분산(+ 금)" 의 장기 성과 차이가 한 화면에 드러난다.

필요한 자산 데이터가 없으면 해당 전략은 자동으로 생략된다.

## 지금 준비된 자산 (2000-01-01 ~ 2026-04-24, 26년 일치)

각 자산의 정확한 정의:

- **SPY · S&P 500 ETF (미국 대형주)** — *USD*
  SPDR S&P 500 ETF Trust. 미국 대형주 500개 시가총액 가중. 운용보수 0.0945%/년.
  → Yahoo Finance Adj Close (배당·주식분할 반영). 일별 USDKRW로 KRW 환산.

- **KOSPI 200 지수 (한국 대형주)** — *KRW*
  KRX 정보데이터시스템의 KOSPI 200 종가 + 배당수익률을 합성한 **수정주가지수**.
  ETF가 아니라 지수 — **운용보수 미반영**. KODEX200(0.15%)이나 TIGER200(0.05%) ETF보다 약간 위로 나옴.

- **VFITX · 미국 중기국채 펀드 (평균 만기 ~5.5년)** — *USD*
  Vanguard Intermediate-Term Treasury Fund Investor Shares. **5~10년물 미국 국채를 보유하는 mutual fund, 가중평균 만기 약 5.5년.** 운용보수 0.17%/년.
  → IEF (iShares 7-10Y, 평균 만기 ~7.5년) 와는 듀레이션이 다르므로 변동성이 약 10~15% 작음.

- **XAU · 금 스팟 (XAU/USD)** — *USD*
  Investing.com 발표 XAU/USD OTC 스팟 가격 — **실물 금 자체**.
  ETF가 아니므로 **운용보수 0%** (참고: GLD ETF는 0.40%/년).

- **USD/KRW** — 환율
  서울외국환중개(smbs.biz) 매매기준율. 한국 공식 매매기준율 산출 기관 — 한은 고시 환율과 동일.

⚠ **운용보수 일관성 주의** — KOSPI 200·XAU는 비용 0%, SPY·VFITX는 펀드 비용이 반영됨. 한국주식·금이 약 0.15~0.40%/년 유리하게 나오는 편향이 있음. 절대값보다 전략 간 상대 비교 용도로 활용 권장.

### 데이터 수급 방법

#### A. 자동 수급 (권장) — `fetch_yahoo.py`

```bash
cd rebalancer
pip install yfinance
python3 scripts/fetch_yahoo.py            # SPY, IEF, GLD, VNQ 전부
python3 scripts/fetch_yahoo.py SPY VNQ    # 일부만
```

Yahoo Finance 에서 **Adj Close 포함** 일별 시세를 받아 `raw/{TICKER}.csv` 로 저장한다.
Adj Close 는 배당·주식분할이 반영된 가격이라 장기 총수익 백테스트에 적합 (Google Finance Close 만으로는 배당 재투자가 빠져 리츠·채권 자산이 저평가됨).

#### B. 수동 수급 (Yahoo 계정 없거나 차단된 환경)

| 파일명                          | 링크                                                              |
| ------------------------------- | ----------------------------------------------------------------- |
| `raw/SPY.csv`                   | https://finance.yahoo.com/quote/SPY/history                       |
| `raw/IEF.csv`                   | https://finance.yahoo.com/quote/IEF/history                       |
| `raw/GLD.csv`                   | https://finance.yahoo.com/quote/GLD/history                       |
| `raw/VNQ.csv`                   | https://finance.yahoo.com/quote/VNQ/history                       |
| `raw/KTB10Y_yield.csv`          | https://www.investing.com/rates-bonds/south-korea-10-year-bond-yield-historical-data |

**Time Period: Max**, **Frequency: 1D**, **Apply**, **Download**. 파일명 그대로 `raw/` 에 넣는다.

#### xlsx 도 허용됨 (fallback)

SPY/GLD/IEF/VNQ 는 `.csv` 가 없으면 `.xlsx` 를 시도한다 (`pip install openpyxl` 필요).
CSV 와 xlsx 가 같은 티커에 공존하면 **CSV 가 우선** — Adj Close 를 담는 공식 소스를 기본으로 한다.

Investing.com 은 회원가입 후 데이터 테이블 위의 **Download Data** 버튼을 눌러 받는다. 파일명을 `KTB10Y_yield.csv` 로 바꿔 `raw/` 에 넣는다.

### 변환 실행

```bash
cd rebalancer
pip install openpyxl         # xlsx 원본을 쓸 때만 필요 (CSV 만 쓰면 스킵 가능)
python3 scripts/convert_real_data.py
```

스크립트가 자동으로:
- `raw/` 의 각 CSV를 찾아 날짜를 `YYYY-MM-DD` 로 정규화
- Yahoo 파일은 `Adj Close` 를, KRX 파일은 `종가` 를 사용
- Investing.com 수익률 파일은 **수정 듀레이션 8.2** 기반으로 가격지수로 환산 (`rebalancer/scripts/convert_real_data.py` 상단 `DURATION` 상수에서 조정 가능)
- `data/*.csv` + `data/manifest.json` 자동 생성
- 누락된 자산은 경고와 함께 건너뜀 (부분 실행 지원)

## 실행

```bash
cd rebalancer
python3 -m http.server 8000
```

→ http://localhost:8000 접속

> `file://` 프로토콜에서는 브라우저가 `fetch()` 를 차단하므로 반드시 로컬 서버가 필요. GitHub Pages 배포 시에는 바로 동작한다.

## 주요 기능

- 리밸런싱 방식: 없음(매수후보유) / 주기적 / 임계치 / 하이브리드
- 자산 선택 + 비중 편집, 3분법/4분법/균등분배 프리셋
- 자산 체크박스 변경 시 **시뮬레이션 기간이 선택 자산들의 공통 구간으로 자동 조정** (시작일이 가장 늦은 자산 first date 로 스냅)
- 기간 슬라이더, 거래 비용 조정(0~1%), 원화 기준 시뮬레이션
- 메트릭: CAGR, MDD, Sharpe, 연변동성, 총수익률, 리밸런싱 횟수
- 탭: 포트폴리오 가치 추이 · 낙폭 · 비중 변화 · USD/KRW · 거래 내역
- 여러 전략 동시 비교 (같은 기간·초기자금 기준)

## KTB10Y 환산 공식

Investing.com 은 가격지수가 아니라 **수익률(yield)** 만 제공. 듀레이션 근사로 총수익(Total Return) 가격지수를 만든다:

```
일별 수익률 ≈ -MD × (y_t − y_{t-1}) + y_{t-1} / 252
누적 가격지수 = 이전 지수 × (1 + 일별 수익률),  초기값 = 100
```

- `MD` = 수정 듀레이션 (기본 8.2, 10년물 근사)
- 두 번째 항은 쿠폰 carry 를 단순히 날짜별로 252로 나눠 반영

잔존만기가 다른 국채(5년/3년)로 바꾸고 싶으면 `scripts/convert_real_data.py` 상단의 `DURATION` 값을 조정.

## 자산 확장

`manifest.json` 은 스크립트가 자동 생성하지만, 수동으로 자산을 추가하고 싶다면:
1. `data/<TICKER>.csv` 를 `date,close` 헤더로 추가
2. `data/manifest.json` 에 항목 추가:
   ```json
   { "ticker": "TICKER", "name": "Display Name", "currency": "USD" 또는 "KRW", "color": "#xxxxxx" }
   ```

`currency: "USD"` 인 자산은 시뮬레이션 시 일별 USD/KRW 로 원화 환산 (= 환오픈 기준).

## 한계 / 가정

- 세금(양도세·배당세·환차익세) 미반영
- 슬리피지는 거래비용 % 로만 단순화
- 리밸런싱 시점은 종가 체결 가정
- 배당은 Yahoo Adj Close 에 재투자 반영된 것만 포함 (국내 ETF는 배당 별도 반영 X)
- 환오픈 기준 시뮬레이션이므로 환헤지 상품과는 성과 다름

## 배포

GitHub Pages:
1. `rebalancer/` 를 리포의 루트 또는 `docs/` 로 커밋
2. Settings → Pages → Source 를 해당 폴더로 지정
3. 접근 URL 에서 바로 동작 (추가 설정 불필요)
