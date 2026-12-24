/* 천안·아산 병원·약국 지도 (v1.0) — 응급실 · 달빛어린이병원 · 공공심야/휴일지킴이 약국 전용 */
const DATA_URL = 'data/medical_cheonansi.json?v=20261208-2';
const STYLE_URL = 'map-style-warm-sage.json?v=20261204-4';
const KIND = {
  er: { label: '응급실', short: '응급', mark: '응', cls: 'er' },
  moonlight: { label: '달빛어린이', short: '달빛', mark: '달', cls: 'moonlight' },
  night: { label: '휴일·야간 병·의원', short: '휴일·야간', mark: '야', cls: 'night' },
  pharmacy: { label: '심야·휴일 약국', short: '약국', mark: '약', cls: 'pharmacy' },
};
const state = {
  rows: [], kind: 'all', city: 'all', search: '', specialty: 'all', selectedId: null,
  markers: new Map(), cluster: null, map: null, userLayer: null, lastPinTapAt: 0, origin: null, fitOnFilter: false,
};
const $ = (selector) => document.querySelector(selector);

function escapeHtml(value) { return String(value ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]); }
function hasCoordinates(row) { return Number.isFinite(row?.lat) && Number.isFinite(row?.lng) && row.lat >= 33 && row.lat <= 39 && row.lng >= 124 && row.lng <= 132; }
function primaryKind(row) { return row.kinds.includes('er') ? 'er' : row.kinds.includes('moonlight') ? 'moonlight' : row.kinds.includes('night') ? 'night' : 'pharmacy'; }
function kindLabel(row) { return KIND[primaryKind(row)].short; }
function badges(row) {
  const out = [];
  if (row.kinds.includes('er')) out.push(['er', row.grade || '응급실']);
  if (row.kinds.includes('moonlight')) out.push(['moon', '달빛어린이병원']);
  if (row.kinds.includes('night')) out.push(['night', (row.grade || '').replace('휴일·야간 진료', '').replace(/[()]/g, '') || '휴일·야간 진료']);
  if (row.kinds.includes('midnight')) out.push(['midnight', '공공심야약국']);
  else if (row.kinds.includes('holiday')) out.push(['holiday', '휴일지킴이약국']);
  return out;
}
function badgeHtml(row) { return badges(row).map(([cls, text]) => `<span class="badge badge--${cls}">${escapeHtml(text)}</span>`).join(''); }
function hoursFirst(row) { return row.hours?.[0] || '운영시간 별도 확인'; }
function distanceKm(row) {
  if (!state.origin || !hasCoordinates(row)) return null;
  const toRad = (v) => (v * Math.PI) / 180;
  const dLat = toRad(row.lat - state.origin.lat), dLng = toRad(row.lng - state.origin.lng);
  const a = Math.sin(dLat / 2) ** 2 + Math.cos(toRad(state.origin.lat)) * Math.cos(toRad(row.lat)) * Math.sin(dLng / 2) ** 2;
  return 6371 * 2 * Math.asin(Math.min(1, Math.sqrt(a)));
}
function distanceText(row) {
  const km = distanceKm(row);
  if (km == null) return '';
  return km < 1 ? `${Math.round(km * 1000)}m` : `${km.toFixed(1)}km`;
}
function matches(row) {
  if (state.kind === 'er' && !row.kinds.includes('er')) return false;
  if (state.kind === 'moonlight' && !row.kinds.includes('moonlight')) return false;
  if (state.kind === 'night' && !row.kinds.includes('night')) return false;
  if (state.kind === 'pharmacy' && !row.kinds.includes('midnight') && !row.kinds.includes('holiday')) return false;
  if (state.city !== 'all' && row.city !== state.city) return false;
  if (state.specialty !== 'all' && (row.specialty || '') !== state.specialty) return false;
  const query = state.search.trim().toLocaleLowerCase('ko-KR');
  if (!query) return true;
  return `${row.name} ${row.address} ${row.specialty || ''} ${row.category || ''} ${(row.hours || []).join(' ')} ${row.grade || ''}`.toLocaleLowerCase('ko-KR').includes(query);
}
function sortedRows(rows) {
  const order = { er: 0, moonlight: 1, night: 2, pharmacy: 3 };
  return [...rows].sort((a, b) => {
    if (state.origin) {
      const da = distanceKm(a), db = distanceKm(b);
      if (da != null && db == null) return -1;
      if (da == null && db != null) return 1;
      if (da != null && db != null && da !== db) return da - db;
    }
    const d = order[primaryKind(a)] - order[primaryKind(b)];
    if (d) return d;
    const r = (a.rank ?? 9) - (b.rank ?? 9);
    if (r) return r;
    return a.name.localeCompare(b.name, 'ko');
  });
}

