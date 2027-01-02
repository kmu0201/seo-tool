#!/usr/bin/env python3
"""SEO·마케팅 도구 정적 검사 — 메타·SEO·3그룹 메뉴·FAQ/JSON-LD 일치·보안 위생·금지어."""
import html
import json
import pathlib
import re
import sys
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parents[1]
errors = []
checks = 0

SERVICES = [
    ("생활·금융 계산기", "https://calculator.modudot.com/"),
    ("계약·서류 점검", "https://doccheck.modudot.com/"),
    ("오늘 환율", "https://exchange.modudot.com/"),
    ("이미지 편집기", "https://imagetool.modudot.com/"),
    ("PDF 생성·편집기", "https://pdftool.modudot.com/"),
    ("엑셀·CSV 변환기", "https://sheettool.modudot.com/"),
    ("QR 생성기", "https://qrtool.modudot.com/"),
    ("SEO·마케팅 도구", "https://seotool.modudot.com/"),
    ("네트워크·보안 도구", "https://networktool.modudot.com/"),
]
GROUPS = [
    ("💰 생활·금융", ["생활·금융 계산기", "계약·서류 점검", "오늘 환율"]),
    ("📁 문서·이미지", ["이미지 편집기", "PDF 생성·편집기", "엑셀·CSV 변환기"]),
    ("💼 비즈니스", ["QR 생성기", "SEO·마케팅 도구", "네트워크·보안 도구"]),
]
FORBIDDEN = ["미니게임", "오늘뭐먹지", "사다리타기", "menu-roulette", "menupick", "룰렛", "돌림판"]


def check(cond, label):
    global checks
    checks += 1
    if cond:
        print("  ✓", label)
    else:
        errors.append(label)
        print("  ✗", label)


def norm(s):
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


