const DATA_URL = 'data/parking_cheonansi.json?v=20261206-fee2';
const CSV_URL = 'https://www.data.go.kr/data/15110970/fileData.do';
const FEE_GUIDE_URL = 'https://www.cauc.or.kr/_parking/main.asp?no=2';
const FEE_LIST_URL = 'https://parking.cauc.or.kr/views/parkinglot/fee/fee.html';
const STYLE_URL = 'map-style-warm-sage.json?v=20261204-4';
const NUMBER = new Intl.NumberFormat('ko-KR');
const FILTER_LABELS = {
  free: '무료', paid: '유료', ev: '전기차 구획', accessible: '장애인 구획',
  pregnant: '임산부 구획', compact: '경차 구획', restricted: '이용 제한 있음'
};
const state = { rows: [], selected: new Set(), search: '', selectedId: null, markers: new Map(), cluster: null, map: null, lastPinTapAt: 0 };
const $ = (selector) => document.querySelector(selector);

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, (c) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  })[c]);
}

function formatSpaces(value) {
  return `${NUMBER.format(Number(value) || 0)}면`;
}

function hasRestriction(value) {
  const text = String(value ?? '').trim();
  return Boolean(text && !['0', '없음', '해당없음', '-'].includes(text));
}

function matches(row) {
  const priceFilters = ['free', 'paid'].filter((key) => state.selected.has(key));
  if (priceFilters.length) {
    const priceFilter = row.priceType === '무료' ? 'free' : 'paid';
    if (!priceFilters.includes(priceFilter)) return false;
  }
  if (state.selected.has('ev') && row.evSpaces <= 0) return false;
  if (state.selected.has('accessible') && row.accessibleSpaces <= 0) return false;
  if (state.selected.has('pregnant') && row.pregnantSpaces <= 0) return false;
  if (state.selected.has('compact') && row.compactSpaces <= 0) return false;
  if (state.selected.has('restricted') && !hasRestriction(row.restrictions)) return false;
  const query = state.search.trim().toLocaleLowerCase('ko-KR');
  if (query && !`${row.name} ${row.address}`.toLocaleLowerCase('ko-KR').includes(query)) return false;
  return true;
}

function openParkingPopup(row, marker) {
  state.lastPinTapAt = Date.now();
  state.selectedId = row.id;
  renderDetail(row);
  highlightSelectedRow();
  const popupHtml = `<div class="popup-title">${escapeHtml(row.name)}</div>` +
    `<div class="popup-sub">${escapeHtml(row.address)}</div>` +
    `<div class="popup-badges"><span class="popup-badge">${escapeHtml(row.priceType)}</span>` +
    `<span class="popup-badge">${formatSpaces(row.totalSpaces)}</span>` +
    `<span class="popup-badge popup-fee">${escapeHtml(feeShortLabel(row))}</span>` +
    (row.evSpaces > 0 ? `<span class="popup-badge">전기차 ${formatSpaces(row.evSpaces)}</span>` : '') + `</div>`;
  const popup = L.popup({ closeButton: true, closeOnClick: false, autoPan: true, maxWidth: 310, className: 'parking-popup' })
    .setLatLng(marker.getLatLng())
    .setContent(popupHtml);
  popup.openOn(state.map);
}

function makeMarker(row) {
  const paidClass = row.priceType === '유료' ? 'is-paid' : '';
  const evClass = row.evSpaces > 0 ? 'has-ev' : '';
  const icon = L.divIcon({
    className: '',
    html: `<span class="park-marker ${paidClass} ${evClass}" aria-hidden="true"><span>P</span></span>`,
    iconSize: [32, 39],
    iconAnchor: [16, 36],
    popupAnchor: [0, -32]
  });
  const marker = L.marker([row.lat, row.lng], { icon, title: row.name, alt: row.name, riseOnHover: true });
  marker.on('click', () => openParkingPopup(row, marker));
  state.markers.set(row.id, marker);
  return marker;
}

function feeShortLabel(row) {
  if (row.priceType === '무료') return '무료 · 공식 CSV 구분';
  const fee = row.feeInfo || {};
  if (fee.status === 'confirmed') {
    const daily = String(fee.dailyFee || '');
    return daily.startsWith('공식 자료에 미기재') ? `${fee.schedule} · 상세 요금표` : `1일 ${daily.replace(/^\s*/, '')}`;
  }
  return fee.notice ? '야간 무료 · 세부 요금 미확인' : '요금 구역 미매칭';
}