// 네이버 지도는 바로 길찾기(/p/directions/) 대신 장소 정보가 뜨는 검색(/p/search/)으로 연다.
// 가게명 + 풀 도로명주소(번지·층·호)로 검색하면 표기가 조금만 달라도 "검색 결과가 없습니다"가 떠서
// 가게명 + 시(천안/아산) + 읍·면·동(없으면 구)까지만 짧게 붙인다. 카카오는 좌표 핀 보기(link/map)를 쓴다.
function buildNaverSearchQuery(name, addr, extra) {
  const clean = (v) => String(v == null ? '' : v).replace(/\s+/g, ' ').trim();
  const nm = clean(name);
  const addrText = clean(addr);
  const extraText = clean(extra);
  const all = [addrText, extraText].filter(Boolean).join(' ');
  const cityMatch = all.match(/(천안|아산)시/) || all.match(/(천안|아산)/);
  const city = cityMatch ? cityMatch[1] : '';
  const dongFrom = (text) => {
    const re = /(?:^|[\s,(·])([가-힣]{1,4}\d{0,2}[가-힣]{0,2}(?:읍|면|동|리))(?=$|[\s,)·])/g;
    let m;
    while ((m = re.exec(text))) {
      if (!/(상가|시설|아파트|빌딩|근생|주차|호점|아울렛)/.test(m[1])) return m[1];
    }
    return '';
  };
  const dong = dongFrom(extraText) || dongFrom(addrText);
  const guMatch = all.match(/(서북구|동남구)/);
  const tokens = [nm];
  if (city) tokens.push(city);
  if (dong) tokens.push(dong);
  else if (guMatch) tokens.push(guMatch[1]);
  return tokens.filter(Boolean).join(' ');
}
function naverSearchUrl(name, addr, extra) {
  return `https://map.naver.com/p/search/${encodeURIComponent(buildNaverSearchQuery(name, addr, extra))}`;
}
function mapLinks(row) {
  const name = row.name || '';
  const addr = row.address || '';
  const region = `${row.city || ''} ${row.district || ''}`;
  const query = encodeURIComponent(buildNaverSearchQuery(name, addr, region));
  const safeName = String(name).replace(/,/g, ' ').trim();
  const coords = hasCoordinates(row);
  return {
    naver: naverSearchUrl(name, addr, region),
    kakao: coords ? `https://map.kakao.com/link/map/${encodeURIComponent(safeName)},${row.lat},${row.lng}` : `https://map.kakao.com/link/search/${query}`,
    tel: row.phone ? `tel:${row.phone.replace(/[^\d+]/g, '')}` : '',
  };
}

