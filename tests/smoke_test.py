#!/usr/bin/env python3
"""
Rebalance Lab 자동 스모크 테스트.
서버가 http://localhost:8000 에 떠있다고 가정.
"""
from __future__ import annotations
import asyncio
import re
import sys
from pathlib import Path
from playwright.async_api import async_playwright, Page

URL = "http://localhost:8000"
SHOT_DIR = Path(__file__).resolve().parent / "shots"
SHOT_DIR.mkdir(exist_ok=True)


class Recorder:
    def __init__(self):
        self.fails: list[str] = []
        self.infos: list[str] = []

    def check(self, cond: bool, msg: str):
        status = "OK  " if cond else "FAIL"
        print(f"  {status} {msg}")
        (self.infos if cond else self.fails).append(msg)


async def wait_loaded(page: Page):
    for _ in range(60):
        t = await page.locator("#data-range").text_content()
        if t and "—" not in t and t.strip():
            # 전략이 최소 1개 렌더될 때까지
            n = await page.locator("#strategies .strategy-card").count()
            if n >= 1:
                return
        await asyncio.sleep(0.15)
    raise RuntimeError("data-range 또는 기본 전략이 로드되지 않음")


async def run(p, rec: Recorder):
    browser = await p.chromium.launch()
    ctx = await browser.new_context(viewport={"width": 1600, "height": 1000})
    page = await ctx.new_page()
    console_errors: list[str] = []
    page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: console_errors.append(str(e)))
    # confirm() 다이얼로그 자동 수락
    page.on("dialog", lambda d: asyncio.create_task(d.accept()))

    print("\n[1] 초기 로드")
    await page.goto(URL)
    await wait_loaded(page)
    badge = (await page.locator("#data-badge").text_content() or "").strip()
    rec.check(badge == "REAL DATA", f"뱃지 = REAL DATA (got {badge!r})")
    n_assets = await page.locator("#asset-list .asset-row").count()
    rec.check(n_assets == 5, f"자산 5개 (SPY/VNQ/KODEX200/IEF/GLD) (got {n_assets})")
    n_str = await page.locator("#strategies .strategy-card").count()
    rec.check(n_str >= 1, f"기본 전략 >= 1 (got {n_str})")
    await page.screenshot(path=str(SHOT_DIR / "01_initial.png"), full_page=True)

    print("\n[2] 기본 차트 렌더")
    has_data = await page.evaluate("""() => {
      const c = Chart.getChart('chart-growth');
      if (!c) return { ok: false, reason: 'no chart' };
      const lens = c.data.datasets.map(s => s.data.length);
      return { ok: lens.length > 0 && lens.every(l => l > 50), lens, n: c.data.datasets.length };
    }""")
    rec.check(has_data.get("ok"), f"growth chart datasets {has_data}")

    print("\n[3] 4분법 프리셋 (KTB10Y 없음 → 3자산 균등)")
    await page.click("#btn-preset-4way")
    await asyncio.sleep(0.3)
    total_txt = (await page.locator("#weight-total").text_content() or "").strip()
    rec.check(re.match(r"(99\.9|100\.00)", total_txt) is not None, f"합계 ≈ 100% (got {total_txt})")
    sel = await page.locator(".asset-row input[type='checkbox']:checked").count()
    rec.check(sel == 3, f"체크 3개 (got {sel})")
    sd = await page.locator("#start-date").input_value()
    ed = await page.locator("#end-date").input_value()
    label = (await page.locator("#data-range").text_content() or "").strip()
    m = re.match(r"(\d{4}-\d{2}-\d{2})\s*→\s*(\d{4}-\d{2}-\d{2})", label)
    if m:
        lmin, lmax = m.group(1), m.group(2)
        rec.check(sd == lmin, f"프리셋 후 시작일 input({sd}) == 헤더 min({lmin})")
        rec.check(ed == lmax, f"프리셋 후 종료일 input({ed}) == 헤더 max({lmax})")
    else:
        rec.check(False, f"data-range 파싱 실패: {label!r}")
    await page.screenshot(path=str(SHOT_DIR / "02_preset_4way.png"), full_page=True)

    print("\n[4] 체크박스 토글 → 날짜 범위 동적 재계산")
    # VNQ 추가 → 공통 시작일은 2004-11-18 (GLD 또는 VNQ 의 first) 로 밀려야
    await page.check(".asset-row input[type='checkbox'][data-ticker='VNQ']")
    await asyncio.sleep(0.3)
    label2 = (await page.locator("#data-range").text_content() or "").strip()
    rec.check("2004" in label2, f"VNQ 추가 후 시작년도=2004 (label: {label2})")
    await page.uncheck(".asset-row input[type='checkbox'][data-ticker='VNQ']")
    await asyncio.sleep(0.2)

    print("\n[5] 균등 분배")
    await page.click("#btn-normalize")
    await asyncio.sleep(0.2)
    total_txt = (await page.locator("#weight-total").text_content() or "").strip()
    rec.check(re.match(r"(99\.9|100\.00)", total_txt) is not None, f"균등분배 합계 (got {total_txt})")

    print("\n[6] 전략 추가")
    before = await page.locator("#strategies .strategy-card").count()
    await page.click("#btn-add-strategy")
    await asyncio.sleep(0.5)
    after = await page.locator("#strategies .strategy-card").count()
    rec.check(after == before + 1, f"전략 +1 (before={before}, after={after})")
    last_name = (await page.locator("#strategies .strategy-card:last-child .strategy-name").text_content() or "").strip()
    rec.check(any(x in last_name for x in ["SPY", "KODEX", "IEF", "자산"]),
              f"신규 전략 이름 (got {last_name!r})")

    print("\n[7] 단일 자산 (GLD 100%)")
    for t in ("SPY", "KODEX200", "IEF", "VNQ"):
        try:
            await page.uncheck(f".asset-row input[type='checkbox'][data-ticker='{t}']")
        except Exception:
            pass
    await page.check(".asset-row input[type='checkbox'][data-ticker='GLD']")
    await asyncio.sleep(0.2)
    await page.click("#btn-normalize")
    await asyncio.sleep(0.2)
    await page.click("#btn-add-strategy")
    await asyncio.sleep(0.5)
    last_name = (await page.locator("#strategies .strategy-card:last-child .strategy-name").text_content() or "").strip()
    rec.check("GLD" in last_name, f"단일 GLD 전략 이름 (got {last_name!r})")
    await page.screenshot(path=str(SHOT_DIR / "03_gld_single.png"), full_page=True)

    print("\n[8] 탭 전환")
    for tab in ("drawdown", "weights", "fx", "log"):
        await page.click(f".tab[data-tab='{tab}']")
        await asyncio.sleep(0.2)
    await page.screenshot(path=str(SHOT_DIR / "04_log_tab.png"), full_page=True)
    chart_states = await page.evaluate("""() => {
      return ['chart-growth', 'chart-drawdown', 'chart-fx'].map(id => {
        const c = Chart.getChart(id);
        return { id, exists: !!c, n: c ? c.data.datasets.length : 0 };
      });
    }""")
    for cs in chart_states:
        rec.check(cs["exists"] and cs["n"] > 0, f"{cs['id']} 렌더 (datasets={cs['n']})")

    print("\n[9] 시작일 수동 변경 → 시뮬레이션 재계산")
    await page.click(".tab[data-tab='growth']")
    await asyncio.sleep(0.2)
    # 5자산 체크 복귀
    for t in ("SPY", "KODEX200", "IEF"):
        await page.check(f".asset-row input[type='checkbox'][data-ticker='{t}']")
    await page.click("#btn-preset-4way")
    await asyncio.sleep(0.3)
    # 시작일을 2015-01-02 로 설정 후 전략 추가
    await page.fill("#start-date", "2015-01-02")
    await page.dispatch_event("#start-date", "change")
    await asyncio.sleep(0.2)
    before = await page.locator("#strategies .strategy-card").count()
    await page.click("#btn-add-strategy")
    await asyncio.sleep(0.5)
    after = await page.locator("#strategies .strategy-card").count()
    rec.check(after == before + 1, "시작일 변경 후 전략 추가 성공")

    print("\n[10] 전체 삭제")
    await page.click("#btn-clear")
    await asyncio.sleep(0.5)
    n_str = await page.locator("#strategies .strategy-card").count()
    rec.check(n_str == 0, f"전체삭제 후 전략 0개 (got {n_str})")

    print("\n[11] 0자산 상태 보호")
    for t in ("SPY", "KODEX200", "IEF", "GLD", "VNQ"):
        try:
            await page.uncheck(f".asset-row input[type='checkbox'][data-ticker='{t}']")
        except Exception:
            pass
    await asyncio.sleep(0.2)
    # 합계 0 에서 전략 추가 시도 — alert 처리
    alert_shown = {"v": False}
    page.on("dialog", lambda d: (alert_shown.update(v=True), asyncio.create_task(d.accept())))
    await page.click("#btn-add-strategy")
    await asyncio.sleep(0.5)
    # 실패든 성공이든 app 이 깨지지 않으면 OK
    still_alive = await page.evaluate("() => !!document.getElementById('data-badge')")
    rec.check(still_alive, "0자산 상태에서도 앱 crash X")
    await page.screenshot(path=str(SHOT_DIR / "05_zero_assets.png"), full_page=True)

    print("\n[12] 콘솔 에러 점검")
    real = [e for e in console_errors if not any(s in e for s in ["favicon", "DevTools", "Download the React"])]
    if real:
        print("  detected errors:")
        for e in real[:8]:
            print(f"    - {e[:220]}")
    rec.check(len(real) == 0, f"콘솔 에러 {len(real)} 건")

    await ctx.close()
    await browser.close()


async def main():
    rec = Recorder()
    async with async_playwright() as p:
        try:
            await run(p, rec)
        except Exception as e:
            rec.check(False, f"EXCEPTION: {e}")
            import traceback
            traceback.print_exc()

    print(f"\n{'='*60}")
    print(f"PASS {len(rec.infos)}   FAIL {len(rec.fails)}")
    if rec.fails:
        print("\n실패:")
        for f in rec.fails:
            print(f"  - {f}")
    print(f"\nshots: {SHOT_DIR}")
    return 0 if not rec.fails else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
