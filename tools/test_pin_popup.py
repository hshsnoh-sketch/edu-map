#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""교육지도 핀 클릭 → 정보창(팝업) 유지 회귀 테스트 (Playwright).

정보창을 마커에 매달면 정보창이 열리며 지도가 autoPan으로 움직일 때
Leaflet.MarkerCluster가 마커를 removeLayer 하면서 팝업까지 닫히는 문제가 있었다(2026-12-04).
정보창을 지도에 직접 띄우도록 바꾼 뒤 아래를 확인한다.

  1) 모바일 390×844(터치) · 데스크톱 1280×900
  2) 핀을 누르고 1초·1.5초 뒤에도 정보창이 열려 있는지
  3) 핀을 누른 직후(300ms) 같은 자리 재탭(모바일 고스트 탭)에도 열려 있는지
  4) 지도 빈 곳을 누르면 닫히는지, 콘솔 오류 0인지

실행: python3 tools/test_pin_popup.py
"""
import functools
import http.server
import os
import socketserver
import sys
import threading

_SYSROOT = '/workspace/tmp/sysroot/usr/lib/x86_64-linux-gnu'
if os.path.isdir(_SYSROOT):
    os.environ['LD_LIBRARY_PATH'] = _SYSROOT + ((':' + os.environ['LD_LIBRARY_PATH']) if os.environ.get('LD_LIBRARY_PATH') else '')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = 8801
SEL = '.pin-wrap'


def serve():
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(('127.0.0.1', PORT), functools.partial(Quiet, directory=ROOT))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def pins(page):
    return page.eval_on_selector_all(SEL, """els => els.map(el => {
        const r = el.getBoundingClientRect();
        const x = r.x + r.width / 2, y = r.y + r.height / 2;
        const top = document.elementFromPoint(x, y);
        return {x: x, y: y, hit: !!top && el.contains(top)};
    })""")


def popup_count(page):
    return page.evaluate("() => document.querySelectorAll('.leaflet-popup').length")


def main():
    from playwright.sync_api import sync_playwright

    httpd = serve()
    fails = []

    def check(name, cond, got=''):
        print(('  OK  ' if cond else ' FAIL ') + name + ('' if cond else f'   [{got}]'))
        if not cond:
            fails.append(name)

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
            for label, w, h, mobile in (('mobile', 390, 844, True), ('desktop', 1280, 900, False)):
                ctx = browser.new_context(viewport={'width': w, 'height': h}, has_touch=mobile,
                                          is_mobile=mobile, locale='ko-KR',
                                          device_scale_factor=2 if mobile else 1)
                page = ctx.new_page()
                errors = []
                page.on('pageerror', lambda e: errors.append(str(e)))
                page.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)
                tag = f'[{label}]'

                def open_page():
                    page.goto(f'http://127.0.0.1:{PORT}/', wait_until='domcontentloaded')
                    page.wait_for_function("() => document.querySelectorAll('.pin-wrap').length > 0", timeout=30000)
                    page.wait_for_timeout(2500)

                def tap(x, y):
                    if mobile:
                        page.touchscreen.tap(x, y)
                    else:
                        page.mouse.click(x, y)

                def first_pin():
                    found = [x for x in pins(page) if x['hit']]
                    return found[0] if found else None

                open_page()
                pin = first_pin()
                check(f'{tag} 핀을 누를 수 있음', pin is not None, 'no visible pin')
                if pin:
                    tap(pin['x'], pin['y'])
                    # 핀을 누른 직후(300ms) 같은 자리 재탭 — 모바일 고스트 탭으로 정보창이 닫히면 안 됩니다.
                    page.wait_for_timeout(300)
                    tap(pin['x'], pin['y'])
                    page.wait_for_timeout(700)
                    mid = popup_count(page)
                    check(f'{tag} 같은 자리 재탭(고스트 탭)에도 정보창 유지', mid >= 1, mid)
                    page.wait_for_timeout(500)
                    late = popup_count(page)
                    check(f'{tag} 핀 탭 1.5초 뒤 정보창 유지', late >= 1, late)
                    check(f'{tag} 정보창에 내용이 보임',
                          len(page.evaluate("() => (document.querySelector('.leaflet-popup-content')||{}).innerText||''").strip()) > 3)

                    # 팝업의 '자세히' → 상세 시트가 열리는지
                    more = page.query_selector('.leaflet-popup-content [data-open]')
                    if more:
                        more.click()
                        page.wait_for_timeout(600)
                        check(f'{tag} 정보창 "자세히" → 상세 시트 열림',
                              page.evaluate("() => !document.getElementById('sheet').hidden"))
                        page.evaluate("() => document.getElementById('sheetClose').click()")
                        page.wait_for_timeout(400)

                    # 지도 빈 곳을 누르면 닫힘(정보창·핀·버튼·범례 제외한 지도 면)
                    empty = page.eval_on_selector('#map', """el => {
                        const r = el.getBoundingClientRect();
                        for (let fy = 0.12; fy <= 0.92; fy += 0.08) {
                            for (let fx = 0.1; fx <= 0.92; fx += 0.08) {
                                const x = r.x + r.width * fx, y = r.y + r.height * fy;
                                const t = document.elementFromPoint(x, y);
                                if (!t) continue;
                                if (t.closest('.leaflet-popup, .leaflet-marker-icon, .pin-wrap, .cluster, button, a, .map-legend, .legend, .leaflet-control')) continue;
                                if (t.closest('#map')) return {x: x, y: y};
                            }
                        }
                        return null;
                    }""")
                    if empty:
                        opened = popup_count(page)
                        tap(empty['x'], empty['y'])
                        page.wait_for_timeout(700)
                        check(f'{tag} 지도 빈 곳을 누르면 정보창이 닫힘',
                              opened >= 1 and popup_count(page) == 0, f'opened={opened} now={popup_count(page)}')

                check(f'{tag} 콘솔 오류 0', len(errors) == 0, errors[:2])
                ctx.close()
            browser.close()
    finally:
        httpd.shutdown()

    print()
    if fails:
        print(f'실패: {len(fails)}')
        for f in fails:
            print('  -', f)
        return 1
    print('전체 통과')
    return 0


if __name__ == '__main__':
    sys.exit(main())