function renderFeePanel(row) {
  const fee = row.feeInfo || {};
  const free = row.priceType === '무료';
  const matched = fee.status === 'confirmed';
  const status = free ? '무료 · CSV 표기' : (matched ? `공식 요금표 확인 · ${fee.schedule}` : '공식 구역 미매칭');
  const hourly = free ? '무료 (공식 CSV의 무료 구분)' : (fee.hourlyFee || '공식 자료에 미기재');
  const daily = free ? '세부 일일 요금표 없음' : (fee.dailyFee || '공식 자료에 미기재');
  const monthly = free ? '세부 월 정기권 요금표 없음' : (fee.monthlyFee || '공식 자료에 미기재');
  const note = free ? '무료·유료 구분은 천안도시공사 CSV 기준입니다.' : (matched && !String(fee.schedule || '').startsWith('도시공원') ? ((fee.conditions || [])[0] || fee.matchNote) : fee.matchNote);
  const notice = fee.notice ? `<p class="fee-notice"><b>운영 참고</b> ${escapeHtml(fee.notice)}</p>` : '';
  const urls = free ? [CSV_URL] : (fee.sources || [FEE_GUIDE_URL, FEE_LIST_URL]);
  const sourceLinks = [...new Set(urls)].map((url) => {
    const label = url.includes('parking.cauc.or.kr') ? '요금·정기권 목록' : (url.includes('data.go.kr') ? '공식 주차장 CSV' : '천안도시공사 요금 안내');
    return `<a class="fee-source-link" href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer">${label} ↗</a>`;
  }).join('');
  return `<section class="fee-panel" aria-label="주차 요금">
    <div class="fee-panel-head"><h3>주차 요금</h3><span class="fee-status${matched || free ? ' is-confirmed' : ' is-unmatched'}">${escapeHtml(status)}</span></div>
    <div class="fee-rows">
      <div class="fee-row"><span class="fee-label">구간 요금</span><span class="fee-value">${escapeHtml(hourly)}</span></div>
      <div class="fee-row"><span class="fee-label">1일 요금</span><span class="fee-value">${escapeHtml(daily)}</span></div>
      <div class="fee-row"><span class="fee-label">월 정기권</span><span class="fee-value">${escapeHtml(monthly)}</span></div>
    </div>
    ${notice}
    <p class="fee-note">${escapeHtml(note)}</p>
    <div class="fee-sources">${sourceLinks}</div>
  </section>`;
}

function renderDetail(row) {
  const detail = $('#parking-detail');
  if (!row) {
    detail.innerHTML = `<div class="detail-top"><div><div class="detail-kicker">PARKING INFO</div><h2>주차장 상세 정보</h2></div><span class="type-badge">시설 선택 전</span></div>` +
      `<p class="detail-empty"><b>지도 핀이나 목록에서 시설을 선택해 보세요.</b><br>공식 파일에 실제로 들어 있는 값만 표시합니다.</p>`;
    return;
  }
  const rawRestriction = String(row.restrictions ?? '').trim();
  const restriction = hasRestriction(rawRestriction)
    ? (/^\d+$/.test(rawRestriction) ? `있음 (원자료 값 ${rawRestriction})` : rawRestriction)
    : '별도 제한 내용 미기재';
  const evText = row.evSpaces > 0 ? formatSpaces(row.evSpaces) : '해당 CSV에 전기차 구획 없음';
  const fields = [
    ['주차 가능 면수', formatSpaces(row.totalSpaces)],
    ['전기차 구획', evText],
    ['장애인 전용', formatSpaces(row.accessibleSpaces)],
    ['임산부 전용', formatSpaces(row.pregnantSpaces)],
    ['경차 전용', formatSpaces(row.compactSpaces)],
    ['주소', row.address, true],
    ['이용 제한', restriction, true]
  ];
  const mapsUrl = `https://map.naver.com/p/search/${encodeURIComponent(`${row.name} ${row.address}`)}`;
  detail.innerHTML = `<div class="detail-top"><div><div class="detail-kicker">PARKING INFO</div><h2>${escapeHtml(row.name)}</h2></div><span class="type-badge">${escapeHtml(row.priceType)}</span></div>` +
    renderFeePanel(row) +
    `<div class="detail-grid">${fields.map(([label, value, wide]) => `<div class="detail-field${wide ? ' wide' : ''}"><span class="detail-label">${escapeHtml(label)}</span><span class="detail-value">${escapeHtml(value)}</span></div>`).join('')}</div>` +
    `<p class="detail-note">전기차 구획 수는 충전기 수나 현재 가용 상태를 뜻하지 않습니다. 충전기 타입·운영사·출력·실시간 상태는 연결되지 않았습니다.</p>` +
    `<div class="detail-actions"><a class="detail-action" href="${mapsUrl}" target="_blank" rel="noopener noreferrer">네이버 지도에서 위치 보기</a></div>`;
}

