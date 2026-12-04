/* 천안·아산 내 아이 교육지도
   데이터: data/edu.json (나이스 학원교습소정보 + 행안부 체육시설업 인허가 + 상가정보 좌표)
   성향 태그: 학부모가 직접 체크해 이 기기(localStorage)에만 저장 — 집계·평점 아님 */
(function () {
  'use strict';

  var CATS = ['학습', '운동', '예술'];
  var CAT_ICON = { '학습': '📚', '운동': '⚽', '예술': '🎨' };
  var CAT_CLS = { '학습': 'study', '운동': 'sport', '예술': 'art' };

  // 브리프·검수 지시에 맞춘 성향 태그 세트 (맞춤법·띄어쓰기 통일)
  var TAGS = {
    '학습': ['기초 꼼꼼', '진도 빠름', '숙제 많음', '소수 정예', '1:1 관리', '원장 직강', '내신·입시 전문', '셔틀버스 있음', '형제 할인'],
    '운동': ['학교 앞 픽업·하원', '주말반 있음', '방학 돌봄·특강', '시설 깨끗함', '아이가 가기 좋아함', '인성·예절 강조', '선수 출신·전공 강사', '정식 단증·자격증'],
    '예술': ['1:1 개인 레슨', '음대·미대 전공 강사', '개인 연습실 충분', '악기 대여 가능', '정기 연주회·전시회', '창의·표현 미술', '재료비 포함', '픽업·셔틀 있음']
  };

  var STORE_KEY = 'eduMapTags.v1';
  var DEFAULT_CENTER = [36.8302, 127.1251]; // 백석동 일대
  var PAGE = 60;

  var state = {
    tab: '전체', region: '전체', sub: '전체', q: '', sort: 'name',
    tagFilters: {},        // {tag: true}
    feeOnly: false,        // 수강료(교습비) 금액이 공개된 곳만
    limit: PAGE,
    origin: null,          // [lat, lng] 가까운 순 기준
    originLabel: '지도 중심'
  };

  var DATA = null, ITEMS = [], BY_ID = {};
  var map = null, cluster = null, markers = {}, meMarker = null;

  // 핀 정보창 — 마커에 매달지 않고 지도에 직접 띄웁니다. (아래 bindPinPopup 설명 참고)
  var POPUP_OPTS = { maxWidth: 260, closeOnClick: false, autoPan: true, autoPanPadding: [18, 30] };
  var lastPinTapAt = 0;
  var activePopup = null;   // { id, popup }

  function $(id) { return document.getElementById(id); }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function num(n) { return Number(n || 0).toLocaleString('ko-KR'); }

  /* ── 저장소 ── */
  function loadTags() {
    try { return JSON.parse(localStorage.getItem(STORE_KEY) || '{}') || {}; }
    catch (e) { return {}; }
  }
  function saveTags(obj) {
    try { localStorage.setItem(STORE_KEY, JSON.stringify(obj)); } catch (e) { /* 저장 불가 시 무시 */ }
  }
  var myTags = loadTags();
  function tagsOf(item) {
    var a = myTags[item.id];
    return Array.isArray(a) ? a.filter(function (t) { return (TAGS[item.cat] || []).indexOf(t) >= 0; }) : [];
  }

  /* ── 거리 ── */
  function dist(a, b) {
    var R = 6371000, toR = Math.PI / 180;
    var dLat = (b[0] - a[0]) * toR, dLon = (b[1] - a[1]) * toR;
    var s = Math.sin(dLat / 2) * Math.sin(dLat / 2) +
      Math.cos(a[0] * toR) * Math.cos(b[0] * toR) * Math.sin(dLon / 2) * Math.sin(dLon / 2);
    return 2 * R * Math.asin(Math.sqrt(s));
  }
  function distText(m) {
    if (m == null) return '';
    return m < 1000 ? Math.round(m / 10) * 10 + 'm' : (m / 1000).toFixed(1) + 'km';
  }

  /* ── 필터 ── */
  function matches(it) {
    if (state.tab !== '전체' && it.cat !== state.tab) return false;
    if (state.region !== '전체' && it.gu !== state.region) return false;
    if (state.sub !== '전체' && it.sub !== state.sub) return false;
    if (state.feeOnly && !it.fee) return false;
    var picked = Object.keys(state.tagFilters).filter(function (t) { return state.tagFilters[t]; });
    if (picked.length) {
      var mine = tagsOf(it);
      for (var i = 0; i < picked.length; i++) if (mine.indexOf(picked[i]) < 0) return false;
    }
    if (state.q) {
      var words = state.q.toLowerCase().split(/\s+/).filter(Boolean);
      var hay = [it.n, it.sub, it.dong, it.gu, it.addr, it.field, it.series, it.course, it.kind].join(' ').toLowerCase();
      for (var w = 0; w < words.length; w++) if (hay.indexOf(words[w]) < 0) return false;
    }
    return true;
  }

  function sortKey(n) {
    return String(n || '').replace(/^[\s(\[\{（【'"'"'·\-–—]+/, '');
  }

  function view() {
    var out = ITEMS.filter(matches);
    if (state.sort === 'years') {
      out.sort(function (a, b) { return (b.years || 0) - (a.years || 0); });
    } else if (state.sort === 'near' && state.origin) {
      out.sort(function (a, b) {
        var da = (a.lat == null) ? Infinity : dist(state.origin, [a.lat, a.lng]);
        var db = (b.lat == null) ? Infinity : dist(state.origin, [b.lat, b.lng]);
        return da - db;
      });
    } else {
      out.sort(function (a, b) { return sortKey(a.n).localeCompare(sortKey(b.n), 'ko'); });
    }
    return out;
  }

  /* ── 칩 그리기 ── */
  function regionChips() {
    var regions = ['전체', '천안 서북구', '천안 동남구', '아산시'];
    var box = $('regions');
    box.innerHTML = regions.map(function (r) {
      var c = (r === '전체') ? ITEMS.length : ITEMS.filter(function (i) { return i.gu === r; }).length;
      return '<button class="chip' + (state.region === r ? ' is-on' : '') + '" data-region="' + esc(r) + '" type="button">' +
        esc(r) + '<small>' + num(c) + '</small></button>';
    }).join('');
  }

  function subChips() {
    var pool = ITEMS.filter(function (i) { return state.tab === '전체' || i.cat === state.tab; });
    var cnt = {};
    pool.forEach(function (i) { cnt[i.sub] = (cnt[i.sub] || 0) + 1; });
    var subs = Object.keys(cnt).sort(function (a, b) { return cnt[b] - cnt[a]; }).slice(0, 16);
    if (state.sub !== '전체' && subs.indexOf(state.sub) < 0) subs.unshift(state.sub);
    var html = '<button class="chip' + (state.sub === '전체' ? ' is-on' : '') + '" data-sub="전체" type="button">전체</button>';
    html += subs.map(function (s) {
      return '<button class="chip' + (state.sub === s ? ' is-on' : '') + '" data-sub="' + esc(s) + '" type="button">' +
        esc(s) + '<small>' + num(cnt[s]) + '</small></button>';
    }).join('');
    $('subs').innerHTML = html;
  }

  function feeChip() {
    var box = $('feeFilter');
    if (!box) return;
    var n = ITEMS.filter(function (i) { return i.fee && (state.tab === '전체' || i.cat === state.tab); }).length;
    box.innerHTML = '<button class="chip' + (state.feeOnly ? ' is-on' : '') + '" data-fee="only" type="button">' +
      '💰 수강료 기재만<small>' + num(n) + '</small></button>';
  }

  function tagFilterChips() {
    var box = $('tagFilter');
    var mine = {};
    ITEMS.forEach(function (i) {
      if (state.tab !== '전체' && i.cat !== state.tab) return;
      tagsOf(i).forEach(function (t) { mine[t] = (mine[t] || 0) + 1; });
    });
    var tags = Object.keys(mine);
    if (!tags.length) {
      box.innerHTML = '<span class="chip-hint">아직 체크한 태그가 없어요 — 카드를 열어 성향 태그를 눌러 보세요</span>';
      return;
    }
    box.innerHTML = tags.sort(function (a, b) { return mine[b] - mine[a]; }).map(function (t) {
      return '<button class="chip chip--my' + (state.tagFilters[t] ? ' is-on' : '') + '" data-tag="' + esc(t) + '" type="button">' +
        esc(t) + '<small>' + num(mine[t]) + '</small></button>';
    }).join('');
  }

  /* ── 목록 ── */
  function card(it) {
    var c = CAT_CLS[it.cat];
    var tags = tagsOf(it);
    var meta = [];
    if (it.dong) meta.push(esc(it.dong));
    else meta.push(esc(it.gu));
    if (it.years != null) meta.push('업력 ' + it.years + '년');
    if (it.cap) meta.push('정원 ' + num(it.cap) + '명');
    if (it.fee) {
      var min = feeMin(it);
      meta.push(min ? '수강료 ' + Math.round(min / 10000) + '만원~' : '수강료 공개');
    }
    var flag = '';
    if (it.coord === '도로명 위치 추정') flag = '<span class="card-flag">위치 추정</span>';
    else if (it.coord === '좌표 미확보') flag = '<span class="card-flag">좌표 미확인</span>';
    var distHtml = (state.origin && it.lat != null) ? '<span>' + distText(dist(state.origin, [it.lat, it.lng])) + '</span>' : '';
    return '<button class="card" type="button" data-id="' + esc(it.id) + '">' +
      '<span class="card-pin card-pin--' + c + '">' + CAT_ICON[it.cat] + '</span>' +
      '<span class="card-body">' +
        '<span class="card-top"><b class="card-name">' + esc(it.n) + '</b>' +
          '<span class="card-cat card-cat--' + c + '">' + esc(it.cat) + '</span>' + flag + '</span>' +
        '<span class="card-meta">' + meta.join('<i>·</i>') + distHtml + '</span>' +
        '<span class="card-addr">' + esc(it.addr) + '</span>' +
        (tags.length ? '<span class="card-tags">' + tags.map(function (t) { return '<span class="card-tag">' + esc(t) + '</span>'; }).join('') + '</span>' : '') +
      '</span></button>';
  }

  function renderList() {
    var rows = view();
    var box = $('list');
    $('resultLine').innerHTML = '<b>' + num(rows.length) + '곳</b> · ' +
      (state.tab === '전체' ? '전체 분류' : CAT_ICON[state.tab] + ' ' + state.tab) +
      (state.region === '전체' ? '' : ' · ' + esc(state.region)) +
      (state.sub === '전체' ? '' : ' · ' + esc(state.sub)) +
      (state.q ? ' · "' + esc(state.q) + '"' : '');

    if (!rows.length) {
      box.innerHTML = '<div class="empty"><b>조건에 맞는 곳이 없어요</b>검색어나 필터를 하나씩 풀어 보세요.</div>';
      $('more').hidden = true;
      return;
    }
    box.innerHTML = rows.slice(0, state.limit).map(card).join('');
    $('more').hidden = rows.length <= state.limit;
    if (!$('more').hidden) $('more').textContent = '더 보기 (' + num(rows.length - state.limit) + '곳)';
  }

  /* ── 지도 ── */
  function pinIcon(cat) {
    return L.divIcon({
      className: 'pin-wrap',
      html: '<div class="pin pin--' + CAT_CLS[cat] + '"><i></i></div>',
      iconSize: [22, 22], iconAnchor: [11, 20], popupAnchor: [0, -18]
    });
  }

  function popupHtml(it) {
    var links = '';
    if (it.tel) links += '<a href="tel:' + esc(it.tel) + '">전화</a>';
    links += '<a href="' + naverUrl(it) + '" target="_blank" rel="noopener">네이버 지도</a>';
    return '<p class="pop-name">' + esc(it.n) + '</p>' +
      '<p class="pop-meta">' + esc(it.cat) + ' · ' + esc(it.sub) + (it.dong ? ' · ' + esc(it.dong) : '') + '</p>' +
      '<p class="pop-meta">' + esc(it.addr) + '</p>' +
      '<div class="pop-act">' + links + '<a href="#" data-open="' + esc(it.id) + '">자세히</a></div>';
  }

  function naverUrl(it) {
    return 'https://map.naver.com/p/search/' + encodeURIComponent(it.n + ' ' + it.addr);
  }

  function drawMap(rows) {
    if (!map) return;
    cluster.clearLayers();
    markers = {};
    var pts = [];
    rows.forEach(function (it) {
      if (it.lat == null || it.lng == null) return;
      var m = L.marker([it.lat, it.lng], { icon: pinIcon(it.cat), title: it.n, keyboard: false });
      m.__id = it.id;
      bindPinPopup(m, popupHtml(it));
      markers[it.id] = m;
      cluster.addLayer(m);
      pts.push([it.lat, it.lng]);
    });
    if (pts.length && state.sort === 'near' && !state.origin) { /* noop */ }
    $('mapHint').textContent = '핀 ' + num(pts.length) + '곳 · 지도를 움직이면 가까운 순 기준이 바뀝니다';
    prunePopup();
  }

  /* ── 핀 정보창 ──
     정보창을 마커에 bindPopup으로 매달면, 정보창이 열리며 지도가 autoPan으로 움직일 때
     Leaflet.MarkerCluster가 화면 밖으로 밀린 마커를 removeLayer 하면서 팝업까지 닫힙니다.
     그래서 정보창은 지도에 직접 띄워(L.popup().openOn(map)) 마커 수명과 분리합니다. */
  function bindPinPopup(m, html, opts) {
    m.__popupHtml = html;
    m.__popupOpts = opts || null;
    m.on('click', function () {
      lastPinTapAt = Date.now();
      showPinPopup(m);
    });
  }

  function showPinPopup(m) {
    if (!m) return;
    var id = m.__id;
    if (activePopup && activePopup.id === id && map.hasLayer(activePopup.popup)) return;  // 이미 열려 있으면 그대로
    var opts = {};
    for (var k in POPUP_OPTS) if (Object.prototype.hasOwnProperty.call(POPUP_OPTS, k)) opts[k] = POPUP_OPTS[k];
    if (m.__popupOpts) for (var j in m.__popupOpts) if (Object.prototype.hasOwnProperty.call(m.__popupOpts, j)) opts[j] = m.__popupOpts[j];
    map.closePopup();
    var popup = L.popup(opts).setLatLng(m.getLatLng()).setContent(m.__popupHtml);
    popup.openOn(map);
    activePopup = { id: id, popup: popup };
  }

  function prunePopup() {
    if (!activePopup) return;
    if (!map.hasLayer(activePopup.popup)) { activePopup = null; return; }
    if (!markers[activePopup.id]) { map.closePopup(activePopup.popup); activePopup = null; }
  }

  /* ── 상세 시트 ── */
  var sheetItem = null;

  function feePairs(raw, full) {
    if (!raw) return [];
    var segs = String(raw).split(',');
    var out = [], buf = '';
    segs.forEach(function (seg) {
      var cur = buf ? buf + ',' + seg : seg;
      if (/:\d+\s*$/.test(cur)) { out.push(cur.trim()); buf = ''; }
      else buf = cur;
    });
    if (buf.trim()) out.push(buf.trim());
    var pairs = out.map(function (p) {
      var i = p.lastIndexOf(':');
      if (i < 0) return null;
      var label = p.slice(0, i).trim(), won = p.slice(i + 1).trim();
      if (!/^\d+$/.test(won)) return null;
      return { label: label, won: won };
    }).filter(Boolean);
    // 원자료 끝값이 잘려 보이면(5자리 이하) 표시에서 제외 — 나이스 민원서비스 원문(full)은 그대로 표시
    if (!full && pairs.length > 1 && pairs[pairs.length - 1].won.length <= 5) pairs = pairs.slice(0, -1);
    return pairs;
  }

  function feeText(raw, full) {
    var pairs = feePairs(raw, full);
    if (!pairs.length) return '';
    var shown = pairs.slice(0, 4).map(function (p) {
      return esc(p.label) + ' <b>' + num(p.won) + '원</b>';
    });
    var more = pairs.length > 4 ? ' 외 ' + (pairs.length - 4) + '개 과정' : '';
    return shown.join('<br>') + more;
  }

  function feeMin(it) {
    var pairs = feePairs(it.fee, it.feeFull);
    if (!pairs.length) return 0;
    var v = pairs.map(function (p) { return Number(p.won); }).filter(function (n) { return n > 0; });
    return v.length ? Math.min.apply(null, v) : 0;
  }

  function feeSourceNote(it) {
    if (!it.feeSrc) return '교육청 공개 원자료 표기 그대로';
    var d = it.feeAsOf || '';
    if (/^\d{8}$/.test(d)) d = d.slice(0, 4) + '-' + d.slice(4, 6) + '-' + d.slice(6, 8);
    var tail = d === '조정중' ? ' · 최종 교습비 변경 심사 중(조정중)' : (d ? ' · 최종 교습비 변경 ' + d : '');
    return '나이스 학원민원서비스 공개 교습내역(교습비 A)' + tail;
  }

  function openSheet(it) {
    sheetItem = it;
    var c = CAT_CLS[it.cat];
    $('sheetKicker').className = 'kicker' + (c === 'study' ? '' : ' kicker--' + c);
    $('sheetKicker').textContent = CAT_ICON[it.cat] + ' ' + it.cat + ' · ' + it.sub;
    $('sheetTitle').textContent = it.n;
    $('sheetSub').textContent = [it.gu, it.dong].filter(Boolean).join(' ') + ' · ' + it.kind;

    var facts = [];
    facts.push(['주소', esc(it.addr)]);
    if (it.open) facts.push(['개설일', it.open.slice(0, 4) + '-' + it.open.slice(4, 6) + '-' + it.open.slice(6, 8) + (it.years != null ? ' <span class="muted">(업력 ' + it.years + '년)</span>' : '')]);
    if (it.cap) facts.push(['정원', num(it.cap) + '명']);
    if (it.fee) facts.push(['수강료', feeText(it.fee, it.feeFull) + '<br><span class="muted">' + feeSourceNote(it) + '</span>']);
    else facts.push(['수강료', '<span class="muted">미기재 — 원자료에 금액이 없습니다</span>']);
    facts.push(['좌표', coordLabel(it.coord)]);
    facts.push(['출처', esc(it.src)]);
    $('sheetFacts').innerHTML = facts.map(function (f) {
      return '<dt>' + f[0] + '</dt><dd>' + f[1] + '</dd>';
    }).join('');

    var acts = '';
    if (it.tel) acts += '<a class="act act--tel" href="tel:' + esc(it.tel) + '">📞 ' + esc(it.tel) + '</a>';
    acts += '<a class="act act--naver" href="' + naverUrl(it) + '" target="_blank" rel="noopener">네이버 지도</a>';
    if (it.lat != null) acts += '<button class="act act--zoom" type="button" id="actZoom">건물 확대(19)</button>';
    $('sheetActs').innerHTML = acts;

    var pick = (TAGS[it.cat] || []);
    var mine = tagsOf(it);
    $('tagPick').innerHTML = pick.map(function (t) {
      return '<button class="tagbtn' + (mine.indexOf(t) >= 0 ? ' is-on' : '') + '" type="button" data-tag="' + esc(t) + '">' + esc(t) + '</button>';
    }).join('');
    $('myTagCount').textContent = mine.length + '개 체크';
    $('tagEmpty').hidden = mine.length > 0;

    var raw = [];
    if (it.field) raw.push(['분야', esc(it.field)]);
    if (it.series) raw.push(['교습계열', esc(it.series)]);
    if (it.course) raw.push(['교습과정', esc(it.course)]);
    raw.push(['구분', esc(it.kind)]);
    if (it.feeAsOf) raw.push(['교습비 적용일', esc(it.feeAsOf)]);
    if (it.feeSrc) raw.push(['교습비 출처', esc(it.feeSrc)]);
    raw.push(['자료 기준일', esc(it.asOf)]);
    if (it.leaders) raw.push(['지도자 수', esc(it.leaders) + '명']);
    $('rawList').innerHTML = raw.map(function (r) { return '<dt>' + r[0] + '</dt><dd>' + r[1] + '</dd>'; }).join('');

    $('sheet').hidden = false;
    $('backdrop').hidden = false;
  }

  function coordLabel(c) {
    var map = {
      '건물 확인': '건물 단위 확인 (도로명주소 건물 좌표)',
      '같은 번지 건물': '같은 번지 건물 좌표',
      '공공데이터 좌표': '공공데이터 좌표(체육시설업 신고 좌표)',
      '도로명 위치 추정': '<span class="muted">도로명 기준 위치 추정 — 건물 확인 아님</span>',
      '좌표 미확보': '<span class="muted">좌표 미확인 — 목록에서만 표시</span>'
    };
    return map[c] || esc(c || '');
  }

  function closeSheet() {
    $('sheet').hidden = true;
    $('backdrop').hidden = true;
    sheetItem = null;
  }

  /* ── 출처 모달 ── */
  function openNotes() {
    var m = (DATA && DATA.meta) || {};
    var co = m.coord || {};
    var body =
      '<h3>무엇을 옮겼나</h3><ul>' +
      '<li><b>나이스(NEIS) 학원교습소정보</b> — 충청남도교육청 자료를 2026-12-03 조회. 등록상태 <b>개원</b>인 천안시·아산시 학원·교습소 ' + num((m.sources && m.sources[0] && m.sources[0].count) || 0) + '곳.</li>' +
      '<li><b>행정안전부 지방행정 인허가</b> — 체육도장업·수영장업·무도장업·무도학원업·체력단련장업 중 <b>영업/정상</b>인 천안·아산 ' + num((m.sources && m.sources[1] && m.sources[1].count) || 0) + '곳. 체력단련장업(헬스)은 이름에 유소년 신호가 있는 곳만 넣었습니다.</li>' +
      '<li><b>소상공인시장진흥공단 상가(상권)정보(충남, 2026-09)</b> — 도로명주소로 건물 좌표를 맞추는 데만 사용했습니다.</li>' +
      '<li><b>나이스 학원민원서비스 · 충청남도교육청 · 학원·교습소 정보(교습비등)</b> — 2026-12-03 조회·내려받기. 천안·아산 전체에서 수강료가 비어 있던 학원·교습소 ' + num(((m.feeFilled || {}).filled) || 0) + '곳의 <b>교습과정별 교습비(A)</b>를 교습과목명과 함께 옮겼습니다.</li></ul>' +
      '<h3>좌표 확인율</h3><ul>' +
      '<li>건물 확인 ' + num(co['건물 확인'] || 0) + '곳 · 같은 번지 건물 ' + num(co['같은 번지 건물'] || 0) + '곳 · 공공데이터 좌표 ' + num(co['공공데이터 좌표'] || 0) + '곳</li>' +
      '<li>도로명 위치 추정 ' + num(co['도로명 위치 추정'] || 0) + '곳(카드에 <b>위치 추정</b> 표시) · 좌표 미확인 ' + num(co['좌표 미확보'] || 0) + '곳(지도 핀 없이 목록에만)</li></ul>' +
      '<h3>주의</h3><ul>' +
      '<li>폐원·휴원·이전·명칭 변경은 2026-12-03 이후 달라질 수 있습니다. 방문 전에 학원에 직접 확인하세요.</li>' +
      '<li>수강료는 교육청에 공개된 원자료 표기만 옮겼습니다. 금액이 없는 곳은 <b>미기재</b>로 표시합니다.</li>' +
      '<li>수강료 금액 뒤의 이름은 학원이 신고한 <b>교습과목</b>, 숫자는 <b>교습비(A)</b>(월 기준)입니다. 기타경비(재료비·차량비 등)는 넣지 않았습니다. 카드의 상세 화면에서 <b>최종 교습비 변경일</b>을 함께 볼 수 있고, 그 날짜가 오래된 곳은 지금 금액과 다를 수 있습니다.</li>' +
      '<li>성향 태그는 학부모가 직접 눌러 저장하는 <b>개인 메모</b>입니다. 다른 학부모의 평가를 집계한 점수·순위가 아니며, 저장값은 이 브라우저에만 남습니다.</li>' +
      '<li>이 지도는 학원 선택을 돕는 참고 자료이며, 특정 학원을 추천·보증하지 않습니다.</li></ul>' +
      '<h3>원문 링크</h3><ul>' +
      '<li><a href="https://open.neis.go.kr/portal/data/service/selectServicePage.do?infId=OPEN19220231012134453534385&infSeq=1" target="_blank" rel="noopener">나이스 교육정보 개방 포털 · 학원교습소정보</a></li>' +
      '<li><a href="https://hakwon.neis.go.kr/nxui/index.html" target="_blank" rel="noopener">나이스 학원민원서비스 · 학원·교습소 정보(교습비 조회)</a></li>' +
      '<li><a href="https://file.localdata.go.kr/file/martial_arts_dojo/info" target="_blank" rel="noopener">지방행정 인허가 데이터 · 업종별 파일</a></li>' +
      '<li><a href="https://www.data.go.kr/data/15083033/fileData.do" target="_blank" rel="noopener">공공데이터포털 · 상가(상권)정보</a></li></ul>';
    $('notesBody').innerHTML = body;
    $('notes').hidden = false;
    $('notesBackdrop').hidden = false;
  }
  function closeNotes() {
    $('notes').hidden = true;
    $('notesBackdrop').hidden = true;
  }

  /* ── 초기화 ── */
  function initMap() {
    map = L.map('map', {
      center: DEFAULT_CENTER, zoom: 12, zoomControl: true,
      maxZoom: 20, preferCanvas: false
    });
    // good---price---map과 같은 OpenFreeMap Positron(온화한 세이지·한글 지명 우선) 벡터 지도.
    // 스타일 attribution에 OpenFreeMap·OpenMapTiles·OpenStreetMap을 명시합니다.
    var warmSageStyle = 'map-style-warm-sage.json?v=20261204-2';   // 캐시 무력화(디자인 갱신 즉시 반영)
    if (typeof window.maplibreGL === 'function') {
      window.maplibreGL({ style: warmSageStyle }).addTo(map);
    } else {
      L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
        maxNativeZoom: 19, maxZoom: 20,
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a>'
      }).addTo(map);
    }
    // 벡터 지도 캔버스 위로 핀이 보이도록 전용 pane을 씁니다.
    map.createPane('eduPane');
    map.getPane('eduPane').style.zIndex = 640;
    cluster = L.markerClusterGroup({ maxClusterRadius: 42, disableClusteringAtZoom: 18, chunkedLoading: true, showCoverageOnHover: false, clusterPane: 'eduPane' });
    map.addLayer(cluster);
    map.on('moveend', function () {
      if (state.sort === 'near' && state.originLabel === '지도 중심') {
        state.origin = [map.getCenter().lat, map.getCenter().lng];
        renderList();
      }
    });
    map.on('click', function () {
      // 핀을 누른 직후 도착하는 지도 클릭(모바일 고스트 탭·중복 클릭)은 무시합니다.
      if (Date.now() - lastPinTapAt < 700) return;
      map.closePopup();
    });
    map.on('popupclose', function (e) {
      if (!activePopup || !e || e.popup === activePopup.popup) activePopup = null;
    });
    state.origin = [DEFAULT_CENTER[0], DEFAULT_CENTER[1]];
  }

  function syncControlsH() {
    var c = document.getElementById('controls');
    if (c) document.documentElement.style.setProperty('--controls-h', c.offsetHeight + 'px');
  }

  function refresh() {
    var rows = view();
    state.limit = PAGE;
    renderList();
    drawMap(rows);
    tagFilterChips();
    feeChip();
    var near = $('nearNote');
    if (state.sort === 'near') {
      near.hidden = false;
      $('nearLabel').textContent = state.originLabel;
    } else {
      near.hidden = true;
    }
  }

  function bind() {
    $('tabs').addEventListener('click', function (e) {
      var b = e.target.closest('[data-tab]');
      if (!b) return;
      state.tab = b.getAttribute('data-tab');
      state.sub = '전체';
      state.limit = PAGE;
      Array.prototype.forEach.call($('tabs').children, function (el) {
        el.classList.toggle('is-on', el === b);
      });
      subChips(); refresh();
    });
    $('regions').addEventListener('click', function (e) {
      var b = e.target.closest('[data-region]');
      if (!b) return;
      state.region = b.getAttribute('data-region');
      regionChips(); refresh();
    });
    $('subs').addEventListener('click', function (e) {
      var b = e.target.closest('[data-sub]');
      if (!b) return;
      state.sub = b.getAttribute('data-sub');
      subChips(); refresh();
    });
    $('tagFilter').addEventListener('click', function (e) {
      var b = e.target.closest('[data-tag]');
      if (!b) return;
      var t = b.getAttribute('data-tag');
      state.tagFilters[t] = !state.tagFilters[t];
      refresh();
    });
    $('feeFilter') && $('feeFilter').addEventListener('click', function (e) {
      if (!e.target.closest('[data-fee]')) return;
      state.feeOnly = !state.feeOnly;
      refresh();
    });
    $('sort').addEventListener('change', function (e) {
      state.sort = e.target.value;
      if (state.sort === 'near' && state.originLabel !== '내 위치') {
        state.origin = [map.getCenter().lat, map.getCenter().lng];
        state.originLabel = '지도 중심';
      }
      refresh();
    });
    var qTimer = null;
    $('q').addEventListener('input', function (e) {
      var v = e.target.value;
      $('qClear').hidden = !v;
      clearTimeout(qTimer);
      qTimer = setTimeout(function () { state.q = v.trim(); refresh(); }, 120);
    });
    $('qClear').addEventListener('click', function () {
      $('q').value = ''; $('qClear').hidden = true; state.q = ''; refresh();
    });
    $('more').addEventListener('click', function () {
      state.limit += PAGE; renderList();
    });
    $('list').addEventListener('click', function (e) {
      var c = e.target.closest('[data-id]');
      if (!c) return;
      var it = BY_ID[c.getAttribute('data-id')];
      if (it) { openSheet(it); if (it.lat != null) map.panTo([it.lat, it.lng]); }
    });
    $('sheetClose').addEventListener('click', closeSheet);
    $('backdrop').addEventListener('click', closeSheet);
    $('btnNotes').addEventListener('click', openNotes);
    $('notesClose').addEventListener('click', closeNotes);
    $('notesBackdrop').addEventListener('click', closeNotes);
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') { closeSheet(); closeNotes(); }
    });
    $('sheetActs').addEventListener('click', function (e) {
      if (e.target.id === 'actZoom' && sheetItem && sheetItem.lat != null) {
        map.setView([sheetItem.lat, sheetItem.lng], 19);
        closeSheet();
        if (window.innerWidth < 900) $('map').scrollIntoView({ behavior: 'smooth', block: 'center' });
      }
    });
    $('tagPick').addEventListener('click', function (e) {
      var b = e.target.closest('[data-tag]');
      if (!b || !sheetItem) return;
      var t = b.getAttribute('data-tag');
      var arr = tagsOf(sheetItem);
      var i = arr.indexOf(t);
      if (i >= 0) arr.splice(i, 1); else arr.push(t);
      if (arr.length) myTags[sheetItem.id] = arr; else delete myTags[sheetItem.id];
      saveTags(myTags);
      var mine = tagsOf(sheetItem);
      b.classList.toggle('is-on', mine.indexOf(t) >= 0);
      $('myTagCount').textContent = mine.length + '개 체크';
      $('tagEmpty').hidden = mine.length > 0;
      renderList(); tagFilterChips();
      if (state.origin && sheetItem.lat != null) { /* 목록만 갱신 */ }
    });
    map && map.on('popupopen', function (e) {
      var el = e.popup.getElement();
      if (!el) return;
      var a = el.querySelector('[data-open]');
      if (a) a.addEventListener('click', function (ev) {
        ev.preventDefault();
        var it = BY_ID[a.getAttribute('data-open')];
        if (it) openSheet(it);
      });
    });
    $('btnLocate').addEventListener('click', function () {
      if (!navigator.geolocation) return;
      navigator.geolocation.getCurrentPosition(function (pos) {
        var ll = [pos.coords.latitude, pos.coords.longitude];
        if (meMarker) map.removeLayer(meMarker);
        meMarker = L.circleMarker(ll, { radius: 7, color: '#2d3c31', weight: 2, fillColor: '#2f6b53', fillOpacity: 1 }).addTo(map);
        map.setView(ll, 14);
        state.origin = ll; state.originLabel = '내 위치';
        $('btnLocate').classList.add('is-on');
        state.sort = 'near'; $('sort').value = 'near';
        refresh();
      }, function () {
        $('mapHint').textContent = '위치를 가져오지 못했어요 — 지도 중심 기준으로 정렬합니다';
      }, { timeout: 8000 });
    });
  }

  function boot() {
    fetch('data/edu.json', { cache: 'no-cache' })
      .then(function (r) { return r.json(); })
      .then(function (d) {
        DATA = d;
        ITEMS = d.items.map(function (it) { it.tags = tagsOf(it); return it; });
        d.items.forEach(function (it) { BY_ID[it.id] = it; });
        var c = d.meta.counts || {};
        $('nAll').textContent = num(d.meta.total);
        $('nStudy').textContent = num(c['학습']);
        $('nSport').textContent = num(c['운동']);
        $('nArt').textContent = num(c['예술']);
        var co = d.meta.coord || {};
        var confirmed = (co['건물 확인'] || 0) + (co['같은 번지 건물'] || 0) + (co['공공데이터 좌표'] || 0);
        $('nCoord').textContent = num(confirmed);
        $('nTotalSrc').textContent = num(d.meta.total);
        initMap();
        regionChips(); subChips(); tagFilterChips(); bind();
        syncControlsH();
        window.addEventListener('resize', function () { syncControlsH(); });
        refresh();
        if (window.L && map) { setTimeout(function () { map.invalidateSize(); }, 120); }
      })
      .catch(function (err) {
        $('resultLine').textContent = '데이터를 불러오지 못했습니다. 잠시 뒤 새로 고침해 주세요.';
        if (window.console) console.error(err);
      });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();

  // 검증 스크립트에서 쓸 수 있도록 최소 노출
  window.EDU = { state: state, view: view, tags: myTags, TAGSETS: TAGS, openSheet: function (id) { var it = BY_ID[id]; if (it) openSheet(it); } };
})();