function renderDetail(row) {
  const detail = $('#medical-detail');
  if (!row) {
    detail.innerHTML = `<div class="detail-top"><div><div class="detail-kicker">NIGHT · HOLIDAY CARE</div><h2>기관 상세 정보</h2></div><span class="badge">선택 전</span></div>
      <p class="detail-empty"><b>지도 핀이나 목록에서 기관을 선택해 보세요.</b><br>평일 낮에만 여는 병·의원은 담지 않았습니다. 응급실 · 달빛어린이병원 · 휴일·야간 병·의원 · 심야/휴일 약국만 표시합니다.</p>`;
    return;
  }
  const links = mapLinks(row);
  const hours = (row.hours || []).length
    ? `<ul class="hours-list">${row.hours.map((h) => `<li>${escapeHtml(h)}</li>`).join('')}</ul>`
    : '<p class="hours-list">운영시간 정보 없음</p>';
  const phoneText = row.phone || '전화번호 미확인';
  const noteParts = [];
  if (row.note) noteParts.push(row.note);
  if (row.updated) noteParts.push(row.source === 'pharmacy' ? `약사회 등록 갱신 ${row.updated}` : `E-Gen 등록 갱신 ${row.updated}`);
  const kindText = [row.specialty, row.category].filter(Boolean).join(' · ') || '진료과목 미표시';
  detail.innerHTML = `<div class="detail-top"><div><div class="detail-kicker">NIGHT · HOLIDAY CARE</div><h2>${escapeHtml(row.name)}</h2></div><span class="badge badge--${primaryKind(row) === 'pharmacy' ? 'holiday' : primaryKind(row)}">${escapeHtml(kindLabel(row))}</span></div>
    <div class="badge-row">${badgeHtml(row)}</div>
    <div class="hours-box"><div class="hours-head"><h3>문 여는 시간</h3><span class="hours-state${row.hours?.length ? '' : ' is-unknown'}">${row.hours?.length ? '확인된 값' : '별도 확인'}</span></div>${hours}
      <p class="hours-note">휴진·명절·임시휴진으로 달라질 수 있습니다. 방문 전 전화 확인을 권합니다.</p></div>    <div class="detail-grid">
      <div class="detail-field wide"><span class="detail-label">주소</span><span class="detail-value">${escapeHtml(row.address)}</span></div>
      <div class="detail-field"><span class="detail-label">진료과목</span><span class="detail-value">${escapeHtml(kindText)}</span></div>
      <div class="detail-field"><span class="detail-label">전화</span><span class="detail-value">${escapeHtml(phoneText)}</span></div>
      <div class="detail-field"><span class="detail-label">지역</span><span class="detail-value">${escapeHtml([row.city, row.district].filter(Boolean).join(' '))}</span></div>
      <div class="detail-field wide"><span class="detail-label">좌표</span><span class="detail-value">${hasCoordinates(row) ? escapeHtml(row.coordSource) : '좌표 미확인 · 목록에만 표시'}</span></div>
    </div>
    <div class="detail-actions">
      <a class="detail-action" href="${links.naver}" target="_blank" rel="noopener noreferrer">네이버 지도</a>
      <a class="detail-action" href="${links.kakao}" target="_blank" rel="noopener noreferrer">카카오 지도</a>
      ${links.tel ? `<a class="detail-action detail-action--tel" href="${links.tel}">전화 ${escapeHtml(row.phone)}</a>` : '<span class="detail-action">전화번호 미확인</span>'}
    </div>
    <p class="detail-note">${noteParts.length ? escapeHtml(noteParts.join(' · ')) + ' · ' : ''}출처 <a href="${escapeHtml(row.sourceInfo.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(row.sourceInfo.label)}</a></p>`;
}

function popupHtml(row) {
  const links = mapLinks(row);
  return `<div class="popup-title">${escapeHtml(row.name)}</div>
    <div class="popup-sub">${escapeHtml(row.address)}</div>
    <div class="popup-hours">${escapeHtml(hoursFirst(row))}</div>
    <div class="popup-badges">${badges(row).map(([, t]) => `<span class="popup-badge">${escapeHtml(t)}</span>`).join('')}${row.phone ? `<span class="popup-badge">${escapeHtml(row.phone)}</span>` : ''}</div>
    <div class="popup-links"><a class="popup-link" href="${links.naver}" target="_blank" rel="noopener noreferrer">네이버 지도로 열기 ↗</a><a class="popup-link" href="${links.kakao}" target="_blank" rel="noopener noreferrer">카카오 지도로 열기 ↗</a></div>`;
}

function makeMarker(row) {
  if (!hasCoordinates(row)) return null;
  const kind = primaryKind(row);
  const icon = L.divIcon({ className: '', html: `<span class="med-marker ${KIND[kind].cls}" aria-hidden="true"><span>${KIND[kind].mark}</span></span>`, iconSize: [32, 39], iconAnchor: [16, 36], popupAnchor: [0, -32] });
  const marker = L.marker([row.lat, row.lng], { icon, title: row.name, alt: row.name, riseOnHover: true });
  marker.on('click', () => openPopup(row, marker));
  state.markers.set(row.id, marker);
  return marker;
}

