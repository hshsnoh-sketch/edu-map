#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""편한 주차지도 브라우저 회귀 테스트 (v3.11: 천안 55 · 아산 26 · 운영자 확인 1)."""
import json
import os
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = json.load(open(os.path.join(ROOT, 'data', 'parking_cheonansi.json'), encoding='utf-8'))
ITEMS = DATA['items']
TOTAL = len(ITEMS)
WITH_COORDS = [r for r in ITEMS if r.get('lat') is not None and r.get('lng') is not None]
ASAN = [r for r in ITEMS if r.get('region') == '아산' and str(r['id']).startswith('asan-public')]
ERRORS = []
FAILS = []
MAP_INSTRUMENT = """document.addEventListener('DOMContentLoaded',()=>{
  if(!window.L)return;const factory=window.L.map;
  window.L.map=function(...args){const map=factory.apply(this,args);window.__parkingMap=map;return map;};
},{once:true});"""
MAP_READY = """() => {
  const map=window.__parkingMap;if(!map)return false;
  const layer=Object.values(map._layers).find(x=>x._glMap);
  if(layer)return layer._glMap.isStyleLoaded()&&layer._glMap.isSourceLoaded('openmaptiles');
  return document.querySelectorAll('.leaflet-tile-loaded').length>0;
}"""


def wait_for_map_tiles(page, label):
    try:
        page.wait_for_function(MAP_READY, timeout=30000)
        page.wait_for_timeout(750)
        print('  ✓ ' + label)
        return True
    except Exception as exc:
        print(f'  ! {label} — 외부 타일 응답 지연으로 캡처 생략 ({type(exc).__name__})')
        return False


