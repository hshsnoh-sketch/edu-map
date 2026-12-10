#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""천안·아산 내 아이 교육지도 — 라이브(GitHub Pages) 배포 검증.

확인: 라이브 URL 응답, 자산 HTTP 상태, 콘솔 오류 0, 데이터 3,009곳 로드,
      데스크톱/모바일 렌더, 지도 핀, 탭 필터, 스크린샷.
"""
import json, os, sys

_SYSROOT = '/workspace/tmp/sysroot/usr/lib/x86_64-linux-gnu'
if os.path.isdir(_SYSROOT):
    os.environ['LD_LIBRARY_PATH'] = _SYSROOT + ((':' + os.environ['LD_LIBRARY_PATH']) if os.environ.get('LD_LIBRARY_PATH') else '')

BASE = 'https://hshsnoh-sketch.github.io/edu-map/'
SHOTS = '/workspace/screenshots'
errors, bad_assets = [], []


def main():
    os.makedirs(SHOTS, exist_ok=True)
    from playwright.sync_api import sync_playwright
    ok = True

    def check(cond, msg):
        nonlocal ok
        print(('  ✓ ' if cond else '  ✗ ') + msg)
        if not cond:
            ok = False

    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={'width': 1440, 'height': 900}, locale='ko-KR')
        page = ctx.new_page()
        page.on('console', lambda m: errors.append('CONSOLE ' + m.text) if m.type == 'error' else None)
        page.on('pageerror', lambda e: errors.append('PAGEERROR ' + str(e)))

        def on_resp(r):
            if r.url.startswith(BASE):
                if r.status >= 400:
                    bad_assets.append(f'{r.status} {r.url}')
        page.on('response', on_resp)

        resp = page.goto(BASE, wait_until='networkidle')
        print('HTTP', resp.status, resp.url)
        check(resp.status == 200, f'HTTP {resp.status} 200')
        page.wait_for_function("() => document.querySelector('#resultLine') && /3,009|3009/.test(document.querySelector('#resultLine').innerText)", timeout=40000)
        page.wait_for_timeout(1500)

        st = page.evaluate("""() => {
          const t = document.querySelector('#tabs').getBoundingClientRect();
          const h = document.querySelector('h1').getBoundingClientRect();
          const sub = document.querySelector('.sub').getBoundingClientRect();
          const src = document.querySelector('.srcbar').getBoundingClientRect();
          return {
            title: document.title,
            h1: document.querySelector('h1').innerText,
            tabsTop: t.top, h1Top: h.top, tabsBottom: t.bottom,
            subTop: sub.top, srcbarTop: src.top, srcbarBottom: src.bottom,
            controlsTop: document.querySelector('.controls').getBoundingClientRect().top,
            modesBottom: document.querySelector('.modes').getBoundingClientRect().bottom,
            nAll: document.querySelector('#nAll').innerText,
            nStudy: document.querySelector('#nStudy').innerText,
            nSport: document.querySelector('#nSport').innerText,
            nArt: document.querySelector('#nArt').innerText,
            result: document.querySelector('#resultLine').innerText,
            pins: document.querySelectorAll('.leaflet-marker-icon').length,
            seg: [...document.querySelectorAll('#regions .segbtn')].map(b => b.innerText.replace(/\s+/g,' ').trim()),
            segRows: new Set([...document.querySelectorAll('#regions .segbtn')].map(b => Math.round(b.getBoundingClientRect().top))).size,
            dongInSearch: !!document.querySelector('.search-row #dongSelect'),
            sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth,
            mapTiles: document.querySelectorAll('.leaflet-tile-loaded').length,
            glCanvas: document.querySelectorAll('#map .maplibregl-canvas').length
          };
        }""")
        print('1 데스크톱:', json.dumps(st, ensure_ascii=False))
        check(st['title'].startswith('천안·아산 내 아이 교육지도'), '문서 제목')
        check('천안·아산 내 아이 교육지도' in st['h1'].replace('\n', ' '), '히어로 제목')
        # 2026-12-11 v3.20부터 지도 탭 → 공통 제목 → 분류 탭 순서 (test_app.py와 같은 기준)
        check(st['modesBottom'] <= st['h1Top'] + 1 and st['h1Top'] <= st['tabsTop'] + 1, '지도 탭 → 제목 → 분류 탭 순서')
        # 2026-12-11 v3.22: 분류 탭은 '기준' 줄 아래(필터바 바로 위)
        check(st['h1Top'] < st['subTop'] < st['srcbarTop'] < st['tabsTop']
              and st['tabsBottom'] <= st['controlsTop'] + 1,
              f"제목 → 설명 → 기준 → 분류 탭 → 필터바 순서 "
              f"({st['h1Top']:.0f}/{st['subTop']:.0f}/{st['srcbarTop']:.0f}/{st['tabsTop']:.0f}/{st['controlsTop']:.0f})")
        check(6 <= st['tabsTop'] - st['srcbarBottom'] <= 16 and 6 <= st['controlsTop'] - st['tabsBottom'] <= 16,
              f"기준·칩·필터바 사이 간격 ({st['tabsTop'] - st['srcbarBottom']:.0f}px / {st['controlsTop'] - st['tabsBottom']:.0f}px)")
        check(st['nAll'] == '3,009' and st['nStudy'] == '1,900' and st['nSport'] == '410' and st['nArt'] == '699', '탭 건수 3,009/1,900/410/699')
        check('3,009곳' in st['result'], f"결과 줄: {st['result']}")
        check(st['sw'] <= st['cw'] + 1, f"가로 넘침 없음 ({st['sw']}/{st['cw']})")
        check(st['pins'] > 0, f"지도 핀 {st['pins']}")
        check(st['mapTiles'] > 0 or st['glCanvas'] > 0, f"지도 바탕 (래스터 타일 {st['mapTiles']} · 벡터 캔버스 {st['glCanvas']})")
        # 2026-12-11 v3.21: 지역은 혜택 탭과 같은 알약형 세그먼트(1행), 동별 선택은 검색행(2행)
        check(st['seg'] == ['전체 3,009', '천안 서북구 1,479', '천안 동남구 643', '아산 887'] and st['segRows'] == 1,
              f"지역 세그먼트 4칸·건수 {st['seg']}")
        check(st['dongInSearch'], '동별 선택이 검색행에 있음')
        page.screenshot(path=os.path.join(SHOTS, 'edu-map-live-desktop.png'))

        page.click('[data-tab="운동"]')
        page.wait_for_timeout(800)
        r = page.evaluate("() => document.querySelector('#resultLine').innerText")
        check('410곳' in r, f'운동 탭: {r}')
        page.screenshot(path=os.path.join(SHOTS, 'edu-map-live-sport.png'))

        page.click('[data-tab="전체"]')
        page.wait_for_timeout(400)
        page.fill('#q', '태권도')
        page.wait_for_timeout(600)
        r = page.evaluate("() => document.querySelector('#resultLine').innerText")
        check('263곳' in r, f'검색 "태권도": {r}')

        page.fill('#q', '')
        page.wait_for_timeout(400)
        page.click('.card')
        page.wait_for_timeout(500)
        sheet = page.evaluate("() => ({open: !document.querySelector('#sheet').hidden, title: document.querySelector('#sheetTitle').innerText, tags: document.querySelectorAll('#tagPick .tagbtn').length})")
        check(sheet['open'] and bool(sheet['title']) and sheet['tags'] == 9, f"상세 시트: {json.dumps(sheet, ensure_ascii=False)}")
        page.screenshot(path=os.path.join(SHOTS, 'edu-map-live-sheet.png'))
        ctx.close()

        ctx2 = b.new_context(viewport={'width': 390, 'height': 844}, locale='ko-KR', is_mobile=True, has_touch=True)
        m = ctx2.new_page()
        m.on('console', lambda x: errors.append('MOBILE CONSOLE ' + x.text) if x.type == 'error' else None)
        m.on('pageerror', lambda e: errors.append('MOBILE PAGEERROR ' + str(e)))
        m.on('response', on_resp)
        m.goto(BASE, wait_until='networkidle')
        m.wait_for_function("() => /3,009/.test(document.querySelector('#resultLine').innerText)", timeout=40000)
        m.wait_for_timeout(1500)
        ms = m.evaluate("""() => {
          const t = document.querySelector('#tabs').getBoundingClientRect();
          const h = document.querySelector('h1').getBoundingClientRect();
          const sub = document.querySelector('.sub').getBoundingClientRect();
          const src = document.querySelector('.srcbar').getBoundingClientRect();
          const mp = document.querySelector('#map').getBoundingClientRect();
          return {tabsBottom: t.bottom, h1Top: h.top, tabsTop: t.top, mapTop: mp.top, mapH: mp.height,
                  subTop: sub.top, srcbarTop: src.top, srcbarBottom: src.bottom,
                  controlsTop: document.querySelector('.controls').getBoundingClientRect().top,
                  modesBottom: document.querySelector('.modes').getBoundingClientRect().bottom,
                  sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth,
                  pins: document.querySelectorAll('.leaflet-marker-icon').length,
                  segRows: new Set([...document.querySelectorAll('#regions .segbtn')].map(b => Math.round(b.getBoundingClientRect().top))).size,
                  segFits: [...document.querySelectorAll('#regions .segbtn')].every(b => b.scrollWidth <= b.clientWidth + 1),
                  more: !document.querySelector('#subsMore').hidden,
                  mask: getComputedStyle(document.querySelector('#subs')).maskImage};
        }""")
        print('2 모바일:', json.dumps(ms, ensure_ascii=False))
        check(ms['modesBottom'] <= ms['h1Top'] + 1 and ms['h1Top'] <= ms['tabsTop'] + 1, '모바일: 지도 탭 → 제목 → 분류 탭 순서')
        check(ms['h1Top'] < ms['subTop'] < ms['srcbarTop'] < ms['tabsTop']
              and ms['tabsBottom'] <= ms['controlsTop'] + 1,
              f"모바일: 제목 → 설명 → 기준 → 분류 탭 → 필터바 순서 "
              f"({ms['h1Top']:.0f}/{ms['subTop']:.0f}/{ms['srcbarTop']:.0f}/{ms['tabsTop']:.0f}/{ms['controlsTop']:.0f})")
        check(6 <= ms['tabsTop'] - ms['srcbarBottom'] <= 16 and 6 <= ms['controlsTop'] - ms['tabsBottom'] <= 16,
              f"모바일: 기준·칩·필터바 사이 간격 ({ms['tabsTop'] - ms['srcbarBottom']:.0f}px / {ms['controlsTop'] - ms['tabsBottom']:.0f}px)")
        check(ms['sw'] <= ms['cw'] + 1, f"모바일: 가로 넘침 없음 ({ms['sw']}/{ms['cw']})")
        check(ms['pins'] > 0, f"모바일 핀 {ms['pins']}")
        check(ms['segRows'] == 1 and ms['segFits'], '모바일 지역 세그먼트 한 줄·글자 잘림 없음')
        check(ms['mask'] in ('none', '') and ms['more'], "모바일 세부 과목 칩 페이드 없음·'›' 손잡이 표시")
        m.screenshot(path=os.path.join(SHOTS, 'edu-map-live-mobile.png'), full_page=False)
        ctx2.close()
        b.close()

    print('3 자산 실패:', bad_assets if bad_assets else '없음')
    check(not bad_assets, '모든 자산 200')
    print('4 콘솔 오류:', errors if errors else '0건')
    check(not errors, '콘솔 오류 0')
    print('\n' + ('✓ 라이브 전체 통과' if ok else '✗ 실패 항목 있음'))
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