function openPopup(row, marker) {
  state.lastPinTapAt = Date.now();
  state.selectedId = row.id;
  renderDetail(row);
  highlightSelectedRow();
  L.popup({ closeButton: true, closeOnClick: false, autoPan: true, maxWidth: 300, className: 'medical-popup' })
    .setLatLng(marker.getLatLng())
    .setContent(popupHtml(row))
    .openOn(state.map);
}

function highlightSelectedRow() {
  document.querySelectorAll('.result-item').forEach((item) => item.classList.toggle('is-selected', item.dataset.id === state.selectedId));
}

function renderRows(rows) {
  const list = $('#result-list');
  if (!rows.length) {
    list.innerHTML = '<div class="empty-results">조건에 맞는 기관이 없습니다.<br>필터를 풀거나 검색어를 바꿔 보세요.</div>';
    return;
  }
  list.innerHTML = rows.map((row) => {
    const kind = primaryKind(row);
    const dist = distanceText(row);
    return `<button class="result-item${row.id === state.selectedId ? ' is-selected' : ''}" type="button" data-id="${escapeHtml(row.id)}" aria-label="${escapeHtml(`${row.name} ${row.grade || ''} ${row.address}`)}">
      <span><span class="result-name"><em class="${KIND[kind].cls}">${KIND[kind].short}</em><span>${escapeHtml(row.name)}</span></span>
      <span class="result-address">${escapeHtml(row.address)}</span>
      <span class="result-hours">${escapeHtml(hoursFirst(row))}</span></span>
      <span class="result-meta">${dist ? `<span class="result-dist">${dist}</span>` : ''}${hasCoordinates(row) ? '' : '<span class="result-dist">지도 미표시</span>'}</span>
    </button>`;
  }).join('');
  list.querySelectorAll('.result-item').forEach((button) => button.addEventListener('click', () => selectItem(button.dataset.id)));
}

function countsFor(rows) {
  return {
    all: rows.length,
    er: rows.filter((r) => r.kinds.includes('er')).length,
    moonlight: rows.filter((r) => r.kinds.includes('moonlight')).length,
    night: rows.filter((r) => r.kinds.includes('night')).length,
    pharmacy: rows.filter((r) => r.kinds.includes('midnight') || r.kinds.includes('holiday')).length,
  };
}

function updateChips() {
  const base = state.rows.filter((row) => (state.city === 'all' ? true : row.city === state.city)
    && (state.specialty === 'all' || (row.specialty || '') === state.specialty)
    && (!state.search.trim() || `${row.name} ${row.address}`.toLocaleLowerCase('ko-KR').includes(state.search.trim().toLocaleLowerCase('ko-KR'))));
  const counts = countsFor(base);
  document.querySelectorAll('.chip[data-kind]').forEach((chip) => {
    const n = counts[chip.dataset.kind];
    chip.setAttribute('aria-pressed', String(state.kind === chip.dataset.kind));
    const slot = chip.querySelector('.chip-n');
    if (slot) slot.textContent = n ? String(n) : '';
  });
}

function applyFilters() {
  const rows = sortedRows(state.rows.filter(matches));
  if (state.cluster) {
    state.cluster.clearLayers();
    state.cluster.addLayers(rows.map((row) => state.markers.get(row.id)).filter(Boolean));
  }
  if (state.selectedId && !rows.some((row) => row.id === state.selectedId)) {
    state.selectedId = null;
    renderDetail(null);
    state.map?.closePopup();
  }
  if (state.fitOnFilter && rows.some(hasCoordinates)) {
    const pts = rows.filter(hasCoordinates);
    state.map.fitBounds(L.latLngBounds(pts.map((row) => [row.lat, row.lng])), { padding: [26, 26], maxZoom: 13 });
    state.fitOnFilter = false;
  }
  const label = state.kind === 'all' ? '전체' : KIND[state.kind].label;
  const region = state.city === 'all' ? '천안·아산' : state.city;
  const extra = state.search.trim() ? ` · 검색 “${state.search.trim()}”` : '';
  const spec = state.specialty === 'all' ? '' : ` · ${state.specialty === '' ? '진료과목 미표시' : state.specialty}`;
  $('#results-summary').textContent = `${region} ${label} ${rows.length}곳${spec}${extra} · 좌표 미확인 기관은 목록에만 표시`;
  const sortLabel = $('#medical-sort-label');
  if (sortLabel) sortLabel.textContent = state.origin ? '내 위치에서 가까운 순' : '응급실 → 달빛어린이 → 휴일·야간 → 약국';
  renderRows(rows);
  updateChips();
}

