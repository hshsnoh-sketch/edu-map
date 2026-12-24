/* 천안·아산 생활지도 — 맨 아래 한 줄 푸터의 '안내' · '수정·제보' 창
   두 저장소(good---price---map, edu-map)에 같은 파일을 둡니다.
   페이지별 내용은 각 HTML의 window.MAP_SITE 로 넘깁니다.

   window.MAP_SITE = {
     page: '주차',                        // 제보 폼의 '탭' 기본값
     guide: {
       subtitle: '…',                    // 안내 창 제목 아래 한 줄(선택)
       rows: [['자료', '…'], …],         // 화면별 출처·기준
       notes: ['…', …],                  // 화면별 주의 문구(선택)
       deep: { label: '데이터 기준 자세히 보기', selector: '#srcModal' }  // 선택
     }
   };
*/
(function () {
  'use strict';

  var FEEDBACK_URL = 'https://agent-talk-webapp.onrender.com/api/map-feedback';
  var CONFIG = window.MAP_SITE || {};
  var GUIDE = CONFIG.guide || {};
  var TABS = ['할인', '맛집', '학원', '주차', '주유', '병원·약국', '혜택', '응모', '공연·행사'];
  var KINDS = ['오류 수정', '폐업·변경', '신규 등록 요청', '기타'];
  var COMMON_ROWS = [
    ['접속 통계', 'Google Analytics(GA4) 접속 통계만 봅니다. 이름·전화번호·이메일 같은 개인정보를 수집하지 않습니다.'],
    ['현재 위치', '‘현재 내 위치’는 브라우저 안에서만 쓰이고, 서버로 보내거나 저장하지 않습니다.'],
    ['변동 안내', '영업 여부·가격·요금·운영시간은 바뀔 수 있습니다. 방문 전에 전화나 공식 안내로 확인해 주세요.'],
    ['수정·제보', '보내 주신 내용은 지도 고치는 데만 씁니다. 회신 받을 연락처를 적은 경우에만 답을 드립니다.']
  ];
  var OPEN_BUTTONS = '[data-map-footer]';
  var lastFocus = null;

  function el(tag, attrs, text) {
    var node = document.createElement(tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (k) {
        if (k === 'class') node.className = attrs[k];
        else if (k === 'text') node.textContent = attrs[k];
        else node.setAttribute(k, attrs[k]);
      });
    }
    if (text != null) node.textContent = text;
    return node;
  }

  function stopFocusEscape(modal, e) {
    if (e.key !== 'Tab') return;
    var focusable = modal.querySelectorAll('button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])');
    var list = Array.prototype.filter.call(focusable, function (n) {
      return !n.disabled && n.offsetParent !== null;
    });
    if (!list.length) return;
    var first = list[0];
    var last = list[list.length - 1];
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  }

  function openModal(modal) {
    if (!modal) return;
    if (modal._reset) modal._reset();
    lastFocus = document.activeElement;
    modal.hidden = false;
    document.body.classList.add('site-modal-open');
    var target = modal.querySelector('[data-autofocus]') || modal.querySelector('.site-modal-x');
    if (target) setTimeout(function () { target.focus(); }, 30);
  }

  function closeModal(modal) {
    if (!modal || modal.hidden) return;
    modal.hidden = true;
    if (!document.querySelector('.site-modal:not([hidden])')) document.body.classList.remove('site-modal-open');
    if (lastFocus && lastFocus.focus) { try { lastFocus.focus(); } catch (err) {} }
  }

  /* ── 안내 창 ─────────────────────────────────────────────── */
  function buildGuide() {
    var modal = el('div', { class: 'site-modal', id: 'siteGuideModal', role: 'presentation', hidden: 'hidden' });
    var card = el('div', {
      class: 'site-modal-card', role: 'dialog', 'aria-modal': 'true',
      'aria-labelledby': 'siteGuideTitle'
    });
    var head = el('div', { class: 'site-modal-head' });
    var titles = el('div');
    var h2 = el('h2', { id: 'siteGuideTitle' }, (GUIDE.title || '천안·아산 생활지도 안내'));
    titles.appendChild(h2);
    if (GUIDE.subtitle) titles.appendChild(el('p', { class: 'site-modal-sub' }, GUIDE.subtitle));
    var x = el('button', { class: 'site-modal-x', type: 'button', 'aria-label': '안내 창 닫기' }, '✕');
    head.appendChild(titles);
    head.appendChild(x);

    var body = el('div', { class: 'site-modal-body' });
    var dataBlock = el('div', { class: 'site-guide-block' });
    dataBlock.appendChild(el('p', { class: 'site-guide-block-title' }, '자료와 기준'));
    var table = el('table', { class: 'site-guide-table' });
    var tbody = el('tbody');
    (GUIDE.rows || []).forEach(function (row) {
      var tr = el('tr');
      tr.appendChild(el('th', null, row[0]));
      tr.appendChild(el('td', null, row[1]));
      tbody.appendChild(tr);
    });
    table.appendChild(tbody);
    dataBlock.appendChild(table);

    if (GUIDE.notes && GUIDE.notes.length) {
      var ul = el('ul', { class: 'site-guide-notes' });
      GUIDE.notes.forEach(function (note) { ul.appendChild(el('li', null, note)); });
      dataBlock.appendChild(ul);
    }
    if (GUIDE.links && GUIDE.links.length) {
      var linksTitle = el('p', { class: 'site-guide-block-title' }, '자료 링크');
      var linkWrap = el('p', { class: 'site-guide-links' });
      GUIDE.links.forEach(function (item, i) {
        if (i) linkWrap.appendChild(el('span', { class: 'site-guide-linksep', 'aria-hidden': 'true' }, '·'));
        linkWrap.appendChild(el('a', {
          href: item[1], target: '_blank', rel: 'noopener noreferrer'
        }, item[0] + ' ↗'));
      });
      dataBlock.appendChild(linksTitle);
      dataBlock.appendChild(linkWrap);
    }
    if (GUIDE.deep && GUIDE.deep.selector) {
      var deep = el('button', { class: 'site-guide-deep', type: 'button' }, GUIDE.deep.label || '자세히 보기');
      deep.addEventListener('click', function () {
        var target = document.querySelector(GUIDE.deep.selector);
        closeModal(modal);
        if (!target) return;
        // 화면에 이미 있는 상세 창이면 그 버튼을 눌러 연다.
        if (target.hasAttribute('hidden')) {
          var trigger = document.querySelector(GUIDE.deep.trigger || '#srcMore');
          if (trigger) { trigger.click(); return; }
          target.hidden = false;
        } else if (target.scrollIntoView) {
          target.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }
      });
      dataBlock.appendChild(deep);
    }
    body.appendChild(dataBlock);

    var privacyBlock = el('div', { class: 'site-guide-block' });
    privacyBlock.appendChild(el('p', { class: 'site-guide-block-title' }, '모든 화면 공통'));
    var ptable = el('table', { class: 'site-guide-table' });
    var pbody = el('tbody');
    COMMON_ROWS.forEach(function (row) {
      var tr = el('tr');
      tr.appendChild(el('th', null, row[0]));
      tr.appendChild(el('td', null, row[1]));
      pbody.appendChild(tr);
    });
    ptable.appendChild(pbody);
    privacyBlock.appendChild(ptable);
    body.appendChild(privacyBlock);

    card.appendChild(head);
    card.appendChild(body);
    modal.appendChild(card);
    modal.addEventListener('click', function (e) { if (e.target === modal) closeModal(modal); });
    x.addEventListener('click', function () { closeModal(modal); });
    return modal;
  }

  /* ── 수정·제보 창 ─────────────────────────────────────────── */
  function buildFeedback() {
    var modal = el('div', { class: 'site-modal', id: 'siteFeedbackModal', role: 'presentation', hidden: 'hidden' });
    var card = el('div', {
      class: 'site-modal-card', role: 'dialog', 'aria-modal': 'true',
      'aria-labelledby': 'siteFeedbackTitle'
    });
    var head = el('div', { class: 'site-modal-head' });
    var titles = el('div');
    titles.appendChild(el('h2', { id: 'siteFeedbackTitle' }, '수정·제보'));
    titles.appendChild(el('p', { class: 'site-modal-sub' }, '틀린 곳이나 빠진 곳을 알려 주세요. 확인해서 지도에 반영합니다.'));
    var x = el('button', { class: 'site-modal-x', type: 'button', 'aria-label': '제보 창 닫기' }, '✕');
    head.appendChild(titles);
    head.appendChild(x);

    var body = el('div', { class: 'site-modal-body' });
    var form = el('form', { id: 'siteFeedbackForm', novalidate: 'novalidate' });

    var kindField = el('label', { class: 'site-field' });
    kindField.appendChild(el('span', null, '구분'));
    var kind = el('select', { id: 'siteFeedbackKind', name: 'kind' });
    KINDS.forEach(function (k, i) {
      var opt = el('option', { value: k }, k);
      if (i === 0) opt.selected = true;
      kind.appendChild(opt);
    });
    kindField.appendChild(kind);
    form.appendChild(kindField);

    var row = el('div', { class: 'site-field-row' });
    var tabField = el('label', { class: 'site-field' });
    tabField.appendChild(el('span', null, '탭'));
    var tab = el('select', { id: 'siteFeedbackTab', name: 'tab' });
    TABS.forEach(function (t) {
      var opt = el('option', { value: t }, t);
      if (CONFIG.page === t) opt.selected = true;
      tab.appendChild(opt);
    });
    tabField.appendChild(tab);
    row.appendChild(tabField);

    var placeField = el('label', { class: 'site-field' });
    var placeLabel = el('span', null, '장소·가게명');
    placeLabel.appendChild(el('i', { class: 'site-field-note' }, '선택'));
    placeField.appendChild(placeLabel);
    var place = el('input', { id: 'siteFeedbackPlace', name: 'place', type: 'text', maxlength: '80', autocomplete: 'off', placeholder: '예) 불당동 ○○국밥' });
    placeField.appendChild(place);
    row.appendChild(placeField);
    form.appendChild(row);

    var bodyField = el('label', { class: 'site-field' });
    var bodyLabel = el('span', null, '내용');
    bodyLabel.appendChild(el('em', null, '필수'));
    bodyField.appendChild(bodyLabel);
    var content = el('textarea', { id: 'siteFeedbackBody', name: 'body', maxlength: '1000', rows: '4', placeholder: '무엇이 틀렸는지 알려 주세요. 예) 이 가게는 지난달에 문을 닫았어요.', 'aria-describedby': 'siteFeedbackCount' });
    bodyField.appendChild(content);
    var count = el('span', { class: 'site-count', id: 'siteFeedbackCount' }, '0 / 1000');
    bodyField.appendChild(count);
    form.appendChild(bodyField);

    var contactField = el('label', { class: 'site-field' });
    var contactLabel = el('span', null, '회신 받을 연락처');
    contactLabel.appendChild(el('i', { class: 'site-field-note' }, '선택 · 답을 드릴 때만 씁니다'));
    contactField.appendChild(contactLabel);
    var contact = el('input', { id: 'siteFeedbackContact', name: 'contact', type: 'text', maxlength: '100', autocomplete: 'off', placeholder: '이메일 또는 전화번호' });
    contactField.appendChild(contact);
    form.appendChild(contactField);

    var honeyField = el('label', { class: 'site-honeypot', 'aria-hidden': 'true', tabindex: '-1' });
    honeyField.appendChild(el('span', null, '웹사이트'));
    honeyField.appendChild(el('input', { id: 'siteFeedbackWebsite', name: 'website', type: 'text', tabindex: '-1', autocomplete: 'off' }));
    form.appendChild(honeyField);

    var submit = el('button', { class: 'site-submit', type: 'submit' }, '제보 보내기');
    form.appendChild(submit);
    var status = el('p', { class: 'site-status', id: 'siteFeedbackStatus', role: 'status', 'aria-live': 'polite' });
    form.appendChild(status);
    form.appendChild(el('p', { class: 'site-privacy' }, '보낸 내용은 지도 수정에만 쓰고, 개인정보는 회신용 연락처 외에 받지 않습니다.'));

    content.addEventListener('input', function () {
      count.textContent = content.value.length + ' / 1000';
    });
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      submitFeedback();
    });

    function setStatus(text, tone) {
      status.textContent = text || '';
      if (tone) status.setAttribute('data-tone', tone);
      else status.removeAttribute('data-tone');
    }

    function showDone(id) {
      var done = el('div', { class: 'site-done' });
      done.appendChild(el('strong', null, '제보가 접수됐습니다'));
      done.appendChild(el('p', null, '알려 주셔서 고마워요. 확인한 뒤 지도에 반영하겠습니다.'));
      if (id) done.appendChild(el('p', { class: 'site-done-id' }, '접수 번호 ' + id));
      var again = el('button', { class: 'site-guide-deep', type: 'button' }, '하나 더 제보하기');
      again.addEventListener('click', function () {
        done.remove();
        form.hidden = false;
        submit.disabled = false;
        submit.textContent = '제보 보내기';
        setStatus('', '');
        content.value = '';
        count.textContent = '0 / 1000';
        kind.focus();
      });
      done.appendChild(again);
      form.hidden = true;
      body.insertBefore(done, form.nextSibling);
    }

    function submitFeedback() {
      var text = (content.value || '').replace(/\s+/g, ' ').trim();
      if (text.length < 2) {
        setStatus('내용을 2자 이상 적어 주세요.', 'err');
        content.focus();
        return;
      }
      if ((contact.value || '').trim().length > 100) {
        setStatus('연락처가 너무 깁니다. 100자 안으로 적어 주세요.', 'err');
        contact.focus();
        return;
      }
      submit.disabled = true;
      submit.textContent = '보내는 중…';
      setStatus('잠시만 기다려 주세요. 처음 보낼 때는 30초쯤 걸릴 수 있어요.', '');

      var payload = {
        kind: kind.value,
        tab: tab.value,
        place: (place.value || '').trim(),
        body: text,
        contact: (contact.value || '').trim(),
        page: (location.pathname || '') + (location.hash || ''),
        website: honeyField.querySelector('input').value
      };
      var timer = null;
      var controller = null;
      try { controller = new AbortController(); } catch (err) { controller = null; }
      var opts = {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      };
      if (controller) {
        opts.signal = controller.signal;
        timer = setTimeout(function () { try { controller.abort(); } catch (err) {} }, 75000);
      }
      fetch(CONFIG.feedbackUrl || FEEDBACK_URL, opts)
        .then(function (res) {
          return res.json().catch(function () { return {}; }).then(function (data) {
            return { ok: res.ok, status: res.status, data: data };
          });
        })
        .then(function (out) {
          if (out.ok && out.data && out.data.ok) {
            showDone(out.data.id || '');
          } else if (out.status === 429) {
            setStatus('제보가 너무 잦았어요. 잠시 뒤에 다시 보내 주세요.', 'err');
            submit.disabled = false;
            submit.textContent = '제보 보내기';
          } else if (out.status === 400) {
            setStatus((out.data && out.data.message) || '내용을 확인해 주세요.', 'err');
            submit.disabled = false;
            submit.textContent = '제보 보내기';
          } else {
            setStatus('보내지 못했어요. 잠시 뒤 다시 시도해 주세요.', 'err');
            submit.disabled = false;
            submit.textContent = '다시 보내기';
          }
        })
        .catch(function () {
          setStatus('연결이 끊겼어요. 잠시 뒤 다시 보내 주세요.', 'err');
          submit.disabled = false;
          submit.textContent = '다시 보내기';
        })
        .then(function () { if (timer) clearTimeout(timer); });
    }

    card.appendChild(head);
    card.appendChild(body);
    body.appendChild(form);
    modal._reset = function () {
      var doneEl = modal.querySelector('.site-done');
      if (doneEl) doneEl.remove();
      form.hidden = false;
      submit.disabled = false;
      submit.textContent = '제보 보내기';
      setStatus('', '');
      content.value = '';
      count.textContent = '0 / 1000';
    };
    modal.appendChild(card);
    modal.addEventListener('click', function (e) { if (e.target === modal) closeModal(modal); });
    x.addEventListener('click', function () { closeModal(modal); });
    return modal;
  }

  /* ── 상단 지도 탭 가로 스크롤(≤900px) ───────────────────────────────
     9탭(공연·행사 추가)은 좁은 화면에서 한 줄 가로 스크롤로 두고,
     양쪽이 더 있을 때만 페이드 + 동그란 ‹/› 손잡이를 띄운다. (site.css와 짝) */
  var MODE_OVERFLOW_SLACK = 4;

  function bindModeStrip(nav) {
    var inEl = nav.querySelector('.modes-in');
    if (!inEl) return;
    var prev = nav.querySelector('.modes-more.is-prev');
    var next = nav.querySelector('.modes-more.is-next');
    if (!prev) {
      prev = el('button', { 'class': 'modes-more is-prev', type: 'button', 'aria-label': '이전 탭 보기', hidden: 'hidden' }, '‹');
      nav.appendChild(prev);
    }
    if (!next) {
      next = el('button', { 'class': 'modes-more is-next', type: 'button', 'aria-label': '다음 탭 보기', hidden: 'hidden' }, '›');
      nav.appendChild(next);
    }
    var wasOverflow = false;

    function overflowNow() { return inEl.scrollWidth - inEl.clientWidth > MODE_OVERFLOW_SLACK; }
    function sync() {
      var overflow = overflowNow();
      var prevOn = overflow && inEl.scrollLeft > MODE_OVERFLOW_SLACK;
      var nextOn = overflow && (inEl.scrollLeft + inEl.clientWidth) < (inEl.scrollWidth - MODE_OVERFLOW_SLACK);
      nav.classList.toggle('has-prev', prevOn);
      nav.classList.toggle('has-next', nextOn);
      prev.hidden = !prevOn;
      next.hidden = !nextOn;
      wasOverflow = overflow;
    }
    function activeVisible() {
      var active = inEl.querySelector('.mode.is-on');
      if (!active) return true;
      var box = active.getBoundingClientRect();
      var view = inEl.getBoundingClientRect();
      return box.left >= view.left - 1 && box.right <= view.right + 1;
    }
    function scrollActiveIntoView() {
      if (!overflowNow()) return;
      var active = inEl.querySelector('.mode.is-on');
      if (!active) return;
      var box = active.getBoundingClientRect();
      var view = inEl.getBoundingClientRect();
      var leftVisible = box.left - view.left;
      var rightVisible = box.right - view.left;
      var maxLeft = inEl.scrollWidth - inEl.clientWidth;
      if (rightVisible > inEl.clientWidth - 44) {
        inEl.scrollLeft = Math.min(inEl.scrollLeft + (rightVisible - (inEl.clientWidth - 44)), maxLeft);
      } else if (leftVisible < 8) {
        inEl.scrollLeft = Math.max(0, inEl.scrollLeft + leftVisible - 10);
      }
    }
    function step() { return Math.max(120, Math.round(inEl.clientWidth * 0.6)); }

    prev.addEventListener('click', function () {
      if (inEl.scrollBy) inEl.scrollBy({ left: -step(), behavior: 'smooth' });
      else inEl.scrollLeft = inEl.scrollLeft - step();
    });
    next.addEventListener('click', function () {
      if (inEl.scrollBy) inEl.scrollBy({ left: step(), behavior: 'smooth' });
      else inEl.scrollLeft = inEl.scrollLeft + step();
    });
    inEl.addEventListener('scroll', sync, { passive: true });
    window.addEventListener('resize', function () {
      sync();
      // 폭이 바뀌어 지금 보고 있는 탭이 화면 밖으로 밀렸으면 다시 보이게 맞춘다.
      if (overflowNow() && !activeVisible()) { scrollActiveIntoView(); sync(); }
    });
    window.addEventListener('load', function () { scrollActiveIntoView(); sync(); });
    if (window.ResizeObserver) {
      try { new ResizeObserver(sync).observe(inEl); } catch (e) {}
    }
    if (document.fonts && document.fonts.ready && document.fonts.ready.then) {
      document.fonts.ready.then(function () { scrollActiveIntoView(); sync(); }).catch(function () {});
    }
    scrollActiveIntoView();
    sync();
    window.setTimeout(function () { scrollActiveIntoView(); sync(); }, 120);
  }

  function initModeStrips() {
    Array.prototype.forEach.call(document.querySelectorAll('.modes'), bindModeStrip);
  }

  function ensure() {
    if (!document.getElementById('siteGuideModal')) {
      document.body.appendChild(buildGuide());
    }
    if (!document.getElementById('siteFeedbackModal')) {
      document.body.appendChild(buildFeedback());
    }
  }

  function boot() {
    initModeStrips();
    // 창은 그때 만들어 올린다 — 화면을 열자마자 숨은 입력 폼을 만들지 않는다.
    document.addEventListener('click', function (e) {
      var btn = e.target && e.target.closest ? e.target.closest(OPEN_BUTTONS) : null;
      if (!btn) return;
      e.preventDefault();
      ensure();
      var which = btn.getAttribute('data-map-footer');
      openModal(document.getElementById(which === 'feedback' ? 'siteFeedbackModal' : 'siteGuideModal'));
    });
    document.addEventListener('keydown', function (e) {
      var open = document.querySelector('.site-modal:not([hidden])');
      if (!open) return;
      if (e.key === 'Escape') { e.preventDefault(); closeModal(open); }
      else stopFocusEscape(open, e);
    });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
