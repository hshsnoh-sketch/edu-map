#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""천안·아산 내 아이 교육지도 — Playwright UI 회귀 점검.

확인: 지역·동 필터, 위치 버튼 배치와 목록 불변, 정렬/교습비/좌표 경고 미노출,
      동일 좌표 그룹의 최대 확대 후 클러스터 펼침, 상세 태그, PC·모바일 레이아웃.
"""
import json, os, sys, threading, time, http.server, socketserver, functools

_SYSROOT = '/workspace/tmp/sysroot/usr/lib/x86_64-linux-gnu'
if os.path.isdir(_SYSROOT):
    os.environ['LD_LIBRARY_PATH'] = _SYSROOT + ((':' + os.environ['LD_LIBRARY_PATH']) if os.environ.get('LD_LIBRARY_PATH') else '')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.path.join(ROOT, 'review-screenshots')
PORT = 8137
DATA = json.load(open(os.path.join(ROOT, 'data', 'edu.json'), encoding='utf-8'))
ITEMS = DATA['items']
META = DATA['meta']
errors = []


def serve():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT)
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(('127.0.0.1', PORT), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def count_where(fn):
    return sum(1 for item in ITEMS if fn(item))


def instrument(page):
    page.add_init_script("""(() => {
      try { Object.defineProperty(navigator, 'geolocation', { configurable: true, value: {
        getCurrentPosition: (ok) => setTimeout(() => ok({coords:{latitude:36.8302, longitude:127.1251}}), 0)
      }}); } catch (e) {}
      document.addEventListener('DOMContentLoaded', () => {
        if (!window.L) return;
        const mapFactory = window.L.map;
        window.L.map = function(...args) {
          const map = mapFactory.apply(this, args); window.__eduMap = map; return map;
        };
        const clusterFactory = window.L.markerClusterGroup;
        window.L.markerClusterGroup = function(...args) {
          const group = clusterFactory.apply(this, args); window.__eduCluster = group; return group;
        };
      }, {once:true});
    })();""")


def main():
    os.makedirs(SHOTS, exist_ok=True)
    httpd = serve()
    time.sleep(0.35)
    from playwright.sync_api import sync_playwright
    base = f'http://127.0.0.1:{PORT}/'
    ok = True

    def check(cond, msg):
        nonlocal ok
        print(('  ✓ ' if cond else '  ✗ ') + msg)
        if not cond:
            ok = False

    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            # ── 데스크톱 ──
            ctx = b.new_context(viewport={'width': 1440, 'height': 900}, locale='ko-KR')
            page = ctx.new_page()
            instrument(page)
            page.on('console', lambda m: errors.append('CONSOLE ' + m.text) if m.type == 'error' else None)
            page.on('pageerror', lambda e: errors.append('PAGEERROR ' + str(e)))
            page.goto(base, wait_until='load')
            page.wait_for_function("() => /3,009|3009/.test(document.querySelector('#resultLine').innerText) && window.__eduCluster && window.__eduCluster._topClusterLevel.getAllChildMarkers().length > 2000", timeout=30000)
            page.wait_for_timeout(900)

            st = page.evaluate("""() => {
              const tabs = document.querySelector('#tabs').getBoundingClientRect();
              const h1 = document.querySelector('h1').getBoundingClientRect();
              const sub = document.querySelector('.sub').getBoundingClientRect();
              const src = document.querySelector('.srcbar').getBoundingClientRect();
              const ctr = document.querySelector('.controls').getBoundingClientRect();
              const modes = [...document.querySelectorAll('.modes .mode')];
              const map = document.querySelector('#map').getBoundingClientRect();
              const loc = document.querySelector('#btnLocate').getBoundingClientRect();
              const reg = document.querySelector('#regions').getBoundingClientRect();
              const dong = document.querySelector('#dongSelect').getBoundingClientRect();
              const search = document.querySelector('.search-row').getBoundingClientRect();
              const full = document.body.innerText;
              return {
                title: document.title, h1: document.querySelector('h1').innerText,
                tabsTop: tabs.top, tabsBottom: tabs.bottom, h1Top: h1.top,
                h1Bottom: h1.bottom, subTop: sub.top, srcbarTop: src.top, srcbarBottom: src.bottom,
                controlsTop: ctr.top,
                nAll: document.querySelector('#nAll').innerText,
                nStudy: document.querySelector('#nStudy').innerText,
                nSport: document.querySelector('#nSport').innerText,
                nArt: document.querySelector('#nArt').innerText,
                result: document.querySelector('#resultLine').innerText,
                pins: document.querySelectorAll('.leaflet-marker-icon').length,
                sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth,
                modes: modes.map(x => x.innerText.replace(/\\s+/g,' ').trim()),
                modeHrefs: modes.map(x => x.getAttribute('href')),
                modeCurrent: modes.map(x => x.getAttribute('aria-current')),
                modeTops: modes.map(x => Math.round(x.getBoundingClientRect().top)),
                modeTrunc: modes.map(x => x.querySelector('.mode-t').scrollWidth - x.querySelector('.mode-t').clientWidth),
                modesTop: document.querySelector('.modes').getBoundingClientRect().top,
                modesBottom: document.querySelector('.modes').getBoundingClientRect().bottom,
                basis: document.querySelector('.srcbar').innerText.replace(/\\s+/g,' ').trim(),
                sourceFooter: document.querySelector('.foot').innerText,
                noSort: !document.querySelector('#sort') && !document.querySelector('#nearNote') && !document.querySelector('.fgroup--sort'),
                noFeeText: !/수강료|교습비/.test(full),
                noCoordWarning: !/좌표 확인\\s*\\d|2953\\s*\\/\\s*3009|출처·주의/.test(full),
                locateOnMap: !!document.querySelector('#btnLocate').closest('.map-panel') &&
                  loc.right <= map.right + 1 && loc.top >= map.top - 1,
                locateOutsideSearch: !document.querySelector('.search-row').contains(document.querySelector('#btnLocate')),
                dongAfterRegions: document.querySelector('#dongSelect').compareDocumentPosition(document.querySelector('#regions')) & Node.DOCUMENT_POSITION_PRECEDING,
                // 2026-12-11: 지역은 칩 대신 혜택 탭과 같은 알약형 세그먼트(1행)로, 동별 선택은 검색행(2행) 오른쪽으로
                seg: (() => {
                  const s = [...document.querySelectorAll('#regions .segbtn')];
                  const rows = new Set(s.map(b => Math.round(b.getBoundingClientRect().top)));
                  return {
                    n: s.length,
                    labels: s.map(b => b.childNodes[0].textContent.trim()),
                    counts: s.map(b => { const c = b.querySelector('small'); return c ? c.textContent.trim() : ''; }),
                    countsShown: s.map(b => { const c = b.querySelector('small'); return c ? getComputedStyle(c).display !== 'none' : false; }),
                    pressed: s.map(b => b.getAttribute('aria-pressed')),
                    rows: rows.size,
                    aboveSearch: reg.bottom <= search.top + 1,
                    fitsWidth: s.every(b => { const r = b.getBoundingClientRect(); return r.width > 0 && b.scrollWidth <= b.clientWidth + 1; })
                  };
                })(),
                dongInSearch: !!document.querySelector('.search-row #dongSelect'),
                dongRightEdge: dong.right <= document.querySelector('.controls-in').getBoundingClientRect().right - 1,
                searchPlace: document.querySelector('#q').placeholder
              };
            }""")
            print('1 데스크톱:', json.dumps(st, ensure_ascii=False))
            check(st['title'].startswith('천안·아산 내 아이 교육지도'), '문서 제목')
            check('천안·아산 내 아이 교육지도' in st['h1'].replace('\n', ' '), '히어로 제목')
            check(st['modesBottom'] <= st['h1Top'] + 1 and st['h1Top'] <= st['tabsTop'] + 1, '상단 지도 탭 → 공통 제목 → 분류 탭 순서로 표시')
            # 2026-12-11 v3.22: 분류 탭을 제목 바로 아래에서 '기준' 줄 아래(필터바 바로 위)로 이동
            check(st['h1Bottom'] <= st['subTop'] + 1 and st['subTop'] < st['srcbarTop']
                  and st['srcbarTop'] < st['tabsTop'] and st['tabsBottom'] <= st['controlsTop'] + 1,
                  f"PC 제목 → 설명 → 기준 → 분류 탭 → 필터바 순서 "
                  f"({st['h1Top']:.0f}/{st['subTop']:.0f}/{st['srcbarTop']:.0f}/{st['tabsTop']:.0f}/{st['controlsTop']:.0f})")
            # 위아래 간격이 한쪽으로 몰리지 않게 (기준↔칩 6~16px, 칩↔필터바 6~16px)
            check(6 <= st['tabsTop'] - st['srcbarBottom'] <= 16 and 6 <= st['controlsTop'] - st['tabsBottom'] <= 16,
                  f"PC 기준·칩·필터바 사이 간격 ({st['tabsTop'] - st['srcbarBottom']:.0f}px / {st['controlsTop'] - st['tabsBottom']:.0f}px)")
            GPM = 'https://hshsnoh-sketch.github.io/good---price---map/'
            check(st['modes'] == ['할인', '맛집', '학원', '주차', '주유', '병원·약국', '혜택', '응모', '공연·행사'], f"지도 탭 순서·라벨: {st['modes']}")
            check(st['modeHrefs'] == [GPM, GPM + '?mode=tasty', './', GPM + 'parking.html', GPM + 'fuel.html', GPM + 'medical.html', GPM + 'benefits/', GPM + 'entries/', GPM + 'events/'], f"지도 탭 링크: {st['modeHrefs']}")
            check(st['modeCurrent'][2] == 'page' and st['modeCurrent'][0] is None and st['modeCurrent'][3] is None, '학원 지도 탭이 현재 화면으로 표시')
            check(len(set(st['modeTops'])) == 1 and max(st['modeTrunc']) <= 1, 'PC 지도 탭 한 줄·글자 잘림 없음')
            check(st['nAll'] == '3,009' and st['nStudy'] == '1,900' and st['nSport'] == '410' and st['nArt'] == '699', '분류 건수 표시')
            check(st['sw'] <= st['cw'] + 1, f"PC 가로 넘침 없음 ({st['sw']}/{st['cw']})")
            check(st['pins'] > 0, f"지도 핀 표시 ({st['pins']})")
            check(st['basis'] == '기준 나이스 학원교습소 2026.12', f"기준 표기만 표시: {st['basis']}")
            check('행안부 체육시설업 인허가' in st['sourceFooter'], '행안부 체육시설업 인허가 출처 안내 복원')
            check(st['noSort'], '정렬 UI·가까운 순 안내 제거')
            check(st['noFeeText'], '화면에 수강료·교습비 표기 없음')
            check(st['noCoordWarning'], '좌표 비율·출처 주의 문구 미노출')
            check(st['locateOnMap'] and st['locateOutsideSearch'], '현재 위치 버튼이 지도 우측 상단, 검색행에는 없음')
            # 2026-12-11: 지역은 혜택 탭과 같은 알약형 세그먼트로 통일 (칩 → 세그먼트)
            check(st['seg']['n'] == 4 and st['seg']['labels'] == ['전체', '천안 서북구', '천안 동남구', '아산'],
                  f"PC 지역 세그먼트 4칸·라벨 {st['seg']['labels']}")
            check(st['seg']['pressed'] == ['true', 'false', 'false', 'false'], f"PC 세그먼트 기본 '전체' 선택 {st['seg']['pressed']}")
            check(st['seg']['aboveSearch'] and st['seg']['rows'] == 1, 'PC 지역 세그먼트가 검색행 위 한 줄')
            check(st['seg']['countsShown'] == [True] * 4 and st['seg']['counts'][0] == '3,009'
                  and st['seg']['counts'][1] == f"{count_where(lambda i: i.get('gu') == '천안 서북구'):,}",
                  f"PC 세그먼트 지역별 건수 {st['seg']['counts']}")
            check(st['seg']['fitsWidth'], 'PC 세그먼트 글자 잘림 없음')
            check(st['dongAfterRegions'] and st['dongInSearch'] and st['dongRightEdge'], '동별 선택이 검색행 오른쪽 끝에 배치')

            # ── 2026-12-10 v3.19: 할인·맛집 탭과 같은 레이아웃 ──
            # PC: 문서 전체는 잠기고(스크롤 없음) 왼쪽 학원 목록만 내부 스크롤, 오른쪽 지도는 그대로.
            lay = page.evaluate("""() => {
              const lp = document.querySelector('.list-panel');
              const map = document.querySelector('#map');
              const before = Math.round(map.getBoundingClientRect().top);
              lp.scrollTop = 1200;
              const res = {
                docScroll: document.documentElement.scrollHeight, vh: window.innerHeight,
                pageY: window.scrollY,
                mapTopBefore: before, mapTopAfter: Math.round(map.getBoundingClientRect().top),
                listScroll: Math.round(lp.scrollTop),
                listScrollable: lp.scrollHeight > lp.clientHeight + 50,
                bodyOverflow: getComputedStyle(document.body).overflow,
                chips: (() => { const cs = [...document.querySelectorAll('#subs .chip')];
                  const box = document.querySelector('#subs').getBoundingClientRect();
                  const last = cs[cs.length - 1].getBoundingClientRect();
                  return {n: cs.length, lastIn: last.right <= box.right + 1 && last.left >= box.left - 1,
                          rows: new Set(cs.map(c => Math.round(c.getBoundingClientRect().top))).size}; })()
              };
              lp.scrollTop = 0;
              return res;
            }""")
            print('5 PC 레이아웃:', json.dumps(lay, ensure_ascii=False))
            check(lay['docScroll'] <= lay['vh'] + 1 and lay['pageY'] == 0, f"PC 문서 전체 스크롤 없음 ({lay['docScroll']}/{lay['vh']})")
            check(lay['listScrollable'] and lay['listScroll'] > 0, f"PC 왼쪽 학원 목록 내부 스크롤 ({lay['listScroll']}px)")
            check(lay['mapTopBefore'] == lay['mapTopAfter'], f"PC 목록을 내려도 오른쪽 지도 고정 ({lay['mapTopBefore']}→{lay['mapTopAfter']})")
            check(lay['bodyOverflow'] == 'hidden', f"PC 본문 잠금 overflow:hidden ({lay['bodyOverflow']})")
            check(lay['chips']['lastIn'], f"PC 세부 과목 마지막 칩까지 잘리지 않음 ({lay['chips']['n']}개 · {lay['chips']['rows']}줄)")
            _subs_txt = page.locator('#subs').inner_text()
            check('종합·보습' in _subs_txt and '종합보습' not in _subs_txt and '종합(전과목)' not in _subs_txt,
                  '세부 과목에 종합·보습 하나로 통합 표시')

            page.wait_for_timeout(8500)  # 벡터 타일·지명 렌더 완료 후 캡처
            page.screenshot(path=os.path.join(SHOTS, 'education-desktop.png'), full_page=False)

            # 현재 위치는 지도만 이동시키고 목록 정렬을 바꾸지 않는다.
            before = page.evaluate("() => ({names:[...document.querySelectorAll('.card-name')].slice(0,12).map(x=>x.innerText), result:document.querySelector('#resultLine').innerText})")
            page.click('#btnLocate')
            page.wait_for_function("() => document.querySelector('#btnLocate').classList.contains('is-on')", timeout=5000)
            after = page.evaluate("() => { const c=window.__eduMap.getCenter(); return {names:[...document.querySelectorAll('.card-name')].slice(0,12).map(x=>x.innerText), result:document.querySelector('#resultLine').innerText, center:[c.lat,c.lng], sort:window.EDU.state.sort, origin:window.EDU.state.origin}; }")
            check(before['names'] == after['names'] and before['result'] == after['result'], '현재 위치 이동 후 목록 순서·결과 유지')
            check(after['sort'] is None and after['origin'] is None, '현재 위치 기능이 정렬 상태를 만들지 않음')

            # ── 분류·지역·동별 선택 ──
            page.click('[data-tab="운동"]')
            page.wait_for_timeout(450)
            r = page.locator('#resultLine').inner_text()
            check('410곳' in r, f'운동 탭 필터: {r}')
            page.click('[data-tab="전체"]')
            page.click('[data-region="아산시"]')
            page.wait_for_timeout(350)
            dongs = page.locator('#dongSelect option').all_text_contents()
            usable = page.locator('#dongSelect option').evaluate_all("els => els.map(x=>x.value).filter(x=>x!=='전체')")
            check(bool(usable), f'아산시 동별 선택 목록 생성 ({len(usable)}개)')
            if usable:
                selected_dong = usable[0]
                page.select_option('#dongSelect', selected_dong)
                page.wait_for_timeout(350)
                expected = count_where(lambda i: i.get('gu') == '아산시' and i.get('dong') == selected_dong)
                r = page.locator('#resultLine').inner_text()
                check(f'{expected:,}곳' in r, f'동별 필터 {selected_dong}: {r} (기대 {expected:,})')
            page.click('[data-region="전체"]')
            page.wait_for_timeout(300)
            page.fill('#q', '태권도')
            page.wait_for_timeout(450)
            expected_tkd = count_where(lambda i: '태권도' in ' '.join([i.get('n',''), i.get('sub',''), i.get('field',''), i.get('series',''), i.get('course',''), i.get('addr','')]))
            r = page.locator('#resultLine').inner_text()
            check(f'{expected_tkd:,}곳' in r, f'검색 “태권도”: {r} (기대 {expected_tkd:,})')
            page.fill('#q', '')
            page.wait_for_timeout(400)

            # ── 같은 건물에 겹친 학원 핀: 최고 확대 후 숫자 클러스터 클릭 ──
            target = page.evaluate("""async() => {
              const c=window.__eduCluster, map=window.__eduMap;
              const all=c._topClusterLevel.getAllChildMarkers(), groups=new Map();
              for(const marker of all){const p=marker.getLatLng(),key=p.lat.toFixed(7)+','+p.lng.toFixed(7);if(!groups.has(key))groups.set(key,[]);groups.get(key).push(marker)}
              const [key,markers]=[...groups.entries()].sort((a,b)=>b[1].length-a[1].length)[0];
              const [lat,lng]=key.split(',').map(Number);window.__targetGroup=markers;
              map.setView([lat,lng],20);await new Promise(r=>setTimeout(r,650));
              const parent=c.getVisibleParent(markers[0]);window.__targetCluster=parent;
              if(parent&&parent._icon)parent._icon.dataset.testcluster='target';
              return {key,n:markers.length,childCount:parent&&parent.getChildCount?parent.getChildCount():1,hasIcon:!!(parent&&parent._icon),zoom:map.getZoom(),hint:document.querySelector('#mapHint').innerText};
            }""")
            print('2 중복 좌표 군집:', json.dumps(target, ensure_ascii=False))
            check(target['n'] >= 3 and target['childCount'] >= target['n'], f"같은 좌표 그룹을 숫자 클러스터로 표시 ({target['n']}곳)")
            check(target['hasIcon'] and target['zoom'] == 20, '최대 확대에서 대상 클러스터가 보임')
            check('숫자 표식' in target['hint'] and not page.locator('#mapHint').evaluate('(x)=>x.hidden'), '최대 확대 시 숫자 표식 클릭 안내 표시')
            if target['hasIcon']:
                page.locator('#map [data-testcluster="target"]').click()
                page.wait_for_timeout(600)
                expanded = page.evaluate("""() => ({visible:window.__targetGroup.filter(x=>x._icon&&x._icon.isConnected).length,total:window.__targetGroup.length})""")
                check(expanded['visible'] == expanded['total'] and expanded['total'] >= 3,
                      f"숫자 클러스터 클릭 후 모든 핀이 개별 노출 ({expanded['visible']}/{expanded['total']})")

            # ── 상세 시트 + 수강료 미노출 + 성향 태그 저장 ──
            page.click('.card')
            page.wait_for_timeout(300)
            sheet = page.evaluate("""() => ({
              open:!document.querySelector('#sheet').hidden,
              title:document.querySelector('#sheetTitle').innerText,
              facts:document.querySelector('#sheetFacts').innerText,
              raw:document.querySelector('#rawList').innerText,
              tags:document.querySelectorAll('#tagPick .tagbtn').length,
              note:document.querySelector('.tagbox-note').innerText,
              zoom:!!document.querySelector('#actZoom'),
              tel:!!document.querySelector('a[href^="tel:"]'),
              naver:!!document.querySelector('a[href*="map.naver.com"]')
            })""")
            print('3 상세 시트:', json.dumps(sheet, ensure_ascii=False))
            check(sheet['open'] and bool(sheet['title']), '상세 시트 열림')
            check('수강료' not in sheet['facts'] + sheet['raw'] and '교습비' not in sheet['facts'] + sheet['raw'], '상세에도 수강료·교습비 항목 없음')
            check(sheet['tags'] in (8, 9) and '아직 집계 전' in sheet['note'], '개인 성향 태그 및 비집계 안내')
            check(sheet['zoom'] and sheet['tel'] and sheet['naver'], '건물 확대·전화·네이버 지도 링크')
            page.click('#tagPick .tagbtn')
            page.wait_for_timeout(250)
            stored = page.evaluate("() => localStorage.getItem('eduMapTags.v1')")
            check(bool(stored) and len(json.loads(stored)) == 1, '성향 태그가 이 기기에 저장')
            page.click('#sheetClose')
            page.wait_for_timeout(200)
            page.reload(wait_until='load')
            page.wait_for_function("() => /3,009/.test(document.querySelector('#resultLine').innerText)", timeout=30000)
            page.wait_for_timeout(400)
            persisted = page.evaluate("() => ({chips:document.querySelectorAll('#tagFilter .chip--my').length, store:Object.keys(JSON.parse(localStorage.getItem('eduMapTags.v1')||'{}')).length})")
            check(persisted['chips'] == 1 and persisted['store'] == 1, '새로고침 후 태그 유지')
            page.click('#tagFilter .chip--my')
            page.wait_for_timeout(350)
            check('1곳' in page.locator('#resultLine').inner_text(), '개인 태그 필터 적용')
            ctx.close()

            # ── 모바일 ──
            ctx2 = b.new_context(viewport={'width':390,'height':844}, locale='ko-KR', is_mobile=True, has_touch=True)
            mobile = ctx2.new_page()
            instrument(mobile)
            mobile.on('console', lambda m: errors.append('MOBILE CONSOLE ' + m.text) if m.type == 'error' else None)
            mobile.on('pageerror', lambda e: errors.append('MOBILE PAGEERROR ' + str(e)))
            mobile.goto(base, wait_until='load')
            mobile.wait_for_function("() => /3,009/.test(document.querySelector('#resultLine').innerText) && window.__eduCluster && window.__eduCluster._topClusterLevel.getAllChildMarkers().length > 2000", timeout=30000)
            mobile.wait_for_timeout(750)
            ms = mobile.evaluate("""() => {
              const map=document.querySelector('#map').getBoundingClientRect();
              const loc=document.querySelector('#btnLocate').getBoundingClientRect();
              const modes=[...document.querySelectorAll('.modes .mode')];
              const card=document.querySelector('#list .card').getBoundingClientRect();
              const h1=document.querySelector('h1').getBoundingClientRect();
              const sub=document.querySelector('.sub').getBoundingClientRect();
              const src=document.querySelector('.srcbar').getBoundingClientRect();
              const tabs=document.querySelector('#tabs').getBoundingClientRect();
              return {sw:document.documentElement.scrollWidth,cw:document.documentElement.clientWidth,
                mapH:map.height,pins:document.querySelectorAll('.leaflet-marker-icon').length,
                firstCardTop:card.top, listVisible:card.top < window.innerHeight,
                locateInMap:!!document.querySelector('#btnLocate').closest('.map-panel'),
                locateRight:loc.right<=map.right+1,locateTop:loc.top>=map.top-1,
                modeTops:modes.map(x=>Math.round(x.getBoundingClientRect().top)),
                modeTrunc:modes.map(x=>x.querySelector('.mode-t').scrollWidth-x.querySelector('.mode-t').clientWidth),
                basis:document.querySelector('.srcbar').innerText.replace(/\\s+/g,' ').trim(),
                order:[h1.bottom,sub.top,sub.bottom,src.top,src.bottom,tabs.top,tabs.bottom,
                       document.querySelector('.controls').getBoundingClientRect().top],
                tabRows:new Set([...document.querySelectorAll('#tabs .tab')].map(x=>Math.round(x.getBoundingClientRect().top))).size,
                tabFits:[...document.querySelectorAll('#tabs .tab')].every(x=>x.scrollWidth<=x.clientWidth+1),
                noSort:!document.querySelector('#sort')&&!document.querySelector('#nearNote'),
                dong:!!document.querySelector('#dongSelect'),
                seg:(() => {
                  const s=[...document.querySelectorAll('#regions .segbtn')];
                  return {n:s.length, labels:s.map(b=>b.childNodes[0].textContent.trim()),
                    rows:new Set(s.map(b=>Math.round(b.getBoundingClientRect().top))).size,
                    countsShown:s.some(b=>{const c=b.querySelector('small');return c&&getComputedStyle(c).display!=='none';}),
                    fits:s.every(b=>b.scrollWidth<=b.clientWidth+1),
                    pressed:s.filter(b=>b.getAttribute('aria-pressed')==='true').length};
                })(),
                subs:(() => { const b=document.querySelector('#subs');
                  const more=document.querySelector('#subsMore');
                  return {mask:getComputedStyle(b).maskImage||getComputedStyle(b).webkitMaskImage,
                    overflow:b.scrollWidth>b.clientWidth+8, moreShown:more?!more.hidden:false,
                    rows:new Set([...b.querySelectorAll('.chip')].map(c=>Math.round(c.getBoundingClientRect().top))).size,
                    tagMask:getComputedStyle(document.querySelector('#tagFilter')).maskImage}; })()
              };
            }""")
            print('4 모바일:', json.dumps(ms, ensure_ascii=False))
            check(ms['sw'] <= ms['cw'] + 1, f"모바일 가로 넘침 없음 ({ms['sw']}/{ms['cw']})")
            check(ms['mapH'] >= 180 and ms['pins'] > 0, f"모바일 지도·핀 표시 ({ms['mapH']:.0f}px / {ms['pins']})")
            # 2026-12-10: 지도가 첫 화면을 다 덮어 목록이 화면 밖으로 밀리던 문제 → 첫 카드가 첫 화면에 보여야 함
            check(ms['listVisible'], f"모바일 첫 화면에 학원 목록 노출 (첫 카드 y={ms['firstCardTop']:.0f} / 화면 높이 844)")
            check(ms['locateInMap'] and ms['locateRight'] and ms['locateTop'], '모바일 현재 위치 버튼이 지도 우측 상단')
            check(len(set(ms['modeTops'])) == 1 and max(ms['modeTrunc']) <= 1, '모바일 지도 탭 한 줄·글자 잘림 없음')
            o = ms['order']
            check(o[0] <= o[1] + 1 and o[2] < o[3] and o[4] < o[5] and o[6] <= o[7] + 1,
                  f"모바일 제목 → 설명 → 기준 → 분류 탭 → 필터바 순서 ({[round(x) for x in o]})")
            check(6 <= o[5] - o[4] <= 16 and 6 <= o[7] - o[6] <= 16,
                  f"모바일 기준·칩·필터바 사이 간격 ({o[5] - o[4]:.0f}px / {o[7] - o[6]:.0f}px)")
            check(ms['tabRows'] == 1 and ms['tabFits'], '모바일 분류 탭 한 줄·글자 잘림 없음')
            check(ms['basis'] == '기준 나이스 학원교습소 2026.12' and ms['noSort'] and ms['dong'], '모바일 기준 문구·정렬 제거·동별 선택 확인')
            # 2026-12-11: 혜택 탭과 같은 세그먼트 + 라벨·칩 줄 (페이드 잘림 없이)
            check(ms['seg']['n'] == 4 and ms['seg']['labels'] == ['전체', '천안 서북구', '천안 동남구', '아산'],
                  f"모바일 지역 세그먼트 4칸·라벨 {ms['seg']['labels']}")
            check(ms['seg']['rows'] == 1 and ms['seg']['fits'] and ms['seg']['pressed'] == 1,
                  f"모바일 세그먼트 한 줄·글자 잘림 없음 (\"전체\" 선택 {ms['seg']['pressed']}칸)")
            check(not ms['seg']['countsShown'], '모바일에서는 세그먼트 건수 배지를 숨깁니다')
            check(ms['subs']['mask'] in ('none', ''), f"모바일 세부 과목 칩에 가로 페이드 없음 ({ms['subs']['mask']})")
            check(ms['subs']['rows'] == 1, f"모바일 세부 과목 칩 한 줄 유지 ({ms['subs']['rows']}줄)")
            check(ms['subs']['overflow'] and ms['subs']['moreShown'], "모바일 세부 과목 칩이 넘길 때 '›' 손잡이 표시")
            # 2026-12-10 v3.19: 모바일 지도 높이 44dvh 복구
            check(368 <= ms['mapH'] <= 373, f"모바일 지도 높이 44dvh ({ms['mapH']:.0f}px / 844)")
            # 2026-12-11: 주차·병원·약국 탭처럼 지도 위에는 '현재 내 위치' 버튼만 남깁니다.
            noToggle = mobile.evaluate("""() => ({
              toggle: !!document.querySelector('#viewToggle, #mapBig, .map-fab'),
              bigText: /지도 크게|목록 보기/.test(document.body.innerText),
              mapBtns: [...document.querySelectorAll('.map-panel button')].map(b => b.innerText.trim()),
            })""")
            print('5 모바일 지도 위 버튼:', json.dumps(noToggle, ensure_ascii=False))
            check(not noToggle['toggle'] and not noToggle['bigText'], f"'지도 크게' 버튼·모드 제거 {noToggle}")
            check(noToggle['mapBtns'] == ['현재 내 위치'], f"지도 위 버튼은 '현재 내 위치'만 ({noToggle['mapBtns']})")
            mobile.evaluate("window.scrollTo(0, 300)")
            mobile.wait_for_timeout(300)
            sticky_top = mobile.evaluate("() => Math.round(document.querySelector('.controls').getBoundingClientRect().top)")
            check(abs(sticky_top) <= 1, f"스크롤해도 상단 필터바 고정 (top {sticky_top})")
            mobile.evaluate("window.scrollTo(0, 0)")
            mobile.wait_for_timeout(8500)  # 모바일 벡터 타일·지명 렌더 완료 후 캡처
            mobile.screenshot(path=os.path.join(SHOTS, 'education-mobile.png'), full_page=False)
            mobile.click('.card')
            mobile.wait_for_timeout(350)
            check(not mobile.locator('#sheet').evaluate('(x)=>x.hidden'), '모바일 상세 시트 열림')
            mobile.screenshot(path=os.path.join(SHOTS, 'education-mobile-detail.png'), full_page=False)
            ctx2.close()
            b.close()
    finally:
        httpd.shutdown()

    check(not errors, '콘솔 오류 0' + ('' if not errors else ' → ' + ' | '.join(errors[:4])))
    print('\n' + ('✓ 전체 통과' if ok else '✗ 실패 항목 있음'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
