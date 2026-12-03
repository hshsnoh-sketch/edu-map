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
  천안시·아산시 전체 학원·교습소가 들어 있다.

원칙
  - 실제 조회된 원문 금액(교습과목 · 교습비(A))만 넣는다. 추정·보간 없음.
  - 이름 + 도로명주소(도로명·본번)가 정확히 일치하는 학원·교습소만 반영한다.
  - 예외로, 원본 주소가 비어 있는 경우에 한해 이름이 원본 전체에서 1곳뿐이고
    전화번호까지 같으면 그 원본 금액을 반영한다(전화 일치로 표시).
  - 적용일(최종 교습비 변경일)을 feeAsOf 에, 출처를 feeSrc 에 남긴다.
  - 대상: data/edu.json 의 나이스 학원·교습소 전체(천안·아산).
"""
import json, os, re, collections, sys
import openpyxl

BASE = '/workspace'
DL = os.path.join(BASE, 'downloads')
OUT = os.path.join(BASE, 'edu-map', 'data', 'edu.json')
SCOPE = '천안·아산 전체'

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
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    ws = wb[wb.sheetnames[0]]
    ws.reset_dimensions()   # 원본 파일은 dimension 정보가 없어 전체 행을 읽도록 초기화
    recs, cur, sub = [], None, 0
    for r in ws.iter_rows(min_row=6, values_only=True):
        if not r:
            continue
        seq, name, tel, addr, founder, info = r[0], r[1], r[2], r[3], r[4], r[5]
        if seq not in (None, '') and name:
            cur = dict(name=str(name).strip(), tel=re.sub(r'[^0-9]', '', str(tel or '')),
                       addr=(str(addr).strip() if addr else ''),
                       founder=(str(founder).strip() if founder else ''), series=(info or '').strip(),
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
    a = (a or '').replace(',', ' ').replace('충청남도', '').replace('충남', '')
    m = re.search(r'([가-힣0-9]+(?:대로|로|길))\s*(\d+)(?:-(\d+))?', a)
    return (m.group(1) + ' ' + m.group(2)) if m else None


def ntels(s):
    return re.sub(r'[^0-9]', '', s or '')


def won(s):
    s = re.sub(r'[^0-9]', '', str(s or ''))
    return int(s) if s else 0


def fill_item(it, rows, match_by_phone=False):
    """원본 레코드 묶음 → 항목의 fee / feeAsOf / feeSrc 채우기. 채웠으면 True."""
    seen, keep = set(), []
    for r in rows:
        label = re.sub(r'\s+', ' ', (r['subject'] or r['process'] or '')).strip()
        amt = won(r['fee_a'])
        if not label or amt <= 0:
            continue
        k = (label, amt, r['minutes'])
        if k in seen:
            continue
        seen.add(k)
        keep.append((label, amt, r['minutes'], r['applied']))
    if not keep:
        return False
    cnt = collections.Counter(k[0] for k in keep)
    parts = []
    for label, amt, minutes, ap in keep:
        if cnt[label] > 1 and minutes:
            label = '%s(총%s분)' % (label, minutes)
        parts.append('%s:%d' % (label, amt))
    it['fee'] = ', '.join(parts)
    dates = [k[3] for k in keep if re.fullmatch(r'\d{8}', k[3] or '')]
    it['feeAsOf'] = max(dates) if dates else ('조정중' if any(k[3] == '조정중' for k in keep) else '')
    it['feeSrc'] = ('나이스 학원민원서비스(충청남도교육청) 2026-12-03 조회'
                    + (' · 전화 일치 확인' if match_by_phone else ''))
    it['feeFull'] = True
    return True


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
    by_name = collections.defaultdict(list)
    for r in recs:
        k = naddr(r['addr'])
        if k:                       # 주소가 비어 있는 원본은 주소 대조에서 제외(전화 대조로만)
            by_key[(nname(r['name']), k)].append(r)
        by_name[nname(r['name'])].append(r)

    data = json.load(open(OUT, encoding='utf-8'))
    items = [it for it in data['items'] if it['src'].startswith('나이스')]
    todo = [it for it in items if not (it.get('fee') or '').strip()]

    filled_now, filled_phone, no_amount, unmatched = 0, 0, [], []
    for it in todo:
        k = naddr(it['addr'])
        rows = by_key.get((nname(it['n']), k)) if k else None
        if rows and fill_item(it, rows):
            filled_now += 1
            continue
        if rows:                    # 이름+주소는 맞는데 교습비가 0으로만 신고됨
            no_amount.append(it)
            continue
        # 원본 주소가 비어 있는 경우: 이름이 원본에 1곳뿐 + 전화번호 일치 → 채움
        cand = by_name.get(nname(it['n']), [])
        cand_tels = {ntels(r['tel']) for r in cand if ntels(r['tel'])}
        mine = ntels(it.get('tel'))
        if len(cand_tels) == 1 and mine and mine in cand_tels:
            if fill_item(it, cand, match_by_phone=True):
                filled_now += 1
                filled_phone += 1
                continue
        unmatched.append(it)

    # 같은 자료로 다시 돌려도 집계가 흔들리지 않도록, 이 출처로 채워진 전체 건수로 센다
    filled = sum(1 for it in items if it.get('feeSrc'))
    print('\n대상 %d곳 · 이번에 비어 있던 %d곳 → 새로 반영 %d (그중 전화 일치 %d) · 누적 %d · 금액 없음 %d · 못 찾음 %d'
          % (len(items), len(todo), filled_now, filled_phone, filled, len(no_amount), len(unmatched)))
    for it in unmatched:
        print('  못 찾음:', it['n'], '|', it['addr'])
    for it in no_amount:
        print('  금액 없음:', it['n'], '|', it['addr'])

    meta = data['meta']
    meta['feeFilled'] = dict(scope=SCOPE, target=len(items), blankBefore=len(todo), filledNow=filled_now,
                             filled=filled, noAmount=len(no_amount), noAmountItems=[i['n'] for i in no_amount],
                             unmatched=len(unmatched),
                             totalWithFee=sum(1 for i in data['items'] if (i.get('fee') or '').strip()))
    src = dict(name='나이스 학원민원서비스 · 충청남도교육청 · 학원·교습소 정보(교습비등)',
               asOf='2026-12-03 조회·내려받기', count=filled,
               url='https://hakwon.neis.go.kr/nxui/index.html',
               note='천안시·아산시 전체 학원·교습소의 교습과정별 교습비(A). 수강료가 비어 있던 곳을 교습과목명과 함께 옮김')
    if len(meta['sources']) >= 4:
        meta['sources'][3] = src
    else:
        meta['sources'].append(src)

    json.dump(data, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('저장', OUT)


if __name__ == '__main__':
    main()
