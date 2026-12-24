#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""9탭 통합 상단(제목·부제·탭·폰트·모바일 가로 스크롤) 회귀 점검 — edu-map."""
import functools
import http.server
import os
import socketserver
import threading
import time
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = 8262
PAGES = ['index.html', 'parking.html', 'medical.html']
LABELS = ['할인', '맛집', '학원', '주차', '주유', '병원·약국', '혜택', '응모', '공연·행사']
GPM = 'https://hshsnoh-sketch.github.io/good---price---map/'
EDU = 'https://hshsnoh-sketch.github.io/edu-map/'
ENTRIES = GPM + 'entries/'
EVENTS = GPM + 'events/'
ACTIVE = {'index.html': '학원', 'parking.html': '주차', 'medical.html': '병원·약국'}
# 2026-12-08: PC 6탭 틀 통일 — 상단 히어로 폭 · 좌측 목록/우측 지도
HERO_BOX = {'index.html': '.banner-in', 'parking.html': '.park-hero', 'medical.html': '.med-hero'}
COLUMNS = {'index.html': ('.list-panel', '.map-panel'), 'parking.html': ('.side-panel', '.map-card'), 'medical.html': ('.side-panel', '.map-card')}
# 2026-12-08 v3.13: 지도별 '현재 내 위치' 버튼을 지도 우측 상단 한 자리로 통일
LOCATE = {'index.html': ('#btnLocate', '.map-panel'), 'parking.html': ('#locate-me', '.map-card'),
          'medical.html': ('#locate-me', '.map-card')}
# 페이지별 기대 탭 링크 (할인·맛집은 모드 버튼이라 href 없음)
# 2026-12-11: 주차·병원·약국 탭은 edu-map 안의 구버전 사본이 아니라 다른 저장소의 최신 지도로 보낸다.
LINKED = {'index.html': [GPM, GPM + '?mode=tasty', './', GPM + 'parking.html', GPM + 'fuel.html', GPM + 'medical.html', GPM + 'benefits/', ENTRIES, EVENTS],
          'parking.html': [GPM, GPM + '?mode=tasty', './index.html', './parking.html', GPM + 'fuel.html', GPM + 'medical.html', GPM + 'benefits/', ENTRIES, EVENTS],
          'medical.html': [GPM, GPM + '?mode=tasty', './index.html', GPM + 'parking.html', GPM + 'fuel.html', './medical.html', GPM + 'benefits/', ENTRIES, EVENTS]}

ANALYTICS_HOSTS = ('www.googletagmanager.com', 'www.google-analytics.com',
                   'region1.google-analytics.com', 'analytics.google.com')


def route_request(route):
    """로컬 파일만 실제로 받고, GA4 측정 요청은 빈 응답으로 대신한다.

    외부 요청을 abort하면 브라우저가 net::ERR_FAILED를 콘솔 오류로 남긴다.
    """
    host = urlparse(route.request.url).hostname or ''
    if host in ('127.0.0.1', 'localhost'):
        return route.continue_()
    if host in ANALYTICS_HOSTS:
        return route.fulfill(status=204, body='')
    return route.abort()


