#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""천안·아산 내 아이 교육지도 데이터 빌드
입력(실제 공공데이터만):
  1) 나이스 학원교습소정보 (충청남도교육청, 2026-12-03 조회)  /workspace/downloads/학원교습소정보.csv
  2) 행안부 지방행정 인허가 생활_체육도장업/수영장업/체력단련장업/무도장업/무도학원업
     (충남, /workspace/edu-work/dojo_cn.bin 안의 CSV)
  3) 소상공인시장진흥공단 상가(상권)정보 충남 (2026-09)  → 도로명주소 건물 좌표 매칭
출력: /workspace/edu-map/data/edu.json
"""
import csv, io, json, math, re, collections, zipfile, datetime, os, sys

BASE = '/workspace/edu-work'
NEIS = '/workspace/downloads/학원교습소정보.csv'
SANG = '/workspace/gp-work/sangga/소상공인시장진흥공단_상가(상권)정보_충남_202609.csv'
ZIP = os.path.join(BASE, 'dojo_cn.bin')
OUT = '/workspace/edu-map/data/edu.json'
ASOF = '2026-12-03'
TODAY = datetime.date(2026, 12, 3)
CITIES = ('천안시 서북구', '천안시 동남구', '아산시')

# ────────────────────────── 1. 주소 파서 ──────────────────────────
def norm_space(s):
    return re.sub(r'\s+', '', (s or '').strip())

def parse_road(addr):
    """도로명주소 → (city, gu, road(공백제거), 본번, 부번)"""
    a = (addr or '').replace('충청남도', '').replace('충남', '').strip()
    a = re.sub(r'\([^)]*\)', ' ', a)
    a = re.sub(r'\s+', ' ', a).strip()
    m = re.match(r'^(천안시|아산시)\s*(서북구|동남구)?\s*(.*)$', a)
    if not m:
        return None
    city, gu, rest = m.group(1), (m.group(2) or ''), m.group(3).strip()
    mm = re.match(r'^(.+?)\s+(\d+)(?:-(\d+))?(\s|,|$)', rest)
    if not mm:
        return None
    road = norm_space(mm.group(1))
    if not road:
        return None
    return city, gu, road, mm.group(2), (mm.group(3) or '0')

def parse_jibun(addr):
    a = (addr or '').replace('충청남도', '').replace('충남', '').strip()
    a = re.sub(r'\([^)]*\)', ' ', a)
    a = re.sub(r'\s+', ' ', a).strip()
    m = re.match(r'^(천안시|아산시)\s*(서북구|동남구)?\s*(.*)$', a)
    if not m:
        return None
    city, gu, rest = m.group(1), (m.group(2) or ''), m.group(3).strip()
    mm = re.match(r'^([가-힣0-9]+?(?:동|읍|면|가))\s*(산)?\s*(\d+)(?:-(\d+))?', rest)
    if not mm:
        return None
    return city, gu, mm.group(1), mm.group(3), (mm.group(4) or '0')

# ────────────────── 1-1. 동(법정동·읍·면) 판정용 색인 ──────────────────
# 상가(상권)정보의 법정동명에서 ①법정동 화이트리스트 ②도로명→법정동 색인을 만든다.
DONG_CTX = {'legal': {}, 'exact': {}, 'bon': {}, 'road': {}}
DONG_TOKEN = re.compile(r'(?<![가-힣0-9])([가-힣]{1,8}(?:동|읍|면))(?![가-힣0-9])')

def build_dong_context():
    """① 천안·아산 법정동/읍/면 화이트리스트 ② 도로명주소→법정동 색인(번지·본번·도로 단위)"""
    legal = collections.defaultdict(collections.Counter)
    exact = collections.defaultdict(collections.Counter)
    bon = collections.defaultdict(collections.Counter)
    roads = collections.defaultdict(collections.Counter)
    with open(SANG, encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            d = (row['법정동명'] or '').strip()
            if row['시군구명'] not in CITIES or not d or not re.search(r'(동|읍|면)$', d):
                continue
            reg = region_of(row['도로명주소'])
            if not reg:
                continue
            legal[reg][d] += 1
            p = parse_road(row['도로명주소'])
            if not p:
                continue
            exact[(reg, p[2], p[3], p[4])][d] += 1
            bon[(reg, p[2], p[3])][d] += 1
            roads[(reg, p[2])][d] += 1
    DONG_CTX.update(legal=dict(legal), exact=dict(exact), bon=dict(bon), road=dict(roads))


# ────────────────────────── 2. 상가 좌표 인덱스 ──────────────────────────
def build_sang_index():
    roads = collections.defaultdict(list)      # (city, road) -> [(bon, bu, lat, lng)]
    jibun = collections.defaultdict(list)      # (city, gu, dong, bon, bu) -> [(lat, lng)]
    with open(SANG, encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            if row['시군구명'] not in CITIES:
                continue
            try:
                lat, lng = float(row['위도']), float(row['경도'])
            except Exception:
                continue
            p = parse_road(row['도로명주소'])
            if p:
                roads[(p[0], p[2])].append((p[3], p[4], lat, lng))
            j = parse_jibun(row['지번주소'])
            if j:
                jibun[(j[0], j[1], j[2], j[3], j[4])].append((lat, lng))
    return roads, jibun

def locate(addr, roads, jibun):
    """도로명주소 → (lat, lng, 방식, 비고)"""
    p = parse_road(addr)
    if p:
        arr = roads.get((p[0], p[2]))
        if arr:
            ex = [x for x in arr if x[0] == p[3] and x[1] == p[4]]
            if ex:
                return sum(x[2] for x in ex) / len(ex), sum(x[3] for x in ex) / len(ex), 'building', p[2] + ' ' + p[3]
            sb = [x for x in arr if x[0] == p[3]]
            if sb:
                return sum(x[2] for x in sb) / len(sb), sum(x[3] for x in sb) / len(sb), 'sameBon', p[2] + ' ' + p[3]
    return None

# ────────────────────────── 3. EPSG:5174 → WGS84 ──────────────────────────
A_BESSEL = 6377397.155
F_BESSEL = 1 / 299.1528128
E2 = F_BESSEL * (2 - F_BESSEL)
LAT0 = math.radians(38.0)
LON0 = math.radians(127.0)
K0 = 1.0
FE = 200000.0
FN = 500000.0

def tm_inverse(x, y):
    """Korean 1985 / Central Belt (Bessel) 역변환 → Bessel 경위도(rad)"""
    ep2 = E2 / (1 - E2)
    M0 = A_BESSEL * ((1 - E2 / 4 - 3 * E2**2 / 64 - 5 * E2**3 / 256) * LAT0
                     - (3 * E2 / 8 + 3 * E2**2 / 32 + 45 * E2**3 / 1024) * math.sin(2 * LAT0)
                     + (15 * E2**2 / 256 + 45 * E2**3 / 1024) * math.sin(4 * LAT0)
                     - (35 * E2**3 / 3072) * math.sin(6 * LAT0))
    M = (y - FN) / K0 + M0
    mu = M / (A_BESSEL * (1 - E2 / 4 - 3 * E2**2 / 64 - 5 * E2**3 / 256))
    e1 = (1 - math.sqrt(1 - E2)) / (1 + math.sqrt(1 - E2))
    phi1 = (mu + (3 * e1 / 2 - 27 * e1**3 / 32) * math.sin(2 * mu)
            + (21 * e1**2 / 16 - 55 * e1**4 / 32) * math.sin(4 * mu)
            + (151 * e1**3 / 96) * math.sin(6 * mu)
            + (1097 * e1**4 / 512) * math.sin(8 * mu))
    C1 = ep2 * math.cos(phi1)**2
    T1 = math.tan(phi1)**2
    N1 = A_BESSEL / math.sqrt(1 - E2 * math.sin(phi1)**2)
    R1 = A_BESSEL * (1 - E2) / (1 - E2 * math.sin(phi1)**2)**1.5
    D = (x - FE) / (N1 * K0)
    lat = phi1 - (N1 * math.tan(phi1) / R1) * (D**2 / 2
              - (5 + 3 * T1 + 10 * C1 - 4 * C1**2 - 9 * ep2) * D**4 / 24
              + (61 + 90 * T1 + 298 * C1 + 45 * T1**2 - 252 * ep2 - 3 * C1**2) * D**6 / 720)
    lon = LON0 + (D - (1 + 2 * T1 + C1) * D**3 / 6
                  + (5 - 2 * C1 + 28 * T1 - 3 * C1**2 + 8 * ep2 + 24 * T1**2) * D**5 / 120) / math.cos(phi1)
    return lat, lon

def to_wgs(lat_b, lon_b, x0=0.0, y0=0.0, a11=1.0, a12=0.0, a21=0.0, a22=1.0):
    """Bessel 경위도(rad) → WGS84. 아핀 보정(체육시설 좌표 ↔ 상가 건물 좌표 실측 대조로 적합)"""
    la = a11 * (lat_b - LAT0) + a12 * (lon_b - LON0) + LAT0 + x0
    lo = a21 * (lat_b - LAT0) + a22 * (lon_b - LON0) + LON0 + y0
    return math.degrees(la), math.degrees(lo)

# ────────────────────────── 4. 분류 ──────────────────────────
# 2026-12-10 v3.19: 화면 분류 '종합보습'과 '종합(전과목)'을 '종합·보습' 하나로 통합.
SUB_ALL_SUBJECT = '종합·보습'
MUSIC = ('피아노', '바이올린', '비올라', '첼로', '음악', '성악', '실용음악', '드럼', '기타', '플루트', '클라리넷',
         '색소폰', '트럼펫', '국악', '가야금', '해금', '판소리', '우쿨렐레', '오카리나', '작곡', '보컬', '뮤지컬')
ART = ('미술', '회화', '조소', '소묘', '데생', '디자인', '만화', '애니', '웹툰', '공예', '도예', '서예', '캘리')
DANCE = ('무용', '발레', '댄스', '방송댄스', '한국무용', '현대무용', '줄넘기댄스')
SPORT = ('태권도', '합기도', '검도', '유도', '권투', '복싱', '레슬링', '우슈', '수영', '축구', '농구', '야구', '배구',
         '배드민턴', '테니스', '탁구', '줄넘기', '인라인', '스케이트', '클라이밍', '체조', '육상', '골프', '승마',
         '펜싱', '양궁', '사격', '아이스하키', '스쿼시', '볼링', '당구', '요가', '필라테스', '크로스핏', '주짓수',
         '킥복싱', '무에타이', '씨름', '체육', '스포츠', '체대입시')
STUDY = ('수학', '영어', '국어', '과학', '사회', '한국사', '논술', '독서', '보습', '입시', '검정', '코딩', '컴퓨터',
         '정보', '중국어', '일본어', '제2외국어', '외국어', '한자', '바둑', '체스', '창의', '사고력', '토론', '글쓰기')

def guess_sub(text):
    t = text or ''
    for k in ('수학', '영어', '국어', '과학', '사회', '한국사', '논술', '독서', '코딩', '컴퓨터', '중국어', '일본어',
              '한자', '바둑', '태권도', '합기도', '검도', '유도', '권투', '수영', '축구', '농구', '줄넘기', '발레',
              '피아노', '바이올린', '음악', '미술', '무용', '댄스', '서예', '성악', '드럼', '기타'):
        if k in t:
            return k
    return None

def classify_neis(r, name=''):
    """NEIS 행 → (분류, 세부과목)"""
    field = r['분야명'] or ''
    series = r['교습계열명'] or ''
    courses = (r['교습과정목록명'] or '') + ' ' + (r['교습과정명'] or '')
    text = field + ' ' + series + ' ' + courses + ' ' + (name or '')
    if field.startswith('예능') or field.startswith('기예'):
        if any(k in text for k in SPORT):
            return '운동', (guess_sub(text) or '체육')
        if any(k in text for k in MUSIC):
            return '예술', (guess_sub(text) or '음악')
        if any(k in text for k in ART):
            return '예술', (guess_sub(text) or '미술')
        if any(k in text for k in DANCE):
            return '예술', (guess_sub(text) or '무용')
        if '기예' in field:
            if '서예' in text or '캘리' in text:
                return '예술', '서예'
            return '학습', '바둑'
        return '예술', (guess_sub(text) or '예술 기타')
    # 이하 학습 계열
    if field == '국제화' or series == '외국어':
        s = guess_sub(text)
        return '학습', ('영어' if (s in (None, '영어') and '영어' in text) else (s or '외국어'))
    if field == '독서실':
        return '학습', '독서실'
    if field == '정보' or series == '컴퓨터':
        return '학습', '코딩·컴퓨터'
    if field == '직업기술':
        return '학습', '직업·자격'
    if field == '인문사회(대)':
        return '학습', '인문·사회'
    if field == '종합(대)':
        # 2026-12-10: 화면 분류는 '종합보습'과 '종합(전과목)'을 하나로 통합
        return '학습', SUB_ALL_SUBJECT
    if field == '기타(대)':
        s = guess_sub(text)
        if s in ('바둑', '한자', '논술', '독서'):
            return '학습', s
        return '학습', '기타'
    s = guess_sub(text)
    if s:
        return '학습', s
    return '학습', SUB_ALL_SUBJECT

GU_ORDER = {'천안 서북구': 0, '천안 동남구': 1, '아산시': 2}

def region_of(addr):
    if '천안시' in addr:
        if '서북구' in addr:
            return '천안 서북구'
        if '동남구' in addr:
            return '천안 동남구'
        return '천안 서북구'
    if '아산시' in addr:
        return '아산시'
    return None

def dong_of(addr, detail=''):
    """주소 → 법정동·읍·면.
    아파트·건물 동(401동, 상가동, 토마토타워1동 등)은 법정동 화이트리스트에 없으므로 배제하고,
    괄호 안 지번 표기 → 시·구 뒤 읍·면/동 → 도로명주소의 법정동 색인 순으로 판정한다."""
    a = ((addr or '') + ' ' + (detail or '')).strip()
    a = re.split(r'\s*/', a)[0]            # '본주소 / 실습장: …' 형태는 앞(본 주소)만 사용
    reg = region_of(a) or ''
    allowed = DONG_CTX['legal'].get(reg, {})
    # ① 괄호 안 지번 표기 — NEIS 상세주소의 '(모종동, 아파트명)' 포함
    for g in re.findall(r'\(([^)]*)\)', a):
        for t in DONG_TOKEN.findall(g):
            if t in allowed:
                return t
    # ② 시·구 바로 뒤의 읍·면, 그다음 동
    m = re.search(r'(?:서북구|동남구|아산시)\s+([가-힣]{1,6}(?:읍|면))(?=\s|$)', a)
    if m and m.group(1) in allowed:
        return m.group(1)
    m = re.search(r'(?:서북구|동남구|아산시)\s+([가-힣]{1,6}동)(?=\s|$)', a)
    if m and m.group(1) in allowed:
        return m.group(1)
    # ③ 도로명주소 → 법정동 (상가정보 색인): 번지 일치 → 본번 일치 → 도로 전체가 한 동일 때만
    p = parse_road(addr)
    if p:
        for key in ((reg, p[2], p[3], p[4]), (reg, p[2], p[3])):
            c = DONG_CTX['exact'].get(key) or DONG_CTX['bon'].get(key)
            if c:
                return c.most_common(1)[0][0]
        c = DONG_CTX['road'].get((reg, p[2]))
        if c:
            top, n = c.most_common(1)[0]
            if n / sum(c.values()) >= 0.9:
                return top
    return ''

def tel_fmt(t):
    t = re.sub(r'[^0-9]', '', t or '')
    if not t or t == 'null':
        return ''
    if len(t) == 8 and t.startswith('0'):
        return ''
    if len(t) == 10 and t.startswith('0'):
        return f'{t[:3]}-{t[3:6]}-{t[6:]}'
    if len(t) == 11 and t.startswith('01'):
        return f'{t[:3]}-{t[3:7]}-{t[7:]}'
    if len(t) == 11 and t.startswith('0'):
        return f'{t[:3]}-{t[3:7]}-{t[7:]}'
    if len(t) == 9 and t.startswith('02'):
        return f'{t[:2]}-{t[2:5]}-{t[5:]}'
    if len(t) == 10 and t.startswith('02'):
        return f'{t[:2]}-{t[2:6]}-{t[6:]}'
    return t

def norm_open(opendate, regdate):
    """개설일자가 미래(원자료 오류, 예: 2060년)면 등록일자로 대체"""
    o = re.sub(r'[^0-9]', '', opendate or '')
    r = re.sub(r'[^0-9]', '', regdate or '')
    try:
        y = int(o[:4])
    except Exception:
        y = 0
    if y < 1950 or y > 2026:
        return r if len(r) == 8 else o
    return o


def clean_addr(road, detail):
    a = (road or '').strip()
    d = (detail or '').strip()
    if d:
        a = a + ' ' + d
    a = re.sub(r'\s*,\s*', ', ', a)
    a = re.sub(r'\s+', ' ', a).strip()
    return a


def years_since(datestr):
    try:
        d = datetime.date(int(datestr[:4]), int(datestr[4:6]), int(datestr[6:8]))
    except Exception:
        return None
    v = round((TODAY - d).days / 365.25, 1)
    return max(0.0, v)

# ────────────────────── 5. 체육시설 좌표 보정 적합 ──────────────────────
def load_zip_csv(name):
    z = zipfile.ZipFile(ZIP)
    raw = z.read(name)
    for enc in ('utf-8-sig', 'cp949', 'euc-kr'):
        try:
            txt = raw.decode(enc)
            break
        except Exception:
            continue
    return list(csv.DictReader(io.StringIO(txt)))

def fit_transform(sports_rows, roads, jibun):
    """체육시설 좌표(EPSG:5174)와 상가 건물 좌표가 함께 확인되는 쌍으로 보정계수 적합.
    모델: WGS - Bessel 차이(dlat,dlon)를 (lat,lon) 중심화 선형식으로 적합."""
    pairs = []
    for r in sports_rows:
        try:
            x, y = float(r['좌표정보(X)']), float(r['좌표정보(Y)'])
        except Exception:
            continue
        loc = locate(r['도로명주소'], roads, jibun)
        if not loc:
            continue
        lat_b, lon_b = tm_inverse(x, y)
        pairs.append((lat_b, lon_b, math.radians(loc[0]), math.radians(loc[1])))
    if len(pairs) < 20:
        return dict(a11=1, a12=0, a21=0, a22=1, c_lat=0, c_lon=0), 0, (0, 0)
    import statistics
    mla = sum(p[0] for p in pairs) / len(pairs)
    mlo = sum(p[1] for p in pairs) / len(pairs)
    # 최소제곱 2변수 + 절편
    def fit(vals):
        S = [[0.0] * 3 for _ in range(3)]
        rhs = [0.0] * 3
        for (la, lo, wla, wlo) in pairs:
            v = [la - mla, lo - mlo, 1.0]
            t = vals(la, lo, wla, wlo)
            for i in range(3):
                rhs[i] += v[i] * t
                for j in range(3):
                    S[i][j] += v[i] * v[j]
        # 3x3 solve (Cramer)
        def det(m):
            return (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1])
                    - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
                    + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))
        D = det(S)
        out = []
        for k in range(3):
            M = [row[:] for row in S]
            for i in range(3):
                M[i][k] = rhs[i]
            out.append(det(M) / D)
        return out
    ca = fit(lambda la, lo, wla, wlo: wla - la)   # dlat
    co = fit(lambda la, lo, wla, wlo: wlo - lo)   # dlon
    tr = dict(a11=ca[0], a12=ca[1], c_lat=ca[2] + (mla * 0), a21=co[0], a22=co[1], c_lon=co[2],
              mla=mla, mlo=mlo)
    res = []
    for (la, lo, wla, wlo) in pairs:
        pla = la + ca[0] * (la - mla) + ca[1] * (lo - mlo) + ca[2]
        plo = lo + co[0] * (la - mla) + co[1] * (lo - mlo) + co[2]
        dy = (pla - wla) * 111320
        dx = (plo - wlo) * 111320 * math.cos(wla)
        res.append(math.hypot(dx, dy))
    return tr, len(pairs), (statistics.median(res), max(res))


def apply_transform(la, lo, tr):
    pla = la + tr['a11'] * (la - tr['mla']) + tr['a12'] * (lo - tr['mlo']) + tr['c_lat']
    plo = lo + tr['a21'] * (la - tr['mla']) + tr['a22'] * (lo - tr['mlo']) + tr['c_lon']
    return math.degrees(pla), math.degrees(plo)


def main():
    roads, jibun = build_sang_index()
    build_dong_context()
    print('상가 인덱스: 도로', len(roads), '지번', len(jibun),
          '법정동', {k: len(v) for k, v in DONG_CTX['legal'].items()})

    neis = [r for r in csv.DictReader(open(NEIS, encoding='utf-8-sig')) if r['행정구역명'] in ('천안시', '아산시')]
    sports_raw = []
    for fn in ('생활_체육도장업.csv', '생활_수영장업.csv', '생활_체력단련장업.csv', '생활_무도장업.csv', '생활_무도학원업.csv'):
        for r in load_zip_csv(fn):
            if not ('천안시' in r['도로명주소'] or '아산시' in r['도로명주소']):
                continue
            if not r['영업상태명'].startswith('영업'):
                continue
            r['_src'] = fn
            sports_raw.append(r)
    print('체육시설(영업중, 천안/아산):', len(sports_raw))

    tr, npair, res = fit_transform(sports_raw, roads, jibun)
    print('좌표 보정 적합:', npair, '쌍, 잔차 중앙/최대(m):', res)

    items = []
    seen = set()
    for r in neis:
        addr = (r['도로명주소'] or '').strip()
        region = region_of(addr)
        if not region:
            continue
        cat, sub = classify_neis(r, r['학원명'])
        loc = locate(addr, roads, jibun)
        it = dict(
            id='N' + r['학원지정번호'],
            n=re.sub(r'\s+', ' ', r['학원명'] or r['학원교습소명']).strip(),
            cat=cat, sub=sub, gu=region, dong=dong_of(addr, r['도로명상세주소']),
            addr=clean_addr(addr, (r['도로명상세주소'] or '').strip()),
            kind='학원' if (r['학원교습소명'] or '').strip() == '학원' else '교습소',
            field=r['분야명'], series=r['교습계열명'], course=(r['교습과정목록명'] or '').strip(),
            tel=tel_fmt(r['전화번호']),
            open=norm_open(r['개설일자'], r['등록일자']),
            years=years_since(norm_open(r['개설일자'], r['등록일자'])),
            cap=int(r['정원합계']) if (r['정원합계'] or '').isdigit() else None,
            fee=(r['인당수강료'] or '').strip(),
            feeOpen=(r['수강료공개여부'] or '').strip() == 'Y',
            src='나이스 학원교습소정보(충청남도교육청)',
            asOf=ASOF,
        )
        if loc:
            it.update(lat=round(loc[0], 6), lng=round(loc[1], 6), coord='건물 확인' if loc[2] == 'building' else '같은 번지 건물')
        else:
            it.update(lat=None, lng=None, coord='좌표 미확보')
        key = (norm_space(it['n']), norm_space(addr))
        if key in seen:
            continue
        seen.add(key)
        items.append(it)

    # 체육시설(운동) — NEIS에 같은 이름·주소가 있으면 중복 제외
    neis_keys = {(norm_space(i['n']), norm_space(i['addr'])) for i in items}
    neis_names = collections.defaultdict(set)
    for i in items:
        neis_names[norm_space(i['addr'])].add(norm_space(i['n']))
    KIND_SUB = {'생활_체육도장업.csv': None, '생활_수영장업.csv': '수영', '생활_무도장업.csv': '무도', '생활_무도학원업.csv': '무도'}
    added_sport = 0
    for r in sports_raw:
        addr = (r['도로명주소'] or '').strip()
        region = region_of(addr)
        if not region:
            continue
        fn = r['_src']
        name = re.sub(r'\s+', ' ', r['사업장명'] or '').strip()
        if not name:
            continue
        if fn == '생활_체력단련장업.csv':
            # 체성분·헬스 중심 시설은 아이 대상이 아니므로 이름에 유소년 신호가 있을 때만 수록
            if not re.search(r'어린이|키즈|유소년|주니어|청소년|초등|스포츠클럽|축구|농구|줄넘기|체조|클라이밍|수영', name):
                continue
            sub = '체력단련'
        elif fn == '생활_체육도장업.csv':
            sub = (r.get('업태구분명') or '').strip() or '체육도장'
        else:
            sub = KIND_SUB.get(fn) or '체육'
        if (norm_space(name), norm_space(addr)) in neis_keys:
            continue
        if any(norm_space(n) == norm_space(name) for n in neis_names.get(norm_space(addr), ())):
            continue
        loc = locate(addr, roads, jibun)
        coord_how = None
        if loc:
            lat, lng = loc[0], loc[1]
            coord_how = '건물 확인' if loc[2] == 'building' else '같은 번지 건물'
        else:
            try:
                x, y = float(r['좌표정보(X)']), float(r['좌표정보(Y)'])
                la, lo = tm_inverse(x, y)
                lat, lng = apply_transform(la, lo, tr)
                coord_how = '공공데이터 좌표'
                # 천안·아산 범위 검증
                if not (36.6 <= lat <= 37.05 and 126.85 <= lng <= 127.45):
                    lat = lng = None
                    coord_how = '좌표 미확보'
            except Exception:
                lat = lng = None
                coord_how = '좌표 미확보'
        it = dict(
            id='S' + (r.get('관리번호') or '')[-10:] + str(len(items)),
            n=name, cat='운동', sub=sub, gu=region, dong=dong_of(addr), addr=addr,
            kind={'생활_체육도장업.csv': '체육도장업', '생활_수영장업.csv': '수영장업', '생활_체력단련장업.csv': '체력단련장업',
                  '생활_무도장업.csv': '무도장업', '생활_무도학원업.csv': '무도학원업'}[fn],
            field='체육시설업', series=r.get('업태구분명', ''), course='',
            tel=tel_fmt(r.get('전화번호', '')),
            open=re.sub(r'[^0-9]', '', r.get('인허가일자', '')), years=years_since(re.sub(r'[^0-9]', '', r.get('인허가일자', ''))),
            cap=None, fee='', feeOpen=False,
            src='행안부 지방행정 인허가(' + it_kind_name(fn) + ')', asOf=ASOF,
            lat=(round(lat, 6) if lat else None), lng=(round(lng, 6) if lng else None), coord=coord_how,
            leaders=(r.get('지도자수') or '').strip() or None,
        )
        items.append(it)
        added_sport += 1
    print('체육시설 추가:', added_sport)

    # ── 좌표 없는 항목: 같은 도로의 확인된 건물 좌표로 보간(추정) ──
    by_road = collections.defaultdict(list)
    for i in items:
        p = parse_road(i['addr'])
        if p and i['lat']:
            by_road[(p[0], p[2])].append((int(p[3]), i['lat'], i['lng']))
    filled = 0
    for i in items:
        if i['lat']:
            continue
        p = parse_road(i['addr'])
        if not p:
            continue
        arr = sorted(by_road.get((p[0], p[2]), []))
        if len(arr) < 2:
            continue
        t = int(p[3])
        lo = [a for a in arr if a[0] <= t]
        hi = [a for a in arr if a[0] >= t]
        if lo and hi:
            l, h = lo[-1], hi[0]
            if h[0] == l[0]:
                lat, lng = l[1], l[2]
            else:
                f = (t - l[0]) / (h[0] - l[0])
                lat, lng = l[1] + (h[1] - l[1]) * f, l[2] + (h[2] - l[2]) * f
        elif lo:
            l = lo[-1]; lat, lng = l[1], l[2]
        else:
            h = hi[0]; lat, lng = h[1], h[2]
        i['lat'], i['lng'] = round(lat, 6), round(lng, 6)
        i['coord'] = '도로명 위치 추정'
        filled += 1
    print('도로명 보간:', filled)

    nodong = [i for i in items if not i['dong']]
    print('동 미판정:', len(nodong), [i['addr'] for i in nodong[:5]])
    cnt = collections.Counter(i['cat'] for i in items)
    regions = collections.Counter(i['gu'] for i in items)
    coords = collections.Counter(i['coord'] for i in items)
    subs = {c: collections.Counter(i['sub'] for i in items if i['cat'] == c).most_common() for c in ('학습', '운동', '예술')}
    print('분류', cnt, regions, coords)
    print('세부', {k: v[:12] for k, v in subs.items()})

    items.sort(key=lambda x: (GU_ORDER.get(x['gu'], 9), x['cat'], x['n']))
    meta = dict(
        title='천안·아산 내 아이 교육지도', asOf=ASOF, generated='2026-12-03',
        sources=[
            dict(name='나이스(NEIS) 학원교습소정보 · 충청남도교육청', asOf='2026-12-03 조회', count=sum(1 for i in items if i['src'].startswith('나이스')),
                 url='https://open.neis.go.kr/portal/data/service/selectServicePage.do?infId=OPEN19220231012134453534385&infSeq=1',
                 note='학원·교습소 등록 현황(개원), 정원·개설일·분야·계열·과정·수강료 공개'),
            dict(name='행정안전부 지방행정 인허가 · 체육도장업/수영장업/체력단련장업/무도장업', asOf='2026-12-03 수집(충남 일괄 파일)',
                 count=sum(1 for i in items if i['src'].startswith('행안부')), url='https://file.localdata.go.kr/file/martial_arts_dojo/info',
                 note='영업/정상 업소만. 체력단련장업은 이름에 유소년 신호가 있는 곳만'),
            dict(name='소상공인시장진흥공단 상가(상권)정보 충남 2026-09', asOf='2026-09', count=len(roads),
                 url='https://www.data.go.kr/data/15083033/fileData.do', note='도로명주소 건물 좌표 매칭에 사용'),
        ],
        counts={k: cnt.get(k, 0) for k in ('학습', '운동', '예술')},
        total=len(items),
        regions={k: regions.get(k, 0) for k in ('천안 서북구', '천안 동남구', '아산시')},
        coord={k: coords.get(k, 0) for k in ('건물 확인', '같은 번지 건물', '공공데이터 좌표', '도로명 위치 추정', '좌표 미확보')},
        subs=subs,
        fit=dict(pairs=npair, median_m=round(res[0], 1) if isinstance(res, tuple) else None,
                 max_m=round(res[1], 1) if isinstance(res, tuple) else None),
    )
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(dict(meta=meta, items=items), open(OUT, 'w'), ensure_ascii=False, separators=(',', ':'))
    print('저장', OUT, os.path.getsize(OUT), 'bytes')

def it_kind_name(fn):
    return {'생활_체육도장업.csv': '체육도장업', '생활_수영장업.csv': '수영장업', '생활_체력단련장업.csv': '체력단련장업',
            '생활_무도장업.csv': '무도장업', '생활_무도학원업.csv': '무도학원업'}[fn]

if __name__ == '__main__':
    main()
