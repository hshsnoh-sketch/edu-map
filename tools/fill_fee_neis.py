#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""나이스 학원민원서비스(충청남도교육청) 교습비 → data/edu.json 의 fee 채 우기

입력
  /workspace/downloads/acaInstiList_20261203_천안시.xlsx      (학원, 1~3분할)
  /workspace/downloads/acaInstiList_20261203_천안시-2.xlsx
  /workspace/downloads/acaInstiList_20261203_천안시-3.xlsx
  /workspace/downloads/acaInstiList_20261203_천안시-4.xlsx     (교습소)
  /workspace/downloads/acaInstiList_20261203_아산시.xlsx       (교습소)
  /workspace/downloads/acaInstiList_20261203_아산시-2.xlsx     (학원)

  위 파일은 https://hakwon.neis.go.kr/nxui/index.html → 학원·교습소정보 →
  행정구역(천안시/아산시) + 학원/교습소 선택 → 조회 → 엑셀내려받기 로 받은 원본이다.

원칙
  - 실제 조회된 원문 금액(교습과목 · 교습비(A))만 넣는다. 추정·보간 없음.
  - 이름 + 도로명주소(도로명·본번)가 정확히 일치하는 학원·교습소만 반영한다.
  - 적용일(최종 교습비 변경일)을 feeAsOf 에, 출처를 feeSrc 에 남긴다.
"""
import json, os, re, collections, sys
import openpyxl

BASE = '/workspace'
DL = os.path.join(BASE, 'downloads')
OUT = os.path.join(BASE, 'edu-map', 'data', 'edu.json')
TARGETS = ['불당동', '성성동', '백석동', '두정동', '탕정면']

FILES = {
    'acaInstiList_20261203_천안시.xlsx': '학원',
    'acaInstiList_20261203_천안시-2.xlsx': '학원',
    'acaInstiList_20261203_천안시-3.xlsx': '학원',
    'acaInstiList_20261203_천안시-4.xlsx': '교습소',
    'acaInstiList_20261203_아산시.xlsx': '교습소',
    'acaInstiList_20261203_아산시-2.xlsx': '학원',
}


def parse_file(path):
    """레코드 1건 = 3줄(교습계열 / 교습과정 / 교습과목)."""
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb[wb.sheetnames[0]]
    recs, cur, sub = [], None, 0
    for r in ws.iter_rows(min_row=6, values_only=True):
        if not r:
            continue
        seq, name, tel, addr, founder, info = r[0], r[1], r[2], r[3], r[4], r[5]
        if seq not in (None, '') and name:
            cur = dict(name=str(name).strip(), tel=(tel or '').strip(), addr=(addr or '').strip(),
                       founder=(founder or '').strip(), series=(info or '').strip(),
                       cap=r[6], term=r[7], minutes=str(r[8] or '').strip(),
                       fee_a=r[10], applied=str(r[12] or '').strip(), process='', subject='')
            recs.append(cur)
            sub = 0
        elif cur is not None and info:
            if sub == 0:
                cur['process'] = str(info).strip()
            elif sub == 1:
                cur['subject'] = str(info).strip()
            sub += 1
    wb.close()
    return recs


def nname(s):
    s = re.sub(r'\s+', '', s or '')
    return s.replace('(주)', '').replace('(법인)', '').replace('㈜', '')


def naddr(a):
    a = (a or '').replace('충청남도', '').replace('충남', '')
    m = re.search(r'([가-힣0-9]+(?:대로|로|길))\s*(\d+)(?:-(\d+))?', a)
    return (m.group(1) + ' ' + m.group(2)) if m else None


def won(s):
    s = re.sub(r'[^0-9]', '', str(s or ''))
    return int(s) if s else 0


def main():
    recs = []
    for fn in FILES:
        p = os.path.join(DL, fn)
        if not os.path.exists(p):
            print('없음(건너뜀):', p)
            continue
        got = parse_file(p)
        print('%-42s %5d건' % (fn, len(got)))
        recs += got

    by_key = collections.defaultdict(list)
    for r in recs:
        by_key[(nname(r['name']), naddr(r['addr']))].append(r)

    data = json.load(open(OUT, encoding='utf-8'))
    items = [it for it in data['items'] if it['dong'] in TARGETS and it['src'].startswith('나이스')]
    todo = [it for it in items if not (it.get('fee') or '').strip()]

    filled_now, no_amount, unmatched = 0, [], []
    for it in todo:
        rows = by_key.get((nname(it['n']), naddr(it['addr'])))
        if not rows:
            unmatched.append(it)
            continue
        seen, keep = set(), []
        for r in rows:
            label = (r['subject'] or r['process'] or '').strip()
            amt = won(r['fee_a'])
            if not label or amt <= 0:
                continue
            k = (label, amt, r['minutes'])
            if k in seen:
                continue
            seen.add(k)
            keep.append((label, amt, r['minutes'], r['applied']))
        if not keep:
            no_amount.append(it)
            continue
        cnt = collections.Counter(k[0] for k in keep)
        parts = []
        for label, amt, minutes, ap in keep:
            if cnt[label] > 1 and minutes:
                label = '%s(총%s분)' % (label, minutes)
            parts.append('%s:%d' % (label, amt))
        it['fee'] = ', '.join(parts)
        dates = [k[3] for k in keep if re.fullmatch(r'\d{8}', k[3] or '')]
        it['feeAsOf'] = max(dates) if dates else ('조정중' if any(k[3] == '조정중' for k in keep) else '')
        it['feeSrc'] = '나이스 학원민원서비스(충청남도교육청) 2026-12-03 조회'
        it['feeFull'] = True
        filled_now += 1

    # 같은 자료로 다시 돌려도 집계가 흔들리지 않도록, 이 출처로 채워진 전체 건수로 센다
    filled = sum(1 for it in items if it.get('feeSrc'))
    print('\n대상 %d곳 · 이번에 비어 있던 %d곳 → 새로 반영 %d (누적 %d) · 금액 없음 %d · 못 찾음 %d'
          % (len(items), len(todo), filled_now, filled, len(no_amount), len(unmatched)))
    for it in unmatched:
        print('  못 찾음:', it['n'], '|', it['addr'])
    for it in no_amount:
        print('  금액 없음:', it['n'], '|', it['addr'])

    meta = data['meta']
    meta['feeFilled'] = dict(scope='·'.join(TARGETS), target=len(items), asked=filled + len(no_amount) + len(unmatched),
                             filled=filled, noAmount=len(no_amount), unmatched=len(unmatched),
                             totalWithFee=sum(1 for i in data['items'] if (i.get('fee') or '').strip()))
    src = dict(name='나이스 학원민원서비스 · 충청남도교육청 · 학원·교습소 정보(교습비등)',
               asOf='2026-12-03 조회·내려받기', count=filled,
               url='https://hakwon.neis.go.kr/nxui/index.html',
               note='5개 동네(불당·성성·백석·두정·탕정면) 수강료 미기재 학원·교습소의 교습과정별 교습비(A)')
    if len(meta['sources']) >= 4:
        meta['sources'][3] = src
    else:
        meta['sources'].append(src)

    json.dump(data, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('저장', OUT)


if __name__ == '__main__':
    main()
