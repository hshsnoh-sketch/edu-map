#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""천안·아산 내 아이 교육지도 — 배포 전 데이터·화면 문구 점검.

- data/edu.json 문법·필수값·좌표 범위·중복·집계 일치
- 화면 문구(제목·탭·태그) 맞춤법·띄어쓰기 규칙
- 정적 자산 참조(외부 CDN 없이 로컬만)
"""
import json, os, re, sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LAT = (36.60, 37.05)
LNG = (126.80, 127.45)
CATS = ('학습', '운동', '예술')
GUS = ('천안 서북구', '천안 동남구', '아산시')
COORDS = ('건물 확인', '같은 번지 건물', '공공데이터 좌표', '도로명 위치 추정', '좌표 미확보')
TAGS = {
    '학습': ['기초 꼼꼼', '진도 빠름', '숙제 많음', '소수 정예', '1:1 관리', '원장 직강', '내신·입시 전문', '셔틀버스 있음', '형제 할인'],
    '운동': ['학교 앞 픽업·하원', '주말반 있음', '방학 돌봄·특강', '시설 깨끗함', '아이가 가기 좋아함', '인성·예절 강조', '선수 출신·전공 강사', '정식 단증·자격증'],
    '예술': ['1:1 개인 레슨', '음대·미대 전공 강사', '개인 연습실 충분', '악기 대여 가능', '정기 연주회·전시회', '창의·표현 미술', '재료비 포함', '픽업·셔틀 있음'],
}

errors, warns = [], []


def err(m):
    errors.append(m)


def warn(m):
    warns.append(m)


def check_data():
    p = os.path.join(ROOT, 'data', 'edu.json')
    data = json.load(open(p, encoding='utf-8'))
    meta, items = data['meta'], data['items']
    if meta['title'] != '천안·아산 내 아이 교육지도':
        err('제목이 지시와 다름: ' + meta['title'])
    if meta['asOf'] != '2026-12-03':
        err('기준일이 다름: ' + meta['asOf'])
    if len(items) < 2000:
        err('수록 항목이 너무 적음: %d' % len(items))

    ids, keys = set(), set()
    cnt = Counter()
    region = Counter()
    coords = Counter()
    srcs = Counter()
    for it in items:
        for k in ('id', 'n', 'cat', 'sub', 'gu', 'addr', 'coord', 'src', 'asOf'):
            if it.get(k) in (None, ''):
                err('필수값 없음 %s / %s' % (it.get('n'), k))
        if it['cat'] not in CATS:
            err('분류 값 오류 %s / %s' % (it['n'], it['cat']))
        if it['gu'] not in GUS:
            err('지역 값 오류 %s / %s' % (it['n'], it['gu']))
        if it['coord'] not in COORDS:
            err('좌표 상태 값 오류 %s / %s' % (it['n'], it['coord']))
        if ('천안시' not in it['addr']) and ('아산시' not in it['addr']):
            err('주소가 천안·아산이 아님 %s / %s' % (it['n'], it['addr']))
        lat, lng = it.get('lat'), it.get('lng')
        if lat is None or lng is None:
            if it['coord'] != '좌표 미확보':
                err('좌표 없는데 상태가 다름 %s / %s' % (it['n'], it['coord']))
        else:
            if not (LAT[0] <= lat <= LAT[1] and LNG[0] <= lng <= LNG[1]):
                err('좌표 범위 밖 %s %s,%s' % (it['n'], lat, lng))
            if it['coord'] == '좌표 미확보':
                err('좌표 있는데 미확보 표기 %s' % it['n'])
        if it['id'] in ids:
            err('id 중복 ' + it['id'])
        ids.add(it['id'])
        k2 = (it['n'].replace(' ', ''), it['addr'].replace(' ', ''))
        if k2 in keys:
            err('이름+주소 중복 %s / %s' % k2)
        keys.add(k2)
        cnt[it['cat']] += 1
        region[it['gu']] += 1
        coords[it['coord']] += 1
        srcs['나이스' if it['src'].startswith('나이스') else '행안부'] += 1

        y = it.get('years')
        if y is not None and not (0 <= y <= 60):
            err('업력 값 이상 %s / %s' % (it['n'], y))
        o = it.get('open') or ''
        if o and not re.fullmatch(r'\d{8}', o):
            err('개설일 형식 오류 %s / %s' % (it['n'], o))
        cap = it.get('cap')
        if cap is not None and (not isinstance(cap, int) or cap < 0 or cap > 5000):
            err('정원 값 이상 %s / %s' % (it['n'], cap))

    for c in CATS:
        if meta['counts'].get(c) != cnt[c]:
            err('분류 집계 불일치 %s: meta %s / 실제 %s' % (c, meta['counts'].get(c), cnt[c]))
    if meta['total'] != len(items):
        err('전체 집계 불일치 meta %s / 실제 %s' % (meta['total'], len(items)))
    for g in GUS:
        if meta['regions'].get(g) != region[g]:
            err('지역 집계 불일치 %s' % g)
    for k, v in coords.items():
        if meta['coord'].get(k) != v:
            err('좌표 집계 불일치 %s: meta %s / 실제 %s' % (k, meta['coord'].get(k), v))

    # 출처 건수
    s0 = meta['sources'][0]['count']
    if s0 != srcs['나이스']:
        err('나이스 출처 건수 불일치 %s / %s' % (s0, srcs['나이스']))
    if meta['sources'][1]['count'] != srcs['행안부']:
        err('행안부 출처 건수 불일치')

    # 실제 데이터에 태그 문자열은 저장되지 않는다(집계 없음 확인)
    for it in items:
        if 'tags' in it or 'rating' in it or 'reviews' in it:
            err('집계·평점 흔적이 데이터에 있음: ' + it['n'])
    return data


def check_copy():
    html = open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read()
    app = open(os.path.join(ROOT, 'app.js'), encoding='utf-8').read()
    css = open(os.path.join(ROOT, 'style.css'), encoding='utf-8').read()
    # 맨 아래 푸터의 '안내' 창 내용은 화면 본문이 아니라 안내 문구라 따로 본다.
    # (2026-12-10 복원: 출처·주의 안내 + 수강료·운영 여부 변동 면책)
    footer_block = ''
    _m = re.search(r'<script>\s*window\.MAP_SITE.*?</script>', html, re.S)
    if _m:
        footer_block = _m.group(0)
    body_html = html.replace(footer_block, '')
    blob = body_html + '\n' + app

    # 제목·배지·부제
    if '<h1 class="unified-page-title">천안·아산 내 아이 교육지도</h1>' not in html:
        err('공통 제목 마크업이 지시와 다름')
    if '<span class="unified-brand-title">천안ㆍ아산 우리동네 한곳에</span>' not in html \
            or '<span class="unified-brand-meta">2026.12</span>' not in html:
        err('공통 제목(천안ㆍ아산 우리동네 한곳에 · 2026.12) 없음')
    if '<title>천안·아산 내 아이 교육지도' not in html:
        err('문서 제목이 지시와 다름')
    if '2026.12' not in html or '천안·아산' not in html:
        err('기간·지역 배지 없음')
    if '📚 학습 · ⚽ 운동 · 🎨 예술 | 교육청 공식 정보 + 학부모 성향 태그' not in html:
        err('부제 문구가 지시와 다름')
    if '나이스 학원교습소 2026.12' not in html:
        err('기준 표기가 “나이스 학원교습소 2026.12”와 다름')
    if '행안부 체육시설업 인허가' not in html:
        err('화면 출처 안내에 행안부 체육시설업 인허가 표기가 없음')
    if 'id="dongSelect"' not in html or html.find('id="regions"') > html.find('id="dongSelect"'):
        err('지역 칩 오른쪽 동별 선택이 없음')
    if 'id="sort"' in html or 'id="nearNote"' in html or 'state.sort' in app or 'nearNote' in app:
        err('정렬 UI 또는 위치 기반 재정렬 잔여')
    if '수강료' in blob or '교습비' in blob or 'feeText' in app or 'feePairs' in app:
        err('화면 코드에 수강료·교습비 표기 잔여')
    if '좌표 확인' in blob or '2953/3009' in blob or '출처·주의' in blob:
        err('좌표 확인 수치 또는 출처 주의 문구 잔여')

    # 2026-12-10 배포 전 갈무리: 맨 아래 한 줄 푸터 · 공통 안내/제보 창 · 공유 카드
    if 'class="site-footer"' not in html or 'data-map-footer="guide"' not in html:
        err('맨 아래 한 줄 푸터(안내) 없음')
    if 'data-map-footer="feedback"' not in html:
        err('맨 아래 한 줄 푸터(수정·제보) 없음')
    if 'footer.js' not in html or 'footer.css' not in html:
        err('푸터 스크립트·스타일 연결 없음')
    if not footer_block:
        err('페이지별 안내 내용(window.MAP_SITE) 없음')
    else:
        for need in ('나이스 학원교습소 2026.12', '행안부 체육시설업 인허가', '수강료', '운영 여부'):
            if need not in footer_block:
                err('교육지도 안내 창에 빠진 내용: ' + need)
    if 'og:image' not in html or 'assets/og-map.png' not in html:
        err('공유 썸네일(og:image) 없음')
    for rel in ('assets/og-map.png', 'assets/favicon.png', 'footer.js', 'footer.css'):
        if not os.path.exists(os.path.join(ROOT, rel)):
            err('배포 자산 없음: ' + rel)
    map_panel = html.find('class="map-panel"')
    locate = html.find('id="btnLocate"')
    if map_panel < 0 or locate < map_panel or 'class="locate map-locate"' not in html:
        err('현재 위치 버튼이 지도 패널 안에 없음')
    if '.map-locate{position:absolute;right:10px;top:10px' not in css:
        err('현재 위치 버튼이 지도 우측 상단에 배치되지 않음')
    if 'spiderfyOnMaxZoom: true' not in app or '같은 건물의 숫자 표식을 누르면 개별 교육기관이 펼쳐집니다' not in app:
        err('중복 좌표 클러스터 펼침 동작 또는 안내 없음')

    # 공통 제목 다음에 분류 탭이 오는지
    i_tabs = html.find('id="tabs"')
    i_h1 = html.find('<h1 class="unified-page-title">')
    if i_tabs < 0 or i_h1 < 0 or i_h1 > i_tabs:
        err('공통 제목과 분류 탭 순서가 다름')

    # 성향 태그 세트 (맞춤법·띄어쓰기 확정본)
    for cat, tags in TAGS.items():
        for t in tags:
            if ('"%s"' % t) not in app and ("'%s'" % t) not in app:
                err('성향 태그 누락 %s / %s' % (cat, t))

    # 흔한 띄어쓰기 오류(이전 표기)가 남아 있지 않은지
    bad = ['학교앞', '형제할인', '선수출신', '창의·표현미술', '개인레슨', '소수정예', '셔틀버스있음',
           '내신·입시전문', '방학돌봄', '정식단증', '악기대여', '재료비포함', '아이가가기', '시설깨끗함',
           '주말반있음', '원장직강', '진도빠름', '숙제많음', '기초꼼꼼', '픽업·셔틀있음', '음대·미대전공']
    for b in bad:
        if b in blob:
            err('붙여쓰기 오류 발견: ' + b)

    # 화면 문구의 기본 맞춤법 점검
    pairs = [
        ('성향 태그', '성향태그'), ('세부 과목', '세부과목'), ('더 보기', '더보기'),
        ('학원·교습소 이름, 과목, 동네로 찾기', '학원·교습소이름'),
    ]
    for good, wrong in pairs:
        if good not in blob:
            warn('화면 문구 확인 필요: %s' % good)
        if wrong in blob:
            err('붙여쓰기 오류: ' + wrong)

    # 집계 전 안내 문구
    if '아직 집계 전' not in blob:
        err('“아직 집계 전” 안내 문구 없음')
    if 'localStorage' not in app:
        err('localStorage 저장 없음')

    # 외부 CDN 금지 (로컬 자산만). 단, 상단 지도 탭은 자산이 아니라 다른 지도로 가는 링크다.
    # 예외: GA4 측정 태그(G-WZ8F4ZRRYD) — 화면 모양에 쓰이지 않는 분석 스크립트라 CDN이 죽어도 지도는 그대로 뜬다.
    SIBLING = 'https://hshsnoh-sketch.github.io/good---price---map/'
    GA_TAG = 'https://www.googletagmanager.com/gtag/js?id=G-WZ8F4ZRRYD'
    for m in re.finditer(r'(?:src|href)="(https?://[^"]+)"', html):
        url = m.group(1)
        if 'openstreetmap.org' in url or url.startswith('data:'):
            continue
        if url.startswith(SIBLING):
            continue
        if url == GA_TAG:
            continue
        # 2026-12-10: 표준 주소 표기(canonical)와 공유 카드(og:image)는 자기 사이트 주소라 자산이 아니다.
        if url.startswith('https://hshsnoh-sketch.github.io/edu-map/'):
            continue
        err('외부 자산 참조: ' + url)

    # 상단 9개 지도 탭: 다섯 지도와 같은 순서·디자인, 공통 제목 아래
    i_modes = html.find('class="modes"')
    if i_modes < 0:
        err('최상단 9개 지도 탭 없음(.modes)')
    elif i_tabs >= 0 and i_modes > i_tabs:
        err('9개 지도 탭이 분류 탭보다 아래에 있음')
    for href in (SIBLING, SIBLING + '?mode=tasty', './', SIBLING + 'parking.html', SIBLING + 'fuel.html',
                 SIBLING + 'medical.html', SIBLING + 'benefits/', SIBLING + 'entries/', SIBLING + 'events/'):
        if 'href="%s"' % href not in html:
            err('9개 지도 탭 링크 누락: ' + href)
    for lab in ('<span class="mode-t">할인</span>', '<span class="mode-t">맛집</span>',
                '<span class="mode-t">학원</span>', '<span class="mode-t">주차</span>',
                '<span class="mode-t">주유</span>',
                '<span class="mode-t">병원·약국</span>', '<span class="mode-t">혜택</span>',
                '<span class="mode-t">응모</span>', '<span class="mode-t">공연·행사</span>'):
        if lab not in html:
            err('9개 지도 탭 라벨 누락: ' + lab)
    if 'class="mode is-on"' not in html or 'aria-current="page"' not in html:
        err('학원 지도 탭이 active(aria-current)로 표시되지 않음')
    _e = html.find('>할인</span>')
    _t = html.find('>맛집</span>')
    _s = html.find('>학원</span>')
    _p = html.find('>주차</span>')
    _f = html.find('>주유</span>')
    _m = html.find('>병원·약국</span>')
    _b = html.find('>혜택</span>')
    _en = html.find('>응모</span>')
    _ev = html.find('>공연·행사</span>')
    if not (0 <= _e < _t < _s < _p < _f < _m < _b < _en < _ev):
        err('9개 지도 탭 순서가 할인 → 맛집 → 학원 → 주차 → 주유 → 병원·약국 → 혜택 → 응모 → 공연·행사가 아님')
    # 2026-12-25: 9탭 공용 모바일 가로 스크롤 스타일·다른 페이지 탭 링크
    _site_css = open(os.path.join(ROOT, 'site.css'), encoding='utf-8').read()
    for need in ('.modes-more', 'overflow-x: auto', '@media (max-width: 900px)'):
        if need not in _site_css:
            err('site.css 9탭 모바일 가로 스크롤 스타일 누락: ' + need)
    if 'repeat(8,' in _site_css:
        err('site.css에 8탭 그리드 규칙이 남아 있음')
    for _other in ('parking.html', 'medical.html'):
        _oh = open(os.path.join(ROOT, _other), encoding='utf-8').read()
        if ('href="%sevents/"' % SIBLING) not in _oh or '<span class="mode-t">공연·행사</span>' not in _oh:
            err('공연·행사 탭 링크 누락: ' + _other)
    for cls in ('.modes{', '.modes-in{', '.mode{', '.mode.is-on{'):
        if cls not in css:
            err('지도 탭 기본 스타일 누락: ' + cls)
    if 'site.css?v=' not in html:
        err('공통 탭 스타일(site.css) 링크 없음')
    # 2026-12-11: 주차·병원·약국 탭은 다른 저장소의 최신 지도로 보낸다.
    # edu-map 안의 12월 8일 사본(./parking.html·./medical.html)으로 가면 구버전이 열리므로 로컬 링크는 오류로 본다.
    if 'href="./parking.html"' in html or 'href="./medical.html"' in html:
        err('교육 홈이 구버전 주차·병원 사본으로 연결됨(다른 저장소의 최신 지도로 보내야 함)')
    # 병원·약국 탭 데이터·화면
    for required in ('medical.html', 'medical.css', 'medical.js', 'data/medical_cheonansi.json'):
        if not os.path.exists(os.path.join(ROOT, required)):
            err('병원·약국 필수 파일 없음: ' + required)
    _mp = os.path.join(ROOT, 'data', 'medical_cheonansi.json')
    if os.path.exists(_mp):
        _md = json.load(open(_mp, encoding='utf-8'))
        _mc = _md.get('counts') or {}
        if _mc.get('total') != len(_md.get('items') or []):
            err('병원·약국 전체 수 집계 불일치')
        if _mc.get('er', 0) < 7 or _mc.get('moonlight', 0) < 4 or _mc.get('pharmacy', 0) < 7:
            err(f'병원·약국 데이터 부족: {_mc}')
        if _mc.get('night', 0) < 300 or _mc.get('night', 0) != sum(1 for r in _md.get('items') or [] if 'night' in (r.get('kinds') or [])):
            err(f"병원·약국 휴일·야간 병·의원 집계 오류: {_mc.get('night')}")
        for _row in _md.get('items') or []:
            if _row.get('city') not in ('천안시', '아산시'):
                err('병원·약국 지역 값 오류: ' + str(_row.get('name')))
            if _row.get('lat') is not None and not (36.6 <= _row['lat'] <= 37.0 and 126.8 <= _row['lng'] <= 127.45):
                err('병원·약국 좌표 범위 밖: ' + str(_row.get('name')))
            if _row.get('source') == 'egen':
                _hours = _row.get('hours') or []
                if not any(h.startswith('일요일') or h.startswith('공휴일') for h in _hours):
                    _ends = [re.match(r'^(?:월|화|수|목|금)(?:[~·](?:월|화|수|목|금))*\s+\d{2}:\d{2}~(\d{2}):(\d{2})', h) for h in _hours]
                    if not any(m and int(m.group(1)) * 60 + int(m.group(2)) >= 20 * 60 for m in _ends):
                        err('휴일·야간 근거 없는 기관: ' + str(_row.get('name')))
    _mh = os.path.join(ROOT, 'medical.html')
    if os.path.exists(_mh):
        _mhtml = open(_mh, encoding='utf-8').read()
        for need in ('천안·아산 병원·약국 지도', '휴일·야간 전용', '방문 전 꼭 전화하세요', 'data-kind="night"', 'id="medical-specialty"', 'medical.js?v='):
            if need not in _mhtml:
                err('병원·약국 화면 필수 항목 없음: ' + need)
    parking_html_path = os.path.join(ROOT, 'parking.html')
    parking_js_path = os.path.join(ROOT, 'parking.js')
    parking_css_path = os.path.join(ROOT, 'parking.css')
    parking_data_path = os.path.join(ROOT, 'data', 'parking_cheonansi.json')
    for required in ('parking.html', 'parking.css', 'parking.js', 'tools/build_parking_union.py',
                     'data/parking_cheonansi.json', 'data/source/cheonan-city-corporation-parking-20250716.csv',
                     'data/source/asan-facilities-public-parking-20251231.csv',
                     'data/source/cheonan-parking-20250716-v310.json', 'site.css'):
        if not os.path.exists(os.path.join(ROOT, required)):
            err('주차지도 필수 파일 없음: ' + required)
    if os.path.exists(parking_data_path):
        pdata = json.load(open(parking_data_path, encoding='utf-8'))
        pitems = pdata.get('items') or []
        psummary = (pdata.get('meta') or {}).get('csvSummary') or {}
        cheonan = [x for x in pitems if str(x.get('id', '')).startswith('cheon-an-')]
        asan = [x for x in pitems if str(x.get('id', '')).startswith('asan-public-')]
        operator = [x for x in pitems if x not in cheonan and x not in asan]
        if len(pitems) != 82 or len(cheonan) != 55 or len(asan) != 26 or len(operator) != 1:
            err(f'주차 데이터 구성 오류: 전체 {len(pitems)} · 천안 {len(cheonan)} · 아산 {len(asan)} · 운영자 {len(operator)}')
        if psummary.get('rowCount') != 55:
            err('천안 CSV 기준 행 수(55) 누락')
        if (pdata.get('meta') or {}).get('sourceUrl') != 'https://www.data.go.kr/data/15110970/fileData.do':
            err('주차 데이터 공식 출처 URL 오류')
        if psummary.get('totalSpaces') != sum(x.get('totalSpaces', 0) for x in cheonan):
            err('천안 주차 총 면수 집계 불일치')
        summary = (pdata.get('meta') or {}).get('datasetSummary') or {}
        if summary.get('total') != 82 or summary.get('asanPublic') != 26 or summary.get('evStationConfirmed') != 12:
            err('주차 datasetSummary 불일치: ' + str(summary))
        for row in pitems:
            if not row.get('name') or not row.get('address'):
                err('주차 필수값 없음: ' + str(row.get('name')))
                break
            if row.get('lat') is None and row.get('lng') is None:
                continue
            if not (36.6 <= row.get('lat', 0) <= 37.0 and 126.8 <= row.get('lng', 0) <= 127.45):
                err('주차 좌표 범위 밖: ' + str(row.get('name')))
                break
        for row in asan:
            if row.get('lat') is not None or row.get('lng') is not None:
                err('아산 미확인 좌표를 지어냄: ' + str(row.get('name')))
                break
        # ── 공식 주차요금 보강 검증 (v3.8) ──
        FEE_UNLISTED = '공식 자료에 미기재'
        FEE_CONFIRMED = {'cheon-an-001', 'cheon-an-003', 'cheon-an-004', 'cheon-an-005', 'cheon-an-006', 'cheon-an-009', 'cheon-an-011'}
        FEE_UNMATCHED = {'cheon-an-002', 'cheon-an-007', 'cheon-an-008', 'cheon-an-010'}
        FEE_SOURCES = {'https://www.cauc.or.kr/_parking/main.asp?no=2', 'https://parking.cauc.or.kr/views/parkinglot/fee/fee.html'}
        pmeta = pdata.get('meta') or {}
        paid_rows = [x for x in cheonan if x.get('priceType') == '유료']
        free_rows = [x for x in cheonan if x.get('priceType') == '무료']
        if len(paid_rows) != 11 or len(free_rows) != 44:
            err(f'주차 CSV 무료·유료 구분이 원자료(무료 44·유료 11)와 다름: {len(free_rows)}/{len(paid_rows)}')
        if any('feeInfo' in x for x in free_rows):
            err('무료 주차장에 요금 정보가 임의로 붙음')
        fee_confirmed = {x['id'] for x in paid_rows if (x.get('feeInfo') or {}).get('status') == 'confirmed'}
        fee_unmatched = {x['id'] for x in paid_rows if (x.get('feeInfo') or {}).get('status') == 'unmatched'}
        if fee_confirmed != FEE_CONFIRMED or fee_unmatched != FEE_UNMATCHED:
            err(f'요금 매칭 시설이 공식 대조 결과와 다름: {sorted(fee_confirmed)} / {sorted(fee_unmatched)}')
        fee_meta = pmeta.get('feeEnrichment') or {}
        if fee_meta.get('confirmedSchedules') != 7 or fee_meta.get('unmatchedSchedules') != 4:
            err('요금 보강 요약 수치(7곳 확인·4곳 미매칭) 오류')
        if not FEE_SOURCES.issubset(set(fee_meta.get('officialSources') or [])):
            err('주차 데이터에 공식 요금 출처 링크 누락')
        for row in paid_rows:
            fee = row.get('feeInfo') or {}
            if not fee.get('sources') or not fee.get('matchNote') or not fee.get('schedule'):
                err('요금 근거·출처 누락: ' + str(row.get('name')))
            if fee.get('status') == 'unmatched' and any(fee.get(k) != FEE_UNLISTED for k in ('hourlyFee', 'dailyFee', 'monthlyFee')):
                err('미매칭 시설에 추정 금액이 들어감: ' + str(row.get('name')))
        by_id = {x['id']: x for x in pitems}
        shinbu4 = ((by_id.get('cheon-an-007') or {}).get('feeInfo') or {}).get('notice', '')
        if '21:00' not in shinbu4 or '익일 09:00' not in shinbu4:
            err('신부 제4 야간 무료 개방 시간(21:00~익일 09:00) 안내 누락')
        if ((by_id.get('cheon-an-011') or {}).get('feeInfo') or {}).get('monthlyFee') != FEE_UNLISTED:
            err('노태공원 월 정기권은 원자료에 없어 미기재로 남겨야 함')
    if os.path.exists(parking_html_path) and os.path.exists(parking_js_path) and os.path.exists(parking_css_path):
        phtml = open(parking_html_path, encoding='utf-8').read()
        pjs = open(parking_js_path, encoding='utf-8').read()
        pc = open(parking_css_path, encoding='utf-8').read()
        for need in ('편한 주차지도', 'data-filter="ev"', 'data-filter="free"', 'data-filter="paid"',
                     'charger-subfilters', 'charger-filter-options', 'href="parking.css?v=', 'src="parking.js?v=',
                     'href="site.css?v='):
            if need not in phtml:
                err('주차지도 화면 UI·캐시 항목 없음: ' + need)
        if 'data/parking_cheonansi.json?v=' not in pjs or 'L.popup(' not in pjs:
            err('주차지도 JSON 캐시 경로 또는 L.popup 누락')
        if 'Date.now() - state.lastPinTapAt < 700' not in pjs or 'state.selected.add(key)' not in pjs:
            err('주차지도 700ms 고스트 탭 가드 또는 다중 선택 로직 누락')
        if '.park-marker{position:relative' not in pc:
            err('주차 핀 위치 기준 CSS 누락')
        for marker in ('renderFeePanel(row)', 'feeShortLabel(row)', 'const CSV =', 'const GUIDE =', 'const LIST =',
                       'hasCoordinates(row)', 'evChargerTypes(row)'):
            if marker not in pjs:
                err('주차 요금 표시 코드 누락: ' + marker)
        if '있음 (원자료 값' not in pjs:
            err('이용 제한 원자료 값 표기(있음 (원자료 값 N)) 누락')
        if '요금·정기권 운영 목록' not in phtml or '아산시 주차포털' not in phtml:
            err('주차 요금 출처 안내 UI 누락')
        if any(url not in pjs and url not in phtml for url in FEE_SOURCES):
            err('주차 요금 공식 출처 링크가 화면·코드에 없음')
        if '.fee-panel' not in pc or '.result-fee' not in pc:
            err('주차 요금 카드·목록 요약 CSS 누락')

    # 필수 파일
    for f in ('index.html', 'style.css', 'app.js', 'data/edu.json',
              'vendor/leaflet/leaflet.js', 'vendor/leaflet/leaflet.markercluster.js',
              'vendor/leaflet/leaflet.css', 'vendor/maplibre/maplibre-leaflet.js',
              'vendor/maplibre/maplibre-gl.css', 'map-style-warm-sage.json'):
        if not os.path.exists(os.path.join(ROOT, f)):
            err('파일 없음: ' + f)

    # 브라우저 캐시 때문에 예전 디자인이 보이지 않도록 자산에 버전 쿼리를 붙인다
    for need in ('style.css?v=', 'app.js?v='):
        if need not in html:
            err('index.html 캐시 무력화 쿼리 없음: ' + need)
    if 'map-style-warm-sage.json?v=' not in app:
        err('app.js 벡터 스타일 경로에 캐시 무력화 쿼리 없음')

    # 줌 19 · 전화 · 네이버 지도
    if '건물 확대(19)' not in app:
        err('줌 19 버튼 없음')
    if 'tel:' not in app:
        err('전화(tel:) 링크 없음')
    if 'map.naver.com' not in app:
        err('네이버 지도 링크 없음')

    # 가짜 숫자(리뷰 수·평점) 흔적: 화면 문구에 실제 점수 표기가 없는지
    if re.search(r'★\s*\d', html) or re.search(r'평점\s*\d', html):
        err('가짜 평점 표기 발견')


def main():
    data = check_data()
    check_copy()
    print('항목 %d · 학습 %d · 운동 %d · 예술 %d'
          % (data['meta']['total'], data['meta']['counts']['학습'],
             data['meta']['counts']['운동'], data['meta']['counts']['예술']))
    if warns:
        print('\n주의 %d건' % len(warns))
        for w in warns:
            print('  · ' + w)
    if errors:
        print('\n오류 %d건' % len(errors))
        for e in errors:
            print('  ✗ ' + e)
        return 1
    print('\n✓ 점검 통과')
    return 0


if __name__ == '__main__':
    sys.exit(main())
