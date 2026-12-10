#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""맨 아래 한 줄 푸터 · '안내' / '수정·제보' 창 회귀 점검 (두 저장소 공용).

  python3 tools/test_footer_app.py

확인 항목:
  · 1440 / 390 / 320px 에서 푸터가 한 줄로 들어가고 가로 넘침이 없는지, 버튼 터치 영역
  · '안내' 창: 공통 안내(GA4·위치·가격 변동) + 화면별 자료 기준
  · '수정·제보' 창: 구분·탭·장소·내용·연락처, 빈 내용 막기, 전송 성공·실패 표시
  · ESC 로 닫기, 콘솔 오류 0
"""
import functools
import http.server
import json
import os
import socketserver
import threading
import time

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WS = os.path.dirname(ROOT)
PORT = 8271
API = 'https://agent-talk-webapp.onrender.com/api/map-feedback'
IS_GOOD_PRICE = os.path.isdir(os.path.join(ROOT, 'entries'))
SITE = 'good-price-map' if IS_GOOD_PRICE else 'edu-map'
if IS_GOOD_PRICE:
    PAGES = [
        ('할인·맛집', 'index.html', '할인'),
        ('주차', 'parking.html', '주차'),
        ('병원·약국', 'medical.html', '병원·약국'),
        ('응모', 'entries/index.html', '응모'),
        ('혜택', 'benefits/index.html', '혜택'),
    ]
else:
    PAGES = [
        ('학원', 'index.html', '학원'),
        ('주차', 'parking.html', '주차'),
        ('병원·약국', 'medical.html', '병원·약국'),
    ]
fails = []


def check(name, cond, extra=''):
    print(('  OK  ' if cond else ' FAIL ') + name + ('' if cond else '   [%s]' % (extra,)))
    if not cond:
        fails.append(name)


def serve():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=WS)
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(('127.0.0.1', PORT), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def mock_api(page, status=201, body=None):
    payload = body if body is not None else {'ok': True, 'id': 'fb-test0001', 'received_at': '2026-12-10T09:30:00+09:00'}

    def handler(route):
        route.fulfill(status=status, content_type='application/json', body=json.dumps(payload))

    page.route(API, handler)


def main():
    httpd = serve()
    time.sleep(0.4)
    base = 'http://127.0.0.1:%d/%s/' % (PORT, SITE)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
        for label, rel, tab_label in PAGES:
            url = base + rel
            for width, height in ((1440, 900), (390, 844), (320, 720)):
                ctx = browser.new_context(viewport={'width': width, 'height': height},
                                          locale='ko-KR', is_mobile=(width < 700), has_touch=(width < 700))
                page = ctx.new_page()
                errors = []
                page.on('pageerror', lambda e: errors.append('pageerror: ' + str(e)))
                page.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)
                page.goto(url, wait_until='domcontentloaded')
                page.wait_for_timeout(600)
                info = page.evaluate("""() => {
                    const f = document.querySelector('footer.site-footer');
                    if (!f) return null;
                    const inner = f.querySelector('.site-footer-in');
                    const bits = [...inner.children].map(el => el.getBoundingClientRect());
                    const btns = [...f.querySelectorAll('.site-footer-btn')].map(b => {
                        const r = b.getBoundingClientRect();
                        return {w: Math.round(r.width), h: Math.round(r.height), text: b.textContent.trim()};
                    });
                    const tops = bits.map(r => Math.round(r.top));
                    return {
                        text: inner.innerText.replace(/\\s+/g, ' ').trim(),
                        height: Math.round(f.getBoundingClientRect().height),
                        lines: Math.max(...tops) - Math.min(...tops),
                        docScroll: document.documentElement.scrollWidth,
                        docClient: document.documentElement.clientWidth,
                        btns
                    };
                }""")
                tag = '%s %dpx' % (label, width)
                check(tag + ' 푸터 있음', info is not None, info)
                if not info:
                    ctx.close()
                    continue
                check(tag + ' 한 줄(요소 높이차 ≤ 28)', info['lines'] <= 28, info['lines'])
                check(tag + ' 푸터 높이 ≤ 44', info['height'] <= 44, info['height'])
                check(tag + ' 가로 넘침 없음', info['docScroll'] <= info['docClient'], info)
                check(tag + ' 문구 일치', info['text'] == '© 2026 천안·아산 생활지도 · 안내 · 수정·제보', info['text'])
                check(tag + ' 버튼 터치 높이 ≥ 28 · 폭 ≥ 34',
                      all(b['h'] >= 28 and b['w'] >= 34 for b in info['btns']), info['btns'])
                n_wrap = page.evaluate("""() => {
                    const c = document.querySelector('.site-footer-copy');
                    const r = c.getBoundingClientRect();
                    const lh = parseFloat(getComputedStyle(c).lineHeight) || 16;
                    return r.height > lh * 1.7 ? 1 : 0;
                }""")
                check(tag + ' 저작권 문구 줄바꿈 없음', n_wrap == 0, n_wrap)
                if width == 390:
                    check(tag + ' 콘솔 오류 0', not errors, errors[:3])
                ctx.close()

        # ── 창 동작(1440 · 할인·맛집) ────────────────────────────────
        ctx = browser.new_context(viewport={'width': 1440, 'height': 900}, locale='ko-KR')
        page = ctx.new_page()
        errors = []
        page.on('pageerror', lambda e: errors.append('pageerror: ' + str(e)))
        page.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)
        page.goto(base + 'index.html', wait_until='domcontentloaded')
        page.wait_for_timeout(500)

        page.click('footer.site-footer [data-map-footer="guide"]')
        page.wait_for_timeout(250)
        guide = page.inner_text('#siteGuideModal')
        check('안내 창 열림', page.is_visible('#siteGuideModal'))
        for need in ('Google Analytics', '현재 내 위치', '바뀔 수 있습니다'):
            check('안내 창에 ' + need, need in guide, guide[:120])
        page.keyboard.press('Escape')
        page.wait_for_timeout(200)
        check('ESC 로 안내 창 닫힘', page.is_hidden('#siteGuideModal'))

        page.click('footer.site-footer [data-map-footer="feedback"]')
        page.wait_for_timeout(250)
        check('제보 창 열림', page.is_visible('#siteFeedbackModal'))
        fields = page.evaluate("""() => ({
            kind: !!document.querySelector('#siteFeedbackKind'),
            tab: document.querySelector('#siteFeedbackTab') ? document.querySelector('#siteFeedbackTab').value : '',
            place: !!document.querySelector('#siteFeedbackPlace'),
            body: !!document.querySelector('#siteFeedbackBody'),
            contact: !!document.querySelector('#siteFeedbackContact')
        })""")
        check('제보 입력칸 모두 있음', all([fields['kind'], fields['place'], fields['body'], fields['contact']]), fields)
        check('탭 기본값 = 현재 화면(%s)' % PAGES[0][2], fields['tab'] == PAGES[0][2], fields['tab'])

        page.click('#siteFeedbackModal .site-submit')
        page.wait_for_timeout(200)
        status = page.inner_text('#siteFeedbackStatus')
        check('빈 내용은 전송 막고 안내', '2자 이상' in status, status)

        mock_api(page)
        page.fill('#siteFeedbackBody', '이 가게는 지난달에 문을 닫았어요.')
        page.fill('#siteFeedbackPlace', '성성동 ○○국밥')
        page.click('#siteFeedbackModal .site-submit')
        page.wait_for_timeout(600)
        done = page.inner_text('#siteFeedbackModal')
        check('전송 성공 안내', '제보가 접수됐습니다' in done, done[-120:])
        check('접수 번호 표시', 'fb-test0001' in done, done[-120:])
        page.keyboard.press('Escape')
        page.wait_for_timeout(150)

        page.unroute(API)
        mock_api(page, status=500, body={'ok': False})
        page.click('footer.site-footer [data-map-footer="feedback"]')
        page.wait_for_timeout(200)
        page.fill('#siteFeedbackBody', '두 번째 제보입니다.')
        page.click('#siteFeedbackModal .site-submit')
        page.wait_for_timeout(500)
        status = page.inner_text('#siteFeedbackStatus')
        check('서버 오류 시 실패 안내', '다시' in status, status)

        page.unroute(API)
        page.route(API, lambda route: route.abort())
        page.click('#siteFeedbackModal .site-submit')
        page.wait_for_timeout(500)
        status = page.inner_text('#siteFeedbackStatus')
        check('연결 실패 시 안내', '연결' in status or '다시' in status, status)
        real_errors = [e for e in errors if 'Failed to load resource' not in e]
        check('창 동작 중 콘솔 오류 0(의도한 500·중단 제외)', not real_errors, real_errors[:3])
        ctx.close()

        # ── 교육지도 안내 복원(edu-map) ──────────────────────────────
        if not IS_GOOD_PRICE:
            ctx = browser.new_context(viewport={'width': 1440, 'height': 900}, locale='ko-KR')
            page = ctx.new_page()
            page.goto('http://127.0.0.1:%d/edu-map/index.html' % PORT, wait_until='domcontentloaded')
            page.wait_for_timeout(500)
            page.click('footer.site-footer [data-map-footer="guide"]')
            page.wait_for_timeout(250)
            guide = page.inner_text('#siteGuideModal')
            for need in ('나이스 학원교습소 2026.12', '행안부 체육시설업 인허가', '수강료', '운영 여부', '성향 태그'):
                check('교육지도 안내: ' + need, need in guide, guide[:160])
            ctx.close()
        browser.close()
    httpd.shutdown()

    print('\n실패 %d건' % len(fails))
    return 1 if fails else 0


if __name__ == '__main__':
    raise SystemExit(main())