function highlightSelectedRow() {
  document.querySelectorAll('.result-item').forEach((item) => {
    item.classList.toggle('is-selected', item.dataset.id === state.selectedId);
  });
}

function renderRows(rows) {
  const list = $('#result-list');
  if (!rows.length) {
    list.innerHTML = '<div class="empty-results">조건에 맞는 주차장이 없어요.<br>필터를 조금 풀거나 검색어를 바꿔 보세요.</div>';
    return;
  }
  list.innerHTML = rows.map((row) => `<button class="result-item${row.id === state.selectedId ? ' is-selected' : ''}" type="button" data-id="${escapeHtml(row.id)}" aria-label="${escapeHtml(row.name)}, ${escapeHtml(row.priceType)}, ${feeShortLabel(row)}, ${formatSpaces(row.totalSpaces)}">` +
    `<span><span class="result-name">${escapeHtml(row.name)}</span><span class="result-address">${escapeHtml(row.address)}</span><span class="result-fee">${escapeHtml(feeShortLabel(row))}</span></span>` +
    `<span class="result-meta"><span class="result-kind">${escapeHtml(row.priceType)}</span><span class="result-spaces">${formatSpaces(row.totalSpaces)}</span></span></button>`).join('');
  list.querySelectorAll('.result-item').forEach((button) => button.addEventListener('click', () => selectFacility(button.dataset.id)));
}

function updateFilterUI() {
  document.querySelectorAll('.chip[data-filter]').forEach((button) => {
    const key = button.dataset.filter;
    const pressed = state.selected.has(key);
    button.setAttribute('aria-pressed', String(pressed));
  });
  const noConditions = state.selected.size === 0;
  const all = $('[data-filter="all"]');
  all.setAttribute('aria-pressed', String(noConditions));
  $('#charger-subfilters').hidden = !state.selected.has('ev');
}

function currentFilterLabels() {
  const selected = [...state.selected].filter((key) => FILTER_LABELS[key]).map((key) => FILTER_LABELS[key]);
  if (state.search.trim()) selected.push(`검색: ${state.search.trim()}`);
  return selected;
}

function applyFilters() {
  const rows = state.rows.filter(matches);
  const visibleIds = new Set(rows.map((row) => row.id));
  state.cluster.clearLayers();
  const visibleMarkers = rows.map((row) => state.markers.get(row.id)).filter(Boolean);
  state.cluster.addLayers(visibleMarkers);
  if (state.selectedId && !visibleIds.has(state.selectedId)) {
    state.selectedId = null;
    renderDetail(null);
  }
  const labels = currentFilterLabels();
  $('#results-summary').textContent = labels.length ? `선택 조건: ${labels.join(' · ')}` : '공식 CSV 좌표 기준 · 실시간 잔여면 정보 없음';
  renderRows(rows);
  updateFilterUI();
}

function selectFacility(id) {
  const row = state.rows.find((item) => item.id === id);
  const marker = state.markers.get(id);
  if (!row || !marker) return;
  state.selectedId = id;
  renderDetail(row);
  highlightSelectedRow();
  const position = marker.getLatLng();
  const show = () => {
    state.map.setView(position, Math.max(state.map.getZoom(), 16), { animate: true });
    openParkingPopup(row, marker);
  };
  state.cluster.zoomToShowLayer(marker, show);
}

function initMap(rows) {
  state.map = L.map('parking-map', { center: [36.815, 127.15], zoom: 12, zoomControl: true, maxZoom: 20, preferCanvas: false });
  if (typeof window.maplibreGL === 'function') {
    window.maplibreGL({ style: STYLE_URL }).addTo(state.map);
  } else {
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxNativeZoom: 19, maxZoom: 20,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a>'
    }).addTo(state.map);
  }
  state.map.createPane('parkingPane');
  state.map.getPane('parkingPane').style.zIndex = 640;
  state.cluster = L.markerClusterGroup({ maxClusterRadius: 44, disableClusteringAtZoom: 17, spiderfyOnMaxZoom: true, chunkedLoading: true, showCoverageOnHover: false, clusterPane: 'parkingPane' });
  state.map.addLayer(state.cluster);
  const markers = rows.map(makeMarker);
  state.cluster.addLayers(markers);
  if (rows.length) {
    state.map.fitBounds(L.latLngBounds(rows.map((row) => [row.lat, row.lng])), { padding: [26, 26], maxZoom: 13 });
  }
  state.map.on('click', () => {
    // 핀을 누른 직후 들어오는 모바일 고스트 탭·중복 클릭을 무시합니다.
    if (Date.now() - state.lastPinTapAt < 700) return;
    state.map.closePopup();
  });
  window.setTimeout(() => state.map.invalidateSize(), 280);
}

