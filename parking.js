/* 편한 주차지도 (v3.11) — 천안 공영 55 · 아산 공영 26 · 운영자 확인 유료 1, 무료/유료/전기차충전소 필터 */
const DATA_URL = 'data/parking_cheonansi.json?v=20261207-6';
const CSV = 'https://www.data.go.kr/data/15110970/fileData.do';
const GUIDE = 'https://www.cauc.or.kr/_parking/main.asp?no=2';
const LIST = 'https://parking.cauc.or.kr/views/parkinglot/fee/fee.html';
const STYLE_URL = 'map-style-warm-sage.json?v=20261204-4';
const NUMBER = new Intl.NumberFormat('ko-KR');
const FILTER_LABELS = { free: '무료', paid: '유료', ev: '전기차충전소' };
const state = { rows: [], selected: new Set(), search: '', selectedId: null, markers: new Map(), cluster: null, userLayer: null, map: null, lastPinTapAt: 0 };
const $ = (selector) => document.querySelector(selector);

function escapeHtml(value) { return String(value ?? '').replace(/[&<>"']/g, (c) => ({ '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;' })[c]); }
function formatSpaces(value) { return value == null || value === '' ? '면수 미확인' : `${NUMBER.format(Number(value) || 0)}면`; }
function hasRestriction(value) { const text = String(value ?? '').trim(); return Boolean(text && !['0','없음','해당없음','-'].includes(text)); }
// 네이버 지도는 바로 길찾기(/p/directions/) 대신 장소 정보가 뜨는 검색(/p/search/)으로 연다.
// 가게명 + 풀 도로명주소(번지·층·호)로 검색하면 표기가 조금만 달라도 "검색 결과가 없습니다"가 떠서
// 가게명 + 시(천안/아산) + 읍·면·동(없으면 구)까지만 짧게 붙인다.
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
// 카카오는 좌표 핀 보기(link/map), 좌표가 없으면 검색 링크를 쓴다.
function kakaoMapUrl(row) {
  const safeName = String(row.name || '').replace(/,/g, ' ').trim();
  if (hasCoordinates(row)) return `https://map.kakao.com/link/map/${encodeURIComponent(safeName)},${row.lat},${row.lng}`;
  return `https://map.kakao.com/link/search/${encodeURIComponent(buildNaverSearchQuery(row.name, row.address, row.region || ''))}`;
}
function hasCoordinates(row) { return row?.lat != null && row?.lng != null && row.lat !== '' && row.lng !== '' && Number.isFinite(Number(row.lat)) && Number.isFinite(Number(row.lng)) && Number(row.lat) >= 33 && Number(row.lat) <= 39 && Number(row.lng) >= 124 && Number(row.lng) <= 132; }
function hasEvStation(row) { return row?.evStationConfirmed === true; }
function evChargerTypes(row) {
  if (!hasEvStation(row)) return [];
  const chargers = Array.isArray(row.evChargers) ? row.evChargers : [];
  const sourced = chargers.filter((c) => c && String(c.type || '').trim() && String(c.source || '').trim()).map((c) => String(c.type).trim());
  const hasSource = String(row.evSource || '').trim() || (Array.isArray(row.evSources) && row.evSources.length);
  const fallback = Array.isArray(row.evChargerTypes) && hasSource ? row.evChargerTypes.filter((t) => String(t || '').trim()).map((t) => String(t).trim()) : [];
  return [...new Set([...sourced, ...fallback])];
}
function allEvChargerTypes() { return [...new Set(state.rows.flatMap(evChargerTypes))].sort((a,b) => a.localeCompare(b,'ko')); }
function evChargerSources(row) {
  if (!hasEvStation(row)) return [];
  const chargerSources = (Array.isArray(row.evChargers) ? row.evChargers : []).map((c) => c?.source).filter((s) => String(s || '').trim());
  return [...new Set([...chargerSources, ...(Array.isArray(row.evSources) ? row.evSources : []), row.evSource].filter((s) => String(s || '').trim()).map((s) => String(s).trim()))];
}
function priceKinds(row) {
  const values = [row.priceType, ...(Array.isArray(row.priceTypes) ? row.priceTypes : []), ...(Array.isArray(row.feeTypes) ? row.feeTypes : [])].map((v) => String(v || '').trim());
  const text = values.join(' ');
  const kinds = new Set();
  if (values.some((v) => v === '무료') || /무료/.test(text)) kinds.add('free');
  if (values.some((v) => v === '유료') || /유료/.test(text)) kinds.add('paid');
  if (row.priceType === '혼합' || row.priceType === '무료·유료' || row.priceType === '무료/유료') { kinds.add('free'); kinds.add('paid'); }
  return kinds;
}
function priceLabel(row) {
  const kinds = priceKinds(row);
  if (kinds.size === 2) return '혼합(무료·유료)';
  if (kinds.has('free')) return '무료';
  if (kinds.has('paid')) return '유료';
  return row.priceType || '요금 구분 미확인';
}
function matches(row) {
  const priceFilters = ['free','paid'].filter((key) => state.selected.has(key));
  if (priceFilters.length && !priceFilters.some((key) => priceKinds(row).has(key))) return false;
  if (state.selected.has('ev') && !hasEvStation(row)) return false;
  const chargerFilters = [...state.selected].filter((key) => key.startsWith('charger:'));
  if (chargerFilters.length && !chargerFilters.some((key) => evChargerTypes(row).includes(key.slice(8)))) return false;
  const query = state.search.trim().toLocaleLowerCase('ko-KR');
  return !query || `${row.name || ''} ${row.address || ''}`.toLocaleLowerCase('ko-KR').includes(query);
}
function feeShortLabel(row) {
  const kinds = priceKinds(row), fee = row.feeInfo || {};
  const daily = fee.dailyFee && !String(fee.dailyFee).includes('미기재') && !String(fee.dailyFee).includes('미확인') ? fee.dailyFee : '';
  if (kinds.size === 2) return daily ? `혼합 · ${daily}` : '혼합(무료·유료)';
  if (kinds.has('free') && !kinds.has('paid')) return '무료 · 공식 구분';
  if (fee.status === 'confirmed' || fee.status === 'partial') return daily || (fee.hourlyFee && !fee.hourlyFee.includes('미기재') ? fee.hourlyFee : '') || '일부 요금 확인';
  return fee.notice || '요금 구역 미매칭';
}
function sourceLabel(url) {
  const value = String(url || '');
  if (value.includes('data.go.kr')) return '공식 주차장 데이터';
  if (value.includes('parking.cauc.or.kr')) return '요금·정기권 안내';
  if (value.includes('cauc.or.kr')) return '천안도시공사 안내';
  if (value.includes('knpark.com') || value.includes('korailnetworks.com') || value.includes('korail')) return '코레일네트웍스';
  return '시설별 원문 출처';
}
function renderFeePanel(row) {
  const fee = row.feeInfo || {}, kinds = priceKinds(row), free = kinds.has('free') && !kinds.has('paid');
  const status = fee.status === 'confirmed' ? `요금 확인 · ${fee.schedule || '공식 안내'}` : fee.status === 'partial' ? '일부 요금 확인' : (free ? '무료 · 원문 구분' : '공식 구역 미매칭');
  const hourly = free ? '무료(원문 무료 구분)' : (fee.hourlyFee || '구간 요금 미확인');
  const daily = free ? '무료(원문 무료 구분)' : (fee.dailyFee || '일 요금 미확인');
  const monthly = fee.monthlyFee || '월 정기권 요금 미확인';
  const note = fee.matchNote || (free ? '무료·유료 구분은 해당 시설 원문 기준입니다.' : '확인된 요금 항목만 표시합니다.');
  const notices = fee.notice ? `<p class="fee-notice"><b>운영 참고</b> ${escapeHtml(fee.notice)}</p>` : '';
  const listed = [...new Set([...(Array.isArray(fee.sources) ? fee.sources : []), row.sourceUrl].filter((u) => String(u || '').trim()))];
  const urls = listed.length ? listed : [CSV, GUIDE, LIST];
  const sourceLinks = listed.length ? urls.map((url) => `<a class="fee-source-link" href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(sourceLabel(url))} ↗</a>`).join('') : '<span class="fee-source-missing">시설별 요금 출처 미확인</span>';
  return `<section class="fee-panel" aria-label="주차 요금"><div class="fee-panel-head"><h3>주차 요금</h3><span class="fee-status${fee.status === 'confirmed' || fee.status === 'partial' || free ? ' is-confirmed' : ' is-unmatched'}">${escapeHtml(status)}</span></div><div class="fee-rows"><div class="fee-row"><span class="fee-label">구간 요금</span><span class="fee-value">${escapeHtml(hourly)}</span></div><div class="fee-row"><span class="fee-label">1일 요금</span><span class="fee-value">${escapeHtml(daily)}</span></div><div class="fee-row"><span class="fee-label">월 정기권</span><span class="fee-value">${escapeHtml(monthly)}</span></div></div>${notices}<p class="fee-note">${escapeHtml(note)}</p><div class="fee-sources">${sourceLinks}</div></section>`;
}
function openParkingPopup(row, marker) {
  state.lastPinTapAt = Date.now(); state.selectedId = row.id; renderDetail(row); highlightSelectedRow();
  const popupHtml = `<div class="popup-title">${escapeHtml(row.name)}</div><div class="popup-sub">${escapeHtml(row.address)}</div><div class="popup-badges"><span class="popup-badge">${escapeHtml(priceLabel(row))}</span><span class="popup-badge">${formatSpaces(row.totalSpaces)}</span><span class="popup-badge popup-fee">${escapeHtml(feeShortLabel(row))}</span>${hasEvStation(row) ? '<span class="popup-badge">전기차충전소</span>' : ''}</div>`;
  L.popup({ closeButton:true, closeOnClick:false, autoPan:true, maxWidth:310, className:'parking-popup' }).setLatLng(marker.getLatLng()).setContent(popupHtml).openOn(state.map);
}
function makeMarker(row) {
  if (!hasCoordinates(row)) return null;
  const icon = L.divIcon({ className:'', html:`<span class="park-marker ${priceKinds(row).has('paid') ? 'is-paid' : ''} ${hasEvStation(row) ? 'has-ev' : ''}" aria-hidden="true"><span>P</span></span>`, iconSize:[32,39], iconAnchor:[16,36], popupAnchor:[0,-32] });
  const marker = L.marker([Number(row.lat), Number(row.lng)], { icon, title:row.name, alt:row.name, riseOnHover:true });
  marker.on('click', () => openParkingPopup(row, marker)); state.markers.set(row.id, marker); return marker;
}
function renderDetail(row) {
  const detail = $('#parking-detail');
  if (!row) { detail.innerHTML = '<div class="detail-top"><div><div class="detail-kicker">PARKING INFO</div><h2>주차장 상세 정보</h2></div><span class="type-badge">시설 선택 전</span></div><p class="detail-empty"><b>지도 핀이나 목록에서 시설을 선택해 보세요.</b><br>공식 파일에 실제로 들어 있는 값만 표시합니다.</p>'; return; }
  const fee = row.feeInfo || {};
  const rawRestriction = String(row.restrictions ?? '').trim();
  const restriction = hasRestriction(rawRestriction) ? (/^\d+$/.test(rawRestriction) ? `있음 (원자료 값 ${rawRestriction})` : rawRestriction) : '별도 제한 내용 미기재';
  const region = row.region || '지역 미확인', category = row.parkingCategory || row.category || '구분 미확인', operator = row.operator || '운영자 미확인', hours = row.operatingHours || '운영시간 미확인';
  const basis = row.referenceDate || row.asOfDate || row.dataDate || row.sourceDate || '기준일 미확인';
  const special = String(row.special_notes || row.specialNotes || '').trim();
  const coord = hasCoordinates(row) ? '확인됨 (지도 핀 표시)' : '지도 좌표 미확인';
  const sourceUrls = [...new Set([row.sourceUrl, ...(Array.isArray(fee.sources) ? fee.sources : [])].filter((u) => String(u || '').trim()))];
  const sourceHtml = sourceUrls.length ? sourceUrls.map((url) => `<a href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(sourceLabel(url))} ↗</a>`).join(' · ') : '개별 원문 출처 미확인';
  const evText = hasEvStation(row) ? '확인된 전기차 충전소' : (Number(row.evSpaces) > 0 ? `전기차 구획 ${formatSpaces(row.evSpaces)} · 충전소 미확인` : '전기차 충전소 정보 미확인');
  const chargerTypes = evChargerTypes(row), chargerSources = evChargerSources(row);
  const fields = [['지역',region],['공영/민영',category],['운영자',operator],['운영시간',hours],['주차 가능 면수',formatSpaces(row.totalSpaces)],['전기차 정보',evText],['주소',row.address,true],['이용 제한',restriction,true]];
  if (special && special !== String(fee.notice || '').trim() && special !== rawRestriction) fields.push(['특이사항', special, true]);
  fields.push(['지도 좌표', coord, true], ['기준일', basis, true], ['시설별 출처', sourceHtml, true]);
  const mapsUrl = naverSearchUrl(row.name, row.address, row.region || '');
  const kakaoUrl = kakaoMapUrl(row);
  detail.innerHTML = `<div class="detail-top"><div><div class="detail-kicker">PARKING INFO</div><h2>${escapeHtml(row.name)}</h2></div><span class="type-badge">${escapeHtml(priceLabel(row))}</span></div>${renderFeePanel(row)}<div class="detail-grid">${fields.map(([label,value,wide]) => `<div class="detail-field${wide ? ' wide' : ''}"><span class="detail-label">${escapeHtml(label)}</span><span class="detail-value${label === '시설별 출처' ? ' detail-source-value' : ''}">${label === '시설별 출처' ? value : escapeHtml(value)}</span></div>`).join('')}</div><p class="detail-note">${hasEvStation(row) ? `충전기 종류: ${escapeHtml(chargerTypes.length ? chargerTypes.join(' · ') : '충전기 종류 미확인')}. ${escapeHtml(row.evNote || '커넥터 규격과 실시간 상태는 별도 확인해 주세요.')}${chargerSources.length ? ` · 근거 ${chargerSources.map((u) => `<a href="${escapeHtml(u)}" target="_blank" rel="noopener noreferrer">출처 ↗</a>`).join(' · ')}` : ''}` : `원본의 전기차 구획 수만으로 충전소를 단정하지 않습니다. ${escapeHtml(row.evNote || '')}`}</p><div class="detail-actions"><a class="detail-action" href="${mapsUrl}" target="_blank" rel="noopener noreferrer">네이버 지도에서 위치 보기</a><a class="detail-action" href="${kakaoUrl}" target="_blank" rel="noopener noreferrer">카카오 지도</a></div>`;
}
function highlightSelectedRow() { document.querySelectorAll('.result-item').forEach((item) => item.classList.toggle('is-selected', item.dataset.id === state.selectedId)); }
function renderRows(rows) {
  const list = $('#result-list'); if (!rows.length) { list.innerHTML = '<div class="empty-results">조건에 맞는 주차장이 없어요.<br>필터를 조금 풀거나 검색어를 바꿔 보세요.</div>'; return; }
  list.innerHTML = rows.map((row) => `<button class="result-item${row.id === state.selectedId ? ' is-selected' : ''}" type="button" data-id="${escapeHtml(row.id)}" aria-label="${escapeHtml(row.name)}, ${escapeHtml(priceLabel(row))}, ${escapeHtml(feeShortLabel(row))}, ${formatSpaces(row.totalSpaces)}"><span><span class="result-name">${escapeHtml(row.name)}</span><span class="result-address">${escapeHtml(row.address)}</span><span class="result-fee">${escapeHtml(feeShortLabel(row))}${!hasCoordinates(row) ? ' · 지도 좌표 미확인' : ''}</span></span><span class="result-meta"><span class="result-kind">${escapeHtml(priceLabel(row))}</span><span class="result-spaces">${formatSpaces(row.totalSpaces)}</span></span></button>`).join('');
  list.querySelectorAll('.result-item').forEach((button) => button.addEventListener('click', () => selectFacility(button.dataset.id)));
}
function updateFilterUI() {
  const chargerTypes = allEvChargerTypes(), chargerOptions = $('#charger-filter-options');
  if (chargerOptions) chargerOptions.innerHTML = chargerTypes.length ? chargerTypes.map((type) => `<button class="chip" data-filter="charger:${escapeHtml(type)}" type="button" aria-pressed="${state.selected.has(`charger:${type}`)}">${escapeHtml(type)}</button>`).join('') : '<span class="charger-unknown">충전기 종류 미확인</span>';
  document.querySelectorAll('.chip[data-filter]').forEach((button) => button.setAttribute('aria-pressed', String(state.selected.has(button.dataset.filter))));
  $('#charger-subfilters').hidden = !state.selected.has('ev');
}
function currentFilterLabels() { const selected = [...state.selected].map((key) => key.startsWith('charger:') ? `충전기: ${key.slice(8)}` : FILTER_LABELS[key]).filter(Boolean); if (state.search.trim()) selected.push(`검색: ${state.search.trim()}`); return selected; }
function applyFilters() {
  const rows = state.rows.filter(matches), visibleIds = new Set(rows.map((row) => row.id));
  if (state.cluster) { state.cluster.clearLayers(); state.cluster.addLayers(rows.map((row) => state.markers.get(row.id)).filter(Boolean)); }
  if (state.selectedId && !visibleIds.has(state.selectedId)) { state.selectedId = null; renderDetail(null); }
  const labels = currentFilterLabels(); $('#results-summary').textContent = labels.length ? `선택 조건: ${labels.join(' · ')}` : '좌표가 확인되지 않은 시설은 목록에서 확인할 수 있습니다'; renderRows(rows); updateFilterUI();
}
function selectFacility(id) {
  const row = state.rows.find((item) => item.id === id); if (!row) return;
  state.selectedId = id; renderDetail(row); highlightSelectedRow();
  const marker = state.markers.get(id);
  if (!marker || !hasCoordinates(row)) { $('#map-status').textContent = '선택한 시설은 지도 좌표 미확인입니다. 목록에서 시설의 상세 정보를 확인하세요.'; return; }
  const show = () => { if (state.selectedId !== id) return; state.map.setView(marker.getLatLng(), Math.max(state.map.getZoom(),16), {animate:true}); openParkingPopup(row, marker); };
  state.cluster.zoomToShowLayer(marker, show);
}
function initMap(rows) {
  state.map = L.map('parking-map', {center:[36.815,127.15],zoom:12,zoomControl:true,maxZoom:20,preferCanvas:false});
  if (typeof window.maplibreGL === 'function') window.maplibreGL({style:STYLE_URL}).addTo(state.map); else L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{maxNativeZoom:19,maxZoom:20,attribution:'&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a>'}).addTo(state.map);
  state.map.createPane('parkingPane'); state.map.getPane('parkingPane').style.zIndex = 640;
  state.cluster = L.markerClusterGroup({maxClusterRadius:44,disableClusteringAtZoom:17,spiderfyOnMaxZoom:true,chunkedLoading:true,showCoverageOnHover:false,clusterPane:'parkingPane'}); state.map.addLayer(state.cluster);
  state.userLayer = L.layerGroup().addTo(state.map);
  const markers = rows.map(makeMarker).filter(Boolean); state.cluster.addLayers(markers);
  const coordinateRows = rows.filter(hasCoordinates); if (coordinateRows.length) state.map.fitBounds(L.latLngBounds(coordinateRows.map((row) => [Number(row.lat),Number(row.lng)])),{padding:[26,26],maxZoom:13});
  state.map.on('click', () => { if (Date.now() - state.lastPinTapAt < 700) return; state.map.closePopup(); }); window.setTimeout(() => state.map.invalidateSize(),280);
}
function wireControls() {
  $('#charger-filter-options').addEventListener('click',(event) => { const button = event.target.closest('.chip[data-filter]'); if (!button) return; const key=button.dataset.filter; if(state.selected.has(key)) state.selected.delete(key); else state.selected.add(key); applyFilters(); });
  document.querySelectorAll('.chip[data-filter]').forEach((button) => { if(button.closest('#charger-filter-options')) return; button.addEventListener('click',() => { const key=button.dataset.filter; if(key==='all') state.selected.clear(); else if(state.selected.has(key)) { state.selected.delete(key); if(key==='ev') [...state.selected].filter((x) => x.startsWith('charger:')).forEach((x) => state.selected.delete(x)); } else state.selected.add(key); applyFilters(); }); });
  $('#clear-filters').addEventListener('click',() => { state.selected.clear(); state.search=''; $('#parking-search').value=''; applyFilters(); }); $('#parking-search').addEventListener('input',(event) => { state.search=event.target.value; applyFilters(); });
  $('#locate-me').addEventListener('click',() => { if(!navigator.geolocation){$('#map-status').textContent='이 브라우저는 현재 위치를 지원하지 않습니다.';return;} $('#map-status').textContent='현재 위치를 확인하고 있어요…'; navigator.geolocation.getCurrentPosition((p)=>{const ll=[p.coords.latitude,p.coords.longitude]; state.userLayer.clearLayers(); if(Number.isFinite(p.coords.accuracy) && p.coords.accuracy>0) L.circle(ll,{radius:p.coords.accuracy,color:'#4d8177',weight:1,fillColor:'#4d8177',fillOpacity:.12}).addTo(state.userLayer); L.circleMarker(ll,{radius:7,color:'#fffefa',weight:2,fillColor:'#2f6b53',fillOpacity:1,title:'내 위치'}).addTo(state.userLayer); state.map.flyTo(ll,15,{duration:.65});$('#map-status').textContent='내 위치로 이동했어요. 위치는 이 기기에서만 사용합니다.';},()=>{$('#map-status').textContent='위치 권한을 허용하면 현재 위치로 이동할 수 있어요.'},{enableHighAccuracy:false,timeout:8000,maximumAge:300000}); });
}
async function start() {
  wireControls(); try { const response=await fetch(DATA_URL,{cache:'no-cache'}); if(!response.ok) throw new Error(`주차장 데이터 응답 ${response.status}`); const data=await response.json(); state.rows=data.items || []; initMap(state.rows); applyFilters(); } catch(error) { console.error('주차장 자료를 불러오지 못했습니다.',error); $('#result-list').innerHTML='<div class="empty-results">공식 주차장 자료를 불러오지 못했어요.<br>페이지를 새로고침해 주세요.</div>'; $('#results-summary').textContent='공식 주차장 자료를 불러오지 못했습니다.'; $('#map-status').textContent='주차장 데이터 연결을 확인해 주세요.'; }
}
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded',start,{once:true}); else start();
