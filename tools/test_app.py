#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""천안·아산 내 아이 교육지도 — 동작 점검(Playwright).

확인: 탭이 히어로 최상단인지, 분류·지역·검색·정렬 필터, 상세 시트, 성향 태그 저장(localStorage),
      콘솔 오류 0, 가로 넘침 0, 스크린샷 저장.
"""
import json, os, sys, threading, time, http.server, socketserver, functools

# 이 작업 환경의 Chromium은 sysroot 라이브러리가 필요합니다.
_SYSROOT = '/workspace/tmp/sysroot/usr/lib/x86_64-linux-gnu'
if os.path.isdir(_SYSROOT):
    os.environ['LD_LIBRARY_PATH'] = _SYSROOT + ((':' + os.environ['LD_LIBRARY_PATH']) if os.environ.get('LD_LIBRARY_PATH') else '')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = '/workspace/screenshots'
PORT = 8137
DATA = json.load(open(os.path.join(ROOT, 'data', 'edu.json'), encoding='utf-8'))
ITEMS = DATA['items']
META = DATA['meta']
errors = []


def serve():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT)
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(('127.0.0.1', PORT), handler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd


def count_where(fn):
    return sum(1 for i in ITEMS if fn(i))


def main():
    os.makedirs(SHOTS, exist_ok=True)
    httpd = serve()
    time.sleep(0.4)
    from playwright.sync_api import sync_playwright
    base = f'http://127.0.0.1:{PORT}/'
    ok = True

    def check(cond, msg):
        nonlocal ok
        print(('  ✓ ' if cond else '  ✗ ') + msg)
        if not cond:
            ok = False

    with sync_playwright() as p:
        b = p.chromium.launch()
        # ── 데스크톱 ──
        ctx = b.new_context(viewport={'width': 1440, 'height': 900}, locale='ko-KR')
        page = ctx.new_page()
        page.on('console', lambda m: errors.append('CONSOLE ' + m.text) if m.type == 'error' else None)
        page.on('pageerror', lambda e: errors.append('PAGEERROR ' + str(e)))
        page.goto(base, wait_until='networkidle')
        page.wait_for_function("() => document.querySelector('#resultLine') && /3,009|3009/.test(document.querySelector('#resultLine').innerText)", timeout=30000)
        page.wait_for_timeout(1200)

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
            tagsHint: document.querySelector('#tagFilter').innerText,
            modes: [...document.querySelectorAll('.modes .mode')].map(t => t.innerText.replace(/\s+/g, ' ').trim()),
            modeHrefs: [...document.querySelectorAll('.modes .mode')].map(t => t.getAttribute('href')),
            modeCurrent: [...document.querySelectorAll('.modes .mode')].map(t => t.getAttribute('aria-current')),
            modeTops: [...document.querySelectorAll('.modes .mode')].map(t => Math.round(t.getBoundingClientRect().top)),
            modeTrunc: [...document.querySelectorAll('.modes .mode .mode-t')].map(t => t.scrollWidth - t.clientWidth),
            modesTop: document.querySelector('.modes').getBoundingClientRect().top,
            modesBottom: document.querySelector('.modes').getBoundingClientRect().bottom
          };
        }""")
        print('1 데스크톱:', json.dumps(st, ensure_ascii=False))
        check(st['title'].startswith('천안·아산 내 아이 교육지도'), '문서 제목')
        check('천안·아산 내 아이 교육지도' in st['h1'].replace('\n', ' '), '히어로 제목')
        check(st['tabsBottom'] <= st['h1Top'] + 1, '분류 탭이 제목 위(최상단)에 있음')
        GPM = 'https://hshsnoh-sketch.github.io/good---price---map/'
        check(st['modes'] == ['💸 돈아끼는 지도', '🍴 맛있는 지도', '🎓 내 아이 교육지도'],
              f"최상단 3개 지도 탭 순서·라벨: {st['modes']}")
        check(st['modeHrefs'] == [GPM, GPM + '?mode=tasty', './'],
              f"3개 탭 링크 = 돈아끼는/맛있는(?mode=tasty)/교육: {st['modeHrefs']}")
        check(st['modeCurrent'][2] == 'page' and st['modeCurrent'][0] is None, '교육지도 탭이 active')
        check(st['modesBottom'] <= st['tabsTop'] + 1, '3개 지도 탭이 분류 탭보다 위')
        check(len(set(st['modeTops'])) == 1, f"3개 탭 한 줄: {st['modeTops']}")
        check(max(st['modeTrunc']) <= 1, f"3개 탭 글자 잘림 없음: {st['modeTrunc']}")
        check(st['nAll'] == '3,009' and st['nStudy'] == '1,900' and st['nSport'] == '410' and st['nArt'] == '699', '탭 건수 = 3,009/1,900/410/699')
        check(st['sw'] <= st['cw'] + 1, f"가로 넘침 없음 (scrollWidth {st['sw']} / client {st['cw']})")
        check(st['pins'] > 0, f"지도 핀 표시 {st['pins']}")
        page.screenshot(path=os.path.join(SHOTS, 'edu-map-desktop.png'), full_page=False)

        # ── 탭 필터 ──
        page.click('[data-tab="운동"]')
        page.wait_for_timeout(700)
        r = page.evaluate("() => document.querySelector('#resultLine').innerText")
        check('410곳' in r, f'운동 탭 결과: {r}')
        pins_sport = page.evaluate("() => document.querySelectorAll('.leaflet-marker-icon').length")
        check(pins_sport > 0, f'운동 핀 {pins_sport}')

        # ── 지역 필터 ──
        page.click('[data-tab="전체"]')
        page.wait_for_timeout(400)
        page.click('[data-region="아산시"]')
        page.wait_for_timeout(600)
        r = page.evaluate("() => document.querySelector('#resultLine').innerText")
        asan = count_where(lambda i: i['gu'] == '아산시')
        check(f'{asan:,}곳' in r, f'아산시 필터: {r} (기대 {asan:,})')

        # ── 검색 ──
        page.click('[data-region="전체"]')
        page.wait_for_timeout(300)
        page.fill('#q', '태권도')
        page.wait_for_timeout(500)
        r = page.evaluate("() => document.querySelector('#resultLine').innerText")
        n_tkd = count_where(lambda i: '태권도' in ' '.join([i['n'], i['sub'], i['field'], i['series'], i['course'], i['addr']]))
        check(f'{n_tkd:,}곳' in r, f'검색 "태권도": {r} (기대 {n_tkd:,})')

        # ── 정렬 ──
        page.fill('#q', '')
        page.wait_for_timeout(400)
        page.select_option('#sort', 'near')
        page.wait_for_timeout(700)
        near_visible = page.evaluate("() => !document.querySelector('#nearNote').hidden")
        check(near_visible, '가까운 순 기준 안내 표시')

        # ── 상세 시트 + 태그 저장 ──
        page.select_option('#sort', 'name')
        page.wait_for_timeout(300)
        page.click('.card')
        page.wait_for_timeout(400)
        sheet = page.evaluate("""() => ({
          open: !document.querySelector('#sheet').hidden,
          title: document.querySelector('#sheetTitle').innerText,
          tags: document.querySelectorAll('#tagPick .tagbtn').length,
          note: document.querySelector('.tagbox-note').innerText,
          zoom: !!document.querySelector('#actZoom'),
          tel: !!document.querySelector('a[href^="tel:"]'),
          naver: !!document.querySelector('a[href*="map.naver.com"]')
        })""")
        print('2 상세 시트:', json.dumps(sheet, ensure_ascii=False))
        check(sheet['open'] and sheet['title'], '상세 시트 열림')
        check(sheet['tags'] == 9 and sheet['note'].count('아직 집계 전') == 1, '성향 태그 9개 + 집계 전 안내')
        check(sheet['zoom'], '건물 확대(19) 버튼')
        page.click('#tagPick .tagbtn')
        page.wait_for_timeout(300)
        stored = page.evaluate("() => localStorage.getItem('eduMapTags.v1')")
        check(stored and len(json.loads(stored)) == 1, '태그가 localStorage에 저장됨')
        mycount = page.evaluate("() => document.querySelector('#myTagCount').innerText")
        check('1개' in mycount, f'체크 수 표시: {mycount}')
        page.click('#sheetClose')
        page.wait_for_timeout(300)
        tagchip = page.evaluate("() => document.querySelectorAll('#tagFilter .chip--my').length")
        check(tagchip == 1, f'태그 필터 칩 생성 {tagchip}')

        # ── 새로고침 후 유지 ──
        page.reload(wait_until='networkidle')
        page.wait_for_function("() => /3,009/.test(document.querySelector('#resultLine').innerText)", timeout=30000)
        page.wait_for_timeout(600)
        persisted = page.evaluate("() => ({chips: document.querySelectorAll('#tagFilter .chip--my').length, store: Object.keys(JSON.parse(localStorage.getItem('eduMapTags.v1')||'{}')).length})")
        check(persisted['chips'] == 1 and persisted['store'] == 1, '새로고침 후 태그 유지')

        # 태그 필터 적용
        page.click('#tagFilter .chip--my')
        page.wait_for_timeout(500)
        r = page.evaluate("() => document.querySelector('#resultLine').innerText")
        check('1곳' in r, f'태그 필터 적용: {r}')
        ctx.close()

        # ── 모바일 ──
        ctx2 = b.new_context(viewport={'width': 390, 'height': 844}, locale='ko-KR', is_mobile=True, has_touch=True)
        m = ctx2.new_page()
        m.on('console', lambda x: errors.append('MOBILE CONSOLE ' + x.text) if x.type == 'error' else None)
        m.on('pageerror', lambda e: errors.append('MOBILE PAGEERROR ' + str(e)))
        m.goto(base, wait_until='networkidle')
        m.wait_for_function("() => /3,009/.test(document.querySelector('#resultLine').innerText)", timeout=30000)
        m.wait_for_timeout(1200)
        ms = m.evaluate("""() => {
          const t = document.querySelector('#tabs').getBoundingClientRect();
          const h = document.querySelector('h1').getBoundingClientRect();
          const mp = document.querySelector('#map').getBoundingClientRect();
          const tabs = document.querySelector('#tabs').getBoundingClientRect();
          const tabsAll = [...document.querySelectorAll('.modes .mode')];
          return {tabsBottom: t.bottom, h1Top: h.top, mapTop: mp.top, mapH: mp.height,
                  sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth,
                  pins: document.querySelectorAll('.leaflet-marker-icon').length,
                  catTop: tabs.top,
                  modeTops: tabsAll.map(x => Math.round(x.getBoundingClientRect().top)),
                  modeRight: Math.round(tabsAll[tabsAll.length - 1].getBoundingClientRect().right),
                  modeTrunc: [...document.querySelectorAll('.modes .mode .mode-t')].map(x => x.scrollWidth - x.clientWidth),
                  modeBarOverflow: document.querySelector('.modes').scrollWidth - document.querySelector('.modes').clientWidth};
        }""")
        print('3 모바일:', json.dumps(ms, ensure_ascii=False))
        check(ms['tabsBottom'] <= ms['h1Top'] + 1, '모바일: 탭이 제목 위')
        check(len(set(ms['modeTops'])) == 1, f"모바일: 3개 지도 탭 한 줄: {ms['modeTops']}")
        check(max(ms['modeTrunc']) <= 1, f"모바일: 3개 지도 탭 글자 잘림 없음: {ms['modeTrunc']}")
        check(ms['modeRight'] <= ms['cw'] + 1 and ms['modeBarOverflow'] <= 1,
              f"모바일: 3개 지도 탭이 화면 안: right {ms['modeRight']} / overflow {ms['modeBarOverflow']}")
        check(ms['catTop'] >= ms['modeTops'][0], '모바일: 분류 탭이 3개 지도 탭 아래')
        check(ms['sw'] <= ms['cw'] + 1, f"모바일: 가로 넘침 없음 ({ms['sw']}/{ms['cw']})")
        check(ms['mapH'] >= 280, f"모바일 지도 높이 {ms['mapH']:.0f}px")
        m.screenshot(path=os.path.join(SHOTS, 'edu-map-mobile.png'), full_page=False)

        # 모바일에서 시트 열기
        m.click('.card')
        m.wait_for_timeout(400)
        sheet_m = m.evaluate("() => !document.querySelector('#sheet').hidden")
        check(sheet_m, '모바일 상세 시트 열림')
        m.screenshot(path=os.path.join(SHOTS, 'edu-map-mobile-sheet.png'), full_page=False)
        ctx2.close()
        b.close()

    httpd.shutdown()
    check(not errors, '콘솔 오류 0' + ('' if not errors else ' → ' + ' | '.join(errors[:3])))
    print('\n' + ('✓ 전체 통과' if ok else '✗ 실패 항목 있음'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
