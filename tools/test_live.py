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
          return {
            title: document.title,
            h1: document.querySelector('h1').innerText,
            tabsTop: t.top, h1Top: h.top, tabsBottom: t.bottom,
            nAll: document.querySelector('#nAll').innerText,
            nStudy: document.querySelector('#nStudy').innerText,
            nSport: document.querySelector('#nSport').innerText,
            nArt: document.querySelector('#nArt').innerText,
            result: document.querySelector('#resultLine').innerText,
            pins: document.querySelectorAll('.leaflet-marker-icon').length,
            sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth,
            nCoord: document.querySelector('#nCoord').innerText,
            nTotalSrc: document.querySelector('#nTotalSrc').innerText,
            mapTiles: document.querySelectorAll('.leaflet-tile-loaded').length,
            glCanvas: document.querySelectorAll('#map .maplibregl-canvas').length
          };
        }""")
        print('1 데스크톱:', json.dumps(st, ensure_ascii=False))
        check(st['title'].startswith('천안·아산 내 아이 교육지도'), '문서 제목')
        check('천안·아산 내 아이 교육지도' in st['h1'].replace('\n', ' '), '히어로 제목')
        check(st['tabsBottom'] <= st['h1Top'] + 1, '분류 탭이 제목 위(최상단)')
        check(st['nAll'] == '3,009' and st['nStudy'] == '1,900' and st['nSport'] == '410' and st['nArt'] == '699', '탭 건수 3,009/1,900/410/699')
        check('3,009곳' in st['result'], f"결과 줄: {st['result']}")
        check(st['sw'] <= st['cw'] + 1, f"가로 넘침 없음 ({st['sw']}/{st['cw']})")
        check(st['pins'] > 0, f"지도 핀 {st['pins']}")
        check(st['mapTiles'] > 0 or st['glCanvas'] > 0, f"지도 바탕 (래스터 타일 {st['mapTiles']} · 벡터 캔버스 {st['glCanvas']})")
        check(st['nCoord'] == '2,953' and st['nTotalSrc'] == '3,009', f"좌표 표기 {st['nCoord']}/{st['nTotalSrc']}")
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
          const mp = document.querySelector('#map').getBoundingClientRect();
          return {tabsBottom: t.bottom, h1Top: h.top, mapTop: mp.top, mapH: mp.height,
                  sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth,
                  pins: document.querySelectorAll('.leaflet-marker-icon').length};
        }""")
        print('2 모바일:', json.dumps(ms, ensure_ascii=False))
        check(ms['tabsBottom'] <= ms['h1Top'] + 1, '모바일: 탭이 제목 위')
        check(ms['sw'] <= ms['cw'] + 1, f"모바일: 가로 넘침 없음 ({ms['sw']}/{ms['cw']})")
        check(ms['pins'] > 0, f"모바일 핀 {ms['pins']}")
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