function wireControls() {
  document.querySelectorAll('.chip[data-filter]').forEach((button) => {
    button.addEventListener('click', () => {
      const key = button.dataset.filter;
      if (key === 'all') state.selected.clear();
      else if (state.selected.has(key)) state.selected.delete(key);
      else state.selected.add(key);
      applyFilters();
    });
  });
  $('#clear-filters').addEventListener('click', () => {
    state.selected.clear();
    state.search = '';
    $('#parking-search').value = '';
    applyFilters();
  });
  $('#parking-search').addEventListener('input', (event) => {
    state.search = event.target.value;
    applyFilters();
  });
  $('#locate-me').addEventListener('click', () => {
    if (!navigator.geolocation) {
      $('#map-status').textContent = '이 브라우저는 현재 위치를 지원하지 않습니다.';
      return;
    }
    $('#map-status').textContent = '현재 위치를 확인하고 있어요…';
    navigator.geolocation.getCurrentPosition((position) => {
      state.map.flyTo([position.coords.latitude, position.coords.longitude], 15, { duration: 0.65 });
      $('#map-status').textContent = '내 위치로 이동했어요. 위치는 이 기기에서만 사용합니다.';
    }, () => {
      $('#map-status').textContent = '위치 권한을 허용하면 현재 위치로 이동할 수 있어요.';
    }, { enableHighAccuracy: false, timeout: 8000, maximumAge: 300000 });
  });
}

function renderSourceNotes(meta) {
  const summary = meta.csvSummary || {};
  $('#source-status').textContent = `공식 CSV 기준 ${NUMBER.format(summary.rowCount || 0)}행 · 게시일 ${meta.sourceDate || '확인 불가'}`;
  $('#source-quality').innerHTML = `포털 설명은 54개소·총 ${NUMBER.format(meta.pageNarrativeClaims?.totalSpaces || 0)}면·전기차 ${NUMBER.format(meta.pageNarrativeClaims?.evSpaces || 0)}면으로 안내하지만, 다운로드 CSV는 ` +
    `${NUMBER.format(summary.rowCount || 0)}행·총 ${NUMBER.format(summary.totalSpaces || 0)}면·전기차 구획 ${NUMBER.format(summary.evSpaces || 0)}면입니다. ` +
    `화면의 시설과 면수는 다운로드 CSV 값으로 표시합니다.`;
  $('#source-date').textContent = `파일 등록·수정일 ${meta.sourceDate || '미확인'} · 갱신 주기 ${meta.sourceUpdateCycle || '미확인'} · 다음 등록 예정일 ${meta.sourceNextExpectedDate || '미기재'}`;
  const feeInfo = meta.feeEnrichment || {};
  const feeSummary = $('#fee-source-summary');
  if (feeSummary) feeSummary.textContent = `공식 요금표: 유료 ${NUMBER.format(feeInfo.paidFacilities || 0)}곳 중 적용 구역 ${NUMBER.format(feeInfo.confirmedSchedules || 0)}곳 확인 · ${NUMBER.format(feeInfo.unmatchedSchedules || 0)}곳은 금액 미표시. 요금 안내 게시 기준일 ${feeInfo.feeGuideContentDate || '확인 불가'}; 현장 최신 안내를 확인해 주세요.`;
}

async function start() {
  wireControls();
  try {
    const response = await fetch(DATA_URL, { cache: 'no-store' });
    if (!response.ok) throw new Error(`주차장 데이터 응답 ${response.status}`);
    const data = await response.json();
    state.rows = data.items || [];
    renderSourceNotes(data.meta || {});
    initMap(state.rows);
    applyFilters();
  } catch (error) {
    console.error('주차장 자료를 불러오지 못했습니다.', error);
    $('#result-list').innerHTML = '<div class="empty-results">공식 주차장 자료를 불러오지 못했어요.<br>페이지를 새로고침해 주세요.</div>';
    $('#results-summary').textContent = '공식 주차장 자료를 불러오지 못했습니다.';
    $('#map-status').textContent = '주차장 데이터 연결을 확인해 주세요.';
  }
}

if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start, { once: true });
else start();
