#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""주차 데이터 v3.11 재생성 스크립트.

입력(모두 저장소 안에 있음):
  data/source/cheonan-parking-20250716-v310.json  — v3.10 천안 55곳(요금 보강 포함) 기준본
  data/source/asan-facilities-public-parking-20251231.csv — 아산시시설관리공단 공식 CSV(EUC-KR, 26행)
  data/source/keco-ev-cheonan-asan-undated.csv — 환경공단 지역 추출본(참고용, 좌표·커넥터로 쓰지 않음)

출력: data/parking_cheonansi.json (천안 55 + 아산 공영 26 + 운영자 확인 1 = 82, 좌표가 확인된 56곳만 핀)

규칙:
  · 원본에 없는 좌표·요금·운영시간은 만들지 않는다. 확인되지 않은 값은 null 또는 '공식 자료에 미기재'.
  · 천안 55곳 필드·요금 정보는 건드리지 않고 출처·지역·운영자 필드만 보강한다.
  · 아산 26행은 좌표를 만들지 않으므로 지도 핀 없이 목록·상세에만 나온다.
"""
import csv
import json
import os
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'data', 'source')
OUT = os.path.join(ROOT, 'data', 'parking_cheonansi.json')

CHEONAN_CSV = 'https://www.data.go.kr/data/15110970/fileData.do'
ASAN_CSV = 'https://www.data.go.kr/data/15140259/fileData.do'
ASAN_FEE = 'https://parking.asanfmc.or.kr/parkingfeeinfo'
ASAN_INFO = 'https://parking.asanfmc.or.kr/parkinginfo'
ASAN_HOME = 'https://parking.asanfmc.or.kr/'
CAUC_INFO = 'https://www.cauc.or.kr/_parking/main.asp?no=1'
EV_NEWS = 'https://www.hyundaimotorgroup.com/ko/news/CONT0000000000192030'
KORAIL = 'https://knpark.com/parkInfo/parkInfoDetail.do?pluNo=130124'
KORAIL_API = 'https://knpark.com/parkInfo/getParkingLotDetail.do?PARKING_LOT_CD=130124'
PRIVATE_SECONDARY = 'https://app.modu.kr/p/82419'

# 천안도시공사 시설안내에서 시설명·주소가 일치하는 11곳 + 천안종합운동장(운영사 공식 발표) = 12곳.
# 값은 '충전 속도 구분'이며 커넥터 규격·실시간 상태가 아니다. 성정 제2는 주소가 엇갈려 제외.
EV = {
    'cheon-an-001': ['급속'], 'cheon-an-005': ['급속'],
    'cheon-an-011': ['완속'], 'cheon-an-012': ['급속'],
    'cheon-an-013': ['급속', '완속'], 'cheon-an-017': ['급속'],
    'cheon-an-022': ['급속'], 'cheon-an-024': ['완속'],
    'cheon-an-027': ['급속'], 'cheon-an-035': ['급속'],
    'cheon-an-042': ['급속'], 'cheon-an-055': ['급속'],
}
# 아산 주차포털 '시설안내'에 개별 행으로 명시된 운영시간만 넣는다.
ASAN_HOURS = {
    '온양온천시장 공영주차타워': '08:00~22:00',
    '온양온천시장 복합지원센터': '08:00~22:00',
    '온양온천역 제1공영주차장': '08:00~22:00 (5일장 이용제한 별도)',
    '온양온천역 제4공영주차장': '08:00~22:00',
    '아산시청 부설주차장': '평일 08:00~19:00, 주말·공휴일 무료개방',
    '배방읍 행정복지센터 부설주차장': '평일 08:00~19:00, 주말·공휴일 무료개방',
    '캠핑용자동차 전용공영주차장': '24시간(무인), 캠핑용자동차 월정기권 전용',
    **{name: '24시간 운영' for name in [
        '북수리 제1공영주차장', '온천동 제2공영주차장', '온천동 제3공영주차장',
        '공수리 제1공영주차장', '세교리 제1공영주차장', '매곡리 제1공영주차장',
        '탕정 지중해마을 공영주차장', '장재리 제1공영주차장', '장재리 제4공영주차장',
        '공수리 제2공영주차장', '공수리 제3공영주차장', '모종동 제1공영주차장',
        '한들물빛도시 제1공영주차장']}
}
# CSV 면수와 시설안내 면수가 다른 3곳은 둘 다 밝히고 하나로 단정하지 않는다.
CAPACITY_CONFLICTS = {'온양온천시장 공영주차타워': 171, '온양온천시장 복합지원센터': 174, '아산시청 부설주차장': 852}
UNLISTED = '공식 자료에 미기재'


def won(value, unit):
    return f'{value:,}원 / {unit}' if value not in (None, '', '해당없음') else UNLISTED


def read_asan_csv():
    raw = open(os.path.join(SRC, 'asan-facilities-public-parking-20251231.csv'), 'rb').read()
    rows = list(csv.DictReader(raw.decode('euc-kr').splitlines()))
    assert len(rows) == 26, f'아산 CSV 행 수 {len(rows)}'
    return rows


def asan_rows():
    added = []
    for i, r in enumerate(read_asan_csv(), 1):
        name = r['주차장명']
        special = (r['특이사항'] or '').strip()
        if special == '없음':
            special = ''
        daily = None if r['1일주차권요금'].strip() in ('', '해당없음') else int(r['1일주차권요금'])
        monthly = None if r['월정기권요금'].strip() in ('', '해당없음') else int(r['월정기권요금'])
        has_fee = daily is not None or monthly is not None or '10분' in special
        fee = {
            'status': 'partial' if has_fee else 'unmatched',
            'schedule': '아산 시설관리공단 원본',
            'hourlyFee': special if '10분' in special else UNLISTED,
            'dailyFee': won(daily, '1일주차권'),
            'monthlyFee': won(monthly, '월 정기권'),
            'matchNote': '2025-12-31 공식 원본 해당 행 기준. 현장 최신 요금과 운영 상태는 별도 확인이 필요합니다.',
            'notice': special,
            'conditions': [],
            'sources': [ASAN_CSV, ASAN_FEE, ASAN_INFO],
        }
        # 포털 요금표에서 시설 행과 요금이 직접 연결된 3곳만 구간 요금을 확정 표시한다.
        if name == '온양온천시장 공영주차타워':
            fee.update(status='confirmed', schedule='아산 주차포털 요금표',
                       hourlyFee='최초 30분 무료 · 30분 초과 1시간 이하 500원 · 1시간 초과 10분마다 200원',
                       notice='평일 점심 무료: 11:30~12:30 입차 후 1시간 무료, 12:30~13:00 입차는 13:30까지 무료 (2026-11-16부터).',
                       matchNote='아산 주차포털 요금표에서 시설 행과 요금을 직접 확인했습니다. 현장 운영 상태는 다시 확인해 주세요.')
            fee['sources'].append(ASAN_HOME)
        elif name == '아산시청 부설주차장':
            fee.update(status='confirmed', schedule='아산 주차포털 요금표',
                       hourlyFee='최초 120분 무료 · 120분 초과 후 10분 이내 1,000원 · 이후 10분당 200원',
                       dailyFee='7,000원 / 1일 최대',
                       matchNote='아산 주차포털 요금표에서 해당 시설 행을 직접 확인했습니다. 운영시간과 요금징수 시간은 다를 수 있습니다.')
        elif name == '모종동 재1공영주차장' or name == '모종동 제1공영주차장':
            fee.update(status='confirmed', schedule='아산 주차포털 요금표',
                       hourlyFee='최초 30분 무료 · 30분 초과 10분마다 200원 · 1시간 초과 10분마다 300원',
                       dailyFee='8,000원 / 1일 최대',
                       matchNote='아산 주차포털 요금표에서 해당 시설 행을 직접 확인했습니다. 정기권 요금은 2025-12-31 원본 기준입니다.')
        spaces = int(r['주차구획수'])
        # CSV '특이사항'에는 요금 규정과 실제 이용 제한이 섞여 있다. 요금 문구는 상세 '특이사항'과
        # 요금 카드에만 두고, '이용 제한'에는 이용을 막는 내용만 남긴다.
        restrict = special if any(word in special for word in ('불가', '제한', '견인', '미출차', '예정')) else ''
        note = (f"2025-12-31 CSV는 {spaces}면, 주차포털 시설안내는 {CAPACITY_CONFLICTS[name]}면으로 차이가 있습니다."
                if name in CAPACITY_CONFLICTS else special)
        added.append({
            'id': f'asan-public-{i:03d}',
            'name': name,
            'priceType': r['요금정보'].strip(),
            'region': '아산',
            'parkingCategory': r['주차장구분'].strip(),
            'operator': r['관리기관명'].strip(),
            'address': r['주소'].strip(),
            'totalSpaces': spaces,
            'accessibleSpaces': None, 'pregnantSpaces': None, 'compactSpaces': None, 'evSpaces': None,
            'restrictions': restrict,
            'lat': None, 'lng': None,
            'operatingHours': ASAN_HOURS.get(name),
            'operationSource': ASAN_INFO,
            'specialNotes': note,
            'dataDate': r['데이터기준일자'],
            'sourceUrl': ASAN_CSV,
            'feeInfo': fee,
        })
    return added


def operator_row():
    return {
        'id': 'asan-private-korail-plaza2',
        'name': '천안아산역 광장2 주차장',
        'priceType': '유료',
        'region': '아산',
        'parkingCategory': '민영(보조자료 분류)',
        'operator': '코레일네트웍스',
        'address': '충청남도 아산시 배방읍 희망로 100 천안아산광장2 주차장',
        'totalSpaces': 260,
        'accessibleSpaces': None, 'pregnantSpaces': None, 'compactSpaces': None, 'evSpaces': None,
        'restrictions': '',
        # 운영자 공개 조회의 입구 좌표. 주소 지오코딩으로 만든 값이 아니다.
        'lat': 36.7921159911169, 'lng': 127.1021417426888,
        'operatingHours': '평일·주말·공휴일 00:00~23:59',
        'operationSource': KORAIL_API,
        'dataDate': '2026-12-06 확인',
        'sourceUrl': KORAIL,
        'categorySource': PRIVATE_SECONDARY,
        'coordinateSource': KORAIL_API,
        'feeInfo': {
            'status': 'confirmed',
            'schedule': '코레일네트웍스 공식 안내',
            'hourlyFee': '기본 30분 1,000원 · 추가 10분당 500원',
            'dailyFee': '13,000원 / 1일 최대',
            'monthlyFee': '80,000원 / 월 정기권',
            'matchNote': '운영자 공식 안내에 주소·요금·운영시간이 명시되어 있습니다. 민영 분류는 보조 플랫폼의 표기입니다.',
            'conditions': ['철도이용 30%, 경차·유공자·장애인·친환경·다자녀 50% 할인; 적용 조건은 공식 안내 확인. 정기권 중복 할인 불가.'],
            'sources': [KORAIL, KORAIL_API, PRIVATE_SECONDARY],
        },
    }


def build():
    data = json.load(open(os.path.join(SRC, 'cheonan-parking-20250716-v310.json'), encoding='utf-8'))
    base = data['items']
    assert len(base) == 55, len(base)
    for row in base:
        row.update(region='천안', parkingCategory='공영', operator='천안도시공사',
                   sourceUrl=CHEONAN_CSV, operatingHours=None)
        for key in ('evStationConfirmed', 'evChargers', 'evSource', 'evNote'):
            row.pop(key, None)
        if row['id'] in EV:
            source = EV_NEWS if row['id'] == 'cheon-an-055' else CAUC_INFO
            row['evStationConfirmed'] = True
            row['evChargers'] = [{'type': kind, 'source': source} for kind in EV[row['id']]]
            row['evNote'] = ('천안종합운동장 내 3개 구역 충전소. 100kW급 급속; 개별 커넥터 규격은 미확인.'
                             if row['id'] == 'cheon-an-055' else
                             '시설안내에서 충전 속도 구분만 확인; 커넥터 규격 및 실시간 상태는 미확인.')
        elif row['id'] == 'cheon-an-029':
            row['evNote'] = '공식 자료 간 주소가 달라 동일 충전소 여부 확인 보류.'

    items = base + asan_rows() + [operator_row()]
    data['items'] = items
    counts = Counter(row['priceType'] for row in items)
    with_coords = sum(1 for row in items if row.get('lat') is not None and row.get('lng') is not None)
    data['meta']['coverage'] = '천안도시공사 공영 55개, 아산 시설관리공단 공영 26개 및 운영자 확인 주차장 1개; 전체 목록이 아님'
    data['meta']['limitations'] = [
        '공공데이터 설명문과 다운로드 CSV의 행 수·일부 합계가 달라 지도는 CSV 원본 값을 기준으로 함.',
        'CSV에는 운영시간과 세부 요금이 없어 해당 항목은 제공하지 않음.',
        'CSV의 전기차 값은 전기차 구획 수이며 충전기 타입·운영사·출력·실시간 상태가 아님.',
        '아산 원본과 철도 운영자 정보는 좌표가 없는 경우 목록에서만 보여 주며 핀을 추정하지 않음.',
        '아산 원본은 2025-12-31 기준이며 현재 운영·요금과 다를 수 있음.',
    ]
    data['meta']['extraSources'] = [
        {'title': '아산시시설관리공단 공영주차장 운영현황', 'url': ASAN_CSV, 'date': '2025-12-31', 'count': 26},
        {'title': '코레일네트웍스 천안아산역 광장2', 'url': KORAIL, 'checkedOn': '2026-12-06', 'count': 1},
        {'title': '천안도시공사 공영주차장 시설이용안내', 'url': CAUC_INFO, 'checkedOn': '2026-12-06'},
    ]
    data['meta']['datasetSummary'] = {
        'updatedOn': '2026-12-07',
        'total': len(items),
        'cheonanPublic': sum(1 for r in items if r.get('region') == '천안'),
        'asanPublic': sum(1 for r in items if str(r.get('id', '')).startswith('asan-public')),
        'operatorConfirmed': sum(1 for r in items if not str(r.get('id', '')).startswith(('cheon-an', 'asan-public'))),
        'withCoordinates': with_coords,
        'withoutCoordinates': len(items) - with_coords,
        'evStationConfirmed': sum(1 for r in items if r.get('evStationConfirmed')),
        'free': counts['무료'], 'paid': counts['유료'], 'mixed': counts['혼합'],
    }
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, separators=(',', ':'))
        f.write('\n')
    print(f"OK: 천안 {len(base)} + 아산 {len(items) - len(base) - 1} + 운영자 확인 1 = {len(items)}곳 · "
          f"좌표 {with_coords}곳 · 전기차충전소 확인 {data['meta']['datasetSummary']['evStationConfirmed']}곳")


if __name__ == '__main__':
    build()
