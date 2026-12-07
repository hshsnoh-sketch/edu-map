#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""병원·약국 탭 기능 점검 — 필터·검색·상세·핀 팝업·모바일 배치 (good-price-map v3.14)."""
import functools
import http.server
import os
import socketserver
import threading
import time

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = 8265
PAGE = 'medical.html'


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
            errors = []
            page.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.goto(f'http://127.0.0.1:{PORT}/{PAGE}', wait_until='load')
            page.wait_for_selector('.result-item')
            page.wait_for_timeout(400)

            title = page.locator('h1.unified-page-title').first.inner_text().strip()
            check(title == '천안·아산 병원·약국 지도', f'제목 {title}')
            hero = page.locator('.med-hero .sub').first.inner_text()
            check('휴일·야간 전용' in hero and '평일 낮' in hero, f'히어로 설명(휴일·야간 전용): {hero[:40]}')
            notice = page.locator('.med-notice').first.inner_text()
            check('전화' in notice and '119' in notice, '방문 전 전화·119 안내 문구')
            stats = page.locator('#medStats').inner_text().replace('\n', ' ')
            check('응급실 7' in stats and '달빛어린이 4' in stats and '휴일·야간 병·의원 411' in stats and '97' in stats, f'요약 칩 {stats}')

            total = page.locator('.result-item').count()
            check(total == 518, f'전체 목록 {total}곳')
            first = page.locator('.result-item').first.inner_text().replace('\n', ' | ')
            check('단국대학교병원' in first, f'응급실 우선 정렬: {first[:50]}')

            # 응급실 필터
            page.locator('.chip[data-kind="er"]').click()
            page.wait_for_timeout(700)
            er_rows = page.locator('.result-item').count()
            summary = page.inner_text('#results-summary')
            check(er_rows == 7, f'응급실 필터 {er_rows}곳 · {summary}')
            check('24시간' in page.locator('.result-item').first.inner_text(), '응급실 24시간 표기')

            # 달빛어린이 필터
            page.locator('.chip[data-kind="moonlight"]').click()
            page.wait_for_timeout(700)
            moon_rows = page.locator('.result-item').count()
            names = page.locator('.result-name span').evaluate_all("els => els.map(x => x.innerText)")
            check(moon_rows == 4, f'달빛어린이 필터 {moon_rows}곳 {names}')
            check('두정이진병원' in names and '신도시이진병원' in names, '달빛어린이 4곳 이름 확인')

            # 약국 필터 + 공공심야약국 노출
            page.locator('.chip[data-kind="pharmacy"]').click()
            page.wait_for_timeout(700)
            ph_rows = page.locator('.result-item').count()
            check(ph_rows == 97, f'심야·휴일 약국 필터 {ph_rows}곳')
            page.fill('#medical-search', '천안제일약국')
            page.wait_for_timeout(600)
            found = page.locator('.result-item').count()
            row_text = page.locator('.result-item').first.inner_text()
            check(found == 1 and '심야 22:00' in row_text, f'공공심야약국 검색 {found}건 · {row_text.replace(chr(10), " | ")[:60]}')

            # 휴일·야간 병·의원 필터 (v3.14)
            page.fill('#medical-search', '')
            page.locator('.chip[data-kind="night"]').click()
            page.wait_for_timeout(900)
            night_rows = page.locator('.result-item').count()
            check(night_rows == 411, f'휴일·야간 병·의원 필터 {night_rows}곳')
            night_first = page.locator('.result-item').first.inner_text().replace('\n', ' | ')
            check('일요일' in night_first or '공휴일' in night_first or '~' in night_first, f'휴일·야간 목록 첫 항목 시간: {night_first[:70]}')

            # 진료과목 필터
            options = page.eval_on_selector_all('#medical-specialty option', 'els => els.map(e => e.value)')
            check('소아청소년과' in options and '내과' in options and 'all' in options, f'진료과목 선택지 {len(options)}개')
            page.select_option('#medical-specialty', '소아청소년과')
            page.wait_for_timeout(800)
            peds = page.locator('.result-item').count()
            ped_names = page.locator('.result-name span').evaluate_all('els => els.map(x => x.innerText)')
            check(peds == 14 and all('소아청소년과' in n for n in ped_names), f'소아청소년과 필터 {peds}곳 {ped_names[:3]}')
            page.locator('.result-item').first.click()
            page.wait_for_timeout(1000)
            ped_detail = page.inner_text('#medical-detail')
            check('진료과목' in ped_detail and '소아청소년과' in ped_detail, '휴일·야간 상세에 진료과목 표시')
            check('일요일' in ped_detail or '공휴일' in ped_detail, '휴일·야간 상세에 휴일 진료시간 표시')
            page.select_option('#medical-specialty', 'all')
            page.wait_for_timeout(500)

            # 상세 카드 (공공심야약국으로 되돌려 확인)
            page.locator('.chip[data-kind="pharmacy"]').click()
            page.fill('#medical-search', '천안제일약국')
            page.wait_for_timeout(900)
            page.locator('.result-item').first.click()
            page.wait_for_timeout(1200)
            detail = page.inner_text('#medical-detail')
            check('천안제일약국' in detail and '심야 22:00~익일 01:00' in detail, '상세 운영시간')
            tel = page.locator('#medical-detail a[href^="tel:"]').count()
            naver = page.locator('#medical-detail a', has_text='네이버 지도').count()
            kakao = page.locator('#medical-detail a', has_text='카카오 길찾기').count()
            check(tel == 1 and naver == 1 and kakao == 1, f'상세 버튼 tel={tel} naver={naver} kakao={kakao}')
            popup = page.evaluate("() => { const el = document.querySelector('.leaflet-popup-content'); return el ? el.innerText : ''; }")
            check('천안제일약국' in popup, f'핀 팝업 열림: {popup.replace(chr(10), " | ")[:60]}')
            page.wait_for_timeout(1300)
            still = page.evaluate("() => !!document.querySelector('.leaflet-popup-content')")
            check(still, '고스트 탭 가드 이후에도 팝업 유지')

            # 지역 필터
            page.fill('#medical-search', '')
            page.locator('.chip[data-kind="all"]').click()
            page.wait_for_timeout(400)
            page.locator('.seg-b[data-city="아산시"]').click()
            page.wait_for_timeout(900)
            asan = page.locator('.result-item').count()
            check(asan == 151, f'아산 필터 {asan}곳')

            # 콘솔 오류
            check(not errors, f'콘솔 오류 {len(errors)}건 {errors[:2]}')

            # 모바일 배치: 지도 → 목록
            page.set_viewport_size({'width': 390, 'height': 844})
            page.locator('.seg-b[data-city="all"]').click()
            page.wait_for_timeout(800)
            layout = page.evaluate("""() => {
              const map = document.querySelector('.map-card').getBoundingClientRect();
              const list = document.querySelector('.side-panel').getBoundingClientRect();
              return {mapTop: Math.round(map.top), listTop: Math.round(list.top),
                      sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth,
                      rows: document.querySelectorAll('.result-item').length};
            }""")
            check(layout['mapTop'] < layout['listTop'], f'390px 지도 → 목록 순서 ({layout["mapTop"]} < {layout["listTop"]})')
            check(layout['sw'] <= layout['cw'] + 1, f'390px 가로 넘침 없음 ({layout["sw"]}/{layout["cw"]})')
            page.set_viewport_size({'width': 320, 'height': 740})
            page.wait_for_timeout(400)
            narrow = page.evaluate("() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]")
            check(narrow[0] <= narrow[1] + 1, f'320px 가로 넘침 없음 ({narrow[0]}/{narrow[1]})')
            browser.close()
    finally:
        httpd.shutdown()
        httpd.server_close()

    print('\\n' + ('✓ 전체 통과' if not fails else f'✗ 실패 {len(fails)}건: {fails}'))
    return 1 if fails else 0


if __name__ == '__main__':
    raise SystemExit(main())
