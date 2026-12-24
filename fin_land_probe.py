"""새 네이버 부동산(fin.land) 점검: 미성1차 한 단지만 열어 형식을 확인한다.

시트·드라이브에는 접속하지 않는다. 일반 창 모드 브라우저를 기본 설정 그대로 쓰며
(접속 정보 위장 없음), 사이트가 403/429로 거절하면 바로 멈춘다.
"""
import asyncio
import json
import os
from urllib.parse import urlsplit

from playwright.async_api import async_playwright

OUT = "probe_out"
URL = "https://new.land.naver.com/complexes/728"
refused = []
saved = []


def outline(v, depth=0):
    """값은 짧게 줄이고 구조만 남긴다."""
    if isinstance(v, dict):
        return {k: outline(x, depth + 1) for k, x in v.items()} if depth < 7 else "{…}"
    if isinstance(v, list):
        return [f"len={len(v)}"] + [outline(x, depth + 1) for x in v[:1]]
    return v[:60] if isinstance(v, str) else v


async def on_response(r):
    p = urlsplit(r.url)
    if not p.hostname or not p.hostname.endswith("land.naver.com"):
        return
    if r.status in (403, 429):
        refused.append(f"{r.status} {p.hostname}{p.path}")
        print("거절", refused[-1])
    api = "api" in p.path
    if api or r.status >= 400 or r.request.resource_type == "document":
        print(f"[상태] {r.status} {r.request.method} {p.hostname}{p.path} 형식={r.headers.get('content-type')}"
              f" 다음주소={(r.headers.get('location') or '')[:120]}")
    if api and r.status >= 400:
        try:
            print("  본문:", (await r.text())[:400])
        except Exception as e:
            print("  본문 못 읽음:", str(e)[:100])
    if "json" not in (r.headers.get("content-type") or ""):
        return
    try:
        data = await r.json()
    except Exception:
        return
    n = len(saved)
    saved.append(p.path)
    print(f"[응답 {n}] {r.status} {r.request.method} {p.path}?{p.query[:200]} 본문={(r.request.post_data or '')[:500]}")
    with open(f"{OUT}/{n:02d}.json", "w", encoding="utf-8") as f:
        json.dump({"url": r.url, "method": r.request.method, "post": r.request.post_data,
                   "status": r.status, "data": data}, f, ensure_ascii=False, indent=1)
    if "article" in p.path.lower() or "error" in str(data)[:200].lower():
        print("  구조:", json.dumps(outline(data), ensure_ascii=False)[:5000])


async def state(page, name):
    text = await page.evaluate("document.body ? document.body.innerText : ''")
    print(f"--- {name}\n주소: {page.url}\n제목: {await page.title()}\n글자: {text[:1500]!r}")
    try:
        await page.screenshot(path=f"{OUT}/{name}.png")
    except Exception as e:
        print("캡처 실패", e)


async def main():
    os.makedirs(OUT, exist_ok=True)
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        try:
            page = await browser.new_page(viewport={"width": 1600, "height": 1000}, locale="ko-KR")
            page.on("response", on_response)
            page.on("requestfailed", lambda q: print("[실패]", q.failure, q.url[:160]) if "land.naver.com" in q.url else None)
            page.on("console", lambda m: print("[콘솔]", m.type, m.text[:300]) if m.type == "error" else None)
            page.on("pageerror", lambda e: print("[화면오류]", str(e)[:300]))
            page.on("framenavigated", lambda f: print("이동:", f.url[:300]) if f == page.main_frame else None)
            resp = await page.goto(URL, wait_until="domcontentloaded", timeout=60000)
            print("첫 응답:", resp.status if resp else None, resp.url if resp else None)
            await page.wait_for_timeout(8000)
            await state(page, "1_open")
            if refused:
                print("사이트가 거절해 멈춥니다."); return
            for role in ("tab", "link", "button"):
                tab = page.get_by_role(role, name="매물", exact=True)
                if await tab.count():
                    print(f"매물 탭({role}) {await tab.count()}개 → 클릭")
                    await tab.first.click(timeout=8000)
                    break
            else:
                print("매물 탭을 찾지 못함"); return
            await page.wait_for_timeout(6000)
            await state(page, "2_articles")
        finally:
            await browser.close()
    print("응답 수", len(saved), "거절", refused)


if __name__ == "__main__":
    asyncio.run(main())