def serve():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT)
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(('127.0.0.1', PORT), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def main():
    fails = []
    httpd = serve()
    time.sleep(.25)

    def check(ok, message):
        print(('  OK  ' if ok else ' FAIL ') + message)
        if not ok:
            fails.append(message)

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={'width': 1440, 'height': 900}, locale='ko-KR')
            page.route('**/*', route_request)
            for rel in PAGES:
                page.set_viewport_size({'width': 1440, 'height': 900})
                page.goto(f'http://127.0.0.1:{PORT}/{rel}', wait_until='domcontentloaded')
                page.wait_for_selector('.modes .mode-t')
                labels = page.locator('.modes .mode-t').evaluate_all("els => els.map(x => x.innerText.replace(/\\s+/g,' ').trim())")
                brand = page.locator('.unified-brand-title').first.inner_text().strip()
                date = page.locator('.unified-brand-meta').first.inner_text().strip()
                h1 = page.locator('h1.unified-page-title:visible').first
                font = h1.evaluate("el => getComputedStyle(el).fontSize")
                weight = h1.evaluate("el => getComputedStyle(el).fontWeight")
                css = page.request.get(f'http://127.0.0.1:{PORT}/site.css').status
                hrefs = page.locator('.modes .mode').evaluate_all(
                    "els => els.map(x => x.getAttribute('href')).filter(Boolean)")
                check(labels == LABELS, f'{rel}: 탭 라벨·순서 {labels}')
                check(brand == '천안ㆍ아산 우리동네 한곳에' and date == '2026.12', f'{rel}: 공통 제목·부제 ({brand} / {date})')
                check(font == '34px' and weight == '850', f'{rel}: PC 제목 글꼴 {font}/{weight}')
                check(css == 200, f'{rel}: site.css 로드 (HTTP {css})')
                check(hrefs == LINKED[rel], f'{rel}: 탭 링크 {hrefs}')
                frame = page.evaluate("""(sel) => {
                  const box = document.querySelector(sel).getBoundingClientRect();
                  const h = document.querySelector('h1.unified-page-title');
                  return {left: Math.round(box.left), right: Math.round(box.right),
                          h1h: Math.round(h.getBoundingClientRect().height)};
                }""", HERO_BOX[rel])
                check(frame['left'] == 40 and frame['right'] == 1400,
                      f'{rel}: 상단 히어로 전체 폭 1360 (좌우 {frame["left"]}~{frame["right"]})')
                check(frame['h1h'] <= 46, f'{rel}: 제목 한 줄 ({frame["h1h"]}px)')
                lsel, rsel = COLUMNS[rel]
                lx, rx = page.evaluate("""([l, r]) => [
                  Math.round(document.querySelector(l).getBoundingClientRect().left),
                  Math.round(document.querySelector(r).getBoundingClientRect().left)]""", [lsel, rsel])
                check(lx < rx, f'{rel}: 왼쪽 목록 / 오른쪽 지도 ({lx} < {rx})')
                if rel in LOCATE:
                    lsel, msel = LOCATE[rel]
                    loc = page.evaluate("""([l, m]) => {
                      const el = document.querySelector(l), box = document.querySelector(m);
                      if (!el || !box || !el.offsetParent) return null;
                      const a = el.getBoundingClientRect(), b = box.getBoundingClientRect();
                      const z = document.querySelector('.leaflet-control-zoom');
                      const inter = (x, y) => { if (!y) return 0;
                        const p = y.getBoundingClientRect();
                        return Math.max(0, Math.min(x.right, p.right) - Math.max(x.left, p.left)) *
                               Math.max(0, Math.min(x.bottom, p.bottom) - Math.max(x.top, p.top)); };
                      return {text: el.innerText.trim(), right: Math.round(b.right - a.right),
                              top: Math.round(a.top - b.top), zoom: inter(a, z)};
                    }""", [lsel, msel])
                    check(loc is not None, f'{rel}: 현재 내 위치 버튼 표시')
                    if loc:
                        check(loc['text'] == '현재 내 위치', f'{rel}: 버튼 문구 {loc["text"]}')
                        check(0 <= loc['right'] <= 40 and 0 <= loc['top'] <= 40,
                              f'{rel}: 지도 우측 상단 배치 (우 {loc["right"]}px · 위 {loc["top"]}px)')
                        check(loc['zoom'] == 0,
                              f'{rel}: 확대·축소 버튼과 겹침 없음 (줌 {loc["zoom"]})')
                page.set_viewport_size({'width': 390, 'height': 844})
                page.wait_for_timeout(240)
                m = page.evaluate("""() => {
                  const inEl = document.querySelector('.modes-in');
                  const nav = document.querySelector('.modes');
                  const tabs = [...document.querySelectorAll('.modes .mode')];
                  const on = document.querySelector('.modes .mode.is-on');
                  const view = inEl.getBoundingClientRect();
                  const ob = on ? on.getBoundingClientRect() : null;
                  const next = nav.querySelector('.modes-more.is-next');
                  const shown = (b) => !!(b && !b.hidden && getComputedStyle(b).display !== 'none');
                  const nr = next ? next.getBoundingClientRect() : null;
                  return {
                    sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth,
                    tops: tabs.map(x => Math.round(x.getBoundingClientRect().top)),
                    trunc: tabs.map(x => x.querySelector('.mode-t').scrollWidth - x.querySelector('.mode-t').clientWidth),
                    brandTrunc: document.querySelector('.unified-brand-title').scrollWidth - document.querySelector('.unified-brand-title').clientWidth,
                    h1: getComputedStyle(document.querySelector('h1.unified-page-title')).fontSize,
                    labels: tabs.map(x => x.querySelector('.mode-t').innerText.trim()),
                    onText: on ? on.querySelector('.mode-t').innerText.trim() : null,
                    onVisible: ob ? (ob.left >= view.left - 1 && ob.right <= view.right + 1) : false,
                    stripSw: inEl.scrollWidth, stripCw: inEl.clientWidth, left: Math.round(inEl.scrollLeft),
                    prevShown: shown(nav.querySelector('.modes-more.is-prev')), nextShown: shown(next),
                    handleW: nr ? Math.round(nr.width) : 0,
                    handleRadius: next ? getComputedStyle(next).borderRadius : ''
                  };
                }""")
                check(m['sw'] <= m['cw'] + 1, f'{rel}: 390px 가로 넘침 없음 ({m["sw"]}/{m["cw"]})')
                check(m['brandTrunc'] <= 1 and m['h1'] == '24px', f'{rel}: 390px 제목 잘림 없음·글꼴 ({m["h1"]})')
                check(len(m['labels']) == 9 and len(set(m['tops'])) == 1 and max(m['trunc'], default=0) <= 1,
                      f'{rel}: 390px 아홉 탭 한 줄·잘림 없음 ({len(m["labels"])}개)')
                check(m['stripSw'] > m['stripCw'], f'{rel}: 390px 탭 가로 스크롤 ({m["stripSw"]}>{m["stripCw"]})')
                check(m['onText'] == ACTIVE[rel] and m['onVisible'], f'{rel}: 390px 활성 탭({m["onText"]}) 보임')
                check(m['nextShown'] and m['handleW'] >= 24 and m['handleRadius'] == '50%',
                      f'{rel}: 390px › 손잡이 표시 ({m["handleW"]}px · {m["handleRadius"]})')
                before = m['left']
                page.locator('.modes .modes-more.is-next').click()
                page.wait_for_timeout(750)
                after = page.evaluate("() => Math.round(document.querySelector('.modes-in').scrollLeft)")
                check(after > before, f'{rel}: 탭 손잡이 눌러 스크롤 {before}→{after}')
                check(page.locator('.modes .modes-more.is-prev').is_visible(), f'{rel}: 스크롤 후 ‹ 손잡이 표시')
                page.set_viewport_size({'width': 320, 'height': 740})
                page.wait_for_timeout(240)
                n = page.evaluate("""() => {
                  const inEl = document.querySelector('.modes-in');
                  const tabs = [...document.querySelectorAll('.modes .mode')];
                  const on = document.querySelector('.modes .mode.is-on');
                  const view = inEl.getBoundingClientRect();
                  const ob = on ? on.getBoundingClientRect() : null;
                  return {
                    sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth,
                    tops: tabs.map(x => Math.round(x.getBoundingClientRect().top)),
                    trunc: tabs.map(x => x.querySelector('.mode-t').scrollWidth - x.querySelector('.mode-t').clientWidth),
                    brandTrunc: document.querySelector('.unified-brand-title').scrollWidth - document.querySelector('.unified-brand-title').clientWidth,
                    labels: tabs.map(x => x.querySelector('.mode-t').innerText.trim()),
                    onVisible: ob ? (ob.left >= view.left - 1 && ob.right <= view.right + 1) : false,
                    stripSw: inEl.scrollWidth, stripCw: inEl.clientWidth
                  };
                }""")
                check(n['sw'] <= n['cw'] + 1 and n['brandTrunc'] <= 1, f'{rel}: 320px 가로 넘침·제목 잘림 없음')
                check(len(n['labels']) == 9 and len(set(n['tops'])) == 1 and max(n['trunc'], default=0) <= 1,
                      f'{rel}: 320px 아홉 탭 한 줄·잘림 없음')
                check(n['stripSw'] > n['stripCw'] and n['onVisible'], f'{rel}: 320px 탭 가로 스크롤·활성 탭 보임')
            browser.close()
    finally:
        httpd.shutdown()
        httpd.server_close()

    print('\\n' + ('✓ 전체 통과' if not fails else f'✗ 실패 {len(fails)}건'))
    return 1 if fails else 0


if __name__ == '__main__':
    raise SystemExit(main())