function selectItem(id) {
  const row = state.rows.find((item) => item.id === id);
  if (!row) return;
  state.selectedId = id;
  renderDetail(row);
  highlightSelectedRow();
  const marker = state.markers.get(id);
  if (!marker || !hasCoordinates(row)) {
    $('#map-status').textContent = '좌표가 확인되지 않은 기관입니다. 목록의 상세 정보를 확인하세요.';
    return;
  }
  const show = () => {
    state.map.setView(marker.getLatLng(), Math.max(state.map.getZoom(), 15), { animate: true });
    openPopup(row, marker);
  };
  state.cluster.zoomToShowLayer(marker, show);
}

function populateSpecialties(rows) {
  const select = $('#medical-specialty');
  if (!select) return;
  const counts = new Map();
  rows.filter((row) => row.kinds.includes('night')).forEach((row) => {
    const key = row.specialty || '';
    counts.set(key, (counts.get(key) || 0) + 1);
  });
  const order = ['내과', '소아청소년과', '이비인후과', '정형외과', '가정의학과', '피부과', '산부인과', '안과', '비뇨의학과', '신경외과', '신경과', '외과', '정신건강의학과', '재활의학과', '마취통증의학과', '성형외과', '결핵과', '치과', '한방'];
  const keys = [...counts.keys()].sort((a, b) => {
    const ia = order.indexOf(a), ib = order.indexOf(b);
    return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib) || a.localeCompare(b, 'ko');
  });
  select.innerHTML = '<option value="all">진료과목 전체</option>' + keys.map((key) => {
    const name = key || '진료과목 미표시';
    return `<option value="${escapeHtml(key)}">${escapeHtml(name)} ${counts.get(key)}</option>`;
  }).join('');
}

function initMap(rows) {
  state.map = L.map('medical-map', { center: [36.815, 127.13], zoom: 11, zoomControl: true, maxZoom: 20, preferCanvas: false });
  if (typeof window.maplibreGL === 'function') {
    window.maplibreGL({ style: STYLE_URL }).addTo(state.map);
  } else {
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxNativeZoom: 19, maxZoom: 20, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a>' }).addTo(state.map);
  }
  state.map.createPane('medicalPane');
  state.map.getPane('medicalPane').style.zIndex = 640;
  state.cluster = L.markerClusterGroup({ maxClusterRadius: 42, disableClusteringAtZoom: 17, spiderfyOnMaxZoom: true, chunkedLoading: true, showCoverageOnHover: false, clusterPane: 'medicalPane' });
  state.map.addLayer(state.cluster);
  state.userLayer = L.layerGroup().addTo(state.map);
  state.cluster.addLayers(rows.map(makeMarker).filter(Boolean));
  const withCoords = rows.filter(hasCoordinates);
  if (withCoords.length) {
    state.map.fitBounds(L.latLngBounds(withCoords.map((row) => [row.lat, row.lng])), { padding: [26, 26], maxZoom: 12 });
  }
  state.map.on('click', () => { if (Date.now() - state.lastPinTapAt < 700) return; state.map.closePopup(); });
  window.setTimeout(() => state.map.invalidateSize(), 280);
}

