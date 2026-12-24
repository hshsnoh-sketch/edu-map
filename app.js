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
    tab: '전체', region: '전체', dong: '전체', sub: '전체', q: '',
    tagFilters: {},        // {tag: true}
    limit: PAGE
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

  /* ── 필터 ── */
  function matches(it) {
    if (state.tab !== '전체' && it.cat !== state.tab) return false;
    if (state.region !== '전체' && it.gu !== state.region) return false;
    if (state.dong !== '전체' && it.dong !== state.dong) return false;
    if (state.sub !== '전체' && it.sub !== state.sub) return false;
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
    out.sort(function (a, b) { return sortKey(a.n).localeCompare(sortKey(b.n), 'ko'); });
    return out;
  }

  /* ── 칩 그리기 ── */
  var REGIONS = [
    { v: '전체', label: '전체' },
    { v: '천안 서북구', label: '천안 서북구' },
    { v: '천안 동남구', label: '천안 동남구' },
    { v: '아산시', label: '아산' }
  ];
  function regionCount(r) {
    return (r === '전체') ? ITEMS.length : ITEMS.filter(function (i) { return i.gu === r; }).length;
  }
  function regionChips() {
    var box = $('regions');
    box.innerHTML = REGIONS.map(function (r) {
      return '<button class="segbtn" data-region="' + esc(r.v) + '" type="button"' +
        ' aria-pressed="' + (state.region === r.v ? 'true' : 'false') + '">' +
        esc(r.label) + ' <small>' + num(regionCount(r.v)) + '</small></button>';
    }).join('');
    var note = $('regionNote');
    if (note) {
      note.textContent = (state.region === '전체')
        ? '천안·아산 전체 ' + num(ITEMS.length) + '곳'
        : state.region + ' ' + num(regionCount(state.region)) + '곳';
    }
    var dongs = ITEMS.filter(function (i) { return state.region === '전체' || i.gu === state.region; })
      .map(function (i) { return i.dong; }).filter(Boolean)
      .filter(function (d, i, a) { return a.indexOf(d) === i; })
      .sort(function (a, b) { return a.localeCompare(b, 'ko'); });
    if (state.dong !== '전체' && dongs.indexOf(state.dong) < 0) state.dong = '전체';
    $('dongSelect').innerHTML = '<option value="전체">동별 전체</option>' + dongs.map(function (d) {
      return '<option value="' + esc(d) + '"' + (state.dong === d ? ' selected' : '') + '>' + esc(d) + '</option>';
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
    syncSubsMore();
  }

  /* 모바일에서 세부 과목 칩이 한 줄을 넘칠 때만 오른쪽 '›' 안내를 보입니다.
     (가로 페이드로 글자를 흐리게 자르던 표시를 없앤 대신 두는 손잡이) */
  function syncSubsMore() {
    var box = $('subs'), more = $('subsMore');
    if (!box || !more) return;
    var rest = box.scrollWidth - box.clientWidth - box.scrollLeft;
    more.hidden = !(rest > 8);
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
      box.innerHTML = '<span class="chip-hint">카드를 열어 성향 태그를 눌러 보세요</span>';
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
    var flag = '';
    return '<button class="card" type="button" data-id="' + esc(it.id) + '">' +
      '<span class="card-pin card-pin--' + c + '">' + CAT_ICON[it.cat] + '</span>' +
      '<span class="card-body">' +
        '<span class="card-top"><b class="card-name">' + esc(it.n) + '</b>' +
          '<span class="card-cat card-cat--' + c + '">' + esc(it.cat) + '</span>' + flag + '</span>' +
        '<span class="card-meta">' + meta.join('<i>·</i>') + '</span>' +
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
    links += '<a href="' + kakaoUrl(it) + '" target="_blank" rel="noopener">카카오 지도</a>';
    return '<p class="pop-name">' + esc(it.n) + '</p>' +
      '<p class="pop-meta">' + esc(it.cat) + ' · ' + esc(it.sub) + (it.dong ? ' · ' + esc(it.dong) : '') + '</p>' +
      '<p class="pop-meta">' + esc(it.addr) + '</p>' +
      '<div class="pop-act">' + links + '<a href="#" data-open="' + esc(it.id) + '">자세히</a></div>';
  }

  // 네이버 지도는 바로 길찾기(/p/directions/) 대신 장소 정보가 뜨는 검색(/p/search/)으로 연다.
  // 가게명 + 풀 도로명주소(번지·층·호)로 검색하면 표기가 조금만 달라도 "검색 결과가 없습니다"가 떠서
  // 가게명 + 시(천안/아산) + 읍·면·동(없으면 구)까지만 짧게 붙인다.
  function buildNaverSearchQuery(name, addr, extra) {
    var clean = function (v) { return String(v == null ? '' : v).replace(/\s+/g, ' ').trim(); };
    var nm = clean(name);
    var addrText = clean(addr);
    var extraText = clean(extra);
    var all = [addrText, extraText].filter(function (v) { return !!v; }).join(' ');
    var cityMatch = all.match(/(천안|아산)시/) || all.match(/(천안|아산)/);
    var city = cityMatch ? cityMatch[1] : '';
    var dongFrom = function (text) {
      var re = /(?:^|[\s,(·])([가-힣]{1,4}\d{0,2}[가-힣]{0,2}(?:읍|면|동|리))(?=$|[\s,)·])/g;
      var m;
      while ((m = re.exec(text))) {
        if (!/(상가|시설|아파트|빌딩|근생|주차|호점|아울렛)/.test(m[1])) return m[1];
      }
      return '';
    };
    var dong = dongFrom(extraText) || dongFrom(addrText);
    var guMatch = all.match(/(서북구|동남구)/);
    var tokens = [nm];
    if (city) tokens.push(city);
    if (dong) tokens.push(dong);
    else if (guMatch) tokens.push(guMatch[1]);
    return tokens.filter(function (v) { return !!v; }).join(' ');
  }
  function naverUrl(it) {
    var extra = (it.gu || '') + ' ' + (it.dong || '');
    return 'https://map.naver.com/p/search/' + encodeURIComponent(buildNaverSearchQuery(it.n, it.addr, extra));
  }
  // 카카오는 좌표 핀 보기(link/map). 좌표가 없는 항목은 이름+주소 검색으로 보낸다.
  function kakaoUrl(it) {
    var safe = String(it.n || '').replace(/,/g, ' ').trim();
    if (it.lat != null && it.lng != null) {
      return 'https://map.kakao.com/link/map/' + encodeURIComponent(safe) + ',' + it.lat + ',' + it.lng;
    }
    return 'https://map.kakao.com/link/search/' + encodeURIComponent(safe + ' ' + String(it.addr || ''));
  }

  function setZoomHint(message) {
    var hint = $('mapHint');
    if (!hint) return;
    if (message) {
      hint.textContent = message;
      hint.hidden = false;
      return;
    }
    var atMax = map && map.getZoom() >= 20;
    hint.textContent = '같은 건물의 숫자 표식을 누르면 개별 교육기관이 펼쳐집니다';
    hint.hidden = !atMax;
  }

  function drawMap(rows) {
    if (!map) return;
    cluster.clearLayers();
    markers = {};
    rows.forEach(function (it) {
      if (it.lat == null || it.lng == null) return;
      var m = L.marker([it.lat, it.lng], { icon: pinIcon(it.cat), title: it.n, keyboard: false });
      m.__id = it.id;
      bindPinPopup(m, popupHtml(it));
      markers[it.id] = m;
      cluster.addLayer(m);
    });
    setZoomHint();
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
    facts.push(['출처', esc(it.src)]);
    $('sheetFacts').innerHTML = facts.map(function (f) {
      return '<dt>' + f[0] + '</dt><dd>' + f[1] + '</dd>';
    }).join('');

    var acts = '';
    if (it.tel) acts += '<a class="act act--tel" href="tel:' + esc(it.tel) + '">📞 ' + esc(it.tel) + '</a>';
    acts += '<a class="act act--naver" href="' + naverUrl(it) + '" target="_blank" rel="noopener">네이버 지도</a>';
    acts += '<a class="act act--kakao" href="' + kakaoUrl(it) + '" target="_blank" rel="noopener">카카오 지도</a>';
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
    raw.push(['자료 기준일', esc(it.asOf)]);
    if (it.leaders) raw.push(['지도자 수', esc(it.leaders) + '명']);
    $('rawList').innerHTML = raw.map(function (r) { return '<dt>' + r[0] + '</dt><dd>' + r[1] + '</dd>'; }).join('');

    $('sheet').hidden = false;
    $('backdrop').hidden = false;
  }

  function closeSheet() {
    $('sheet').hidden = true;
    $('backdrop').hidden = true;
    sheetItem = null;
  }

  /* ── 초기화 ── */
  function initMap() {
    map = L.map('map', {
      center: DEFAULT_CENTER, zoom: 12, zoomControl: true,
      maxZoom: 20, preferCanvas: false
    });
    // good---price---map과 같은 OpenFreeMap Positron(온화한 세이지·한글 지명 우선) 벡터 지도.
    // 스타일 attribution에 OpenFreeMap·OpenMapTiles·OpenStreetMap을 명시합니다.
    var warmSageStyle = 'map-style-warm-sage.json?v=20261204-4';   // 캐시 무력화(디자인 갱신 즉시 반영)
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
    cluster = L.markerClusterGroup({ maxClusterRadius: 42, disableClusteringAtZoom: 21, spiderfyOnMaxZoom: true, chunkedLoading: true, showCoverageOnHover: false, clusterPane: 'eduPane' });
    map.addLayer(cluster);
    map.on('zoomend', function () { setZoomHint(); });
    map.on('click', function () {
      // 핀을 누른 직후 도착하는 지도 클릭(모바일 고스트 탭·중복 클릭)은 무시합니다.
      if (Date.now() - lastPinTapAt < 700) return;
      map.closePopup();
    });
    map.on('popupclose', function (e) {
      if (!activePopup || !e || e.popup === activePopup.popup) activePopup = null;
    });
    /* maplibre GL 레이어는 Leaflet이 클릭을 받지 않는 요소(_leaflet_disable_events)라,
       지도 빈 곳을 누르면 정보창이 닫히는 규칙이 지도 대부분 영역에서 먹지 않았습니다.
       (지도를 줄이면 GL 레이어가 지도를 다 덮어 현상이 드러남, 2026-12-10) */
    var glBox = document.querySelector('#map .leaflet-gl-layer');
    if (glBox) {
      glBox.addEventListener('click', function () {
        if (Date.now() - lastPinTapAt < 700) return;   // 핀 누른 직후 고스트 탭 무시
        map.closePopup();
      });
    }
  }

  /* 지도 칸 크기가 바뀌면(필터가 두 줄로 줄바뀜·창 크기) Leaflet에 알려 줍니다. */
  var mapSizeTimer = null;
  function watchMapSize() {
    if (!window.ResizeObserver || !map) return;
    try {
      new ResizeObserver(function () {
        clearTimeout(mapSizeTimer);
        mapSizeTimer = setTimeout(function () { if (map) map.invalidateSize({ pan: false }); }, 140);
      }).observe($('map'));
    } catch (e) { /* 구형 브라우저는 resize 이벤트로만 처리 */ }
  }

  function refresh() {
    var rows = view();
    state.limit = PAGE;
    renderList();
    drawMap(rows);
    tagFilterChips();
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
      state.dong = '전체';
      regionChips(); refresh();
    });
    $('dongSelect').addEventListener('change', function (e) {
      state.dong = e.target.value;
      refresh();
    });
    $('subs').addEventListener('click', function (e) {
      var b = e.target.closest('[data-sub]');
      if (!b) return;
      state.sub = b.getAttribute('data-sub');
      subChips(); refresh();
    });
    // 세부 과목 칩 줄을 한 화면씩 옆으로 넘기는 안내 버튼(모바일) + 넘김/창 크기에 따른 표시 갱신
    $('subsMore').addEventListener('click', function () {
      var box = $('subs');
      box.scrollBy({ left: Math.max(160, Math.round(box.clientWidth * 0.7)), behavior: 'smooth' });
    });
    $('subs').addEventListener('scroll', syncSubsMore, { passive: true });
    window.addEventListener('resize', syncSubsMore);
    $('tagFilter').addEventListener('click', function (e) {
      var b = e.target.closest('[data-tag]');
      if (!b) return;
      var t = b.getAttribute('data-tag');
      state.tagFilters[t] = !state.tagFilters[t];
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
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') { closeSheet(); }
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
      if (!navigator.geolocation) {
        setZoomHint('이 브라우저에서는 현재 위치를 사용할 수 없습니다');
        return;
      }
      navigator.geolocation.getCurrentPosition(function (pos) {
        var ll = [pos.coords.latitude, pos.coords.longitude];
        if (meMarker) map.removeLayer(meMarker);
        meMarker = L.circleMarker(ll, { radius: 7, color: '#2d3c31', weight: 2, fillColor: '#2f6b53', fillOpacity: 1 }).addTo(map);
        map.setView(ll, 14);
        $('btnLocate').classList.add('is-on');
      }, function () {
        setZoomHint('현재 위치를 가져오지 못했어요 — 브라우저 위치 권한을 확인해 주세요');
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
        initMap();
        regionChips(); subChips(); tagFilterChips(); bind();
        watchMapSize();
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