def main():
    print("== 파일 · 도메인 메타 ==")
    required = ["index.html", "guide-seo-meta.html", "about.html", "privacy.html", "terms.html", "404.html",
                "styles.css", "core.js", "app.js", "pwa.js", "sw.js", "favicon.svg", "CNAME", "robots.txt",
                "sitemap.xml", "ads.txt", "_config.yml", "README.md",
                "icon-192.png", "icon-512.png", "icon-maskable-192.png", "icon-maskable-512.png", "apple-touch-icon.png"]
    for f in required:
        check((ROOT / f).is_file(), f"{f} 존재")
    cfg = (ROOT / "_config.yml").read_text(encoding="utf-8") if (ROOT / "_config.yml").is_file() else ""
    check("exclude:" in cfg and "tests" in cfg and "README.md" in cfg, "_config.yml: tests·README.md 배포 산출물 제외")
    check(not (ROOT / ".nojekyll").exists(), ".nojekyll 없음(Jekyll exclude 적용)")
    check((ROOT / "CNAME").read_text(encoding="utf-8").strip() == "seotool.modudot.com", "CNAME = seotool.modudot.com")
    check((ROOT / "ads.txt").read_text(encoding="utf-8").strip() == "google.com, pub-3354868182171200, DIRECT, f08c47fec0942fa0", "ads.txt 정확히 일치")
    robots = (ROOT / "robots.txt").read_text(encoding="utf-8")
    check("User-agent: *" in robots and "Allow: /" in robots and "Sitemap: https://seotool.modudot.com/sitemap.xml" in robots, "robots.txt 내용")
    st = ET.parse(ROOT / "sitemap.xml").getroot()
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    locs = [e.text.strip() for e in st.findall(".//s:loc", ns)]
    lastmods = [e.text.strip() for e in st.findall(".//s:lastmod", ns)]
    check(locs[0] == "https://seotool.modudot.com/" and lastmods[0] == "2026-12-28", "sitemap 첫 URL·lastmod 2026-12-28")
    check(len(locs) == 5, f"sitemap URL 5개 ({len(locs)})")
    check(all(u.startswith("https://seotool.modudot.com/") for u in locs), "sitemap 모든 URL이 seotool.modudot.com")
    check(all(m == "2026-12-28" for m in lastmods), "sitemap 모든 lastmod 2026-12-28")
    check("https://seotool.modudot.com/guide-seo-meta.html" in locs, "sitemap에 guide-seo-meta.html 포함")

    index = (ROOT / "index.html").read_text(encoding="utf-8")
    print("== index.html 메타·SEO·보안 위생 ==")
    check('<html lang="ko">' in index and 'name="viewport"' in index, "한국어 문서 + viewport")
    check('<link rel="canonical" href="https://seotool.modudot.com/">' in index, "canonical = https://seotool.modudot.com/")
    for prop in ["og:type", "og:site_name", "og:title", "og:description", "og:url", "og:image", "og:locale"]:
        check(f'property="{prop}"' in index, f"{prop} 메타 존재")
    check('property="og:url" content="https://seotool.modudot.com/"' in index, "og:url 일치")
    check('name="twitter:card"' in index, "twitter:card 메타")
    check(index.count('<meta name="naver-site-verification" content="481423a4185568b0d7a5be339b6b48d2d83a5405" />') == 1, "naver-site-verification 메타 정확히 1회")
    check("100% 브라우저 처리" in index, "상단 브라우저 처리 배지 문구")
    check(index.count("https://seotool.modudot.com/") >= 3, "도메인 메타 반영")
    check("pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-3354868182171200" in index, "AdSense 스크립트 포함")
    srcs = re.findall(r'<script[^>]+src="([^"]+)"', index)
    allowed = [s for s in srcs if s.startswith("https://pagead2.googlesyndication.com/") or s.startswith("./")]
    check(srcs == allowed, f"외부 스크립트는 AdSense뿐 ({srcs})")
    check("./core.js?v=11" in index and "./app.js?v=11" in index and "./pwa.js?v=11" in index, "로컬 core·app·pwa ?v=11 로드")
    check(not re.search(r'<link[^>]+rel="stylesheet"[^>]+href="https?://|href="https?://[^"]+"[^>]*rel="stylesheet"', index), "외부 CSS/CDN 링크 없음")
    check(not re.search(r'\son[a-z]+\s*=\s*"', index), "인라인 이벤트 핸들러 없음")

    print("== 5개 탭 · 핵심 입력 요소 ==")
    tab_btns = re.findall(r'class="tab-btn"[^>]*data-tab="([a-z]+)"', index)
    check(tab_btns == ["og", "utm", "robots", "jsonld", "serp"], f"탭 5개 순서 {tab_btns}")
    for t in ["og", "utm", "robots", "jsonld", "serp"]:
        check(f'id="panel-{t}"' in index, f"탭 패널 panel-{t} 존재")
    check('role="tablist"' in index and index.count('role="tabpanel"') == 5, "탭 접근성 역할")
    for eid in [
        "og-url", "og-title", "og-desc", "og-image", "og-site", "og-type", "og-code", "copy-og", "og-warnings",
        "pv-kakao-title", "pv-kakao-desc", "pv-kakao-domain", "pv-kakao-img", "pv-kakao-ph",
        "pv-slack-title", "pv-slack-desc", "pv-slack-site", "pv-slack-img",
        "pv-discord-title", "pv-discord-desc", "pv-discord-site", "pv-discord-img",
        "pv-gpc-title", "pv-gpc-desc", "pv-gpc-host", "pv-gmob-title", "pv-gmob-desc", "pv-gmob-host",
        "utm-url", "utm-source", "utm-medium", "utm-campaign", "utm-term", "utm-content", "utm-lower",
        "utm-source-chips", "utm-medium-chips", "utm-out", "copy-utm", "utm-save", "utm-copy-status",
        "utm-history-list", "utm-history-count", "utm-history-empty", "utm-history-clear", "utm-csv", "utm-warnings",
        "robots-sitemap", "robots-ai", "robots-rules", "robots-rule-add", "robots-out", "copy-robots", "dl-robots", "robots-warnings",
        "sitemap-domain", "sitemap-urls", "sitemap-lastmod", "sitemap-changefreq", "sitemap-priority",
        "sitemap-out", "sitemap-count", "copy-sitemap", "dl-sitemap", "sitemap-warnings",
        "faq-items", "faq-add", "jf-faq-panel", "jf-article-panel", "jf-local-panel",
        "art-headline", "art-desc", "art-author", "art-publisher", "art-published", "art-modified", "art-image", "art-url",
        "loc-type", "loc-name", "loc-desc", "loc-tel", "loc-url", "loc-street", "loc-locality", "loc-postal", "loc-price", "loc-image", "loc-hours", "loc-hour-add",
        "jsonld-out", "copy-jsonld", "jsonld-valid", "jsonld-warnings",
        "serp-title", "serp-desc", "serp-domain", "serp-title-stats", "serp-desc-stats", "serp-warnings",
        "serp-pv-googlePc", "serp-pv-googleMobile", "serp-pv-naverPc", "serp-pv-naverMobile",
    ]:
        check(f'id="{eid}"' in index, f"요소 #{eid} 존재")
    preset_vals = re.findall(r'name="robots-preset" value="([a-z]+)"', index)
    check(preset_vals == ["allow", "admin", "ai"], f"robots 프리셋 3종 {preset_vals}")
    jtype_vals = re.findall(r'name="jsonld-type" value="([a-z]+)"', index)
    check(jtype_vals == ["faq", "article", "local"], f"JSON-LD 유형 3종 {jtype_vals}")
    freq_opts = re.findall(r'<select id="sitemap-changefreq">(.*?)</select>', index, re.S)[0]
    check(all(v in freq_opts for v in ["weekly", "daily", "monthly", "yearly", "always", "hourly", "never"]), "sitemap changefreq 옵션")
    og_types = re.findall(r'<select id="og-type">(.*?)</select>', index, re.S)[0]
    check('value="website"' in og_types and 'value="article"' in og_types, "OG 유형 website/article")

    print("== 모든 HTML 페이지 공통 3그룹 메뉴·링크 위생 ==")
    html_files = sorted(ROOT.glob("*.html"))
    for f in html_files:
        text = f.read_text(encoding="utf-8")
        if f.name == "404.html":
            check('name="robots" content="noindex' in text, "404.html: noindex")
            continue
        for name, url in SERVICES:
            check(f'href="{url}"' in text, f"{f.name}: {url} 링크")
        menu = re.search(r'id="modudot-menu-life"[^>]*>(.*?)\n        </div>\n      </details>', text, re.S)
        check(bool(menu), f"{f.name}: 모두닷 서비스 메뉴 존재")
        if menu:
            menu_html = menu.group(1)
            titles = re.findall(r'class="modudot-menu-title"[^>]*>([^<>]+)</span>', menu_html)
            check(titles == [g[0] for g in GROUPS], f"{f.name}: 카테고리 제목 3개 {titles}")
            groups = re.findall(r'<div class="modudot-menu-group"[^>]*>(.*?)</div>', menu_html, re.S)
            check(len(groups) == 3, f"{f.name}: 메뉴 그룹 3개 ({len(groups)})")
            if len(groups) == 3:
                for (gname, expected), gh in zip(GROUPS, groups):
                    names = re.findall(r'>([^<>]+)</a>', gh)
                    check(names == expected, f"{f.name}: {gname} → {names}")
            names_all = re.findall(r'<a href="https://[^"]+"[^>]*>([^<>]+)</a>', menu_html)
            check(names_all == [n for n, _ in SERVICES], f"{f.name}: 전체 9개 서비스 순서 {names_all}")
            check(names_all[-1] == "네트워크·보안 도구", f"{f.name}: 네트워크·보안 도구 맨 끝 유지")
        check(text.count('<details class="nav-tools">') == 1, f"{f.name}: 전체 도구 드롭다운 1개만 유지")
        check(text.count('aria-current="page"') == (2 if f.name == 'guide-seo-meta.html' else 1) and 'href="https://seotool.modudot.com/" aria-current="page">SEO·마케팅 도구</a>' in text,
              f"{f.name}: 현재 페이지 SEO·마케팅 도구 표시")
        check('<a class="brand" href="https://modudot.com/" aria-label="모두닷 홈">' in text and '<span class="brand-mark" aria-hidden="true">m</span>' in text,
              f"{f.name}: 헤더 브랜드 m 모두닷 → modudot.com")
        hdr = re.search(r'<header class="site-header">.*?</header>', text, re.S).group(0)
        order = [hdr.index('class="pwa-install-btn" href="https://modudot.com/install"'), hdr.index('<details class="nav-tools">'),
                 hdr.index('href="./guide-seo-meta.html"'), hdr.index('href="https://modudot.com/about"')]
        check(order == sorted(order), f"{f.name}: 헤더 순서 설치 → 전체 도구 ▾ → 가이드 → 소개")
        check('class="pwa-install-btn" href="https://modudot.com/install"' in hdr and 'id="pwaInstallBtn"' not in hdr and 'id="pwaInstallTip"' not in hdr,
              f"{f.name}: 설치 링크는 항상 보이는 https://modudot.com/install 소프트링크(옛 숨김 버튼 제거)")
        check(hdr.count('<details class="nav-more">') == 1 and 'id="navMobileToggle"' in hdr and 'aria-controls="site-menu"' in hdr,
              f"{f.name}: 모바일 ≡ 시트(54px 1줄)")
        check('modudot-bar' not in text and 'modudot-toggle' not in text and 'class="modudot-brand"' not in text,
              f"{f.name}: 옛 2단 헤더(modudot-bar) 제거")
        for m in re.finditer(r'<a\b[^>]*target="_blank"[^>]*>', text):
            check('rel="noopener noreferrer"' in m.group(0), f"{f.name}: _blank 링크 rel=noopener noreferrer")
        check('rel="icon"' in text and 'lang="ko"' in text, f"{f.name}: lang·favicon")

    print("== guide-seo-meta.html 가이드 페이지 ==")
    guide_html = (ROOT / "guide-seo-meta.html").read_text(encoding="utf-8")
    check('<link rel="canonical" href="https://seotool.modudot.com/guide-seo-meta.html">' in guide_html, "guide canonical")
    check('property="og:url" content="https://seotool.modudot.com/guide-seo-meta.html"' in guide_html, "guide og:url 일치")
    check('property="og:type" content="article"' in guide_html, "guide og:type article")
    for prop in ["og:site_name", "og:title", "og:description", "og:locale", "og:image"]:
        check(f'property="{prop}"' in guide_html, f"guide {prop} 메타 존재")
    check('name="twitter:card"' in guide_html, "guide twitter:card 메타")
    check("pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-3354868182171200" in guide_html, "guide AdSense 스크립트 포함")
    guide_srcs = re.findall(r'<script[^>]+src="([^"]+)"', guide_html)
    guide_allowed = [s for s in guide_srcs if s.startswith("https://pagead2.googlesyndication.com/") or s.startswith("./")]
    check(guide_srcs == guide_allowed, f"guide 외부 스크립트는 AdSense뿐 ({guide_srcs})")
    check(not re.search(r'\son[a-z]+\s*=\s*"', guide_html), "guide 인라인 이벤트 핸들러 없음")
    check('href="./index.html#tool"' in guide_html, "guide → 도구 CTA 버튼")
    check('href="./guide-seo-meta.html"' in index, "index → guide-seo-meta.html 내부 링크")
    check("2026-12-28" in guide_html and "기준일 2026-12-28" in guide_html, "guide 기준일 2026-12-28")
    check("캐시" in guide_html and "og:image" in guide_html and "utm_source" in guide_html, "guide: 캐시·og:image·utm_source 내용")
    gld_scripts = re.findall(r'<script type="application/ld\+json">(.*?)</script>', guide_html, re.S)
    check(len(gld_scripts) == 1, "guide: JSON-LD 스크립트 1개")
    gld = json.loads(gld_scripts[0])
    ggraph = gld.get("@graph", [])
    gtypes = [x.get("@type") for x in ggraph]
    check("Article" in gtypes and "BreadcrumbList" in gtypes and "FAQPage" in gtypes, "guide: JSON-LD Article·BreadcrumbList·FAQPage")
    garticle = next(x for x in ggraph if x.get("@type") == "Article")
    check(garticle.get("datePublished") == "2026-12-28" and garticle.get("dateModified") == "2026-12-30", "guide: Article 날짜 2026-12-28 발행·2026-12-30 수정")
    gfaq = next(x for x in ggraph if x.get("@type") == "FAQPage")
    gqs = gfaq["mainEntity"]
    check(len(gqs) == 4, f"guide: FAQPage 질문 4개 ({len(gqs)})")
    check(all(q["acceptedAnswer"]["text"].strip() for q in gqs), "guide: 모든 FAQ 답변 비어 있지 않음")
    gvisible = re.findall(r'<details class="faq-item">\s*<summary>(.*?)</summary>\s*<div class="faq-a"><p>(.*?)</p></div>', guide_html, re.S)
    check(len(gvisible) == len(gqs), f"guide: 화면 FAQ 개수 == JSON-LD ({len(gvisible)}/{len(gqs)})")
    gmatch = True
    for (vq, va), lq in zip(gvisible, gqs):
        if norm(vq) != lq["name"].strip() or norm(va) != lq["acceptedAnswer"]["text"].strip():
            gmatch = False
            print("    불일치:", norm(vq)[:40], "|", lq["name"][:40])
    check(gmatch, "guide: 화면 FAQ 문구 == FAQPage JSON-LD 문구")
    gart = re.search(r'<article class="prose">.*?</article>', guide_html, re.S)
    gkorean = len(re.sub(r"\s+", "", norm(gart.group(0) if gart else "")))
    check(2500 <= gkorean <= 3500, f"guide: 본문 분량 {gkorean}자 (2,500~3,500)")

    print("== index FAQ · JSON-LD · 본문 분량 ==")
    ld_scripts = re.findall(r'<script type="application/ld\+json">(.*?)</script>', index, re.S)
    check(len(ld_scripts) == 1, "JSON-LD 스크립트 1개")
    ld = json.loads(ld_scripts[0])
    graph = ld.get("@graph", [])
    types = [g.get("@type") for g in graph]
    check("WebApplication" in types and "WebSite" in types and "FAQPage" in types, "JSON-LD WebApplication·WebSite·FAQPage")
    faq_ld = next(g for g in graph if g.get("@type") == "FAQPage")
    qs = faq_ld["mainEntity"]
    check(len(qs) >= 8, f"FAQPage 질문 {len(qs)}개")
    check(all(q["acceptedAnswer"]["text"].strip() for q in qs), "모든 FAQ 답변 비어 있지 않음")
    visible_q = re.findall(r'<details class="faq-item"(?: open)?>\s*<summary>(.*?)</summary>\s*<div class="faq-a"><p>(.*?)</p></div>', index, re.S)
    check(index.count('<details class="faq-item" open>') == 2 and index.count('<details class="more-fold" id="faq" open>') == 1,
          "FAQ 상위 2개 기본 open·FAQ 접힘 자체도 open(기본 노출 본문 확보)")
    check(len(visible_q) == len(qs), f"화면 FAQ 개수 == JSON-LD ({len(visible_q)}/{len(qs)})")
    match = True
    for (vq, va), lq in zip(visible_q, qs):
        if norm(vq) != lq["name"].strip() or norm(va) != lq["acceptedAnswer"]["text"].strip():
            match = False
            print("    불일치:", norm(vq)[:40], "|", lq["name"][:40])
    check(match, "화면 FAQ 문구 == FAQPage JSON-LD 문구")

    guide = re.search(r'<section class="section seo-more".*?</section>', index, re.S)
    content = norm(guide.group(0) if guide else "")
    korean_chars = len(re.sub(r"\s+", "", content))
    check(korean_chars >= 1500, f"가이드+FAQ 본문 분량 {korean_chars}자 (≥1,500)")
    check(index.count('<details class="more-fold"') == 2 and index.count('<details class="more-fold" id="faq"') == 1,
          "긴 글(가이드·FAQ)은 하단 접힘(details) 안에만 배치")
    check('class="guide-grid" id="guide"' in index, "index #guide 접힘 섹션")

    print("== JS 보안 위생 ==")
    core_js = (ROOT / "core.js").read_text(encoding="utf-8")
    app_js = (ROOT / "app.js").read_text(encoding="utf-8")
    for f, js in [("core.js", core_js), ("app.js", app_js)]:
        check(not re.search(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write", js), f"{f}: HTML 주입 API 미사용")
        check("eval(" not in js and "new Function" not in js, f"{f}: eval/new Function 없음")
        check("fetch(" not in js and "XMLHttpRequest" not in js and "sendBeacon" not in js, f"{f}: 파일 전송 API 없음")
    check("textContent" in app_js and "createElement" in app_js, "app.js: createElement + textContent 사용")
    check("sessionStorage" not in app_js and "sessionStorage" not in core_js, "sessionStorage 미사용")
    check("localStorage" not in core_js, "core.js: localStorage 미사용")
    check("localStorage" in app_js and "modudot-seotool-utm-history-v1" in app_js, "app.js: UTM 이력 localStorage 키")
    check("UTM_MAX = 20" in app_js, "app.js: UTM 이력 최대 20건")
    check("utmHistoryToCsv" in core_js and "csvCell" in core_js, "core.js: CSV 내보내기·셀 이스케이프")
    for needle, label in [
        ("og:title", "core.js: og:title 생성"),
        ("twitter:card", "core.js: twitter:card 생성"),
        ("canonical", "core.js: canonical 생성"),
        ("utm_source", "core.js: utm_source"),
        ("AI_BOTS", "core.js: AI 봇 차단 목록"),
        ("Sitemap: ", "core.js: Sitemap 줄"),
        ("urlset xmlns=\"http://www.sitemaps.org/schemas/sitemap/0.9\"", "core.js: sitemap urlset"),
        ("FAQPage", "core.js: FAQPage"),
        ("Article", "core.js: Article"),
        ("LocalBusiness", "core.js: LocalBusiness"),
        ("OpeningHoursSpecification", "core.js: 영업시간 스펙"),
        ("SERP_LIMITS", "core.js: SERP 한도표"),
        ("truncateByWeight", "core.js: 가중치 잘림 계산"),
        ("0x1100", "core.js: 한글 2배 가중치"),
    ]:
        check(needle in core_js, label)
    check("buildOgMeta" in core_js and "buildUtmUrl" in core_js and "buildRobots" in core_js and "buildSitemap" in core_js
          and "buildJsonLd" in core_js and "analyzeSerp" in core_js, "core.js: 6개 빌더 export")

    print("== 보조 페이지 정책 문구 ==")
    privacy = (ROOT / "privacy.html").read_text(encoding="utf-8")
    terms = (ROOT / "terms.html").read_text(encoding="utf-8")
    about = (ROOT / "about.html").read_text(encoding="utf-8")
    check("서버로 전송되거나 자체 서버에 저장되지 않습니다" in privacy and "Google AdSense" in privacy, "privacy: 미전송·AdSense 안내")
    check("localStorage" in privacy and "최대 20건" in privacy and "초기화" in privacy, "privacy: UTM 이력 localStorage 안내")
    check("면책" in terms and "고의 또는 중대한 과실" in terms and "contact@modudot.com" in terms, "terms: 면책·문의 안내")
    check("seo-tool" in about and "contact@modudot.com" in about and "JSON-LD" in about, "about: 저장소·문의·기능 안내")
    for f in [about, privacy, terms, guide_html]:
        check("contact@modudot.com" in f, "공개 문의 메일 contact@modudot.com")
    idx_fb = re.search(r'<div class="wrap footer-bottom">(.*?)</div>', index, re.S)
    check(bool(idx_fb) and '<a href="mailto:contact@modudot.com">contact@modudot.com</a>' in idx_fb.group(1),
          "index 푸터에 문의 메일 링크 mailto:contact@modudot.com")

    print("== 광고 슬롯 사전 예약 · 최종 검토일 · 문맥 상호 링크 ==")
    content_pages = ["index.html", "guide-seo-meta.html"]
    policy_pages = ["about.html", "privacy.html", "terms.html"]
    context_links = [
        ("https://qrtool.modudot.com/", "QR 코드 생성기"),
        ("https://networktool.modudot.com/phishing-check.html", "피싱 문자·의심 링크 진단기"),
    ]
    for pname in content_pages:
        txt = (ROOT / pname).read_text(encoding="utf-8")
        slots = re.findall(r'<div class="ad-slot" data-ad-slot="([a-z0-9-]+)" aria-hidden="true"></div>', txt)
        prefix = "index" if pname == "index.html" else "guide-seo-meta"
        expect = {f"{prefix}-top", f"{prefix}-after-result", f"{prefix}-bottom"} if pname == "index.html" else {f"{prefix}-top", f"{prefix}-bottom"}
        check(len(slots) == len(expect) and set(slots) == expect, f"{pname}: 표준 .ad-slot {len(expect)}개 {sorted(slots)}")
        check(txt.count('<div class="ad-slot"') == len(slots), f"{pname}: .ad-slot 이 모두 빈 사전 예약 컨테이너")
        if pname == "index.html":
            ar = txt.index('data-ad-slot="index-after-result"')
            check(txt.index('id="tool"') < txt.index('</section>', txt.index('id="tool"')) < ar < txt.index('class="section seo-more"'),
                  "index: after-result 슬롯이 도구 섹션 뒤·가이드(접힘) 앞")
        else:
            check(txt.index('id="main"') < txt.index('data-ad-slot="guide-seo-meta-top"') < txt.index('<article class="prose">'), "guide: top 슬롯이 본문 앞")
            check(txt.index('</article>') < txt.index('data-ad-slot="guide-seo-meta-bottom"') < txt.index('</main>'), "guide: bottom 슬롯이 본문 뒤")
        for href, label in context_links:
            check(f'href="{href}"' in txt and f'>{label}</a>' in txt, f"{pname}: 문맥 상호 링크 {label}")
        check(txt.count('class="context-links"') == 1 and 'class="context-links-title">함께 쓰면 좋은 도구<' in txt, f"{pname}: 문맥 상호 링크 1줄 카드 1개")
        check("최종 검토일 2027-01-02" in txt and "© 2027 모두닷." in txt and "© 2026" not in txt, f"{pname}: © 2027 · 최종 검토일 2027-01-02")
        check("?v=10" not in txt and "?v=11" in txt, f"{pname}: ?v=11 캐시 버스팅")
    for pname in policy_pages:
        txt = (ROOT / pname).read_text(encoding="utf-8")
        check('class="ad-slot"' not in txt, f"{pname}: 정책 페이지 광고 슬롯 0개")
        check("최종 검토일 2027-01-02" in txt and "© 2027 모두닷." in txt and "© 2026" not in txt, f"{pname}: © 2027 · 최종 검토일 2027-01-02")
    css_ad = (ROOT / "styles.css").read_text(encoding="utf-8")
    check(".ad-slot { margin: 26px 0; }" in css_ad and ".ad-slot:empty { display: none; }" in css_ad, "CSS: .ad-slot 여백 26px · 빈 슬롯 완전 숨김")
    ad_i = css_ad.find(".ad-slot:not(:empty) {")
    ad_block = css_ad[ad_i:ad_i + 700]
    check(ad_i != -1 and "min-height: 90px;" in ad_block and 'content: "광고";' in css_ad, "CSS: 승인 후 광고 삽입 시 min-height 90px · 상단 광고 라벨")
    check("@media print { .ad-slot { display: none !important; } }" in css_ad, "CSS: 인쇄 시 광고 슬롯 숨김")
    check(".context-links {" in css_ad and ".context-links a {" in css_ad, "CSS: 문맥 상호 링크 카드")

    print("== PWA (오프라인 캐시 · 개별 앱 설치 UI 없음) ==")
    check(not (ROOT / "manifest.json").exists(), "PWA: 개별 manifest.json 없음")
    sw_js = (ROOT / "sw.js").read_text(encoding="utf-8")
    check("const VERSION = 'v11';" in sw_js, "PWA sw.js: VERSION v11")
    check("const CACHE = 'modudot-seotool-' + VERSION;" in sw_js, "PWA sw.js: 캐시 이름 modudot-seotool-")
    pwa_core = re.findall(r"'\./[^']*'", sw_js.split("const CORE = [")[1].split("];")[0])
    check(len(pwa_core) >= 12 and all(c == "'./'" or (ROOT / c.strip("'").split("?")[0].lstrip("./")).exists() for c in pwa_core),
          f"PWA sw.js: 프리캐시 CORE {len(pwa_core)}개 모두 로컬 파일 존재")
    check("'./guide-seo-meta.html'" in pwa_core and "'./core.js?v=11'" in pwa_core and "'./app.js?v=11'" in pwa_core, "PWA sw.js: CORE에 가이드·core·app(?v=11) 포함")
    check("'./styles.css?v=11'" in pwa_core and "'./pwa.js?v=11'" in pwa_core, "PWA sw.js: CORE CSS·JS ?v=11 버전 일치")
    check("request.destination === 'style'" in sw_js and "request.destination === 'script'" in sw_js and "isCode" in sw_js,
          "PWA sw.js: CSS·JS network-first")
    check("manifest.json" not in sw_js, "PWA sw.js: manifest.json 없음")
    check("skipWaiting" in sw_js and "clients.claim" in sw_js and "caches.delete" in sw_js, "PWA sw.js: skipWaiting·clients.claim·옛 캐시 삭제")
    pwa_js = (ROOT / "pwa.js").read_text(encoding="utf-8")
    check("serviceWorker.register" in pwa_js and "sw.js" in pwa_js and "innerHTML" not in pwa_js, "PWA pwa.js: 서비스 워커 등록 전용")
    check("navMobileToggle" in pwa_js and "https://modudot.com/install" in pwa_js
          and "pwaInstallBtn" not in pwa_js and "beforeinstallprompt" not in pwa_js and "pwa-install-bar" not in pwa_js,
          "PWA pwa.js: 모바일 메뉴 로직 · 옛 설치 버튼/팝업 로직 제거(설치 링크는 /install)")
    for pname in ["index.html", "guide-seo-meta.html", "about.html", "privacy.html", "terms.html"]:
        body = (ROOT / pname).read_text(encoding="utf-8")
        check(not ('rel="manifest"' in body or 'apple-mobile-web-app' in body or 'pwa-install-bar' in body),
              f"PWA {pname}: 개별 manifest·설치 바 없음")
        check(body.count('class="pwa-install-btn" href="https://modudot.com/install"') == 1
              and 'id="pwaInstallBtn"' not in body and 'id="pwaInstallTip"' not in body,
              f"PWA {pname}: 헤더 설치 링크 1개(/install)·옛 숨김 버튼/안내 패널 제거")
        check('<link rel="apple-touch-icon" href="./apple-touch-icon.png">' in body
              and '<script src="./pwa.js?v=11" defer></script>' in body,
              f"PWA {pname}: apple 아이콘·pwa.js 연결")

    # 통일 헤더: 모두닷 홈과 같은 유리 네이비 1줄 (기존 2단 헤더 제거)
    css = (ROOT / "styles.css").read_text(encoding="utf-8")
    hs = css.index(".site-header {")
    he = css.index(".brand-text {", hs)
    head_css = css[hs:he]
    check(all(need in head_css for need in ["background: rgba(11, 37, 69, 0.92);", "backdrop-filter: saturate(140%) blur(14px);",
                                             "border-bottom: 1px solid rgba(255, 255, 255, 0.10);", "min-height: 60px;"]),
          "통일 헤더: 유리 네이비 rgba(11,37,69,.92) · blur(14px) · hairline · 60px")
    check(".header-inner { min-height: 54px;" in css and ".site-nav a.nav-link { display: none; }" in css,
          "모바일 헤더 54px · 가이드/소개 숨김 · ≡ 시트")
    check(".modudot-bar" not in css and ".modudot-toggle" not in css and "modudot-bar" not in css,
          "옛 2단 헤더 CSS 제거")
    check("radial-gradient" not in css and "linear-gradient(180deg" not in css and "linear-gradient(160deg" not in css,
          "히어로·버튼 그라데이션 제거")
    check(".hero {\n  background: #0b2545;" in css and ".page-head {\n  background: #0b2545;" in css,
          "히어로·페이지 상단 단색 #0b2545")
    check(".nav-menu {" in css and ".modudot-menu-group {" in css and ".modudot-menu-title {" in css and "min-width: 224px" in css,
          "전체 도구 3그룹 드롭다운(.modudot-menu-group·.modudot-menu-title)")
    check(".pwa-install-btn {" in css and "height: 32px" in css and "text-decoration: none;" in css and ".pwa-install-tip {" not in css,
          "설치 링크 32px 유리 hairline · 밑줄 없음 · 옛 안내 패널 CSS 제거")
    check("#tool, #guide, #faq { scroll-margin-top: 76px; }" in css, "앵커 섹션 scroll-margin-top 76px")
    old_year = [f.name for f in list(ROOT.glob("*.html")) if '© 2026' in f.read_text(encoding="utf-8")]
    check(not old_year, f"© 2026 잔존 없음 {old_year}")
    check(all('© 2027' in (ROOT / p).read_text(encoding='utf-8') for p in ['index.html', 'guide-seo-meta.html', 'about.html', 'privacy.html', 'terms.html']), "© 2027 모든 페이지")
    check(".nav-mobile-toggle {" in css and ".nav-more-menu {" in css and "min-height: 54px;" in css, "모바일 ≡ 시트 스타일")

    print("== 금지어 0건 (미니게임 흔적 · 개인 이메일) ==")
    scan_files = [p for p in ROOT.rglob("*") if p.is_file() and ".git" not in p.parts and "tests" not in p.parts and p.suffix in
                  {".html", ".css", ".js", ".md", ".txt", ".xml", ".py", ".svg"}]
    for word in FORBIDDEN:
        hits = []
        for p in scan_files:
            try:
                txt = p.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            if word in txt:
                hits.append(str(p.relative_to(ROOT)))
        check(not hits, f"금지어 '{word}' 0건 ({hits[:3]})")
    email_hits = []
    for p in scan_files:
        try:
            txt = p.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        if re.search(r"[A-Za-z0-9._%+-]+@naver\.com", txt):
            email_hits.append(str(p.relative_to(ROOT)))
    check(not email_hits, f"개인 이메일(@naver.com) 0건 ({email_hits[:3]})")

    print(f"\n결과: {checks - len(errors)}/{checks} 통과")
    if errors:
        for e in errors:
            print(" -", e)
        sys.exit(1)


if __name__ == "__main__":
    main()