def serve():
    handler = lambda *args, **kwargs: SimpleHTTPRequestHandler(*args, directory=ROOT, **kwargs)
    server = ThreadingHTTPServer(('127.0.0.1', 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def main():
    from playwright.sync_api import sync_playwright

    server = serve()
    base = f'http://127.0.0.1:{server.server_address[1]}/parking.html'
    shots = os.environ.get('PARKING_SCREENSHOT_DIR')
    if shots:
        os.makedirs(shots, exist_ok=True)

    def check(label, ok, detail=''):
        print(('  ✓ ' if ok else '  ✗ ') + label + (f' — {detail}' if detail else ''))
        if not ok:
            FAILS.append(label)

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            context = browser.new_context(viewport={'width': 1440, 'height': 1000}, locale='ko-KR')
            page = context.new_page()
            page.add_init_script(MAP_INSTRUMENT)
            page.on('console', lambda msg: ERRORS.append('console: ' + msg.text) if msg.type == 'error' else None)
            page.on('pageerror', lambda exc: ERRORS.append('pageerror: ' + str(exc)))
            page.goto(base, wait_until='domcontentloaded')
            page.wait_for_function(f"() => document.querySelectorAll('#result-list .result-item').length === {TOTAL}", timeout=30000)
            desktop_tiles_ready = wait_for_map_tiles(page, 'PC Warm Sage 벡터 타일·한글 지명 렌더 완료')

            labels = page.locator('.modes .mode-t').evaluate_all("els => els.map(x => x.innerText.replace(/\\s+/g,' ').trim())")
            tops = page.locator('.modes .mode').evaluate_all("els => els.map(x => Math.round(x.getBoundingClientRect().top))")
            widths = page.evaluate('() => ({scroll:document.documentElement.scrollWidth, client:document.documentElement.clientWidth})')
            check('상단 지도 탭 9개 및 순서', labels == ['할인', '맛집', '학원', '주차', '주유', '병원·약국', '혜택', '응모', '공연·행사'], str(labels))
            check('상단 아홉 탭 한 줄·화면 넘침 없음', len(tops) == 9 and len(set(tops)) == 1 and widths['scroll'] <= widths['client'] + 1, f'top={tops}, width={widths}')
            check('공통 제목·부제 표시', page.locator('.unified-brand-title').inner_text().strip() == '천안ㆍ아산 우리동네 한곳에'
                  and page.locator('.unified-brand-meta').inner_text().strip() == '2026.12')
            check('전체 레코드 렌더링(천안 55 + 아산 26 + 운영자 확인 1)', TOTAL == 82 and page.locator('#result-list .result-item').count() == TOTAL)
            cluster_pins = page.evaluate("() => [...Object.values(window.__parkingMap._layers)].filter(x=>x._topClusterLevel)[0]?._topClusterLevel.getAllChildMarkers().length")
            check('좌표 확인 시설만 지도 핀 표시', len(WITH_COORDS) == 56
                  and page.locator('.leaflet-container').count() == 1 and cluster_pins == len(WITH_COORDS),
                  f"기대 {len(WITH_COORDS)}, 클러스터 마커={cluster_pins}")
            check('아산 미확인 좌표는 목록에 표시', all(page.locator(f'#result-list .result-item[data-id="{r["id"]}"]').count() == 1 for r in ASAN))
            check('아산 26곳 모두 좌표 없음(핀 날조 없음)', len(ASAN) == 26 and all(r.get('lat') is None and r.get('lng') is None for r in ASAN))
            check('화면에 시설 수 배지·헤더 없음',
                  page.locator('#results-count, #list-count, .results-count').count() == 0
                  and '82곳 표시' not in page.locator('body').inner_text() and '82개 시설' not in page.locator('body').inner_text())

            paid_items = [row for row in ITEMS if row['priceType'] == '유료']
            matched_fees = [row for row in paid_items if row.get('feeInfo', {}).get('status') == 'confirmed']
            unmatched_fees = [row for row in paid_items if row.get('feeInfo', {}).get('status') == 'unmatched']
            check('천안 유료 11곳 중 7곳 요금표 매칭·4곳 미매칭',
                  sum(1 for r in paid_items if r.get('region') == '천안') == 11
                  and sum(1 for r in paid_items if r.get('region') == '천안' and r['feeInfo'].get('status') == 'confirmed') == 7
                  and sum(1 for r in paid_items if r.get('region') == '천안' and r['feeInfo'].get('status') == 'unmatched') == 4,
                  f'유료 {len(paid_items)}, 확인 {len(matched_fees)}, 미매칭 {len(unmatched_fees)}')
            check('미매칭 시설에 추정 금액 없음', all(
                row['feeInfo']['hourlyFee'] == row['feeInfo']['dailyFee'] == row['feeInfo']['monthlyFee'] == '공식 자료에 미기재'
                for row in unmatched_fees if row.get('region') == '천안'))
            check('공식 요금 출처 링크 표시', 'https://www.cauc.or.kr/_parking/main.asp?no=2' in page.locator('body').inner_html()
                  and 'https://parking.cauc.or.kr/views/parkinglot/fee/fee.html' in page.locator('body').inner_html())

            free_expected = sum(1 for row in ITEMS if row['priceType'] in ('무료', '혼합'))
            page.click('[data-filter="free"]')
            page.wait_for_function(f"() => document.querySelectorAll('#result-list .result-item').length === {free_expected}")
            check('무료 필터', page.locator('#result-list .result-item').count() == free_expected, f'기대 {free_expected}')
            page.click('[data-filter="paid"]')
            page.wait_for_function(f"() => document.querySelectorAll('#result-list .result-item').length === {TOTAL}")
            check('무료·유료 동시 선택은 합집합', page.locator('#result-list .result-item').count() == TOTAL, f'기대 {TOTAL}')
            page.click('[data-filter="free"]')
            page.click('[data-filter="paid"]')
            page.wait_for_function(f"() => document.querySelectorAll('#result-list .result-item').length === {TOTAL}")

            ev_expected = sum(1 for row in ITEMS if row.get('evStationConfirmed'))
            page.click('[data-filter="ev"]')
            page.wait_for_function(f"() => document.querySelectorAll('#result-list .result-item').length === {ev_expected}")
            check('전기차충전소 필터(확인된 12곳)', page.locator('#result-list .result-item').count() == ev_expected, f'기대 {ev_expected}')
            check('전기차 필터 선택 시 충전기 종류 하위필터 노출', page.locator('#charger-subfilters').is_visible())
            rapid_expected = sum(1 for row in ITEMS if any(c.get('type') == '급속' for c in (row.get('evChargers') or [])))
            page.click('[data-filter="charger:급속"]')
            page.wait_for_function(f"() => document.querySelectorAll('#result-list .result-item').length === {rapid_expected}")
            check('급속 하위 필터', page.locator('#result-list .result-item').count() == rapid_expected, f'기대 {rapid_expected}')
            page.click('[data-filter="charger:급속"]')
            page.click('[data-filter="ev"]')
            page.wait_for_function(f"() => document.querySelectorAll('#result-list .result-item').length === {TOTAL}")

            page.click('#clear-filters')
            page.wait_for_timeout(200)
            search_name = ITEMS[0]['name']
            page.fill('#parking-search', search_name)
            page.wait_for_timeout(250)
            search_count = page.locator('#result-list .result-item').count()
            check('주차장 이름 검색', search_count > 0 and all(search_name in x for x in page.locator('.result-name').all_text_contents()), f'결과 {search_count}')
            page.fill('#parking-search', '')
            page.wait_for_timeout(200)

            page.locator('#result-list .result-item[data-id="cheon-an-001"]').evaluate('(el) => el.click()')
            fee_text = page.locator('#parking-detail .fee-panel').inner_text()
            check('불당 제1의 1급지 구간·1일·월 요금 표시', '최초 30분 무료' in fee_text and '10,000원 / 24시간' in fee_text and '80,000원 / 월 정기권' in fee_text, fee_text)
            check('이용 제한 원자료 값 표기', '있음 (원자료 값 8)' in page.locator('#parking-detail').inner_text())
            if shots and desktop_tiles_ready:
                page.wait_for_timeout(700)
                page.screenshot(path=os.path.join(shots, 'parking-fee-desktop.png'), full_page=True)

            page.locator('#result-list .result-item[data-id="cheon-an-002"]').evaluate('(el) => el.click()')
            page.wait_for_function("() => document.querySelector('#parking-detail h2')?.innerText === '불당 제5공영주차장'")
            unmatched_text = page.locator('#parking-detail .fee-panel').inner_text()
            check('주소 미일치 시설은 금액 없이 미매칭 사유 표시', '공식 구역 미매칭' in unmatched_text and '공식 자료에 미기재' in unmatched_text and '10,000원' not in unmatched_text)
            page.locator('#result-list .result-item[data-id="cheon-an-007"]').evaluate('(el) => el.click()')
            page.wait_for_function("() => document.querySelector('#parking-detail h2')?.innerText === '신부 제4공영주차장'")
            night_text = page.locator('#parking-detail .fee-panel').inner_text()
            check('신부 제4는 야간 무료만 한정 안내', '21:00' in night_text and '익일 09:00' in night_text and '공식 자료에 미기재' in night_text)
            page.locator('#result-list .result-item[data-id="cheon-an-011"]').evaluate('(el) => el.click()')
            page.wait_for_function("() => document.querySelector('#parking-detail h2')?.innerText === '노태공원 공영주차장'")
            urban_text = page.locator('#parking-detail .fee-panel').inner_text()
            check('노태공원은 도시공원 별도 요금과 월정기 미기재 표시',
                  '도시공원 공영주차장' in urban_text and '최초 2시간 무료' in urban_text and '5,000원 / 1일' in urban_text and '공식 자료에 미기재' in urban_text)

            free_id = next(r['id'] for r in ITEMS if r['priceType'] == '무료' and r.get('region') == '천안')
            free_name = next(r['name'] for r in ITEMS if r['id'] == free_id)
            page.locator(f'#result-list .result-item[data-id="{free_id}"]').evaluate('(el) => el.click()')
            page.wait_for_function("name => document.querySelector('#parking-detail h2')?.innerText === name", arg=free_name)
            free_fee = page.locator('#parking-detail .fee-panel').inner_text()
            check('무료 시설도 요금 카드 표시(ReferenceError 없음)', '무료' in free_fee and 'ReferenceError' not in free_fee, free_fee[:120])

            asan_row = ASAN[0]
            page.evaluate("() => window.__parkingMap.closePopup()")
            page.wait_for_timeout(150)
            page.locator(f'#result-list .result-item[data-id="{asan_row["id"]}"]').evaluate('(el) => el.click()')
            page.wait_for_function("name => document.querySelector('#parking-detail h2')?.innerText === name", arg=asan_row['name'])
            asan_detail = page.locator('#parking-detail').inner_text()
            check('아산(좌표 미확인) 상세 열기·안내', '지도 좌표 미확인' in asan_detail and page.locator('.leaflet-popup').count() == 0
                  and '좌표 미확인' in page.locator('#map-status').inner_text(), asan_detail[:160])
            page.locator('#result-list .result-item[data-id="asan-private-korail-plaza2"]').evaluate('(el) => el.click()')
            page.wait_for_function("() => document.querySelector('#parking-detail h2')?.innerText === '천안아산역 광장2 주차장'")
            korail_text = page.locator('#parking-detail .fee-panel').inner_text()
            check('천안아산역 광장2 운영자 요금 표시', '기본 30분 1,000원' in korail_text and '13,000원 / 1일 최대' in korail_text and '80,000원 / 월 정기권' in korail_text)

            first = page.locator('#result-list .result-item').first
            first_name = first.locator('.result-name').inner_text()
            first.evaluate('(el) => el.click()')
            page.wait_for_function("name => document.querySelector('#parking-detail h2')?.innerText === name && document.querySelector('.leaflet-popup')?.innerText.includes(name)", arg=first_name)
            page.wait_for_selector('.leaflet-popup', timeout=8000)
            check('시설 선택 시 L.popup과 상세 정보 표시', page.locator('.leaflet-popup').count() == 1 and page.locator('#parking-detail h2').inner_text() == first_name, f'기대 {first_name}')
            page.wait_for_timeout(900)
            check('선택 팝업 700ms 이후에도 유지', page.locator('.leaflet-popup').count() == 1)
            page.wait_for_timeout(150)
            page.evaluate("() => document.querySelector('#parking-map').dispatchEvent(new MouseEvent('click',{bubbles:true,clientX:10,clientY:10}))")
            page.wait_for_timeout(80)
            check('핀 직후 고스트 탭으로 팝업 유지', page.locator('.leaflet-popup').count() == 1)
            page.wait_for_timeout(720)
            page.evaluate("() => document.querySelector('#parking-map').dispatchEvent(new MouseEvent('click',{bubbles:true,clientX:10,clientY:10}))")
            page.wait_for_timeout(100)
            check('700ms 이후 일반 지도 탭은 팝업을 닫음', page.locator('.leaflet-popup').count() == 0)

            if shots:
                page.screenshot(path=os.path.join(shots, 'parking-desktop.png'))

            context.close()
            mobile_ctx = browser.new_context(viewport={'width': 390, 'height': 844}, locale='ko-KR', is_mobile=True, has_touch=True)
            mobile = mobile_ctx.new_page()
            mobile.add_init_script(MAP_INSTRUMENT)
            mobile.on('console', lambda msg: ERRORS.append('mobile console: ' + msg.text) if msg.type == 'error' else None)
            mobile.on('pageerror', lambda exc: ERRORS.append('mobile pageerror: ' + str(exc)))
            mobile.goto(base, wait_until='domcontentloaded')
            mobile.wait_for_function(f"() => document.querySelectorAll('#result-list .result-item').length === {TOTAL}", timeout=30000)
            mobile_tiles_ready = wait_for_map_tiles(mobile, '모바일 Warm Sage 벡터 타일·한글 지명 렌더 완료')
            mobile_state = mobile.evaluate("""() => {
              const els=[...document.querySelectorAll('.modes .mode')];
              return {labels:els.map(x=>x.innerText.replace(/\\s+/g,' ').trim()),
                tops:els.map(x=>Math.round(x.getBoundingClientRect().top)),
                trunc:els.map(x=>x.querySelector('.mode-t').scrollWidth-x.querySelector('.mode-t').clientWidth),
                scroll:document.documentElement.scrollWidth,client:document.documentElement.clientWidth,
                map:document.querySelector('#parking-map').getBoundingClientRect().height,
                pins:document.querySelectorAll('.leaflet-marker-icon').length,
                filters:document.querySelector('.filters').getBoundingClientRect().height};
            }""")
            check('모바일 390px 9탭 한 줄·가로 넘침 없음',
                  len(mobile_state['labels']) == 9 and len(set(mobile_state['tops'])) == 1
                  and max(mobile_state['trunc']) <= 1 and mobile_state['scroll'] <= mobile_state['client'] + 1, str(mobile_state))
            check('모바일 지도·필터·핀 표시', mobile_state['map'] >= 300 and mobile_state['filters'] > 100 and mobile_state['pins'] > 0, str(mobile_state))
            mobile.locator('#result-list .result-item[data-id="cheon-an-001"]').click()
            mobile.wait_for_function("() => document.querySelector('#parking-detail .fee-panel')?.innerText.includes('80,000원 / 월 정기권')")
            mobile.wait_for_timeout(400)
            mobile_fee = mobile.locator('#parking-detail .fee-panel')
            mobile_fee.scroll_into_view_if_needed()
            mobile_box = mobile_fee.bounding_box()
            mobile_doc = mobile.evaluate('() => ({scroll:document.documentElement.scrollWidth, client:document.documentElement.clientWidth})')
            check('모바일 상세 요금 카드 표시·가로 넘침 없음',
                  mobile_fee.is_visible() and '80,000원 / 월 정기권' in mobile_fee.inner_text()
                  and mobile_box['width'] <= mobile_doc['client'] and mobile_doc['scroll'] <= mobile_doc['client'] + 1,
                  f'box={mobile_box}, widths={mobile_doc}')
            if shots and mobile_tiles_ready:
                mobile.screenshot(path=os.path.join(shots, 'parking-fee-mobile.png'), full_page=True)
                mobile.screenshot(path=os.path.join(shots, 'parking-mobile.png'))
            mobile_ctx.close()

            narrow_ctx = browser.new_context(viewport={'width': 320, 'height': 740}, locale='ko-KR', is_mobile=True, has_touch=True)
            narrow = narrow_ctx.new_page()
            narrow.on('console', lambda msg: ERRORS.append('narrow console: ' + msg.text) if msg.type == 'error' else None)
            narrow.on('pageerror', lambda exc: ERRORS.append('narrow pageerror: ' + str(exc)))
            narrow.goto(base, wait_until='domcontentloaded')
            narrow.wait_for_function(f"() => document.querySelectorAll('#result-list .result-item').length === {TOTAL}", timeout=30000)
            narrow_state = narrow.evaluate("""() => {
              const els=[...document.querySelectorAll('.modes .mode')];
              return {labels:els.map(x=>x.querySelector('.mode-t').innerText.replace(/\\s+/g,' ').trim()),
                tops:els.map(x=>Math.round(x.getBoundingClientRect().top)),
                trunc:els.map(x=>x.querySelector('.mode-t').scrollWidth-x.querySelector('.mode-t').clientWidth),
                scroll:document.documentElement.scrollWidth,client:document.documentElement.clientWidth};
            }""")
            check('좁은 모바일 320px 아홉 탭 라벨·가로 넘침 없음',
                  len(narrow_state['labels']) == 9 and len(set(narrow_state['tops'])) == 1
                  and max(narrow_state['trunc']) <= 1 and narrow_state['scroll'] <= narrow_state['client'] + 1, str(narrow_state))
            narrow_ctx.close()
            browser.close()
    finally:
        server.shutdown()
        server.server_close()

    check('브라우저 콘솔·페이지 오류 없음', not ERRORS, ' | '.join(ERRORS[:5]))
    print('\n' + ('✓ 전체 통과' if not FAILS else f'✗ 실패 {len(FAILS)}건: {FAILS}'))
    return 1 if FAILS else 0


if __name__ == '__main__':
    raise SystemExit(main())