function locate() {
  const button = $('#locate-me');
  if (state.origin) {
    state.origin = null;
    state.userLayer?.clearLayers();
    if (button) {
      button.textContent = '현재 내 위치';
      button.title = '현재 위치로 이동하고 거리순으로 정렬';
      button.setAttribute('aria-pressed', 'false');
    }
    applyFilters();
    $('#map-status').textContent = '거리순 정렬을 해제했어요.';
    return;
  }
  if (!navigator.geolocation) {
    $('#map-status').textContent = '이 브라우저는 현재 위치를 지원하지 않습니다.';
    return;
  }
  if (button?.disabled) return;
  if (button) {
    button.disabled = true;
    button.setAttribute('aria-busy', 'true');
  }
  $('#map-status').textContent = '현재 위치를 확인하고 있어요…';
  navigator.geolocation.getCurrentPosition((pos) => {
    state.origin = { lat: pos.coords.latitude, lng: pos.coords.longitude };
    state.userLayer?.clearLayers();
    const accuracy = Number(pos.coords.accuracy);
    if (Number.isFinite(accuracy) && accuracy > 0) L.circle([state.origin.lat, state.origin.lng], { radius: accuracy, color: '#2f6b53', weight: 1, fillColor: '#4d8177', fillOpacity: .14 }).addTo(state.userLayer);
    L.circleMarker([state.origin.lat, state.origin.lng], { radius: 7, color: '#fffefa', weight: 2, fillColor: '#2f6b53', fillOpacity: 1 }).addTo(state.userLayer);
    state.map.flyTo([state.origin.lat, state.origin.lng], 14, { duration: 0.65 });
    applyFilters();
    $('#map-status').textContent = '내 위치에서 가까운 순으로 정렬했어요. 위치는 이 기기에서만 사용합니다.';
    if (button) { button.disabled = false; button.removeAttribute('aria-busy'); button.textContent = '거리순 해제'; button.title = '현재 위치와 거리순 정렬 해제'; button.setAttribute('aria-pressed', 'true'); }
  }, () => {
    $('#map-status').textContent = '위치 권한을 허용하면 현재 위치에서 가까운 순으로 볼 수 있어요.';
    if (button) { button.disabled = false; button.removeAttribute('aria-busy'); }
  }, { enableHighAccuracy: false, timeout: 8000, maximumAge: 300000 });
}

function wireControls() {
  document.querySelectorAll('.chip[data-kind]').forEach((chip) => chip.addEventListener('click', () => {
    state.kind = chip.dataset.kind;
    state.fitOnFilter = true;
    applyFilters();
  }));
  document.querySelectorAll('.seg-b[data-city]').forEach((button) => button.addEventListener('click', () => {
    state.city = button.dataset.city;
    state.fitOnFilter = true;
    document.querySelectorAll('.seg-b[data-city]').forEach((other) => {
      other.classList.toggle('is-on', other === button);
      other.setAttribute('aria-pressed', String(other === button));
    });
    applyFilters();
  }));
  const search = $('#medical-search');
  search.addEventListener('input', (event) => {
    state.search = event.target.value;
    applyFilters();
  });
  const specialty = $('#medical-specialty');
  specialty?.addEventListener('change', (event) => {
    state.specialty = event.target.value;
    // 진료과목을 고르면 휴일·야간 병·의원에서만 찾도록 종류를 함께 맞춘다.
    if (state.specialty !== 'all' && !['all', 'night'].includes(state.kind)) state.kind = 'night';
    state.fitOnFilter = true;
    applyFilters();
  });
  $('#locate-me').addEventListener('click', locate);
}

async function start() {
  wireControls();
  try {
    const response = await fetch(DATA_URL, { cache: 'no-cache' });
    if (!response.ok) throw new Error(`의료기관 데이터 응답 ${response.status}`);
    const data = await response.json();
    state.rows = data.items || [];
    populateSpecialties(state.rows);
    initMap(state.rows);
    applyFilters();
    renderDetail(null);
    const stats = $('#medStats');
    if (stats) {
      const c = data.counts || {};
      stats.innerHTML = `<span class="med-stat med-stat--er">응급실 ${c.er || 0}</span><span class="med-stat med-stat--moon">달빛어린이 ${c.moonlight || 0}</span><span class="med-stat med-stat--night">휴일·야간 병·의원 ${c.night || 0}</span><span class="med-stat med-stat--pharm">심야·휴일 약국 ${c.pharmacy || 0}</span>`;
    }
  } catch (error) {
    console.error('의료기관 자료를 불러오지 못했습니다.', error);
    $('#result-list').innerHTML = '<div class="empty-results">의료기관 자료를 불러오지 못했어요.<br>페이지를 새로고침해 주세요.</div>';
    $('#results-summary').textContent = '의료기관 자료를 불러오지 못했습니다.';
    $('#map-status').textContent = '데이터 연결을 확인해 주세요.';
  }
}

if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start, { once: true });
else start();
