/* 모두닷 SEO·마케팅 도구 — 순수 함수 코어
 *
 *  - 모든 함수는 브라우저 안에서만 동작합니다. 네트워크 요청·저장소 접근·eval 이 없습니다.
 *  - OG 메타태그, UTM URL, robots.txt, sitemap.xml, JSON-LD, SERP 잘림 계산을 담당합니다.
 */
(function (global) {
  'use strict';

  var UTM_KEYS = ['utm_source', 'utm_medium', 'utm_campaign', 'utm_term', 'utm_content'];

  var AI_BOTS = [
    'GPTBot', 'OAI-SearchBot', 'ChatGPT-User', 'Google-Extended', 'CCBot',
    'anthropic-ai', 'ClaudeBot', 'PerplexityBot', 'Bytespider', 'Meta-ExternalAgent'
  ];

  var ROBOTS_PRESETS = {
    allow: { allow: ['/'], disallow: [] },
    admin: { allow: ['/'], disallow: ['/admin/', '/wp-admin/', '/private/'] },
    ai: { allow: ['/'], disallow: [] }
  };

  var CHANGEFREQ = ['always', 'hourly', 'daily', 'weekly', 'monthly', 'yearly', 'never'];

  var DAY_MAP = { mo: 'Monday', tu: 'Tuesday', we: 'Wednesday', th: 'Thursday', fr: 'Friday', sa: 'Saturday', su: 'Sunday' };
  var DAY_ORDER = ['mo', 'tu', 'we', 'th', 'fr', 'sa', 'su'];

  var LOCAL_SUBTYPES = ['LocalBusiness', 'Restaurant', 'Store', 'MedicalBusiness', 'ProfessionalService', 'BeautySalon', 'CafeOrCoffeeShop'];

  /* ------------------------------------------------------------ 공통 */

  function trim(v) { return String(v == null ? '' : v).trim(); }

  function escapeHtmlAttr(s) {
    return String(s)
      .replace(/&/g, '&amp;')
      .replace(/"/g, '&quot;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;');
  }

  function escapeHtmlText(s) {
    return String(s)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;');
  }

  function escapeXml(s) {
    return String(s)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&apos;');
  }

  function normalizeUrl(raw) {
    var s = trim(raw);
    if (!s) return '';
    if (/^localhost(:\d+)?([/?#]|$)/i.test(s)) return 'https://' + s;
    if (/^[a-z][a-z0-9+.-]*:/i.test(s)) return s;
    /* 공백이 없고 호스트처럼 보일 때만 https:// 를 붙인다 ("not a url" 같은 입력은 거부) */
    if (!/\s/.test(s) && /^((\d{1,3}\.){3}\d{1,3}|[^\s/?#:]+\.[^\s/?#:]+)(:\d+)?([/?#]|$)/.test(s)) return 'https://' + s;
    return s;
  }

  function parseHttpUrl(raw) {
    var s = normalizeUrl(raw);
    if (!s) return null;
    try {
      var u = new URL(s);
      if (u.protocol !== 'http:' && u.protocol !== 'https:') return null;
      if (!u.hostname || /[\s%]/.test(u.hostname)) return null;
      if (u.hostname !== 'localhost' && u.hostname.indexOf('.') === -1 && !/^\[[0-9a-f:]+\]$/i.test(u.hostname)) return null;
      return u;
    } catch (e) {
      return null;
    }
  }

  function pad2(n) { return (n < 10 ? '0' : '') + n; }

  function formatDateTime(iso) {
    var d = new Date(iso);
    if (isNaN(d.getTime())) return '';
    return d.getFullYear() + '-' + pad2(d.getMonth() + 1) + '-' + pad2(d.getDate())
      + ' ' + pad2(d.getHours()) + ':' + pad2(d.getMinutes()) + ':' + pad2(d.getSeconds());
  }

  function formatShortDateTime(iso) {
    var d = new Date(iso);
    if (isNaN(d.getTime())) return '';
    return pad2(d.getMonth() + 1) + '-' + pad2(d.getDate()) + ' ' + pad2(d.getHours()) + ':' + pad2(d.getMinutes());
  }

  /* ------------------------------------------------------------ 글자 폭 (SERP) */

  /* 한글·한자·가나·전각·이모지 등 동아시아 폭 문자 = 2, 영문·숫자·기호·공백 = 1 */
  function codePointWeight(cp) {
    return cp >= 0x1100 ? 2 : 1;
  }

  function charWeight(ch) {
    return codePointWeight(ch.codePointAt(0));
  }

  function weightedWidth(text) {
    var chars = Array.from(String(text == null ? '' : text));
    var total = 0;
    for (var i = 0; i < chars.length; i++) total += charWeight(chars[i]);
    return total;
  }

  var SERP_LIMITS = [
    { key: 'googlePc', label: '구글 PC', engine: 'google', title: 60, desc: 160 },
    { key: 'googleMobile', label: '구글 모바일', engine: 'google', title: 78, desc: 125 },
    { key: 'naverPc', label: '네이버 PC', engine: 'naver', title: 60, desc: 150 },
    { key: 'naverMobile', label: '네이버 모바일', engine: 'naver', title: 50, desc: 100 }
  ];

  var PX_PER_WEIGHT = 9;

  function truncateByWeight(text, limit) {
    var chars = Array.from(String(text == null ? '' : text));
    var total = 0;
    for (var i = 0; i < chars.length; i++) total += charWeight(chars[i]);
    if (total <= limit) return { text: chars.join(''), truncated: false, weight: total };
    var used = 0;
    var out = [];
    for (var j = 0; j < chars.length; j++) {
      var w = charWeight(chars[j]);
      if (used + w + 1 > limit) break; /* 남은 1은 말줄임표(…) 몫 */
      out.push(chars[j]);
      used += w;
    }
    return { text: out.join('').replace(/\s+$/, '') + '…', truncated: true, weight: used + 1 };
  }

  function serpMetrics(text) {
    var s = String(text == null ? '' : text);
    var chars = Array.from(s);
    var noSpace = 0;
    for (var i = 0; i < chars.length; i++) if (!/\s/.test(chars[i])) noSpace++;
    var weight = weightedWidth(s);
    return { chars: chars.length, noSpace: noSpace, weight: weight, px: weight * PX_PER_WEIGHT };
  }

  function analyzeSerp(titleRaw, descRaw) {
    var title = trim(titleRaw);
    var desc = trim(descRaw);
    var tMetrics = serpMetrics(title);
    var dMetrics = serpMetrics(desc);
    var warnings = [];

    var platforms = SERP_LIMITS.map(function (p) {
      var tCut = truncateByWeight(title, p.title);
      var dCut = truncateByWeight(desc, p.desc);
      var tStatus = tCut.truncated ? 'over' : (tMetrics.weight > p.title * 0.9 ? 'warn' : 'ok');
      var dStatus = dCut.truncated ? 'over' : (dMetrics.weight > p.desc * 0.9 ? 'warn' : 'ok');
      var level = (tStatus === 'over' || dStatus === 'over') ? 'over'
        : ((tStatus === 'warn' || dStatus === 'warn') ? 'warn' : 'ok');

      if (tCut.truncated) {
        warnings.push(p.label + ' 제목이 기준 ' + p.title + '을(를) ' + (tMetrics.weight - p.title) + ' 넘어 뒷부분이 ‘…’로 잘려요.');
      } else if (tStatus === 'warn' && title) {
        warnings.push(p.label + ' 제목이 기준의 90%를 넘었어요 (' + tMetrics.weight + '/' + p.title + ').');
      }
      if (dCut.truncated) {
        warnings.push(p.label + ' 설명이 기준 ' + p.desc + '을(를) ' + (dMetrics.weight - p.desc) + ' 넘어 뒷부분이 ‘…’로 잘려요.');
      } else if (dStatus === 'warn' && desc) {
        warnings.push(p.label + ' 설명이 기준의 90%를 넘었어요 (' + dMetrics.weight + '/' + p.desc + ').');
      }

      return {
        key: p.key, label: p.label, engine: p.engine,
        titleLimit: p.title, descLimit: p.desc,
        title: { weight: tMetrics.weight, px: tMetrics.px, truncated: tCut.truncated, shown: tCut.text, status: tStatus },
        desc: { weight: dMetrics.weight, px: dMetrics.px, truncated: dCut.truncated, shown: dCut.text, status: dStatus },
        level: level
      };
    });

    return { title: tMetrics, desc: dMetrics, platforms: platforms, warnings: warnings };
  }

  /* ------------------------------------------------------------ 1. OG 메타태그 */

  function buildOgMeta(input) {
    input = input || {};
    var errors = [];
    var warnings = [];

    var urlObj = parseHttpUrl(input.url);
    var title = trim(input.title);
    var desc = trim(input.description);
    var siteName = trim(input.siteName);
    var type = input.type === 'article' ? 'article' : 'website';
    var imageUrl = '';
    var imageRaw = trim(input.image);

    if (imageRaw) {
      var imgObj = parseHttpUrl(imageRaw);
      if (!imgObj) {
        warnings.push('이미지 URL 형식이 올바르지 않아 og:image에서 뺐어요. https://로 시작하는 주소를 넣어 주세요.');
      } else {
        imageUrl = imgObj.href;
      }
    }

    if (!urlObj) errors.push('URL을 https://example.com 형식으로 입력해 주세요.');
    if (!title) errors.push('제목을 입력해 주세요.');
    if (!desc) warnings.push('설명을 비우면 공유 카드에 제목과 주소만 표시돼요.');
    if (!imageRaw) warnings.push('이미지 URL이 없으면 카카오톡·슬랙 카드에 썸네일이 표시되지 않아요.');

    var titleW = weightedWidth(title);
    var descW = weightedWidth(desc);
    if (titleW > 60) warnings.push('제목이 기준(60)을 넘어 공유 카드·검색 결과에서 잘릴 수 있어요 (' + titleW + ').');
    if (descW > 160) warnings.push('설명이 기준(160)을 넘어 공유 카드에서 잘릴 수 있어요 (' + descW + ').');

    if (errors.length) {
      return { ok: false, html: '', errors: errors, warnings: warnings, preview: null };
    }

    var url = urlObj.href;
    var lines = [];
    lines.push('<title>' + escapeHtmlText(title) + '</title>');
    if (desc) lines.push('<meta name="description" content="' + escapeHtmlAttr(desc) + '">');
    lines.push('<link rel="canonical" href="' + escapeHtmlAttr(url) + '">');
    lines.push('<meta property="og:type" content="' + type + '">');
    if (siteName) lines.push('<meta property="og:site_name" content="' + escapeHtmlAttr(siteName) + '">');
    lines.push('<meta property="og:title" content="' + escapeHtmlAttr(title) + '">');
    if (desc) lines.push('<meta property="og:description" content="' + escapeHtmlAttr(desc) + '">');
    lines.push('<meta property="og:url" content="' + escapeHtmlAttr(url) + '">');
    if (imageUrl) lines.push('<meta property="og:image" content="' + escapeHtmlAttr(imageUrl) + '">');
    lines.push('<meta property="og:locale" content="ko_KR">');
    lines.push('<meta name="twitter:card" content="' + (imageUrl ? 'summary_large_image' : 'summary') + '">');
    lines.push('<meta name="twitter:title" content="' + escapeHtmlAttr(title) + '">');
    if (desc) lines.push('<meta name="twitter:description" content="' + escapeHtmlAttr(desc) + '">');
    if (imageUrl) lines.push('<meta name="twitter:image" content="' + escapeHtmlAttr(imageUrl) + '">');

    var host = urlObj.hostname.replace(/^www\./, '');
    var pathParts = urlObj.pathname.split('/').filter(function (x) { return x !== ''; });

    return {
      ok: true,
      html: lines.join('\n'),
      errors: [],
      warnings: warnings,
      fields: { url: url, title: title, description: desc, image: imageUrl, siteName: siteName, type: type, locale: 'ko_KR' },
      preview: {
        url: url, host: host, pathParts: pathParts, fullUrl: url,
        title: title, description: desc, image: imageUrl, siteName: siteName || host, type: type
      }
    };
  }

  /* ------------------------------------------------------------ 2. UTM 링크 */

  function normalizeUtmValue(v, lowercase) {
    var s = trim(v).replace(/\s+/g, '-');
    if (lowercase) s = s.toLowerCase();
    return s;
  }

  function buildUtmUrl(baseUrl, fields, options) {
    fields = fields || {};
    options = options || {};
    var lower = options.lowercase !== false;
    var warnings = [];
    var u = parseHttpUrl(baseUrl);

    if (!u) {
      var hasInput = trim(baseUrl) !== '';
      return {
        ok: false,
        code: hasInput ? 'invalid_url' : 'empty_url',
        error: hasInput ? '기본 URL을 https://example.com 형식으로 입력해 주세요.' : '기본 URL을 입력해 주세요.',
        url: '', params: {}, warnings: []
      };
    }

    var map = {
      utm_source: normalizeUtmValue(fields.source, lower),
      utm_medium: normalizeUtmValue(fields.medium, lower),
      utm_campaign: normalizeUtmValue(fields.campaign, lower),
      utm_term: normalizeUtmValue(fields.term, lower),
      utm_content: normalizeUtmValue(fields.content, lower)
    };

    /* UTM 값을 붙이기 전 원본 주소(비-UTM 쿼리 포함) — 이력 불러오기에서 그대로 복원한다 */
    var baseHref = u.href;

    var any = UTM_KEYS.some(function (k) { return map[k]; });
    if (!any) {
      return {
        ok: false, code: 'no_params',
        error: 'utm_source·utm_medium·utm_campaign 중 하나 이상 입력해 주세요.',
        url: '', baseUrl: baseHref, params: map, warnings: []
      };
    }

    if (!map.utm_source) warnings.push('utm_source가 비어 있으면 GA4에서 유입 경로가 (not set)으로 묶일 수 있어요.');
    if (!map.utm_medium) warnings.push('utm_medium을 함께 넣으면 채널 유형(소셜·광고·이메일)별 성과를 나눠 볼 수 있어요.');

    /* 기존 utm_* 파라미터는 새 값으로 바꾸고, 나머지 쿼리는 순서 그대로 유지 */
    var kept = [];
    u.searchParams.forEach(function (value, key) {
      if (!/^utm_/i.test(key)) kept.push([key, value]);
    });
    var params = new URLSearchParams();
    kept.forEach(function (pair) { params.append(pair[0], pair[1]); });
    UTM_KEYS.forEach(function (k) { if (map[k]) params.set(k, map[k]); });
    u.search = params.toString();

    return { ok: true, url: u.href, baseUrl: baseHref, params: map, warnings: warnings, errors: [] };
  }

  function csvCell(value) {
    var s = String(value == null ? '' : value);
    if (/^[=+\-@\t\r]/.test(s)) s = "'" + s;
    if (/[",\r\n]/.test(s)) s = '"' + s.replace(/"/g, '""') + '"';
    return s;
  }

  var UTM_CSV_HEADER = ['생성일시', 'utm_source', 'utm_medium', 'utm_campaign', 'utm_term', 'utm_content', 'url'];

  function utmHistoryToCsv(items) {
    var rows = [UTM_CSV_HEADER.map(csvCell).join(',')];
    (items || []).forEach(function (it) {
      var p = (it && it.params) || {};
      rows.push([
        formatDateTime(it.createdAt),
        p.utm_source || '', p.utm_medium || '', p.utm_campaign || '',
        p.utm_term || '', p.utm_content || '', it.url || ''
      ].map(csvCell).join(','));
    });
    return '\ufeff' + rows.join('\r\n') + '\r\n';
  }

  /* ------------------------------------------------------------ 3-1. robots.txt */

  function normalizePath(p) {
    var s = trim(p);
    if (!s) return '';
    if (s.charAt(0) !== '/') s = '/' + s;
    return s;
  }

  function normalizeSitemapUrl(raw) {
    var s = trim(raw);
    if (!s) return '';
    var u = parseHttpUrl(s);
    if (!u) return '';
    if (!u.pathname || u.pathname === '/') u.pathname = '/sitemap.xml';
    return u.href;
  }

  function buildRobots(input) {
    input = input || {};
    var preset = ROBOTS_PRESETS[input.preset] ? input.preset : 'allow';
    var base = ROBOTS_PRESETS[preset];
    var allows = base.allow.slice();
    var disallows = base.disallow.slice();
    var warnings = [];
    var errors = [];

    (input.rules || []).forEach(function (r) {
      if (!r) return;
      var path = normalizePath(r.path);
      if (!path) return;
      var action = String(r.action).toLowerCase() === 'allow' ? 'Allow' : 'Disallow';
      var list = action === 'Allow' ? allows : disallows;
      if (list.indexOf(path) === -1) list.push(path);
    });

    var lines = ['User-agent: *'];
    allows.forEach(function (p) { lines.push('Allow: ' + p); });
    disallows.forEach(function (p) { lines.push('Disallow: ' + p); });

    var aiBlock = !!input.aiBlock || preset === 'ai';
    if (aiBlock) {
      AI_BOTS.forEach(function (bot) {
        lines.push('');
        lines.push('User-agent: ' + bot);
        lines.push('Disallow: /');
      });
    }

    var sitemap = normalizeSitemapUrl(input.sitemapUrl);
    if (sitemap) {
      lines.push('');
      lines.push('Sitemap: ' + sitemap);
    } else if (trim(input.sitemapUrl)) {
      warnings.push('Sitemap 주소 형식이 올바르지 않아 Sitemap 줄을 넣지 않았어요.');
    } else {
      warnings.push('사이트 주소를 입력하면 Sitemap: 줄이 자동으로 들어가요.');
    }

    return {
      ok: true,
      text: lines.join('\n') + '\n',
      preset: preset, aiBlock: aiBlock,
      allow: allows, disallow: disallows, sitemapUrl: sitemap,
      warnings: warnings, errors: errors
    };
  }

  /* ------------------------------------------------------------ 3-2. sitemap.xml */

  /* YYYY-MM-DD 형식과 실제 달력 날짜(2026-13-40 같은 값 거부)를 함께 검사 */
  function isValidYmd(s) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(s)) return false;
    var y = parseInt(s.slice(0, 4), 10);
    var m = parseInt(s.slice(5, 7), 10);
    var d = parseInt(s.slice(8, 10), 10);
    if (m < 1 || m > 12 || d < 1 || d > 31) return false;
    var dt = new Date(Date.UTC(y, m - 1, d));
    return dt.getUTCFullYear() === y && dt.getUTCMonth() === m - 1 && dt.getUTCDate() === d;
  }

  function buildSitemap(input) {
    input = input || {};
    var errors = [];
    var warnings = [];

    var domain = '';
    var domainRaw = trim(input.domain);
    if (domainRaw) {
      var du = parseHttpUrl(domainRaw);
      if (!du) errors.push('사이트 도메인을 https://example.com 형식으로 입력해 주세요.');
      else domain = (du.origin + du.pathname).replace(/\/+$/, '');
    }

    var seen = {};
    var urls = [];
    var skipped = 0;
    String(input.urls == null ? '' : input.urls).split(/\r?\n/).forEach(function (line) {
      var s = trim(line);
      if (!s || s.charAt(0) === '#') return;
      if (s.indexOf('//') === 0) {
        /* 프로토콜 상대 주소(//example.com/x)는 도메인에 붙이지 않고 https:// 로 해석한다 */
        s = 'https:' + s;
      }
      if (!/^[a-z][a-z0-9+.-]*:/i.test(s)) {
        if (!domain) { skipped++; return; }
        s = domain + (s.charAt(0) === '/' ? s : '/' + s);
      } else if (!/^https?:\/\//i.test(s)) {
        skipped++;
        return;
      }
      var u = parseHttpUrl(s);
      if (!u) { skipped++; return; }
      var href = u.href;
      if (seen[href]) return;
      seen[href] = true;
      urls.push(href);
    });

    if (skipped) warnings.push('형식이 맞지 않거나 도메인이 없어 제외한 줄이 ' + skipped + '개 있어요.');
    if (!urls.length) errors.push('URL을 한 줄에 하나씩 입력해 주세요. (/about.html 처럼 경로만 써도 됩니다)');

    var lastmod = trim(input.lastmod);
    if (lastmod && !isValidYmd(lastmod)) errors.push('lastmod는 올바른 날짜(YYYY-MM-DD)로 입력해 주세요.');

    var freq = trim(input.changefreq);
    if (freq && CHANGEFREQ.indexOf(freq) === -1) errors.push('changefreq 값이 올바르지 않아요.');

    var prio = trim(input.priority);
    if (prio) {
      var pn = Number(prio);
      if (!isFinite(pn) || pn < 0 || pn > 1) errors.push('priority는 0.0~1.0 사이 숫자로 입력해 주세요.');
      else prio = pn.toFixed(1);
    }

    if (errors.length) {
      return { ok: false, xml: '', count: 0, urls: urls, errors: errors, warnings: warnings };
    }

    var out = [];
    out.push('<?xml version="1.0" encoding="UTF-8"?>');
    out.push('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">');
    urls.forEach(function (href) {
      out.push('  <url>');
      out.push('    <loc>' + escapeXml(href) + '</loc>');
      if (lastmod) out.push('    <lastmod>' + lastmod + '</lastmod>');
      if (freq) out.push('    <changefreq>' + freq + '</changefreq>');
      if (prio) out.push('    <priority>' + prio + '</priority>');
      out.push('  </url>');
    });
    out.push('</urlset>');

    return { ok: true, xml: out.join('\n') + '\n', count: urls.length, urls: urls, errors: [], warnings: warnings };
  }

  /* ------------------------------------------------------------ 4. JSON-LD */

  function parseDaysOfWeek(raw) {
    var s = trim(raw).toLowerCase().replace(/[^a-z,-]/g, '');
    if (!s) return { ok: false, days: [] };
    var tokens = s.split(',');
    var picked = [];
    for (var i = 0; i < tokens.length; i++) {
      var t = tokens[i];
      if (!t) continue;
      var range = t.split('-');
      if (range.length === 2) {
        var a = DAY_ORDER.indexOf(range[0]);
        var b = DAY_ORDER.indexOf(range[1]);
        if (a === -1 || b === -1) return { ok: false, days: [] };
        if (a <= b) {
          for (var j = a; j <= b; j++) picked.push(DAY_ORDER[j]);
        } else {
          for (var k = a; k < 7; k++) picked.push(DAY_ORDER[k]);
          for (var m = 0; m <= b; m++) picked.push(DAY_ORDER[m]);
        }
      } else if (range.length === 1) {
        if (DAY_ORDER.indexOf(range[0]) === -1) return { ok: false, days: [] };
        picked.push(range[0]);
      } else {
        return { ok: false, days: [] };
      }
    }
    var out = [];
    picked.forEach(function (d) { if (out.indexOf(d) === -1) out.push(d); });
    if (!out.length) return { ok: false, days: [] };
    return { ok: true, days: out.map(function (d) { return 'https://schema.org/' + DAY_MAP[d]; }) };
  }

  function jsonLdScript(obj) {
    /* </script> 문자열이 코드 안에서 태그를 닫지 않도록 '/'를 JSON 이스케이프(\/)로 저장 */
    var json = JSON.stringify(obj, null, 2).replace(/<\//g, '<\\/');
    return { json: json, script: '<script type="application/ld+json">\n' + json + '\n</script>' };
  }

  function isIsoDate(s) { return /^\d{4}-\d{2}-\d{2}$/.test(s); }

  function buildJsonLd(type, data) {
    data = data || {};
    var errors = [];
    var warnings = [];
    var obj = null;

    if (type === 'faq') {
      var items = [];
      var skipped = 0;
      (data.items || []).forEach(function (it) {
        if (!it) return;
        var q = trim(it.q);
        var a = trim(it.a);
        if (!q && !a) return;
        if (!q || !a) { skipped++; return; }
        items.push({ '@type': 'Question', 'name': q, 'acceptedAnswer': { '@type': 'Answer', 'text': a } });
      });
      if (skipped) warnings.push('질문과 답이 모두 입력된 항목만 넣었어요 (' + skipped + '개 제외).');
      if (!items.length) errors.push('질문과 답을 한 쌍 이상 입력해 주세요.');
      else obj = { '@context': 'https://schema.org', '@type': 'FAQPage', 'mainEntity': items };
    } else if (type === 'article') {
      var headline = trim(data.headline);
      var description = trim(data.description);
      if (!headline) errors.push('글 제목(headline)을 입력해 주세요.');
      var pub = trim(data.datePublished);
      var mod = trim(data.dateModified);
      if (pub && !isIsoDate(pub)) errors.push('발행일은 YYYY-MM-DD 형식으로 입력해 주세요.');
      if (mod && !isIsoDate(mod)) errors.push('수정일은 YYYY-MM-DD 형식으로 입력해 주세요.');
      var aUrl = parseHttpUrl(data.url);
      if (trim(data.url) && !aUrl) warnings.push('글 URL 형식이 올바르지 않아 mainEntityOfPage에서 뺐어요.');
      var aImg = parseHttpUrl(data.image);
      if (trim(data.image) && !aImg) warnings.push('이미지 URL 형식이 올바르지 않아 image에서 뺐어요.');
      if (!errors.length) {
        obj = { '@context': 'https://schema.org', '@type': 'Article', 'headline': headline };
        if (description) obj.description = description;
        if (aImg) obj.image = [aImg.href];
        var author = trim(data.author);
        if (author) obj.author = { '@type': 'Person', 'name': author };
        var publisher = trim(data.publisher);
        if (publisher) obj.publisher = { '@type': 'Organization', 'name': publisher };
        if (pub) obj.datePublished = pub;
        if (mod || pub) obj.dateModified = mod || pub;
        if (aUrl) obj.mainEntityOfPage = { '@type': 'WebPage', '@id': aUrl.href };
      }
    } else if (type === 'local') {
      var name = trim(data.name);
      if (!name) errors.push('가게·매장 이름을 입력해 주세요.');
      var subtype = trim(data.subtype) || 'LocalBusiness';
      if (LOCAL_SUBTYPES.indexOf(subtype) === -1) subtype = 'LocalBusiness';
      if (!errors.length) {
        obj = { '@context': 'https://schema.org', '@type': subtype, 'name': name };
        if (trim(data.description)) obj.description = trim(data.description);
        var lUrl = parseHttpUrl(data.url);
        if (lUrl) obj.url = lUrl.href;
        var lImg = parseHttpUrl(data.image);
        if (lImg) obj.image = lImg.href;
        if (trim(data.telephone)) obj.telephone = trim(data.telephone);
        var street = trim(data.streetAddress);
        var locality = trim(data.addressLocality);
        var postal = trim(data.postalCode);
        if (street || locality || postal) {
          obj.address = { '@type': 'PostalAddress' };
          if (street) obj.address.streetAddress = street;
          if (locality) obj.address.addressLocality = locality;
          if (postal) obj.address.postalCode = postal;
          obj.address.addressCountry = 'KR';
        }
        if (trim(data.priceRange)) obj.priceRange = trim(data.priceRange);

        var specs = [];
        var skippedH = 0;
        (data.hours || []).forEach(function (h) {
          if (!h) return;
          var daysRaw = trim(h.days);
          var opens = trim(h.opens);
          var closes = trim(h.closes);
          if (!daysRaw && !opens && !closes) return;
          var parsed = parseDaysOfWeek(daysRaw);
          if (!parsed.ok || !/^\d{2}:\d{2}$/.test(opens) || !/^\d{2}:\d{2}$/.test(closes)) { skippedH++; return; }
          specs.push({
            '@type': 'OpeningHoursSpecification',
            'dayOfWeek': parsed.days,
            'opens': opens,
            'closes': closes
          });
        });
        if (skippedH) warnings.push('영업시간은 요일(Mo-Sa)·시작·종료가 모두 맞아야 넣어요 (' + skippedH + '개 제외).');
        if (specs.length) obj.openingHoursSpecification = specs;
      }
    } else {
      errors.push('JSON-LD 유형을 고르고 입력을 채워 주세요.');
    }

    if (errors.length || !obj) {
      return { ok: false, obj: null, json: '', script: '', errors: errors, warnings: warnings };
    }

    var built = jsonLdScript(obj);
    return { ok: true, obj: obj, json: built.json, script: built.script, errors: [], warnings: warnings };
  }

  /* ------------------------------------------------------------ export */

  global.SEOCore = {
    UTM_KEYS: UTM_KEYS,
    AI_BOTS: AI_BOTS,
    ROBOTS_PRESETS: ROBOTS_PRESETS,
    CHANGEFREQ: CHANGEFREQ,
    SERP_LIMITS: SERP_LIMITS,
    PX_PER_WEIGHT: PX_PER_WEIGHT,
    UTM_CSV_HEADER: UTM_CSV_HEADER,
    LOCAL_SUBTYPES: LOCAL_SUBTYPES,
    trim: trim,
    escapeHtmlAttr: escapeHtmlAttr,
    escapeHtmlText: escapeHtmlText,
    escapeXml: escapeXml,
    normalizeUrl: normalizeUrl,
    parseHttpUrl: parseHttpUrl,
    formatDateTime: formatDateTime,
    formatShortDateTime: formatShortDateTime,
    weightedWidth: weightedWidth,
    truncateByWeight: truncateByWeight,
    serpMetrics: serpMetrics,
    analyzeSerp: analyzeSerp,
    buildOgMeta: buildOgMeta,
    normalizeUtmValue: normalizeUtmValue,
    buildUtmUrl: buildUtmUrl,
    csvCell: csvCell,
    utmHistoryToCsv: utmHistoryToCsv,
    buildRobots: buildRobots,
    buildSitemap: buildSitemap,
    parseDaysOfWeek: parseDaysOfWeek,
    buildJsonLd: buildJsonLd
  };
})(typeof window !== 'undefined' ? window : this);
