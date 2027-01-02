/* 모두닷 SEO·마케팅 도구 — 화면 동작
 *
 *  - 5개 탭: OG 미리보기 · UTM 빌더 · robots/sitemap · JSON-LD · SERP 체크
 *  - 모든 DOM 표시는 createElement + textContent 로만 만듭니다(HTML 문자열 주입 없음).
 *  - 서버 전송 없음. UTM 최근 이력만 localStorage에 최대 20건 저장합니다.
 */
(function () {
  'use strict';

  var C = window.SEOCore;
  if (!C) return;

  function $(id) { return document.getElementById(id); }

  function clearEl(parent) {
    while (parent && parent.firstChild) parent.removeChild(parent.firstChild);
  }

  function make(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
  }

  function renderMessages(container, errors, warnings) {
    if (!container) return;
    clearEl(container);
    var all = [];
    (errors || []).forEach(function (m) { all.push({ kind: 'danger', text: m }); });
    (warnings || []).forEach(function (m) { all.push({ kind: 'warn', text: m }); });
    all.forEach(function (m) {
      container.appendChild(make('p', 'warn-line' + (m.kind === 'danger' ? ' danger' : ''), m.text));
    });
  }

  function fallbackCopy(text) {
    try {
      var ta = document.createElement('textarea');
      ta.value = text;
      ta.setAttribute('readonly', '');
      ta.style.position = 'fixed';
      ta.style.left = '-9999px';
      ta.style.top = '0';
      document.body.appendChild(ta);
      ta.select();
      var ok = document.execCommand('copy');
      document.body.removeChild(ta);
      return ok;
    } catch (e) {
      return false;
    }
  }

  function copyText(text, statusEl, okMsg) {
    function done(ok) {
      if (!statusEl) return;
      statusEl.textContent = ok ? (okMsg || '클립보드에 복사했어요.') : '복사에 실패했어요. 코드 상자를 길게 눌러 직접 복사해 주세요.';
      if (ok) statusEl.classList.remove('is-error');
      else statusEl.classList.add('is-error');
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(function () { done(true); }, function () { done(fallbackCopy(text)); });
    } else {
      done(fallbackCopy(text));
    }
  }

  /* 입력이 바뀌어 다시 계산할 때는 이전 '복사했어요' 상태 문구를 지운다 */
  function clearStatus(id) {
    var el = $(id);
    if (!el) return;
    el.textContent = '';
    el.classList.remove('is-error');
  }

  function downloadFile(filename, content, mime) {
    var blob = new Blob([content], { type: mime || 'text/plain;charset=utf-8' });
    var url = URL.createObjectURL(blob);
    var a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.style.display = 'none';
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    setTimeout(function () { URL.revokeObjectURL(url); }, 2000);
  }

  function safeFilenamePart(s) {
    return String(s || '').replace(/[^0-9A-Za-z_-]/g, '-').replace(/-+/g, '-').replace(/^-|-$/g, '').slice(0, 40) || 'link';
  }

  /* ------------------------------------------------------------ 탭 */

  var tabs = Array.prototype.slice.call(document.querySelectorAll('.tab-btn'));

  /* 모바일 한 줄 가로 스크롤: 뒤에 탭이 더 있는지 페이드·화살표로 알린다 */
  function updateTabScrollHint() {
    var bar = document.querySelector('.tabbar');
    if (!bar || !bar.parentElement || bar.parentElement.className.indexOf('tabbar-wrap') === -1) return;
    var wrap = bar.parentElement;
    var max = bar.scrollWidth - bar.clientWidth;
    var scrollable = max > 4;
    wrap.classList.toggle('is-scrollable', scrollable);
    wrap.classList.toggle('is-end', scrollable && bar.scrollLeft >= max - 2);
  }

  function activateTab(name) {
    tabs.forEach(function (btn) {
      var on = btn.getAttribute('data-tab') === name;
      btn.setAttribute('aria-selected', on ? 'true' : 'false');
      btn.tabIndex = on ? 0 : -1;
      var panel = $('panel-' + btn.getAttribute('data-tab'));
      if (panel) panel.hidden = !on;
      if (on && btn.scrollIntoView) btn.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    });
    setTimeout(updateTabScrollHint, 60);
  }

  tabs.forEach(function (btn, i) {
    btn.addEventListener('click', function () { activateTab(btn.getAttribute('data-tab')); });
    btn.addEventListener('keydown', function (e) {
      if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return;
      e.preventDefault();
      var next = tabs[(i + (e.key === 'ArrowRight' ? 1 : tabs.length - 1)) % tabs.length];
      next.focus();
      activateTab(next.getAttribute('data-tab'));
    });
  });

  (function initTabScrollHint() {
    var bar = document.querySelector('.tabbar');
    if (!bar) return;
    bar.addEventListener('scroll', updateTabScrollHint, { passive: true });
    window.addEventListener('resize', updateTabScrollHint);
    updateTabScrollHint();
  })();

  /* ============================================================ 1. OG 미리보기 */

  function setShareImage(imgId, phId, url) {
    var img = $(imgId);
    var ph = $(phId);
    if (!img || !ph) return;
    if (!url) {
      img.hidden = true;
      img.removeAttribute('src');
      ph.hidden = false;
      ph.textContent = '이미지 없음';
      return;
    }
    img.onload = function () { img.hidden = false; ph.hidden = true; };
    img.onerror = function () { img.hidden = true; ph.hidden = false; ph.textContent = '이미지를 불러올 수 없어요'; };
    ph.hidden = true;
    img.hidden = false;
    img.src = url;
  }

  function ogPlaceholder() {
    return {
      host: 'example.com', pathParts: [], title: '제목을 입력하면 카드에 표시됩니다',
      description: '', image: '', siteName: 'example.com'
    };
  }

  function renderOg() {
    var allBlank = ['og-url', 'og-title', 'og-desc', 'og-image', 'og-site'].every(function (id) {
      return $(id).value.trim() === '';
    });
    var res = C.buildOgMeta({
      url: $('og-url').value,
      title: $('og-title').value,
      description: $('og-desc').value,
      image: $('og-image').value,
      siteName: $('og-site').value,
      type: $('og-type').value
    });

    var code = $('og-code');
    var copyBtn = $('copy-og');
    renderMessages($('og-warnings'), allBlank ? [] : res.errors, allBlank ? [] : res.warnings);
    clearStatus('og-status');

    var p = res.ok ? res.preview : ogPlaceholder();

    /* 카카오톡 */
    var kakaoTitle = $('pv-kakao-title');
    var kakaoDesc = $('pv-kakao-desc');
    kakaoTitle.textContent = p.title;
    kakaoDesc.textContent = p.description;
    kakaoDesc.hidden = !p.description;
    $('pv-kakao-domain').textContent = p.host;
    setShareImage('pv-kakao-img', 'pv-kakao-ph', p.image);

    /* 슬랙 */
    $('pv-slack-site').textContent = p.siteName;
    $('pv-slack-title').textContent = p.title;
    var slackDesc = $('pv-slack-desc');
    slackDesc.textContent = p.description;
    slackDesc.hidden = !p.description;
    $('pv-slack-url').textContent = p.host;
    setShareImage('pv-slack-img', 'pv-slack-ph', p.image);

    /* 디스코드 */
    $('pv-discord-site').textContent = p.siteName;
    $('pv-discord-title').textContent = p.title;
    var discordDesc = $('pv-discord-desc');
    discordDesc.textContent = p.description;
    discordDesc.hidden = !p.description;
    setShareImage('pv-discord-img', 'pv-discord-ph', p.image);

    /* 구글 검색 PC · 모바일 (가중치 기준으로 실제 잘림 표시) */
    var analysis = C.analyzeSerp(p.title, p.description);
    analysis.platforms.forEach(function (plat) {
      if (plat.key !== 'googlePc' && plat.key !== 'googleMobile') return;
      var suffix = plat.key === 'googlePc' ? 'gpc' : 'gmob';
      var pathText = p.pathParts && p.pathParts.length ? ' › ' + p.pathParts.join(' › ') : '';
      $('pv-' + suffix + '-host').textContent = p.host + pathText;
      $('pv-' + suffix + '-title').textContent = plat.title.shown || '제목을 입력해 주세요';
      $('pv-' + suffix + '-desc').textContent = plat.desc.shown || '설명을 입력하면 검색 결과에 이렇게 표시됩니다.';
    });

    if (allBlank) {
      code.textContent = '페이지 URL과 제목을 입력하면 OG 메타태그가 만들어집니다.\n입력하는 대로 공유 카드 미리보기가 바로 바뀝니다.';
      copyBtn.disabled = true;
      document.documentElement.dataset.ogState = 'empty';
      return;
    }
    if (!res.ok) {
      code.textContent = '입력을 확인해 주세요.\n- ' + res.errors.join('\n- ');
      copyBtn.disabled = true;
      document.documentElement.dataset.ogState = 'error';
      return;
    }
    code.textContent = res.html;
    copyBtn.disabled = false;
    document.documentElement.dataset.ogState = 'ok';
  }

  /* ============================================================ 2. UTM 빌더 */

  var UTM_KEY = 'modudot-seotool-utm-history-v1';
  var UTM_MAX = 20;
  var utmHistory = [];
  var currentUtm = null;

  function loadUtmHistory() {
    try {
      var raw = localStorage.getItem(UTM_KEY);
      if (!raw) return [];
      var arr = JSON.parse(raw);
      if (!Array.isArray(arr)) return [];
      return arr.filter(function (it) {
        return it && typeof it.url === 'string' && it.params && typeof it.params === 'object';
      }).slice(0, UTM_MAX);
    } catch (e) {
      return [];
    }
  }

  function persistUtmHistory() {
    try { localStorage.setItem(UTM_KEY, JSON.stringify(utmHistory)); } catch (e) { /* 저장 불가 환경 무시 */ }
  }

  function syncChips(containerId, inputId) {
    var box = $(containerId);
    var input = $(inputId);
    if (!box || !input) return;
    var val = input.value.trim().toLowerCase();
    Array.prototype.slice.call(box.querySelectorAll('.chip')).forEach(function (chip) {
      chip.classList.toggle('is-active', chip.getAttribute('data-value') === val);
    });
  }

  function renderUtm() {
    var utmAllBlank = $('utm-url').value.trim() === '' && ['utm-source', 'utm-medium', 'utm-campaign', 'utm-term', 'utm-content'].every(function (id) {
      return $(id).value.trim() === '';
    });
    if (utmAllBlank) {
      currentUtm = null;
      $('utm-out').textContent = '기본 URL과 utm_source를 입력하면 추적 링크가 만들어집니다.';
      $('copy-utm').disabled = true;
      $('utm-save').disabled = true;
      clearStatus('utm-copy-status');
      renderMessages($('utm-warnings'), [], []);
      document.documentElement.dataset.utmState = 'empty';
      syncChips('utm-source-chips', 'utm-source');
      syncChips('utm-medium-chips', 'utm-medium');
      return;
    }
    var res = C.buildUtmUrl($('utm-url').value, {
      source: $('utm-source').value,
      medium: $('utm-medium').value,
      campaign: $('utm-campaign').value,
      term: $('utm-term').value,
      content: $('utm-content').value
    }, { lowercase: $('utm-lower').checked });

    currentUtm = res;
    /* 오류 상태에서는 출력 박스에 원본 URL을 남기지 않는다 */
    $('utm-out').textContent = res.ok ? res.url : '';
    $('copy-utm').disabled = !res.ok;
    $('utm-save').disabled = !res.ok;
    clearStatus('utm-copy-status');
    renderMessages($('utm-warnings'), res.ok ? [] : [res.error], res.warnings || []);
    document.documentElement.dataset.utmState = res.ok ? 'ok' : (res.code || 'error');
    syncChips('utm-source-chips', 'utm-source');
    syncChips('utm-medium-chips', 'utm-medium');
  }

  function addUtmHistory(res) {
    if (!res || !res.ok) return null;
    var item = { url: res.url, baseUrl: res.baseUrl || '', params: res.params, createdAt: new Date().toISOString() };
    for (var i = 0; i < utmHistory.length; i++) {
      if (utmHistory[i].url === item.url) { utmHistory.splice(i, 1); break; }
    }
    utmHistory.unshift(item);
    if (utmHistory.length > UTM_MAX) utmHistory = utmHistory.slice(0, UTM_MAX);
    persistUtmHistory();
    renderUtmHistory();
    return item;
  }

  function renderUtmHistory() {
    var list = $('utm-history-list');
    var countEl = $('utm-history-count');
    var emptyEl = $('utm-history-empty');
    if (!list) return;
    clearEl(list);
    if (countEl) countEl.textContent = utmHistory.length + '건 / 최대 ' + UTM_MAX + '건';
    if (emptyEl) emptyEl.hidden = utmHistory.length > 0;
    var clearBtn = $('utm-history-clear');
    var csvBtn = $('utm-csv');
    if (clearBtn) clearBtn.disabled = utmHistory.length === 0;
    if (csvBtn) csvBtn.disabled = utmHistory.length === 0;

    utmHistory.forEach(function (item, idx) {
      var li = make('li', 'hist-item');
      var top = make('div', 'hist-top');
      var badges = make('div', 'hist-badges');
      var p = item.params || {};
      if (p.utm_source) badges.appendChild(make('span', 'hist-badge src', p.utm_source));
      if (p.utm_medium) badges.appendChild(make('span', 'hist-badge med', p.utm_medium));
      if (p.utm_campaign) badges.appendChild(make('span', 'hist-badge camp', p.utm_campaign));
      top.appendChild(badges);
      top.appendChild(make('span', 'hist-time', C.formatShortDateTime(item.createdAt)));
      li.appendChild(top);
      li.appendChild(make('div', 'hist-url', item.url));

      var actions = make('div', 'hist-actions');
      var copyBtn = make('button', 'btn tiny hist-copy', '📋 복사');
      copyBtn.type = 'button';
      copyBtn.setAttribute('data-index', String(idx));
      copyBtn.addEventListener('click', function () {
        copyText(item.url, $('utm-copy-status'), '이력에서 URL을 복사했어요.');
      });
      var reBtn = make('button', 'btn tiny hist-load', '↩ 불러오기');
      reBtn.type = 'button';
      reBtn.addEventListener('click', function () {
        /* 저장 시점의 원본 주소(비-UTM 쿼리 keep=1 등 포함)를 그대로 복원한다 */
        $('utm-url').value = item.baseUrl || item.url.split('?')[0].split('#')[0];
        $('utm-source').value = p.utm_source || '';
        $('utm-medium').value = p.utm_medium || '';
        $('utm-campaign').value = p.utm_campaign || '';
        $('utm-term').value = p.utm_term || '';
        $('utm-content').value = p.utm_content || '';
        renderUtm();
      });
      var delBtn = make('button', 'btn tiny hist-del', '✕ 삭제');
      delBtn.type = 'button';
      delBtn.addEventListener('click', function () {
        utmHistory.splice(idx, 1);
        persistUtmHistory();
        renderUtmHistory();
      });
      actions.appendChild(copyBtn);
      actions.appendChild(reBtn);
      actions.appendChild(delBtn);
      li.appendChild(actions);
      list.appendChild(li);
    });
  }

  function bindChipGroup(containerId, inputId) {
    var box = $(containerId);
    var input = $(inputId);
    if (!box || !input) return;
    box.addEventListener('click', function (e) {
      var chip = e.target.closest ? e.target.closest('.chip') : null;
      if (!chip || !box.contains(chip)) return;
      input.value = chip.getAttribute('data-value') || '';
      renderUtm();
    });
  }

  /* ============================================================ 3. robots / sitemap */

  function currentRobotsPreset() {
    var checked = document.querySelector('input[name="robots-preset"]:checked');
    return checked ? checked.value : 'allow';
  }

  function renderRobots() {
    var rules = [];
    Array.prototype.slice.call(document.querySelectorAll('#robots-rules .rule-row')).forEach(function (row) {
      var action = row.querySelector('.rule-action');
      var path = row.querySelector('.rule-path');
      rules.push({ action: action ? action.value : 'Disallow', path: path ? path.value : '' });
    });

    var res = C.buildRobots({
      preset: currentRobotsPreset(),
      aiBlock: $('robots-ai').checked,
      rules: rules,
      sitemapUrl: $('robots-sitemap').value
    });

    $('robots-out').textContent = res.text;
    renderMessages($('robots-warnings'), res.errors, res.warnings);
    clearStatus('robots-status');
    $('copy-robots').disabled = false;
    $('dl-robots').disabled = false;
    document.documentElement.dataset.robotsState = 'ok';
  }

  function addRobotsRule(action, path) {
    var row = make('div', 'rule-row');
    var sel = document.createElement('select');
    sel.className = 'rule-action';
    sel.setAttribute('aria-label', '허용 또는 차단');
    ['Disallow', 'Allow'].forEach(function (v) {
      var o = document.createElement('option');
      o.value = v;
      o.textContent = v === 'Disallow' ? 'Disallow (차단)' : 'Allow (허용)';
      sel.appendChild(o);
    });
    sel.value = action === 'Allow' ? 'Allow' : 'Disallow';
    sel.addEventListener('change', renderRobots);

    var inp = document.createElement('input');
    inp.type = 'text';
    inp.className = 'rule-path';
    inp.autocomplete = 'off';
    inp.spellcheck = false;
    inp.placeholder = '/admin/';
    inp.setAttribute('aria-label', '경로');
    inp.value = path || '';
    inp.addEventListener('input', renderRobots);

    var del = make('button', 'btn tiny rule-del', '✕');
    del.type = 'button';
    del.setAttribute('aria-label', '경로 삭제');
    del.addEventListener('click', function () {
      row.parentNode.removeChild(row);
      renderRobots();
    });

    row.appendChild(sel);
    row.appendChild(inp);
    row.appendChild(del);
    $('robots-rules').appendChild(row);
  }

  function renderSitemap() {
    if ($('sitemap-domain').value.trim() === '' && $('sitemap-urls').value.trim() === '') {
      var sCount = $('sitemap-count');
      if (sCount) sCount.textContent = 'URL 0개';
      renderMessages($('sitemap-warnings'), [], []);
      clearStatus('sitemap-status');
      $('sitemap-out').textContent = '사이트 도메인과 URL 목록을 입력하면 sitemap.xml이 만들어집니다.\nURL 목록은 한 줄에 하나씩 적습니다.';
      $('copy-sitemap').disabled = true;
      $('dl-sitemap').disabled = true;
      document.documentElement.dataset.sitemapState = 'empty';
      return;
    }
    var res = C.buildSitemap({
      domain: $('sitemap-domain').value,
      urls: $('sitemap-urls').value,
      lastmod: $('sitemap-lastmod').value,
      changefreq: $('sitemap-changefreq').value,
      priority: $('sitemap-priority').value
    });

    var out = $('sitemap-out');
    var countEl = $('sitemap-count');
    if (countEl) countEl.textContent = 'URL ' + (res.count || 0) + '개';
    renderMessages($('sitemap-warnings'), res.errors, res.warnings);
    clearStatus('sitemap-status');
    if (!res.ok) {
      out.textContent = '입력을 확인해 주세요.\n- ' + res.errors.join('\n- ');
      $('copy-sitemap').disabled = true;
      $('dl-sitemap').disabled = true;
      document.documentElement.dataset.sitemapState = 'error';
      return;
    }
    out.textContent = res.xml;
    $('copy-sitemap').disabled = false;
    $('dl-sitemap').disabled = false;
    document.documentElement.dataset.sitemapState = 'ok';
  }

  /* ============================================================ 4. JSON-LD */

  function currentJsonLdType() {
    var checked = document.querySelector('input[name="jsonld-type"]:checked');
    return checked ? checked.value : 'faq';
  }

  function addFaqRow(q, a) {
    var row = make('div', 'dyn-row faq-row');
    var head = make('div', 'dyn-head');
    head.appendChild(make('span', 'dyn-label', '질문 · 답변'));
    var del = make('button', 'btn tiny dyn-del', '✕ 삭제');
    del.type = 'button';
    del.setAttribute('aria-label', '질문 삭제');
    del.addEventListener('click', function () {
      row.parentNode.removeChild(row);
      renderJsonLd();
    });
    head.appendChild(del);
    row.appendChild(head);

    var qi = document.createElement('input');
    qi.type = 'text';
    qi.className = 'faq-q';
    qi.placeholder = '질문 (예: 배송은 며칠 걸리나요?)';
    qi.setAttribute('aria-label', '질문');
    qi.value = q || '';
    qi.addEventListener('input', renderJsonLd);
    var ai = document.createElement('textarea');
    ai.className = 'faq-a';
    ai.rows = 2;
    ai.placeholder = '답변 (예: 결제 후 2~3일 이내 발송됩니다.)';
    ai.setAttribute('aria-label', '답변');
    ai.value = a || '';
    ai.addEventListener('input', renderJsonLd);

    row.appendChild(qi);
    row.appendChild(ai);
    $('faq-items').appendChild(row);
  }

  function addHourRow(days, opens, closes) {
    var row = make('div', 'dyn-row hour-row');
    var head = make('div', 'dyn-head');
    head.appendChild(make('span', 'dyn-label', '영업시간'));
    var del = make('button', 'btn tiny dyn-del', '✕ 삭제');
    del.type = 'button';
    del.setAttribute('aria-label', '영업시간 삭제');
    del.addEventListener('click', function () {
      row.parentNode.removeChild(row);
      renderJsonLd();
    });
    head.appendChild(del);
    row.appendChild(head);

    var grid = make('div', 'hour-grid');
    var d = document.createElement('input');
    d.type = 'text';
    d.className = 'hour-days';
    d.placeholder = 'Mo-Sa';
    d.autocomplete = 'off';
    d.spellcheck = false;
    d.setAttribute('aria-label', '요일 (예: Mo-Sa)');
    d.value = days || '';
    d.addEventListener('input', renderJsonLd);

    var o = document.createElement('input');
    o.type = 'time';
    o.className = 'hour-opens';
    o.setAttribute('aria-label', '여는 시간');
    o.value = opens || '';
    o.addEventListener('input', renderJsonLd);
    o.addEventListener('change', renderJsonLd);

    var c = document.createElement('input');
    c.type = 'time';
    c.className = 'hour-closes';
    c.setAttribute('aria-label', '닫는 시간');
    c.value = closes || '';
    c.addEventListener('input', renderJsonLd);
    c.addEventListener('change', renderJsonLd);

    grid.appendChild(d);
    grid.appendChild(o);
    grid.appendChild(c);
    row.appendChild(grid);
    $('loc-hours').appendChild(row);
  }

  function toggleJsonLdPanels(type) {
    ['faq', 'article', 'local'].forEach(function (t) {
      var el = $('jf-' + t + '-panel');
      if (el) el.hidden = t !== type;
    });
  }

  function renderJsonLd() {
    var type = currentJsonLdType();
    toggleJsonLdPanels(type);
    var data = {};
    var jAllBlank = false;

    if (type === 'faq') {
      data.items = Array.prototype.slice.call(document.querySelectorAll('#faq-items .faq-row')).map(function (row) {
        return {
          q: row.querySelector('.faq-q') ? row.querySelector('.faq-q').value : '',
          a: row.querySelector('.faq-a') ? row.querySelector('.faq-a').value : ''
        };
      });
      jAllBlank = data.items.every(function (it) { return it.q.trim() === '' && it.a.trim() === ''; });
    } else if (type === 'article') {
      jAllBlank = ['art-headline', 'art-desc', 'art-author', 'art-publisher', 'art-published', 'art-modified', 'art-image', 'art-url'].every(function (id) {
        return $(id).value.trim() === '';
      });
      data = {
        headline: $('art-headline').value,
        description: $('art-desc').value,
        author: $('art-author').value,
        publisher: $('art-publisher').value,
        datePublished: $('art-published').value,
        dateModified: $('art-modified').value,
        image: $('art-image').value,
        url: $('art-url').value
      };
    } else {
      jAllBlank = ['loc-name', 'loc-desc', 'loc-url', 'loc-image', 'loc-tel', 'loc-street', 'loc-locality', 'loc-postal', 'loc-price'].every(function (id) {
        return $(id).value.trim() === '';
      }) && Array.prototype.slice.call(document.querySelectorAll('#loc-hours .hour-row')).every(function (row) {
        return ['.hour-days', '.hour-opens', '.hour-closes'].every(function (sel) {
          var el = row.querySelector(sel);
          return !el || el.value.trim() === '';
        });
      });
      data = {
        subtype: $('loc-type').value,
        name: $('loc-name').value,
        description: $('loc-desc').value,
        url: $('loc-url').value,
        image: $('loc-image').value,
        telephone: $('loc-tel').value,
        streetAddress: $('loc-street').value,
        addressLocality: $('loc-locality').value,
        postalCode: $('loc-postal').value,
        priceRange: $('loc-price').value,
        hours: Array.prototype.slice.call(document.querySelectorAll('#loc-hours .hour-row')).map(function (row) {
          return {
            days: row.querySelector('.hour-days') ? row.querySelector('.hour-days').value : '',
            opens: row.querySelector('.hour-opens') ? row.querySelector('.hour-opens').value : '',
            closes: row.querySelector('.hour-closes') ? row.querySelector('.hour-closes').value : ''
          };
        })
      };
    }

    var res = C.buildJsonLd(type, data);
    var out = $('jsonld-out');
    var valid = $('jsonld-valid');
    renderMessages($('jsonld-warnings'), jAllBlank ? [] : res.errors, jAllBlank ? [] : res.warnings);
    clearStatus('jsonld-status');

    if (jAllBlank) {
      out.textContent = type === 'faq' ? '질문과 답을 입력하면 FAQPage JSON-LD 코드가 만들어집니다.'
        : type === 'article' ? '글 제목을 입력하면 Article JSON-LD 코드가 만들어집니다.'
        : '가게 이름을 입력하면 LocalBusiness JSON-LD 코드가 만들어집니다.';
      $('copy-jsonld').disabled = true;
      if (valid) {
        valid.textContent = '입력 대기';
        valid.className = 'valid-chip';
      }
      document.documentElement.dataset.jsonldState = 'empty';
      return;
    }

    if (!res.ok) {
      out.textContent = '입력을 확인해 주세요.\n- ' + res.errors.join('\n- ');
      $('copy-jsonld').disabled = true;
      if (valid) {
        valid.textContent = '입력 대기';
        valid.className = 'valid-chip';
      }
      document.documentElement.dataset.jsonldState = 'error';
      return;
    }

    var parsedOk = true;
    try { JSON.parse(res.json); } catch (e) { parsedOk = false; }

    out.textContent = res.script;
    $('copy-jsonld').disabled = false;
    if (valid) {
      valid.textContent = parsedOk ? '✓ 유효한 JSON-LD' : 'JSON 확인 필요';
      valid.className = 'valid-chip ' + (parsedOk ? 'is-ok' : 'is-bad');
    }
    document.documentElement.dataset.jsonldState = parsedOk ? 'ok' : 'error';
  }

  /* ============================================================ 5. SERP 체크 */

  function serpDisplayUrl(raw) {
    var u = C.parseHttpUrl(raw);
    if (!u) return 'example.com';
    var host = u.hostname.replace(/^www\./, '');
    var parts = u.pathname.split('/').filter(function (x) { return x !== ''; });
    return parts.length ? host + ' › ' + parts.join(' › ') : host;
  }

  function renderSerp() {
    var title = $('serp-title').value;
    var desc = $('serp-desc').value;
    var res = C.analyzeSerp(title, desc);

    $('serp-title-stats').textContent = '제목 ' + res.title.chars + '자(공백 제외 ' + res.title.noSpace + '자) · 가중치 '
      + res.title.weight + ' · 약 ' + res.title.px + 'px';
    $('serp-desc-stats').textContent = '설명 ' + res.desc.chars + '자(공백 제외 ' + res.desc.noSpace + '자) · 가중치 '
      + res.desc.weight + ' · 약 ' + res.desc.px + 'px';
    $('serp-title-stats').dataset.weight = String(res.title.weight);
    $('serp-desc-stats').dataset.weight = String(res.desc.weight);

    var domainRaw = $('serp-domain').value.trim();
    var urlText = serpDisplayUrl($('serp-domain').value);
    var domainWarnings = [];
    if (domainRaw && !C.parseHttpUrl(domainRaw)) {
      domainWarnings.push('주소(표시용)가 올바른 URL 형식이 아니어서 example.com으로 표시합니다. https://example.com/page 형식으로 입력해 주세요.');
    }

    res.platforms.forEach(function (plat) {
      var card = $('serp-pv-' + plat.key);
      if (!card) return;
      card.setAttribute('data-level', plat.level);
      var tEl = card.querySelector('.serp-title');
      var dEl = card.querySelector('.serp-desc');
      var uEl = card.querySelector('.serp-url');
      var bEl = card.querySelector('.serp-badge');
      var mEl = card.querySelector('.serp-meta');
      tEl.textContent = plat.title.shown || title || '제목을 입력해 주세요';
      dEl.textContent = plat.desc.shown || desc || '설명을 입력하면 이 위치에 표시됩니다.';
      if (uEl) uEl.textContent = plat.engine === 'google' ? urlText : 'https://' + urlText.replace(/ › /g, '/');
      if (bEl) {
        bEl.textContent = plat.level === 'over' ? '잘림' : (plat.level === 'warn' ? '한도 근접' : '여유 있음');
      }
      if (mEl) {
        mEl.textContent = '제목 ' + plat.title.weight + '/' + plat.titleLimit + ' · 설명 ' + plat.desc.weight + '/' + plat.descLimit;
      }
    });

    renderMessages($('serp-warnings'), [], domainWarnings.concat(res.warnings));
    document.documentElement.dataset.serpState = 'ok';
  }

  /* ============================================================ 이벤트 연결 */

  function onInputs(ids, handler) {
    ids.forEach(function (id) {
      var el = $(id);
      if (!el) return;
      el.addEventListener('input', handler);
      el.addEventListener('change', handler);
    });
  }

  /* OG */
  onInputs(['og-url', 'og-title', 'og-desc', 'og-image', 'og-site', 'og-type'], renderOg);
  $('copy-og').addEventListener('click', function () {
    var txt = $('og-code').textContent || '';
    if (txt) copyText(txt, $('og-status'), '메타태그 HTML을 복사했어요. <head> 안에 붙여 넣으세요.');
  });

  /* UTM */
  onInputs(['utm-url', 'utm-source', 'utm-medium', 'utm-campaign', 'utm-term', 'utm-content', 'utm-lower'], renderUtm);
  bindChipGroup('utm-source-chips', 'utm-source');
  bindChipGroup('utm-medium-chips', 'utm-medium');
  $('copy-utm').addEventListener('click', function () {
    if (!currentUtm || !currentUtm.ok) return;
    copyText(currentUtm.url, $('utm-copy-status'), 'UTM 추적 링크를 복사했어요. 이력에도 저장했습니다.');
    addUtmHistory(currentUtm);
  });
  $('utm-save').addEventListener('click', function () {
    if (!currentUtm || !currentUtm.ok) return;
    addUtmHistory(currentUtm);
    $('utm-copy-status').textContent = '최근 생성 이력에 저장했어요.';
    $('utm-copy-status').classList.remove('is-error');
  });
  $('utm-history-clear').addEventListener('click', function () {
    utmHistory = [];
    try { localStorage.removeItem(UTM_KEY); } catch (e) { /* 무시 */ }
    renderUtmHistory();
    $('utm-copy-status').textContent = '최근 생성 이력을 모두 비웠어요.';
    $('utm-copy-status').classList.remove('is-error');
  });
  $('utm-csv').addEventListener('click', function () {
    if (!utmHistory.length) return;
    downloadFile('utm-links-' + safeFilenamePart($('utm-campaign').value || 'history') + '.csv',
      C.utmHistoryToCsv(utmHistory), 'text/csv;charset=utf-8');
    $('utm-copy-status').textContent = '최근 생성 이력 ' + utmHistory.length + '건을 CSV 파일로 내려받았어요.';
  });

  /* robots · sitemap */
  Array.prototype.slice.call(document.querySelectorAll('input[name="robots-preset"]')).forEach(function (r) {
    r.addEventListener('change', function () {
      if (r.checked && r.value === 'ai') $('robots-ai').checked = true;
      /* '전체 허용'으로 되돌리면 AI 차단 체크박스도 꺼서 차단 블록이 남지 않게 동기화 */
      else if (r.checked && r.value === 'allow') $('robots-ai').checked = false;
      renderRobots();
    });
  });
  $('robots-ai').addEventListener('change', renderRobots);
  onInputs(['robots-sitemap'], renderRobots);
  $('robots-rule-add').addEventListener('click', function () {
    addRobotsRule('Disallow', '');
    renderRobots();
    var rows = document.querySelectorAll('#robots-rules .rule-row');
    var last = rows[rows.length - 1];
    if (last && last.querySelector('.rule-path')) last.querySelector('.rule-path').focus();
  });
  $('copy-robots').addEventListener('click', function () {
    copyText($('robots-out').textContent || '', $('robots-status'), 'robots.txt 내용을 복사했어요. 사이트 루트에 두세요.');
  });
  $('dl-robots').addEventListener('click', function () {
    downloadFile('robots.txt', $('robots-out').textContent || '', 'text/plain;charset=utf-8');
    $('robots-status').textContent = 'robots.txt 파일을 내려받았어요. 사이트 루트(/)에 올리세요.';
    $('robots-status').classList.remove('is-error');
  });

  onInputs(['sitemap-domain', 'sitemap-urls', 'sitemap-lastmod', 'sitemap-changefreq', 'sitemap-priority'], renderSitemap);
  $('copy-sitemap').addEventListener('click', function () {
    copyText($('sitemap-out').textContent || '', $('sitemap-status'), 'sitemap.xml 내용을 복사했어요. 사이트 루트에 두세요.');
  });
  $('dl-sitemap').addEventListener('click', function () {
    downloadFile('sitemap.xml', $('sitemap-out').textContent || '', 'application/xml;charset=utf-8');
    $('sitemap-status').textContent = 'sitemap.xml 파일을 내려받았어요. 사이트 루트(/)에 올리세요.';
    $('sitemap-status').classList.remove('is-error');
  });

  /* JSON-LD */
  Array.prototype.slice.call(document.querySelectorAll('input[name="jsonld-type"]')).forEach(function (r) {
    r.addEventListener('change', renderJsonLd);
  });
  onInputs(['art-headline', 'art-desc', 'art-author', 'art-publisher', 'art-published', 'art-modified', 'art-image', 'art-url',
    'loc-type', 'loc-name', 'loc-desc', 'loc-url', 'loc-image', 'loc-tel', 'loc-street', 'loc-locality', 'loc-postal', 'loc-price'], renderJsonLd);
  $('faq-add').addEventListener('click', function () {
    addFaqRow('', '');
    renderJsonLd();
    var rows = document.querySelectorAll('#faq-items .faq-row');
    var last = rows[rows.length - 1];
    if (last && last.querySelector('.faq-q')) last.querySelector('.faq-q').focus();
  });
  $('loc-hour-add').addEventListener('click', function () {
    addHourRow('', '', '');
    renderJsonLd();
  });
  $('copy-jsonld').addEventListener('click', function () {
    var txt = $('jsonld-out').textContent || '';
    if (txt) copyText(txt, $('jsonld-status'), 'JSON-LD 코드를 복사했어요. 페이지 <head> 또는 <body>에 붙여 넣으세요.');
  });

  /* SERP */
  onInputs(['serp-title', 'serp-desc', 'serp-domain'], renderSerp);

  /* #faq 같은 해시로 들어오면 접힌 <details>를 펼쳐 보여 준다 */
  function openHashDetails() {
    var id = location.hash.replace('#', '');
    if (!id) return;
    var target = document.getElementById(id);
    while (target) {
      if (target.tagName === 'DETAILS') target.open = true;
      target = target.parentElement;
    }
  }
  window.addEventListener('hashchange', openHashDetails);
  openHashDetails();

  /* ============================================================ 초기화 */

  utmHistory = loadUtmHistory();

  /* 기본 행: 빈 FAQ 1행 · 빈 영업시간 1행 (샘플 문구를 미리 채워 두지 않는다) */
  addFaqRow('', '');
  addHourRow('', '', '');

  renderOg();
  renderUtm();
  renderUtmHistory();
  renderRobots();
  renderSitemap();
  renderJsonLd();
  renderSerp();
})();
