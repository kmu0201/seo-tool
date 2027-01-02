#!/usr/bin/env python3
"""로컬 HTTP 서버 + Playwright(Chromium)로 SEO·마케팅 도구 전체 동작을 검증한다.

- 3그룹 9개 서비스 드롭다운(딥 네이비 rgb(11, 37, 69), 34px)과 5개 탭
- OG 미리보기: 카카오톡·슬랙·디스코드·구글(PC/모바일) 카드, 메타태그 HTML 이스케이프
- UTM 빌더: 프리셋 칩·소문자·공백 하이픈·기존 utm 정리, 이력(localStorage, 최대 20건)·초기화·CSV 다운로드
- robots.txt·sitemap.xml: 프리셋 3종·AI 봇·경로 규칙, XML 파싱, 복사·다운로드
- JSON-LD: FAQPage·Article·LocalBusiness 동적 항목, JSON.parse 유효성, 스크립트 탈출 방지
- SERP: 한글 2배 가중 가중치·잘림 경계(구글/네이버 PC·모바일)
- 데스크톱 1280px · 모바일 390px/320px 가로 넘침 0, 모바일 탭 1줄(≤88px)·첫 입력 ≤650px
- 콘솔 오류 0, 외부 요청은 광고 도메인과 미리보기 이미지뿐

실행:
  PLAYWRIGHT_BROWSERS_PATH=/workspace/.cache/ms-playwright \\
  LD_LIBRARY_PATH=/workspace/.browser-libs/usr/lib/x86_64-linux-gnu \\
  python3 tests/browser-check.py
"""
import json
import os
import pathlib
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.parse
import xml.etree.ElementTree as ET

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parents[1]
TMP = pathlib.Path(tempfile.mkdtemp(prefix="seotool-test-"))
VERIFY = pathlib.Path(os.environ.get("VERIFY_DIR", "/workspace/modudot-verify"))
VERIFY.mkdir(parents=True, exist_ok=True)

errors = []
console_errors = []
blocked_external = []
checks = 0

SERVICE_NAMES = ["생활·금융 계산기", "계약·서류 점검", "오늘 환율", "이미지 편집기", "PDF 생성·편집기", "엑셀·CSV 변환기", "QR 생성기", "SEO·마케팅 도구", "네트워크·보안 도구"]
SERVICE_URLS = ["https://calculator.modudot.com/", "https://doccheck.modudot.com/", "https://exchange.modudot.com/",
                "https://imagetool.modudot.com/", "https://pdftool.modudot.com/",
                "https://sheettool.modudot.com/", "https://qrtool.modudot.com/", "https://seotool.modudot.com/",
                "https://networktool.modudot.com/"]
GROUP_TITLES = ["💰 생활·금융", "📁 문서·이미지", "💼 비즈니스"]


def check(cond, label):
    global checks
    checks += 1
    if cond:
        print("  ✓", label)
    else:
        errors.append(label)
        print("  ✗", label)


# ------------------------------------------------------------------ helpers

def start_server():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    proc = subprocess.Popen(
        [sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1", "--directory", str(ROOT)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    deadline = time.time() + 10
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.3):
                break
        except OSError:
            time.sleep(0.1)
    return proc, f"http://127.0.0.1:{port}"


def attach(page, tag):
    page.on("pageerror", lambda exc: console_errors.append(f"[{tag}] pageerror: {exc}"))
    page.on("console", lambda msg: console_errors.append(f"[{tag}] console.{msg.type}: {msg.text}")
            if msg.type == "error" and "ERR_FAILED" not in msg.text and "status of 404" not in msg.text else None)


def make_router(base):
    def route(r):
        url = r.request.url
        if url.startswith(base):
            r.continue_()
        else:
            blocked_external.append(url)
            r.abort()
    return route


def wait_all_states(page, timeout=8000):
    page.wait_for_function(
        """() => {
            const d = document.documentElement.dataset;
            const done = v => v === 'ok' || v === 'empty';
            return done(d.ogState) && done(d.utmState) && d.robotsState === 'ok'
                && done(d.sitemapState) && done(d.jsonldState) && d.serpState === 'ok';
        }""", timeout=timeout)


def clipboard_text(page):
    return page.evaluate("async () => { try { return await navigator.clipboard.readText(); } catch (e) { return null; } }")


def click_download(page, selector, tag):
    with page.expect_download(timeout=15000) as dl:
        page.click(selector)
    item = dl.value
    name = item.suggested_filename
    path = TMP / f"{tag}-{name}"
    item.save_as(str(path))
    return name, path


def extract_jsonld(script_text):
    m = re.match(r'\s*<script type="application/ld\+json">\s*(.*?)\s*</script>\s*$', script_text, re.S)
    return m.group(1) if m else None


def parse_xml_locs(text):
    root = ET.fromstring(text)
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    return {
        "locs": [e.text for e in root.findall(".//s:loc", ns)],
        "lastmods": [e.text for e in root.findall(".//s:lastmod", ns)],
        "freqs": [e.text for e in root.findall(".//s:changefreq", ns)],
        "prios": [e.text for e in root.findall(".//s:priority", ns)],
    }


def overflow_ok(page):
    d = page.evaluate("() => ({doc: document.documentElement.scrollWidth, body: document.body.scrollWidth, w: window.innerWidth})")
    return d, d["doc"] <= d["w"] and d["body"] <= d["w"]


def set_value(page, selector, value):
    page.evaluate(
        """([sel, v]) => {
            const el = document.querySelector(sel);
            el.value = v;
            el.dispatchEvent(new Event('input', { bubbles: true }));
            el.dispatchEvent(new Event('change', { bubbles: true }));
        }""", [selector, value])


def wait_state(page, key, value, timeout=6000):
    page.wait_for_function("([k, v]) => document.documentElement.dataset[k] === v", arg=[key, value], timeout=timeout)


# ------------------------------------------------------------------ main

def main():
    proc, base = start_server()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=["--no-sandbox"])

            # ================= 데스크톱 1280×900 =================
            ctx = browser.new_context(viewport={"width": 1280, "height": 900}, locale="ko-KR",
                                      accept_downloads=True,
                                      permissions=["clipboard-read", "clipboard-write"])
            page = ctx.new_page()
            attach(page, "desktop")
            page.route("**/*", make_router(base))
            page.goto(f"{base}/index.html", wait_until="load")
            wait_all_states(page)

            print("== 1. 첫 화면 · 3그룹 9개 서비스 메뉴 · 5개 탭 ==")
            check("SEO·마케팅 도구" in page.title(), f"title에 SEO·마케팅 도구 포함 ({page.title()[:40]}…)")
            check("100% 브라우저 처리" in page.locator(".trust-badge").inner_text(), "상단 브라우저 처리 배지 문구")
            hdr = page.evaluate("""() => {
                const h = document.querySelector('.site-header');
                const cs = getComputedStyle(h);
                const r = h.getBoundingClientRect();
                const nav = document.querySelector('.site-nav');
                const seq = [];
                Array.from(nav.children).forEach(el => {
                    if (el.classList.contains('pwa-install-btn')) seq.push('설치');
                    else if (el.classList.contains('nav-tools')) seq.push('전체 도구');
                    else if (el.classList.contains('nav-link')) seq.push(el.textContent.trim());
                });
                const links = Array.from(nav.querySelectorAll('a.nav-link'));
                return {
                    height: Math.round(r.height), bg: cs.backgroundColor, blur: cs.backdropFilter || cs.webkitBackdropFilter,
                    border: cs.borderBottomWidth + ' ' + cs.borderBottomColor, seq,
                    brand: document.querySelector('header .brand').getAttribute('href'),
                    brandText: document.querySelector('header .brand').innerText.replace(/\s+/g, ''),
                    guideHref: links[0] ? links[0].getAttribute('href') : '', aboutHref: links[1] ? links[1].getAttribute('href') : '',
                    installHref: document.querySelector('header .pwa-install-btn').getAttribute('href'),
                    installVisible: document.querySelector('header .pwa-install-btn').offsetParent !== null,
                    installBox: (() => { const b = document.querySelector('header .pwa-install-btn').getBoundingClientRect(); return [Math.round(b.width), Math.round(b.height)]; })(),
                    oldInstallBtn: !!document.getElementById('pwaInstallBtn') || !!document.getElementById('pwaInstallTip'),
                    modudotBar: !!document.querySelector('.modudot-bar'),
                    oneLine: Array.from(nav.children).filter(e => e.offsetParent !== null).every(e => { const b = e.getBoundingClientRect(); return Math.abs((b.top + b.height / 2) - (r.top + r.height / 2)) < 2; }),
                };
            }""")
            check(hdr["height"] <= 61 and hdr["oneLine"] and not hdr["modudotBar"], f"데스크톱 헤더 1줄 60px ({hdr['height']}) · 옛 2단 바 없음")
            check(hdr["bg"] == "rgba(11, 37, 69, 0.92)" and "blur(14px)" in hdr["blur"] and hdr["border"].startswith("1px"), f"유리 네이비 헤더 토큰 {hdr['bg']} · {hdr['blur']} · {hdr['border']}")
            check(hdr["seq"] == ["설치", "전체 도구", "가이드", "소개"], f"헤더 순서 설치 → 전체 도구 ▾ → 가이드 → 소개 {hdr['seq']}")
            check(hdr["brand"] == "https://modudot.com/" and hdr["brandText"] == "m모두닷" and hdr["guideHref"] == "./guide-seo-meta.html" and hdr["aboutHref"] == "https://modudot.com/about", "헤더 브랜드 m 모두닷·가이드·소개 링크")
            check(hdr["installHref"] == "https://modudot.com/install" and hdr["installVisible"] and not hdr["oldInstallBtn"] and hdr["installBox"][1] == 32,
                  f"항상 보이는 설치 링크 → https://modudot.com/install 32px {hdr['installBox']} (옛 숨김 버튼 잔존 {hdr['oldInstallBtn']})")
            toggle = page.locator(".nav-tools > summary")
            toggle.click()
            check(page.locator("#modudot-menu-life").is_visible(), "모두닷 서비스 드롭다운 열림")
            titles = page.locator("#modudot-menu-life .modudot-menu-title").all_inner_texts()
            check(titles == GROUP_TITLES, f"카테고리 제목 3개 순서 {titles}")
            group_links = page.evaluate("""() => Array.from(document.querySelectorAll('#modudot-menu-life .modudot-menu-group')).map(g => Array.from(g.querySelectorAll('a')).map(a => [a.textContent.trim(), a.getAttribute('href')]))""")
            check(group_links == [
                [["생활·금융 계산기", "https://calculator.modudot.com/"], ["계약·서류 점검", "https://doccheck.modudot.com/"], ["오늘 환율", "https://exchange.modudot.com/"]],
                [["이미지 편집기", "https://imagetool.modudot.com/"], ["PDF 생성·편집기", "https://pdftool.modudot.com/"], ["엑셀·CSV 변환기", "https://sheettool.modudot.com/"]],
                [["QR 생성기", "https://qrtool.modudot.com/"], ["SEO·마케팅 도구", "https://seotool.modudot.com/"], ["네트워크·보안 도구", "https://networktool.modudot.com/"]],
            ], f"3그룹 9개 서비스 링크 구조 {[(g[0][0], len(g)) for g in group_links]}")
            check(page.locator("#modudot-menu-life a:visible").count() == 9, "열린 드롭다운에 9개 항목 표시")
            check(page.locator('#modudot-menu-life a[aria-current="page"]').text_content().strip() == "SEO·마케팅 도구", "현재 페이지 SEO·마케팅 도구 표시")
            check(page.locator("#modudot-menu-life a").last.text_content().strip() == "네트워크·보안 도구", "네트워크·보안 도구 맨 끝 유지")
            page.keyboard.press("Escape")
            check(not page.locator("#modudot-menu-life").is_visible(), "Escape로 드롭다운 닫힘")
            toggle.click()
            page.mouse.click(640, 600)
            check(not page.locator("#modudot-menu-life").is_visible(), "바깥 클릭으로 드롭다운 닫힘")

            tabs = page.locator(".tab-btn")
            check(tabs.count() == 5, "도구 탭 5개")
            check(page.locator('.tab-btn[aria-selected="true"]').inner_text().strip() == "OG 미리보기" and page.locator('.tab-btn[aria-selected="true"] svg.tab-ico').count() == 1, "기본 활성 탭 OG 미리보기(라인 SVG 아이콘)")
            check(page.locator("#panel-og").is_visible() and page.locator("#panel-utm").is_hidden(), "OG 패널만 표시")
            ov, ok = overflow_ok(page)
            check(ok, f"데스크톱 1280px 가로 넘침 0 ({ov})")
            page.screenshot(path=str(VERIFY / "seotool-desktop.png"))

            print("== 2. 순수 함수 코어 (SEOCore) ==")
            core = page.evaluate(
                """() => {
                    const C = window.SEOCore;
                    const r = {};
                    r.wKo = C.weightedWidth('안녕');
                    r.wAscii = C.weightedWidth('ab');
                    r.wMix = C.weightedWidth('a가 1');
                    r.trNo = C.truncateByWeight('가'.repeat(10), 60);
                    r.trYes = C.truncateByWeight('가'.repeat(40), 60);
                    r.trAscii = C.truncateByWeight('a'.repeat(200), 160);
                    const short = C.analyzeSerp('짧은 제목', '짧은 설명');
                    const long = C.analyzeSerp('가'.repeat(40), 'a'.repeat(200));
                    r.shortLevels = short.platforms.map(p => p.level);
                    r.longLevels = long.platforms.map(p => p.level);
                    r.platKeys = long.platforms.map(p => p.key);
                    r.platLimits = long.platforms.map(p => [p.titleLimit, p.descLimit]);
                    r.longPcTitle = long.platforms[0].title.shown;
                    r.longPcDesc = long.platforms[0].desc.shown;
                    r.longWarnCount = long.warnings.length;
                    r.statsShort = short.title;

                    const og = C.buildOgMeta({url: 'example.com/a?b=1&c=2', title: 'A "B" <C> & D', description: '설명 "인용" & <태그>', image: 'https://example.com/og.png', siteName: '사이트', type: 'article'});
                    r.og = og;
                    const ogNoImg = C.buildOgMeta({url: 'https://example.com/', title: '제목', description: '', image: ''});
                    r.ogNoImg = ogNoImg;
                    const ogBad = C.buildOgMeta({url: '', title: ''});
                    r.ogBad = ogBad;

                    const utm = C.buildUtmUrl('https://example.com/page?x=1&utm_source=old#top',
                        {source: ' Instagram ', medium: 'Social Media', campaign: '봄 세일', term: '', content: ''}, {lowercase: true});
                    r.utm = utm;
                    const utmKeepCase = C.buildUtmUrl('example.com/p', {source: 'Insta', medium: 'Social'}, {lowercase: false});
                    r.utmKeepCase = utmKeepCase;
                    r.utmBad = C.buildUtmUrl('not a url', {source: 'x'});
                    r.utmEmpty = C.buildUtmUrl('https://example.com/', {});
                    r.csv = C.utmHistoryToCsv([{url: 'https://e.com/?utm_source=x', params: {utm_source: 'x', utm_medium: 'y', utm_campaign: '=SUM(A1)', utm_term: 'a,b', utm_content: 'q"t'}, createdAt: '2026-12-28T00:00:00.000Z'}]);

                    r.robotsAllow = C.buildRobots({preset: 'allow', sitemapUrl: 'example.com', aiBlock: false, rules: []});
                    r.robotsAdmin = C.buildRobots({preset: 'admin', sitemapUrl: '', aiBlock: false, rules: [{action: 'Allow', path: 'blog/'}, {action: 'Disallow', path: '/admin/'}]});
                    r.robotsAi = C.buildRobots({preset: 'ai', sitemapUrl: 'https://example.com/custom-sitemap.xml', aiBlock: false, rules: []});
                    r.robotsAiCheck = C.buildRobots({preset: 'allow', sitemapUrl: '', aiBlock: true, rules: []});

                    r.sitemap = C.buildSitemap({domain: 'example.com', urls: '/\\n/about\\n/blog/post-1\\n/\\nhttps://other.com/x\\n# 주석', lastmod: '2026-12-29', changefreq: 'daily', priority: '0.9'});
                    r.sitemapBadDate = C.buildSitemap({domain: 'example.com', urls: '/', lastmod: '2026/12/29', changefreq: 'weekly', priority: '0.8'});
                    r.sitemapNoDomain = C.buildSitemap({domain: '', urls: '/a\\nhttps://other.com/x', lastmod: '', changefreq: '', priority: ''});
                    r.sitemapEmpty = C.buildSitemap({domain: 'example.com', urls: '', lastmod: '', changefreq: '', priority: ''});

                    r.faq = C.buildJsonLd('faq', {items: [{q: '질문1', a: '답1'}, {q: '질문2', a: ''}, {q: '질문3', a: '답3'}]});
                    r.faqEmpty = C.buildJsonLd('faq', {items: [{q: '', a: ''}]});
                    r.faqEscape = C.buildJsonLd('faq', {items: [{q: '</script><script>alert(1)</script>', a: 'ok'}]});
                    r.article = C.buildJsonLd('article', {headline: '글 제목', description: '요약', author: '홍길동', publisher: '모두닷', datePublished: '2026-12-28', dateModified: '', image: 'https://example.com/i.png', url: 'https://example.com/post'});
                    r.articleEmpty = C.buildJsonLd('article', {headline: ''});
                    r.local = C.buildJsonLd('local', {subtype: 'Restaurant', name: '모두닷 카페', description: '카페', url: 'https://example.com', telephone: '042-000-0000', streetAddress: '둔산로 100', addressLocality: '대전 서구', postalCode: '35200', priceRange: '₩₩', hours: [{days: 'Mo-Sa', opens: '09:00', closes: '18:00'}, {days: 'su', opens: '10:00', closes: '15:00'}]});
                    r.localEmpty = C.buildJsonLd('local', {name: ''});
                    r.days = C.parseDaysOfWeek('Mo-Sa');
                    r.daysWrap = C.parseDaysOfWeek('Fr-Mo');
                    r.daysBad = C.parseDaysOfWeek('xx');
                    return r;
                }"""
            )
            check(core["wKo"] == 4, f"한글 가중치 2배 (안녕=4) → {core['wKo']}")
            check(core["wAscii"] == 2 and core["wMix"] == 5, f"영문 1 · 한글 2+공백 1 (a가 1=5) → {core['wMix']}")
            check(core["trNo"]["truncated"] is False and core["trNo"]["text"] == "가" * 10, "한도 이내면 잘리지 않음")
            check(core["trYes"]["truncated"] is True and core["trYes"]["text"] == "가" * 29 + "…", f"가중치 60에서 한글 29자+… ({core['trYes']['text'][-4:]})")
            check(core["trAscii"]["text"] == "a" * 159 + "…", f"가중치 160에서 영문 159자+… ({len(core['trAscii']['text'])})")
            check(core["shortLevels"] == ["ok", "ok", "ok", "ok"], f"짧은 제목·설명은 4개 화면 모두 여유 (ok) {core['shortLevels']}")
            check(core["longLevels"] == ["over", "over", "over", "over"], f"긴 제목·설명은 4개 화면 모두 잘림 (over) {core['longLevels']}")
            check(core["platKeys"] == ["googlePc", "googleMobile", "naverPc", "naverMobile"], "SERP 4개 화면 키")
            check(core["platLimits"] == [[60, 160], [78, 125], [60, 150], [50, 100]], f"SERP 한도표 {core['platLimits']}")
            check(core["longPcTitle"] == "가" * 29 + "…" and core["longPcDesc"] == "a" * 159 + "…", "구글 PC 잘림 지점 미리보기")
            check(core["longWarnCount"] >= 4, f"잘림 경고 메시지 {core['longWarnCount']}개")
            check(core["statsShort"]["chars"] == len("짧은 제목") and core["statsShort"]["noSpace"] == len("짧은제목") and core["statsShort"]["px"] == core["statsShort"]["weight"] * 9, "SERP 글자수·공백 제외·px 근사(가중치×9)")

            og = core["og"]
            check(og["ok"] and og["html"].startswith('<title>A "B" &lt;C&gt; &amp; D</title>'), "OG: <title> HTML 이스케이프")
            check('<meta property="og:title" content="A &quot;B&quot; &lt;C&gt; &amp; D">' in og["html"], "OG: og:title 속성 이스케이프")
            check('<meta name="description" content="설명 &quot;인용&quot; &amp; &lt;태그&gt;">' in og["html"], "OG: description 이스케이프")
            check('<link rel="canonical" href="https://example.com/a?b=1&amp;c=2">' in og["html"], "OG: canonical 절대 URL·& 이스케이프")
            check('<meta property="og:type" content="article">' in og["html"], "OG: type article 반영")
            check('<meta property="og:site_name" content="사이트">' in og["html"], "OG: og:site_name")
            check('<meta property="og:image" content="https://example.com/og.png">' in og["html"], "OG: og:image 절대 URL")
            check('<meta property="og:locale" content="ko_KR">' in og["html"], "OG: og:locale ko_KR")
            check('<meta name="twitter:card" content="summary_large_image">' in og["html"] and '<meta name="twitter:image" content="https://example.com/og.png">' in og["html"], "OG: twitter 카드 summary_large_image")
            check(core["ogNoImg"]["ok"] and '<meta name="twitter:card" content="summary">' in core["ogNoImg"]["html"] and "og:image" not in core["ogNoImg"]["html"], "OG: 이미지 없으면 summary·og:image 생략")
            check(any("이미지 URL이 없으면" in w for w in core["ogNoImg"]["warnings"]), "OG: 이미지 없음 경고")
            check(core["ogBad"]["ok"] is False and len(core["ogBad"]["errors"]) == 2, f"OG: URL·제목 없으면 오류 2개 {core['ogBad']['errors']}")

            utm = core["utm"]
            parsed = urllib.parse.urlparse(utm["url"])
            qs = urllib.parse.parse_qs(parsed.query)
            check(utm["ok"] and parsed.scheme == "https" and parsed.netloc == "example.com" and parsed.path == "/page", f"UTM: 기본 URL 유지 ({utm['url'][:60]})")
            check(qs.get("x") == ["1"] and qs.get("utm_source") == ["instagram"] and qs.get("utm_medium") == ["social-media"], f"UTM: 기존 쿼리 유지·소문자·공백→하이픈 {qs}")
            check(qs.get("utm_campaign") == ["봄 세일"] or qs.get("utm_campaign") == ["봄-세일"], f"UTM: 캠페인 한글 인코딩/하이픈 {qs.get('utm_campaign')}")
            check("utm_source=old" not in utm["url"] and utm["url"].count("utm_source=") == 1, "UTM: 기존 utm_source 덮어쓰기")
            check(parsed.fragment == "top", "UTM: #해시 유지")
            check(core["utmKeepCase"]["ok"] and "utm_source=Insta" in core["utmKeepCase"]["url"] and core["utmKeepCase"]["url"].startswith("https://example.com/p?"), "UTM: 소문자 옵션 끄면 대소문자 유지·스킴 자동")
            check(core["utmBad"]["ok"] is False and core["utmBad"]["code"] == "invalid_url", "UTM: 잘못된 URL 거부")
            check(core["utmEmpty"]["ok"] is False and core["utmEmpty"]["code"] == "no_params", "UTM: 파라미터 없으면 no_params")
            csv = core["csv"]
            check(csv.startswith("\ufeff생성일시,utm_source,utm_medium,utm_campaign,utm_term,utm_content,url\r\n"), "CSV: BOM·헤더")
            check("'=SUM(A1)" in csv and '"a,b"' in csv and '"q""t"' in csv, "CSV: 수식 주입 방지·쉼표/따옴표 이스케이프")

            ra = core["robotsAllow"]
            check(ra["text"].startswith("User-agent: *\nAllow: /\n") and ra["text"].endswith("Sitemap: https://example.com/sitemap.xml\n"), f"robots: 전체 허용 + Sitemap 자동 ({ra['text']!r})")
            rad = core["robotsAdmin"]
            check(all(x in rad["text"] for x in ["Disallow: /admin/", "Disallow: /wp-admin/", "Disallow: /private/", "Allow: /blog/"]), "robots: 관리자 차단 프리셋 + 사용자 Allow 경로")
            check(rad["text"].count("Disallow: /admin/") == 1, "robots: 중복 경로 한 번만")
            rai = core["robotsAi"]
            check("User-agent: GPTBot\nDisallow: /\n" in rai["text"] and "User-agent: CCBot\nDisallow: /" in rai["text"] and "User-agent: ClaudeBot\nDisallow: /" in rai["text"], "robots: AI 봇 차단 10종 블록")
            check("Sitemap: https://example.com/custom-sitemap.xml" in rai["text"], "robots: 사용자 지정 sitemap URL 유지")
            check(core["robotsAiCheck"]["aiBlock"] is True and "User-agent: PerplexityBot" in core["robotsAiCheck"]["text"], "robots: AI 차단 체크박스 단독 동작")

            sm = core["sitemap"]
            check(sm["ok"] and sm["count"] == 4, f"sitemap: 중복(/)·주석 제외 4개 ({sm['count']})")
            check(sm["urls"] == ["https://example.com/", "https://example.com/about", "https://example.com/blog/post-1", "https://other.com/x"], f"sitemap: 경로에 도메인 자동 → {sm['urls']}")
            px = parse_xml_locs(sm["xml"])
            check(px["lastmods"] == ["2026-12-29"] * 4 and px["freqs"] == ["daily"] * 4 and px["prios"] == ["0.9"] * 4, "sitemap: lastmod·changefreq·priority 일괄 반영")
            check(sm["xml"].startswith('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'), "sitemap: XML 선언·네임스페이스")
            check(core["sitemapBadDate"]["ok"] is False and any("YYYY-MM-DD" in e for e in core["sitemapBadDate"]["errors"]), "sitemap: 날짜 형식 오류 안내")
            check(core["sitemapNoDomain"]["ok"] and core["sitemapNoDomain"]["count"] == 1 and core["sitemapNoDomain"]["warnings"], "sitemap: 도메인 없으면 경로 제외·경고")
            check(core["sitemapEmpty"]["ok"] is False, "sitemap: URL 없으면 오류")

            faq = core["faq"]
            check(faq["ok"] and len(faq["obj"]["mainEntity"]) == 2 and any("제외" in w for w in faq["warnings"]), "JSON-LD FAQPage: 미완성 항목 제외·경고")
            check(faq["obj"]["mainEntity"][0] == {"@type": "Question", "name": "질문1", "acceptedAnswer": {"@type": "Answer", "text": "답1"}}, "JSON-LD FAQPage: Question/Answer 구조")
            check(core["faqEmpty"]["ok"] is False, "JSON-LD FAQPage: 빈 입력 오류")
            esc = core["faqEscape"]
            check(esc["ok"] and esc["script"].count("</script>") == 1 and "</script><script>" not in esc["script"], "JSON-LD: </script> 탈출 방지")
            art = core["article"]["obj"]
            check(core["article"]["ok"] and art["@type"] == "Article" and art["headline"] == "글 제목" and art["author"]["name"] == "홍길동"
                  and art["publisher"]["name"] == "모두닷" and art["datePublished"] == "2026-12-28" and art["dateModified"] == "2026-12-28"
                  and art["image"] == ["https://example.com/i.png"] and art["mainEntityOfPage"]["@id"] == "https://example.com/post", "JSON-LD Article 필드 구성")
            check(core["articleEmpty"]["ok"] is False, "JSON-LD Article: 제목 없으면 오류")
            loc = core["local"]["obj"]
            check(core["local"]["ok"] and loc["@type"] == "Restaurant" and loc["name"] == "모두닷 카페" and loc["address"]["streetAddress"] == "둔산로 100"
                  and loc["address"]["addressCountry"] == "KR" and loc["telephone"] == "042-000-0000" and loc["priceRange"] == "₩₩", "JSON-LD LocalBusiness: 주소·전화·가격대")
            spec = loc["openingHoursSpecification"]
            check(len(spec) == 2 and len(spec[0]["dayOfWeek"]) == 6 and spec[0]["dayOfWeek"][0] == "https://schema.org/Monday"
                  and spec[0]["dayOfWeek"][-1] == "https://schema.org/Saturday" and spec[0]["opens"] == "09:00" and spec[0]["closes"] == "18:00",
                  f"JSON-LD LocalBusiness: Mo-Sa 영업시간 스펙 ({len(spec[0]['dayOfWeek'])}일)")
            check(spec[1]["dayOfWeek"] == ["https://schema.org/Sunday"], "JSON-LD: su → Sunday")
            check(core["localEmpty"]["ok"] is False, "JSON-LD LocalBusiness: 이름 없으면 오류")
            check(len(core["days"]["days"]) == 6 and core["daysWrap"]["ok"] and len(core["daysWrap"]["days"]) == 4 and core["daysBad"]["ok"] is False, "요일 파싱 Mo-Sa(6)·Fr-Mo(4)·잘못된 값 거부")

            print("== 3. OG 미리보기 탭 — 실시간 카드·메타태그 복사 ==")
            check(page.locator("#og-url").input_value() == "" and page.locator("#og-title").input_value() == ""
                  and page.locator("#og-desc").input_value() == "" and page.locator("#og-image").input_value() == ""
                  and page.locator("#og-site").input_value() == "", "OG 입력칸 5개 기본 공백 (샘플 메타 값 미리 채움 없음)")
            check(page.locator("#og-url").get_attribute("placeholder") == "https://example.com/page"
                  and page.locator("#og-title").get_attribute("placeholder") == "예: 카톡 링크 미리보기 해결법"
                  and page.locator("#og-desc").get_attribute("placeholder").startswith("예: 공유 카드")
                  and page.locator("#og-site").get_attribute("placeholder") == "예: 모두닷", "OG placeholder 안내 유지")
            check(page.evaluate("() => document.documentElement.dataset.ogState") == "empty"
                  and "페이지 URL과 제목을 입력하면" in page.locator("#og-code").inner_text(), f"빈 상태 안내 문구 ({page.locator('#og-code').inner_text()[:40]!r})")
            check(page.locator("#copy-og").is_disabled() and page.locator("#og-warnings .warn-line").count() == 0, "빈 상태 복사 비활성·경고 없음")
            check("NaN" not in page.locator("#panel-og").inner_text() and "undefined" not in page.locator("#panel-og").inner_text(), "빈 상태 NaN·undefined 없음")
            check(page.locator("#pv-kakao-title").inner_text() == "제목을 입력하면 카드에 표시됩니다" and page.locator("#pv-kakao-domain").inner_text() == "example.com"
                  and page.locator("#pv-gpc-title").inner_text() == "제목을 입력하면 카드에 표시됩니다"
                  and "설명을 입력하면" in page.locator("#pv-gpc-desc").inner_text(), "빈 상태 공유·검색 미리보기 안내 문구")

            page.fill("#og-url", "https://seotool.modudot.com/")
            page.fill("#og-title", "카톡 링크 미리보기 가이드")
            page.fill("#og-image", f"{base}/icon-512.png")
            page.wait_for_function("() => { const i = document.getElementById('pv-kakao-img'); return !i.hidden && i.complete && i.naturalWidth > 0; }", timeout=8000)
            check(page.locator("#pv-kakao-title").inner_text() == "카톡 링크 미리보기 가이드" and page.locator("#pv-kakao-domain").inner_text() == "seotool.modudot.com", "입력한 제목·도메인이 카톡 카드에 표시")
            check(page.locator("#pv-slack-title").inner_text() == "카톡 링크 미리보기 가이드", "슬랙 카드 제목 미리보기")
            check(page.locator("#pv-discord-title").inner_text() == "카톡 링크 미리보기 가이드", "디스코드 카드 제목 미리보기")
            check(page.locator("#pv-gpc-title").inner_text() == "카톡 링크 미리보기 가이드" and "seotool.modudot.com" in page.locator("#pv-gpc-host").inner_text(), "구글 검색 미리보기 제목·호스트")
            og_code = page.locator("#og-code").inner_text()
            check('<meta property="og:title"' in og_code and '<link rel="canonical" href="https://seotool.modudot.com/">' in og_code
                  and '<meta property="og:type" content="website">' in og_code and '<meta name="twitter:card" content="summary_large_image">' in og_code,
                  "메타태그 HTML 코드 실시간 생성")
            check(page.evaluate("() => document.documentElement.dataset.ogState") == "ok" and not page.locator("#copy-og").is_disabled(), "입력 후 ogState ok·HTML 복사 버튼 활성")

            page.fill("#og-title", '테스트 제목 <b> & "따옴표"')
            page.fill("#og-desc", "새 설명 문구입니다.")
            page.select_option("#og-type", "article")
            og_code = page.locator("#og-code").inner_text()
            check(page.locator("#pv-kakao-title").inner_text() == '테스트 제목 <b> & "따옴표"', "제목 변경 → 카톡 카드 즉시 갱신(원문 그대로 표시)")
            check(page.locator("#pv-gpc-title").inner_text() == '테스트 제목 <b> & "따옴표"', "제목 변경 → 구글 검색 미리보기 갱신")
            check('<meta property="og:title" content="테스트 제목 &lt;b&gt; &amp; &quot;따옴표&quot;">' in og_code, "메타태그 코드 이스케이프")
            check('<meta property="og:type" content="article">' in og_code, "유형 article → og:type article")
            check(page.locator("#pv-slack-desc").inner_text() == "새 설명 문구입니다.", "설명 변경 → 슬랙 설명 갱신")

            page.fill("#og-image", "")
            og_code = page.locator("#og-code").inner_text()
            check('og:image' not in og_code and '<meta name="twitter:card" content="summary">' in og_code, "이미지 비우면 og:image 생략·summary 카드")
            check(page.locator("#pv-kakao-ph").is_visible() and "이미지 없음" in page.locator("#pv-kakao-ph").inner_text(), "이미지 없을 때 카톡 썸네일 자리 안내")
            check("이미지 URL이 없으면" in page.locator("#og-warnings").inner_text(), "이미지 없음 경고 표시")

            local_img = f"{base}/icon-512.png"
            page.fill("#og-image", local_img)
            page.wait_for_function("() => { const i = document.getElementById('pv-kakao-img'); return !i.hidden && i.complete && i.naturalWidth > 0; }", timeout=8000)
            check(page.locator("#pv-kakao-img").is_visible() and page.locator("#pv-kakao-ph").is_hidden(), "이미지 URL 입력 → 카톡 썸네일 로드")
            check(not page.locator("#pv-slack-img").is_hidden(), "슬랙 썸네일도 로드")
            check(page.locator("#og-warnings").inner_text().find("이미지 URL이 없으면") == -1, "이미지 입력 후 경고 해소")

            page.fill("#og-title", "")
            check(page.locator("#og-title").input_value() == "" and "제목을 입력해 주세요" in page.locator("#og-warnings").inner_text(), "제목 비우면 오류 안내")
            check(page.locator("#copy-og").is_disabled(), "오류 시 HTML 복사 비활성")
            page.fill("#og-title", "제목 " + "가" * 40)
            long_title_shown = page.locator("#pv-gpc-title").inner_text()
            mob_title_shown = page.locator("#pv-gmob-title").inner_text()
            check(long_title_shown.endswith("…") and len(long_title_shown) < len(mob_title_shown), f"긴 제목: 구글 PC는 잘리고 모바일은 더 길게 ({len(long_title_shown)}/{len(mob_title_shown)})")
            page.fill("#og-title", "카톡 링크 미리보기 가이드")
            check(page.locator("#pv-gpc-title").inner_text() == "카톡 링크 미리보기 가이드", "원래 제목으로 복귀")
            page.click("#copy-og")
            page.wait_for_timeout(200)
            clip = clipboard_text(page)
            check(clip == page.locator("#og-code").inner_text(), "HTML 복사 → 클립보드 내용 일치")
            check("복사" in page.locator("#og-status").inner_text(), f"복사 상태 메시지 ({page.locator('#og-status').inner_text()[:20]}…)")
            page.fill("#og-title", "")
            check(page.locator("#og-status").inner_text().strip() == "", "OG 입력 변경·오류 전환 시 이전 복사 성공 문구 초기화")
            page.fill("#og-title", "카톡 링크 미리보기 가이드")
            check("복사" not in page.locator("#og-status").inner_text(), "OG 입력 복구 후에도 이전 복사 문구 없음")

            print("== 4. UTM 빌더 탭 — 생성·칩·이력(최대 20건)·CSV ==")
            page.click("#tab-utm")
            check(page.locator("#panel-utm").is_visible() and page.locator("#panel-og").is_hidden(), "UTM 탭 전환")
            check(page.locator("#utm-url").input_value() == "" and page.locator("#utm-source").input_value() == ""
                  and page.locator("#utm-medium").input_value() == "" and page.locator("#utm-campaign").input_value() == "", "UTM 입력칸 기본 공백 (샘플 URL·소스·미디엄·캠페인 미리 채움 없음)")
            check(page.locator("#utm-url").get_attribute("placeholder") == "https://example.com/page" and page.locator("#utm-source").get_attribute("placeholder") == "instagram"
                  and page.locator("#utm-medium").get_attribute("placeholder") == "social" and page.locator("#utm-campaign").get_attribute("placeholder") == "winter-launch", "UTM placeholder 유지")
            check(page.evaluate("() => document.documentElement.dataset.utmState") == "empty" and "기본 URL과 utm_source를 입력하면" in page.locator("#utm-out").inner_text()
                  and page.locator("#copy-utm").is_disabled() and page.locator("#utm-save").is_disabled() and page.locator("#utm-warnings .warn-line").count() == 0, "빈 상태 안내·복사/저장 비활성")
            check(page.locator("#utm-source-chips .chip.is-active").count() == 0 and page.locator("#utm-medium-chips .chip.is-active").count() == 0, "빈 상태에서 선택된 소스·미디엄 칩 없음")
            page.fill("#utm-url", "https://seotool.modudot.com/")
            check("utm_source" in page.locator("#utm-warnings").inner_text() and page.locator("#copy-utm").is_disabled(), "URL만 넣으면 utm_source 등 입력 안내")
            page.fill("#utm-source", "instagram")
            page.fill("#utm-medium", "social")
            page.fill("#utm-campaign", "winter-launch")
            utm_out = page.locator("#utm-out").inner_text()
            check(utm_out == "https://seotool.modudot.com/?utm_source=instagram&utm_medium=social&utm_campaign=winter-launch", f"입력값으로 UTM URL 생성 ({utm_out})")
            check(page.locator('#utm-source-chips .chip[data-value="instagram"]').get_attribute("class").find("is-active") != -1, "입력한 소스와 맞는 칩 활성 표시")
            page.click('#utm-source-chips .chip[data-value="naver"]')
            check(page.locator("#utm-source").input_value() == "naver" and "utm_source=naver" in page.locator("#utm-out").inner_text(), "인스타→네이버 프리셋 칩 클릭")
            check("is-active" in (page.locator('#utm-source-chips .chip[data-value="naver"]').get_attribute("class") or ""), "선택한 칩 활성 표시")
            page.fill("#utm-campaign", "Spring Sale")
            check("utm_campaign=spring-sale" in page.locator("#utm-out").inner_text(), "캠페인 대문자·공백 → 소문자·하이픈")
            page.uncheck("#utm-lower")
            page.fill("#utm-source", "Insta")
            check("utm_source=Insta" in page.locator("#utm-out").inner_text(), "소문자 옵션 해제 시 원문 유지")
            page.check("#utm-lower")
            page.fill("#utm-term", "보안 관제")
            page.fill("#utm-content", "banner-a")
            utm_with_term = page.locator("#utm-out").inner_text()
            check("utm_term=%EB%B3%B4%EC%95%88-%EA%B4%80%EC%A0%9C" in utm_with_term and utm_with_term.endswith("utm_content=banner-a"), "utm_term 인코딩·utm_content 순서")
            page.fill("#utm-source", "")
            page.fill("#utm-medium", "")
            page.fill("#utm-campaign", "")
            page.fill("#utm-term", "")
            page.fill("#utm-content", "")
            check(page.locator("#copy-utm").is_disabled() and "utm_source" in page.locator("#utm-warnings").inner_text(), "파라미터 비우면 생성 불가·안내")
            page.fill("#utm-url", "https://example.com/landing?foo=bar&utm_source=old&x=1#sec")
            check(page.locator("#utm-out").inner_text().strip() == "", "UTM 오류 상태에서 출력 박스 비움(원본 URL 잔존 없음)")
            page.fill("#utm-url", "seotool.modudot.com/guide")
            page.fill("#utm-source", "kakao")
            page.fill("#utm-medium", "social")
            page.fill("#utm-campaign", "guide")
            page.fill("#utm-term", "")
            page.fill("#utm-content", "")
            utm_guide = page.locator("#utm-out").inner_text()
            check(utm_guide == "https://seotool.modudot.com/guide?utm_source=kakao&utm_medium=social&utm_campaign=guide", f"스킴 자동 + UTM 링크 ({utm_guide})")

            # 이력: 복사 → 저장, 21건 추가 → 최대 20건 유지
            page.click("#copy-utm")
            page.wait_for_timeout(200)
            clip = clipboard_text(page)
            check(clip == utm_guide, "UTM URL 복사 → 클립보드 일치")
            check("1건 / 최대 20건" in page.locator("#utm-history-count").inner_text(), f"이력 1건 저장 ({page.locator('#utm-history-count').inner_text()})")
            check(page.locator("#utm-history-list .hist-item").count() == 1, "이력 목록 1개")
            stored = page.evaluate("() => JSON.parse(localStorage.getItem('modudot-seotool-utm-history-v1'))")
            check(isinstance(stored, list) and len(stored) == 1 and stored[0]["url"] == utm_guide, "localStorage 키에 URL 저장")
            check(not page.locator("#utm-csv").is_disabled() and not page.locator("#utm-history-clear").is_disabled(), "이력 있으면 CSV·초기화 활성")
            for i in range(1, 21):
                page.fill("#utm-campaign", f"c{i}")
                page.click("#utm-save")
            check("20건 / 최대 20건" in page.locator("#utm-history-count").inner_text(), "21건 이상 저장해도 최대 20건 유지")
            check(page.locator("#utm-history-list .hist-item").count() == 20, "이력 목록 20개")
            stored = page.evaluate("() => JSON.parse(localStorage.getItem('modudot-seotool-utm-history-v1'))")
            check(len(stored) == 20 and stored[0]["params"]["utm_campaign"] == "c20" and all(x["params"]["utm_campaign"] != "guide" for x in stored), "가장 오래된 항목 밀려남·최신이 맨 위")
            # 같은 URL 중복 저장 시 맨 위로 이동, 개수 유지
            page.fill("#utm-campaign", "c5")
            page.click("#utm-save")
            stored = page.evaluate("() => JSON.parse(localStorage.getItem('modudot-seotool-utm-history-v1'))")
            check(len(stored) == 20 and stored[0]["params"]["utm_campaign"] == "c5" and sum(1 for x in stored if x["params"]["utm_campaign"] == "c5") == 1, "같은 URL 다시 저장 → 중복 없이 맨 위로")
            # 불러오기
            page.locator("#utm-history-list .hist-item").nth(1).locator(".hist-load").click()
            check(page.locator("#utm-campaign").input_value() == "c20", "이력 '불러오기'로 입력값 복원")
            # 이력 내 복사 버튼
            page.locator("#utm-history-list .hist-item").nth(0).locator(".hist-copy").click()
            page.wait_for_timeout(200)
            check("복사" in page.locator("#utm-copy-status").inner_text(), "이력 항목 복사 버튼")
            # CSV 다운로드
            name, csv_path = click_download(page, "#utm-csv", "utm")
            csv_text = csv_path.read_text(encoding="utf-8")
            csv_lines = csv_text.splitlines()
            check(name.startswith("utm-links-") and name.endswith(".csv"), f"CSV 파일명 ({name})")
            check(csv_text.startswith("\ufeff생성일시,utm_source,utm_medium,utm_campaign,utm_term,utm_content,url"), "CSV 헤더·BOM")
            check(len(csv_lines) == 21, f"CSV 행 수 헤더+20 ({len(csv_lines)})")
            check("utm_campaign=c5" in csv_text and "utm_source=kakao" in csv_text, "CSV에 캠페인·소스 포함")
            check("CSV 파일로 내려받았어요" in page.locator("#utm-copy-status").inner_text(), "CSV 내보내기 상태 메시지")
            # 초기화
            page.click("#utm-history-clear")
            check("0건 / 최대 20건" in page.locator("#utm-history-count").inner_text() and page.locator("#utm-history-list .hist-item").count() == 0, "이력 초기화 → 0건")
            check(page.locator("#utm-history-empty").is_visible() and page.locator("#utm-csv").is_disabled() and page.locator("#utm-history-clear").is_disabled(), "초기화 후 빈 상태·버튼 비활성")
            check(page.evaluate("() => localStorage.getItem('modudot-seotool-utm-history-v1')") is None, "초기화 시 localStorage 삭제")

            # 이력 '불러오기' — 비-UTM 쿼리 파라미터(keep=1) 보존
            page.fill("#utm-url", "https://example.com/landing?keep=1")
            page.fill("#utm-source", "newsletter")
            page.fill("#utm-medium", "email")
            page.fill("#utm-campaign", "spring")
            page.fill("#utm-term", "")
            page.fill("#utm-content", "")
            page.click("#utm-save")
            check(page.locator("#utm-history-list .hist-item").count() == 1, "비-UTM 쿼리 포함 URL 이력 저장")
            page.fill("#utm-url", "https://other.example.org/")
            page.locator("#utm-history-list .hist-item").nth(0).locator(".hist-load").click()
            check(page.locator("#utm-url").input_value() == "https://example.com/landing?keep=1", f"이력 불러오기: 비-UTM 쿼리 keep=1 포함 원본 복원 ({page.locator('#utm-url').input_value()})")
            check("keep=1" in page.locator("#utm-out").inner_text() and "utm_source=newsletter" in page.locator("#utm-out").inner_text(), "불러오기 후 생성 URL에도 keep=1 유지")
            page.click("#utm-history-clear")

            print("== 5. robots.txt · sitemap.xml 탭 — 프리셋·규칙·다운로드 ==")
            page.click("#tab-robots")
            check(page.locator("#panel-robots").is_visible(), "robots·sitemap 탭 전환")
            robots_out = page.locator("#robots-out").inner_text()
            check(page.locator("#robots-sitemap").input_value() == "" and page.locator("#robots-sitemap").get_attribute("placeholder") == "https://example.com", "robots Sitemap 주소 기본 공백·placeholder 유지")
            check(robots_out == "User-agent: *\nAllow: /\n" and "사이트 주소를 입력하면" in page.locator("#robots-warnings").inner_text(), f"기본 robots.txt 미리보기(사이트 주소 비움 → Sitemap 줄 생략) ({robots_out!r})")
            page.fill("#robots-sitemap", "https://seotool.modudot.com")
            robots_out = page.locator("#robots-out").inner_text()
            check(robots_out == "User-agent: *\nAllow: /\n\nSitemap: https://seotool.modudot.com/sitemap.xml\n", f"Sitemap 주소 입력 후 robots.txt 미리보기 ({robots_out!r})")
            page.click('label.seg-item:has(input[name="robots-preset"][value="admin"])')
            robots_out = page.locator("#robots-out").inner_text()
            check(all(x in robots_out for x in ["Disallow: /admin/", "Disallow: /wp-admin/", "Disallow: /private/", "Allow: /", "Sitemap: https://seotool.modudot.com/sitemap.xml"]), "관리자 차단 프리셋 반영")
            page.click('label.seg-item:has(input[name="robots-preset"][value="ai"])')
            robots_out = page.locator("#robots-out").inner_text()
            check("User-agent: GPTBot\nDisallow: /" in robots_out and "User-agent: Bytespider\nDisallow: /" in robots_out and page.locator("#robots-ai").is_checked(), "AI 봇 차단 프리셋 → AI 체크박스 자동 체크·10종 블록")
            page.click('label.seg-item:has(input[name="robots-preset"][value="allow"])')
            robots_out = page.locator("#robots-out").inner_text()
            check(not page.locator("#robots-ai").is_checked() and "GPTBot" not in robots_out and "Allow: /\n" in robots_out, "전체 허용 복귀 시 AI 체크박스 자동 OFF·AI 블록 제거")
            page.click("#robots-rule-add")
            rows = page.locator("#robots-rules .rule-row")
            check(rows.count() == 1, "경로 규칙 행 추가")
            rows.nth(0).locator(".rule-path").fill("secret")
            robots_out = page.locator("#robots-out").inner_text()
            check("Disallow: /secret\n" in robots_out, "경로 앞 '/' 자동 보정 → Disallow: /secret")
            rows.nth(0).locator(".rule-action").select_option("Allow")
            check("Allow: /secret\n" in page.locator("#robots-out").inner_text(), "Allow 규칙 전환")
            rows.nth(0).locator(".rule-del").click()
            check(page.locator("#robots-rules .rule-row").count() == 0 and "/secret/" not in page.locator("#robots-out").inner_text(), "경로 규칙 삭제")
            page.fill("#robots-sitemap", "")
            check("Sitemap:" not in page.locator("#robots-out").inner_text() and "사이트 주소를 입력하면" in page.locator("#robots-warnings").inner_text(), "Sitemap 주소 비우면 줄 생략·안내")
            page.fill("#robots-sitemap", "https://example.com")
            check(page.locator("#robots-out").inner_text().endswith("Sitemap: https://example.com/sitemap.xml\n"), "Sitemap 주소만 넣으면 /sitemap.xml 자동")
            page.click("#copy-robots")
            page.wait_for_timeout(200)
            check(clipboard_text(page) == page.locator("#robots-out").inner_text(), "robots.txt 복사 → 클립보드 일치")
            name, robots_path = click_download(page, "#dl-robots", "robots")
            check(name == "robots.txt" and robots_path.read_text(encoding="utf-8") == page.locator("#robots-out").inner_text(), "robots.txt 다운로드 내용 일치")

            # sitemap
            init_xml = page.locator("#sitemap-out").inner_text()
            check(page.locator("#sitemap-domain").input_value() == "" and page.locator("#sitemap-urls").input_value() == ""
                  and page.locator("#sitemap-lastmod").input_value() == "", "sitemap 도메인·URL 목록·lastmod 기본 공백 (샘플 사이트맵 없음)")
            check(page.locator("#sitemap-domain").get_attribute("placeholder") == "https://example.com"
                  and page.locator("#sitemap-urls").get_attribute("placeholder") == "/\n/about.html", "sitemap placeholder 유지")
            check(page.evaluate("() => document.documentElement.dataset.sitemapState") == "empty" and "사이트 도메인과 URL 목록을 입력하면" in init_xml
                  and page.locator("#sitemap-count").inner_text() == "URL 0개" and page.locator("#dl-sitemap").is_disabled()
                  and page.locator("#copy-sitemap").is_disabled() and page.locator("#sitemap-warnings .warn-line").count() == 0,
                  f"빈 상태 sitemap 안내·다운로드 비활성 ({init_xml[:30]!r})")
            page.fill("#sitemap-domain", "https://seotool.modudot.com")
            page.fill("#sitemap-urls", "/\n/guide-seo-meta.html\n/about.html\n/privacy.html\n/terms.html")
            init_parsed = parse_xml_locs(page.locator("#sitemap-out").inner_text())
            check(page.locator("#sitemap-count").inner_text() == "URL 5개", f"입력 후 sitemap URL 5개 ({page.locator('#sitemap-count').inner_text()})")
            check(init_parsed["locs"] == ["https://seotool.modudot.com/", "https://seotool.modudot.com/guide-seo-meta.html",
                                          "https://seotool.modudot.com/about.html", "https://seotool.modudot.com/privacy.html",
                                          "https://seotool.modudot.com/terms.html"], "경로만 입력 → 도메인을 붙여 loc 5개")
            check(init_parsed["lastmods"] == [] and init_parsed["freqs"][0] == "weekly" and init_parsed["prios"][0] == "0.8", "lastmod 비우면 생략·changefreq weekly·priority 0.8 기본 옵션 유지")
            page.fill("#sitemap-domain", "https://example.com")
            page.fill("#sitemap-urls", "/\n/about\n/blog/post-1\n/\nhttps://other.com/x")
            page.fill("#sitemap-lastmod", "2026-12-29")
            page.select_option("#sitemap-changefreq", "daily")
            page.select_option("#sitemap-priority", "0.9")
            sm_out = page.locator("#sitemap-out").inner_text()
            parsed = parse_xml_locs(sm_out)
            check(page.locator("#sitemap-count").inner_text() == "URL 4개", f"중복·경로 정리 후 URL 4개 ({page.locator('#sitemap-count').inner_text()})")
            check(parsed["locs"] == ["https://example.com/", "https://example.com/about", "https://example.com/blog/post-1", "https://other.com/x"], f"sitemap loc 정리 {parsed['locs']}")
            check(parsed["lastmods"] == ["2026-12-29"] * 4 and parsed["freqs"] == ["daily"] * 4 and parsed["prios"] == ["0.9"] * 4, "sitemap 일괄 설정 반영")
            # 프로토콜 상대 URL 해석·잘못된 줄 제외
            page.fill("#sitemap-urls", "//example.com/double\njavascript:x\nftp://example.com/x\nhttps://exa mple.com/z")
            sm_proto = page.locator("#sitemap-out").inner_text()
            check("<loc>https://example.com/double</loc>" in sm_proto and "seotool.modudot.com//example.com" not in sm_proto,
                  "프로토콜 상대 URL(//example.com/double) → https://example.com/double 해석")
            check("제외한 줄이 3개" in page.locator("#sitemap-warnings").inner_text(), "잘못된 3줄(javascript:·ftp:·공백 URL) 제외 경고")
            # 달력에 없는 lastmod 날짜 거부 (date 입력에 강제 값 주입)
            page.evaluate("""() => { const el = document.getElementById('sitemap-lastmod'); el.type = 'text'; el.value = '2026-13-40'; el.dispatchEvent(new Event('input', {bubbles:true})); }""")
            check(page.locator("#dl-sitemap").is_disabled() and "lastmod" in page.locator("#sitemap-warnings").inner_text(), "sitemap lastmod 2026-13-40(달력에 없는 날짜) 거부")
            page.evaluate("""() => { const el = document.getElementById('sitemap-lastmod'); el.type = 'date'; el.value = '2026-12-29'; el.dispatchEvent(new Event('input', {bubbles:true})); }""")
            page.fill("#sitemap-urls", "/\n/about\n/blog/post-1\n/\nhttps://other.com/x")
            check(page.locator("#sitemap-out").inner_text() == sm_out, "sitemap 원래 입력 복귀")
            page.click("#copy-sitemap")
            page.wait_for_timeout(200)
            check(clipboard_text(page) == sm_out, "sitemap.xml 복사 → 클립보드 일치")
            name, sm_path = click_download(page, "#dl-sitemap", "sitemap")
            sm_dl = sm_path.read_text(encoding="utf-8")
            check(name == "sitemap.xml" and parse_xml_locs(sm_dl)["locs"] == parsed["locs"], "sitemap.xml 다운로드·XML 파싱 일치")
            page.fill("#sitemap-urls", "")
            check(page.locator("#dl-sitemap").is_disabled() and "URL을 한 줄에 하나씩" in page.locator("#sitemap-warnings").inner_text(), "URL 비우면 오류·다운로드 비활성")
            page.fill("#sitemap-urls", "/")
            check(not page.locator("#dl-sitemap").is_disabled(), "URL 복귀 시 다운로드 활성")

            print("== 6. JSON-LD 탭 — FAQPage · Article · LocalBusiness ==")
            page.click("#tab-jsonld")
            check(page.locator("#panel-jsonld").is_visible() and page.locator("#jf-faq-panel").is_visible(), "JSON-LD 탭 전환·FAQ 패널 표시")
            check(page.locator("#faq-items .faq-row").count() == 1 and page.locator("#faq-items .faq-q").first.input_value() == ""
                  and page.locator("#faq-items .faq-a").first.input_value() == "", "FAQ 기본 1행은 빈 입력칸 (샘플 문답 미리 채움 없음)")
            out = page.locator("#jsonld-out").inner_text()
            check(page.evaluate("() => document.documentElement.dataset.jsonldState") == "empty" and "질문과 답을 입력하면 FAQPage" in out
                  and page.locator("#copy-jsonld").is_disabled() and page.locator("#jsonld-valid").inner_text() == "입력 대기"
                  and page.locator("#jsonld-warnings .warn-line").count() == 0, f"빈 FAQ 상태 안내 ({out[:36]!r})")
            page.locator("#faq-items .faq-row").nth(0).locator(".faq-q").fill("카카오톡 링크 미리보기는 왜 안 바뀌나요?")
            page.locator("#faq-items .faq-row").nth(0).locator(".faq-a").fill("카카오는 링크의 미리보기 정보를 잠시 보관(캐시)하기 때문에 OG 태그를 고친 뒤 카카오 디벨로퍼스의 캐시 삭제 도구로 초기화해야 바로 반영됩니다.")
            page.click("#faq-add")
            check(page.locator("#faq-items .faq-row").count() == 2, "질문 추가 → 2행")
            row2 = page.locator("#faq-items .faq-row").nth(1)
            row2.locator(".faq-q").fill("og:image는 어떤 크기가 좋나요?")
            row2.locator(".faq-a").fill("1200×630px(1.91:1 비율) JPG·PNG를 권장하며, 누구나 접근할 수 있는 https 절대 URL로 넣어야 합니다.")
            out = page.locator("#jsonld-out").inner_text()
            inner = extract_jsonld(out)
            data = json.loads(inner) if inner else None
            check(data is not None and data["@type"] == "FAQPage" and len(data["mainEntity"]) == 2, "FAQPage JSON-LD 2문항·json.loads 유효")
            check(data["mainEntity"][0]["@type"] == "Question" and data["mainEntity"][0]["acceptedAnswer"]["@type"] == "Answer", "FAQPage Question/Answer 구조")
            check(page.locator("#jsonld-valid").inner_text() == "✓ 유효한 JSON-LD" and not page.locator("#copy-jsonld").is_disabled(), "유효 배지·복사 버튼 활성")
            page.click("#faq-add")
            check(page.locator("#faq-items .faq-row").count() == 3, "질문 추가 → 3행")
            row3 = page.locator("#faq-items .faq-row").nth(2)
            row3.locator(".faq-q").fill("질문 3")
            row3.locator(".faq-a").fill("답변 3")
            data = json.loads(extract_jsonld(page.locator("#jsonld-out").inner_text()))
            check(len(data["mainEntity"]) == 3 and data["mainEntity"][2]["name"] == "질문 3" and data["mainEntity"][2]["acceptedAnswer"]["text"] == "답변 3", "질문 추가 → JSON-LD 3문항 반영")
            page.locator("#faq-items .faq-row").nth(1).locator(".dyn-del").click()
            data = json.loads(extract_jsonld(page.locator("#jsonld-out").inner_text()))
            check(page.locator("#faq-items .faq-row").count() == 2 and len(data["mainEntity"]) == 2 and all(q["name"] != "og:image는 어떤 크기가 좋나요?" for q in data["mainEntity"]), "질문 삭제 → JSON-LD 2문항")
            page.click("#faq-add")
            page.locator("#faq-items .faq-row").nth(2).locator(".faq-q").fill("답 없는 질문")
            data = json.loads(extract_jsonld(page.locator("#jsonld-out").inner_text()))
            check(len(data["mainEntity"]) == 2 and "질문과 답이 모두" in page.locator("#jsonld-warnings").inner_text(), "미완성 항목 제외·경고")
            page.locator("#faq-items .faq-row").nth(2).locator(".dyn-del").click()

            page.click('label.seg-item:has(input[name="jsonld-type"][value="article"])')
            check(page.locator("#jf-article-panel").is_visible() and page.locator("#jf-faq-panel").is_hidden(), "Article 유형 전환")
            check(page.locator("#art-headline").input_value() == "" and page.locator("#art-published").input_value() == "" and page.locator("#art-modified").input_value() == "",
                  "Article 입력칸 기본 공백 (샘플 날짜 포함)")
            check(page.evaluate("() => document.documentElement.dataset.jsonldState") == "empty" and "글 제목을 입력하면 Article" in page.locator("#jsonld-out").inner_text(), "Article 빈 상태 안내")
            check(page.locator("#copy-jsonld").is_disabled() and page.locator("#jsonld-valid").inner_text() == "입력 대기", "필수 입력 전 비활성·입력 대기")
            page.fill("#art-headline", "카톡 링크 미리보기 가이드")
            page.fill("#art-desc", "OG 태그와 UTM 설정 요약")
            page.fill("#art-author", "홍길동")
            page.fill("#art-publisher", "모두닷 블로그")
            page.fill("#art-published", "2026-12-28")
            page.fill("#art-modified", "2026-12-28")
            page.fill("#art-image", f"{base}/icon-512.png")
            page.fill("#art-url", "https://example.com/post")
            data = json.loads(extract_jsonld(page.locator("#jsonld-out").inner_text()))
            check(data["@type"] == "Article" and data["headline"] == "카톡 링크 미리보기 가이드" and data["author"] == {"@type": "Person", "name": "홍길동"}
                  and data["publisher"]["name"] == "모두닷 블로그" and data["datePublished"] == "2026-12-28" and data["mainEntityOfPage"]["@id"] == "https://example.com/post", "Article JSON-LD 필드")
            check(extract_jsonld(page.locator("#jsonld-out").inner_text()).strip().startswith("{") and page.locator("#jsonld-out").inner_text().strip().startswith('<script type="application/ld+json">'), "코드가 script ld+json 태그로 감싸짐")

            page.click('label.seg-item:has(input[name="jsonld-type"][value="local"])')
            check(page.locator("#jf-local-panel").is_visible() and page.locator("#jf-article-panel").is_hidden(), "LocalBusiness 유형 전환")
            check(page.locator("#loc-name").input_value() == "" and page.locator("#loc-hours .hour-row").count() == 1
                  and page.locator("#loc-hours .hour-days").first.input_value() == "" and page.locator("#loc-hours .hour-opens").first.input_value() == ""
                  and page.locator("#loc-hours .hour-closes").first.input_value() == "", "LocalBusiness 입력칸·영업시간 1행 기본 공백")
            check(page.evaluate("() => document.documentElement.dataset.jsonldState") == "empty" and "가게 이름을 입력하면 LocalBusiness" in page.locator("#jsonld-out").inner_text(), "LocalBusiness 빈 상태 안내")
            page.select_option("#loc-type", "Restaurant")
            page.fill("#loc-name", "모두닷 카페")
            page.fill("#loc-desc", "대전 둔산동 카페")
            page.fill("#loc-tel", "042-000-0000")
            page.fill("#loc-url", "https://example.com")
            page.fill("#loc-street", "둔산로 100")
            page.fill("#loc-locality", "대전광역시 서구")
            page.fill("#loc-postal", "35200")
            page.fill("#loc-price", "₩₩")
            page.locator("#loc-hours .hour-row").nth(0).locator(".hour-days").fill("Mo-Sa")
            page.locator("#loc-hours .hour-row").nth(0).locator(".hour-opens").fill("09:00")
            page.locator("#loc-hours .hour-row").nth(0).locator(".hour-closes").fill("18:00")
            data = json.loads(extract_jsonld(page.locator("#jsonld-out").inner_text()))
            check(data["@type"] == "Restaurant" and data["name"] == "모두닷 카페" and data["telephone"] == "042-000-0000" and data["priceRange"] == "₩₩", "LocalBusiness 기본 필드")
            check(data["address"]["@type"] == "PostalAddress" and data["address"]["streetAddress"] == "둔산로 100" and data["address"]["addressLocality"] == "대전광역시 서구" and data["address"]["postalCode"] == "35200" and data["address"]["addressCountry"] == "KR", "LocalBusiness 주소")
            spec = data["openingHoursSpecification"]
            check(len(spec) == 1 and len(spec[0]["dayOfWeek"]) == 6 and spec[0]["opens"] == "09:00" and spec[0]["closes"] == "18:00", "LocalBusiness 기본 영업시간 Mo-Sa 09:00~18:00")
            page.click("#loc-hour-add")
            check(page.locator("#loc-hours .hour-row").count() == 2, "영업시간 행 추가")
            page.locator("#loc-hours .hour-row").nth(1).locator(".hour-days").fill("Fr-Mo")
            page.locator("#loc-hours .hour-row").nth(1).locator(".hour-opens").fill("10:00")
            page.locator("#loc-hours .hour-row").nth(1).locator(".hour-closes").fill("15:00")
            data = json.loads(extract_jsonld(page.locator("#jsonld-out").inner_text()))
            check(len(data["openingHoursSpecification"]) == 2 and len(data["openingHoursSpecification"][1]["dayOfWeek"]) == 4, "영업시간 2번째 행(Fr-Mo 4일) 반영")
            page.locator("#loc-hours .hour-row").nth(0).locator(".dyn-del").click()
            data = json.loads(extract_jsonld(page.locator("#jsonld-out").inner_text()))
            check(len(data["openingHoursSpecification"]) == 1 and data["openingHoursSpecification"][0]["opens"] == "10:00", "영업시간 행 삭제")
            page.click("#copy-jsonld")
            page.wait_for_timeout(200)
            check(clipboard_text(page) == page.locator("#jsonld-out").inner_text(), "JSON-LD 코드 복사 → 클립보드 일치")
            check("복사" in page.locator("#jsonld-status").inner_text(), "JSON-LD 복사 상태 문구")
            page.click('label.seg-item:has(input[name="jsonld-type"][value="article"])')
            check(page.locator("#jsonld-status").inner_text().strip() == "", "JSON-LD 유형 전환(입력 변경) 시 이전 복사 성공 문구 초기화")

            print("== 7. SERP 체크 탭 — 가중치·잘림 경계 ==")
            page.click("#tab-serp")
            check(page.locator("#panel-serp").is_visible(), "SERP 탭 전환")
            check(page.locator(".serp-result").count() == 4, "SERP 미리보기 카드 4개(구글·네이버 PC/모바일)")
            check(page.locator("#serp-title").input_value() == "" and page.locator("#serp-desc").input_value() == "" and page.locator("#serp-domain").input_value() == "",
                  "SERP 입력칸 기본 공백 (샘플 제목·설명·주소 미리 채움 없음)")
            check(page.locator("#serp-title").get_attribute("placeholder") == "예: 카톡 링크 미리보기 해결법 · OG·UTM 설정"
                  and page.locator("#serp-desc").get_attribute("placeholder").startswith("예: OG 태그를 고쳐도")
                  and page.locator("#serp-domain").get_attribute("placeholder") == "https://example.com/page", "SERP placeholder 유지")
            check(page.locator("#serp-pv-googlePc .serp-title").inner_text() == "제목을 입력해 주세요"
                  and "설명을 입력하면" in page.locator("#serp-pv-googlePc .serp-desc").inner_text() and page.locator("#serp-warnings .warn-line").count() == 0,
                  "빈 상태 SERP 미리보기 안내·경고 없음")
            check("NaN" not in page.locator("#panel-serp").inner_text() and "undefined" not in page.locator("#panel-serp").inner_text()
                  and "가중치 0" in page.locator("#serp-title-stats").inner_text(), f"빈 상태 통계 0·NaN 없음 ({page.locator('#serp-title-stats').inner_text()!r})")
            default_levels = page.evaluate("() => Array.from(document.querySelectorAll('.serp-result')).map(c => c.dataset.level)")
            check(all(lv == "ok" for lv in default_levels), f"빈 상태 카드 여유 있음 {default_levels}")
            page.fill("#serp-title", "짧은 제목")
            page.fill("#serp-desc", "짧은 설명")
            levels = page.evaluate("() => Array.from(document.querySelectorAll('.serp-result')).map(c => c.dataset.level)")
            check(levels == ["ok", "ok", "ok", "ok"], f"짧은 제목·설명 → 4개 카드 여유 있음 {levels}")
            check(page.locator("#serp-warnings .warn-line").count() == 0, "짧으면 경고 없음")
            tw = page.evaluate("() => window.SEOCore.weightedWidth('짧은 제목')")
            check(page.locator("#serp-title-stats").get_attribute("data-weight") == str(tw) and str(tw) in page.locator("#serp-title-stats").inner_text(), f"제목 가중치 {tw} 표시")
            check(f"약 {tw * 9}px" in page.locator("#serp-title-stats").inner_text(), "픽셀 근사치(가중치×9) 표시")
            check("5자" in page.locator("#serp-title-stats").inner_text() and "4자" in page.locator("#serp-title-stats").inner_text(), "글자수·공백 제외 글자수 표시")

            page.fill("#serp-desc", "짧은 설명")
            page.fill("#serp-title", "가" * 30)  # weight 60 == googlePc limit
            gpc = page.locator("#serp-pv-googlePc")
            check(gpc.get_attribute("data-level") == "warn" and not gpc.locator(".serp-title").inner_text().endswith("…"), "구글 PC 한도 딱 맞음(60) → 잘리지 않지만 '한도 근접' 경고")
            check(gpc.locator(".serp-badge").inner_text() == "한도 근접", "구글 PC 배지 '한도 근접'")
            nm = page.locator("#serp-pv-naverMobile")
            check(nm.get_attribute("data-level") == "over" and nm.locator(".serp-title").inner_text() == "가" * 24 + "…", f"네이버 모바일 한도 50 → 한글 24자+… ({nm.locator('.serp-title').inner_text()})")
            page.fill("#serp-title", "가" * 25)
            check(nm.get_attribute("data-level") == "warn" and not nm.locator(".serp-title").inner_text().endswith("…"), "네이버 모바일 한도 50(한글 25자) → 잘리지 않음")
            page.fill("#serp-title", "가" * 26)
            check(nm.locator(".serp-title").inner_text() == "가" * 24 + "…" and nm.locator(".serp-badge").inner_text() == "잘림", "네이버 모바일 26자(가중치 52) → 잘림")
            page.fill("#serp-title", "가" * 40)
            page.fill("#serp-desc", "a" * 200)
            levels = page.evaluate("() => Array.from(document.querySelectorAll('.serp-result')).map(c => c.dataset.level)")
            check(levels == ["over", "over", "over", "over"], f"긴 제목·설명 → 4개 카드 모두 잘림 {levels}")
            warn_text = page.locator("#serp-warnings").inner_text()
            check("구글 PC 제목이 기준 60을(를) 20 넘어" in warn_text and "네이버 모바일 설명이 기준 100을(를) 100 넘어" in warn_text, "잘림 경고 문구(초과 가중치 포함)")
            check(page.locator("#serp-pv-googlePc .serp-title").inner_text() == "가" * 29 + "…", "구글 PC 제목 잘림 지점(한글 29자+…)")
            check(page.locator("#serp-pv-googlePc .serp-desc").inner_text() == "a" * 159 + "…", "구글 PC 설명 잘림 지점(영문 159자+…)")
            check("제목 80/60" in page.locator("#serp-pv-googlePc .serp-meta").inner_text(), f"카드 메타 수치 ({page.locator('#serp-pv-googlePc .serp-meta').inner_text()})")
            page.fill("#serp-domain", "https://example.com/blog/post")
            check(page.locator("#serp-pv-googlePc .serp-url").inner_text() == "example.com › blog › post", "구글 주소 표시(› 구분)")
            check(page.locator("#serp-pv-naverPc .serp-url").inner_text() == "https://example.com/blog/post", "네이버 주소 표시")
            page.fill("#serp-domain", "not a url")
            check(page.locator("#serp-pv-googlePc .serp-url").inner_text() == "example.com", "잘못된 주소는 example.com으로 표시")
            check("올바른 URL 형식" in page.locator("#serp-warnings").inner_text(), "잘못된 주소 입력 시 경고 표시(조용히 대체하지 않음)")

            print("== 8. 다른 페이지 · 접힌 FAQ 해시 · 404 ==")
            page.goto(f"{base}/about.html", wait_until="load")
            titles = page.locator("#modudot-menu-life .modudot-menu-title").all_text_contents()
            check(titles == GROUP_TITLES, "about.html: 3그룹 메뉴")
            check(page.locator("#modudot-menu-life a").count() == 9 and page.locator('#modudot-menu-life a[aria-current="page"]').text_content().strip() == "SEO·마케팅 도구", "about.html: 9개 서비스·현재 페이지 표시")
            ext_links = page.evaluate("""() => Array.from(document.querySelectorAll('a[target="_blank"]')).map(a => a.rel)""")
            check(all("noopener" in r and "noreferrer" in r for r in ext_links), f"about.html: _blank 링크 rel 위생 ({len(ext_links)}개)")
            check(page.locator("h1").count() == 1 and page.locator(".prose").count() == 1, "about.html: 본문 렌더링")
            for pg in ["privacy.html", "terms.html", "guide-seo-meta.html"]:
                page.goto(f"{base}/{pg}", wait_until="load")
                check(page.locator("h1").count() == 1 and page.locator(".prose").count() == 1, f"{pg}: 본문 렌더링")
                ov2, ok2 = overflow_ok(page)
                check(ok2, f"{pg}: 1280px 가로 넘침 없음 ({ov2['doc']}/{ov2['w']})")
                check(page.locator("#modudot-menu-life a").count() == 9, f"{pg}: 9개 서비스 메뉴")
            guide = page.locator('script[type="application/ld+json"]')
            check(guide.count() == 1, "guide-seo-meta.html: JSON-LD 스크립트 1개")
            gdata = json.loads(guide.first.text_content())
            gtypes = [x.get("@type") for x in gdata.get("@graph", [])]
            check("Article" in gtypes and "BreadcrumbList" in gtypes and "FAQPage" in gtypes, f"guide: Article·BreadcrumbList·FAQPage {gtypes}")
            check(page.locator(".prose .faq-item").count() == 4, "guide: FAQ 4문항")
            check(page.locator('.prose a[href="./index.html#tool"]').count() >= 2, "guide: index.html#tool CTA 연결")
            page.goto(f"{base}/index.html#faq", wait_until="load")
            wait_all_states(page)
            check(page.locator("#faq").get_attribute("open") is not None, "#faq 해시 진입 시 접힌 FAQ 펼침")
            check(page.locator("#faq .faq-item").first.is_visible(), "FAQ 질문 보임")
            page.goto(f"{base}/does-not-exist.html", wait_until="load")
            check("404" in page.content(), "없는 페이지 404 응답")
            page.goto(f"{base}/index.html", wait_until="load")
            wait_all_states(page)
            check(not re.search(r"[A-Za-z0-9._%+-]+@naver\.com", page.content()), "라이브 DOM에 개인 이메일(@naver.com) 0건")
            check(not console_errors, f"데스크톱 콘솔 오류 없음 ({console_errors[:3]})")
            ctx.close()

            # ================= 모바일 390×844 =================
            print("== 9. 모바일 390px — 컴팩트 탭·첫 입력 위치·넘침 0 ==")
            mctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR",
                                       device_scale_factor=2, is_mobile=True, has_touch=True,
                                       user_agent="Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Mobile Safari/537.36")
            mpage = mctx.new_page()
            attach(mpage, "mobile")
            mpage.route("**/*", make_router(base))
            mpage.goto(f"{base}/index.html", wait_until="load")
            wait_all_states(mpage)

            def mob_overflow_ok(tag):
                d, ok = overflow_ok(mpage)
                check(ok, f"모바일 390px {tag} 가로 넘침 0 ({d['doc']}/{d['w']})")

            mob_overflow_ok("OG 탭")
            layout = mpage.evaluate("""() => {
                const tb = document.querySelector('.tabbar').getBoundingClientRect();
                const tabs = Array.from(document.querySelectorAll('.tab-btn')).map(b => { const r = b.getBoundingClientRect(); return {top: Math.round(r.top), h: Math.round(r.height)}; });
                const inp = document.getElementById('og-url').getBoundingClientRect();
                const bar = document.querySelector('.site-header');
                return {tbH: Math.round(tb.height), tops: tabs.map(t => t.top), tabHeights: tabs.map(t => t.h),
                        firstInputTop: Math.round(inp.top + window.scrollY), barW: bar.scrollWidth, winW: window.innerWidth,
                        hdrH: Math.round(bar.getBoundingClientRect().height),
                        oneLine: Array.from(document.querySelector('.site-nav').children).filter(e => e.offsetParent !== null).every(e => { const b = e.getBoundingClientRect(); const bh = bar.getBoundingClientRect(); return Math.abs((b.top + b.height / 2) - (bh.top + bh.height / 2)) < 2; }),
                        heroH: Math.round(document.querySelector('.hero').getBoundingClientRect().height)};
            }""")
            check(layout["tbH"] <= 88, f"모바일 탭 영역 높이 ≤88px ({layout['tbH']}px)")
            check(len(set(layout["tops"])) == 1, f"모바일 5개 탭 한 줄 배치 (row tops={layout['tops']})")
            check(all(h <= 48 for h in layout["tabHeights"]), f"모바일 탭 버튼 높이 컴팩트 {layout['tabHeights']}")
            check(layout["firstInputTop"] <= 650, f"모바일 첫 입력(URL) 위치 ≤650px ({layout['firstInputTop']}px)")
            check(layout["barW"] <= layout["winW"], f"모바일 헤더 넘침 없음 ({layout['barW']}/{layout['winW']})")
            check(layout["hdrH"] in (54, 55) and layout["oneLine"] and mpage.locator(".trust-badge").is_visible(), f"모바일 헤더 1줄 54px({layout['hdrH']}) · 신뢰 배지 표시")
            mpage.screenshot(path=str(VERIFY / "seotool-mobile.png"))
            mpage.click("#navMobileToggle")
            ssheet = mpage.evaluate("""() => { const m = document.getElementById('site-menu'); const r = m.getBoundingClientRect(); return { vis: m.offsetParent !== null, links: m.querySelectorAll('a').length, fitsX: r.left >= -1 && r.right <= innerWidth + 1, aria: document.getElementById('navMobileToggle').getAttribute('aria-expanded') }; }""")
            check(ssheet["vis"] and ssheet["links"] == 8 and ssheet["fitsX"] and ssheet["aria"] == "true", f"모바일 ≡ 시트 링크 {ssheet['links']}개 · 화면 안 {ssheet}")
            mpage.keyboard.press("Escape")
            check(not mpage.locator("#site-menu").is_visible() and mpage.locator("#navMobileToggle").get_attribute("aria-expanded") == "false", "모바일 Escape로 ≡ 시트 닫힘")
            mpage.locator('.nav-tools > summary').click()
            check(mpage.locator("#modudot-menu-life").is_visible() and mpage.locator("#modudot-menu-life a:visible").count() == 9, "모바일 드롭다운 9개 항목 표시")
            mob_overflow_ok("드롭다운 열림")
            mpage.keyboard.press("Escape")

            # 탭별 첫 입력·넘침 확인 (탭 클릭 → 가로 스크롤로 탭이 보이고 세로 위치 유지)
            for tab, first_sel, tag in [
                ("utm", "#utm-url", "UTM 탭"),
                ("robots", "#robots-sitemap", "robots 탭"),
                ("jsonld", "#faq-items .faq-row .faq-q", "JSON-LD 탭"),
                ("serp", "#serp-title", "SERP 탭"),
            ]:
                mpage.locator(f'.tab-btn[data-tab="{tab}"]').click()
                mpage.wait_for_timeout(100)
                pos = mpage.evaluate("sel => { const e = document.querySelector(sel); const r = e.getBoundingClientRect(); return {top: Math.round(r.top + window.scrollY), vis: !!e.offsetParent}; }", first_sel)
                check(pos["vis"] and pos["top"] <= 650, f"모바일 {tag} 첫 입력 위치 ≤650px ({pos['top']}px)")
                mob_overflow_ok(tag)
                tab_rect_ok = mpage.evaluate("""tab => {
                    const b = document.querySelector('.tab-btn[data-tab="' + tab + '"]');
                    const tb = document.querySelector('.tabbar');
                    const r = b.getBoundingClientRect(), t = tb.getBoundingClientRect();
                    return r.left >= t.left - 1 && r.right <= t.right + 1;
                }""", tab)
                check(tab_rect_ok, f"모바일 {tag}: 클릭한 탭이 가로 스크롤 안에 보임")
            check(not console_errors, f"모바일 콘솔 오류 없음 ({console_errors[:3]})")
            mctx.close()

            # ================= 320 · 1080 · 1280 넘침·구조 =================
            print("== 10. 320 / 1080 / 1280px 가로 넘침 0 ==")
            for w in (320, 1080, 1280):
                sctx = browser.new_context(viewport={"width": w, "height": 900}, locale="ko-KR")
                sp = sctx.new_page()
                attach(sp, f"w{w}")
                sp.route("**/*", make_router(base))
                sp.goto(f"{base}/index.html", wait_until="load")
                wait_all_states(sp)
                d, ok = overflow_ok(sp)
                check(ok, f"{w}px index OG 탭 가로 넘침 0 ({d['doc']}/{d['w']})")
                for tab in ["utm", "robots", "jsonld", "serp"]:
                    sp.locator(f'.tab-btn[data-tab="{tab}"]').click()
                    d, ok = overflow_ok(sp)
                    check(ok, f"{w}px index {tab} 탭 가로 넘침 0 ({d['doc']}/{d['w']})")
                if w == 320:
                    tb = sp.evaluate("() => Math.round(document.querySelector('.tabbar').getBoundingClientRect().height)")
                    inp = sp.evaluate("() => Math.round(document.getElementById('og-url').getBoundingClientRect().top + window.scrollY)")
                    sp.locator('.tab-btn[data-tab="og"]').click()
                    inp = sp.evaluate("() => Math.round(document.getElementById('og-url').getBoundingClientRect().top + window.scrollY)")
                    check(tb <= 88 and inp <= 650, f"320px: 탭 영역 {tb}px ≤88 · 첫 입력 {inp}px ≤650")
            # ================= 광고 슬롯 사전 예약 · 문맥 상호 링크 · 최종 검토일 =================
            print("== 9-2. 광고 슬롯·문맥 링크·최종 검토일 (데스크톱 1280 · 모바일 390) ==")
            SLOT_PAGES = {"index.html": 3, "guide-seo-meta.html": 2, "about.html": 0, "privacy.html": 0, "terms.html": 0}
            CONTEXT_HREFS = {
                "index.html": ["https://qrtool.modudot.com/", "https://networktool.modudot.com/phishing-check.html"],
                "guide-seo-meta.html": ["https://qrtool.modudot.com/", "https://networktool.modudot.com/phishing-check.html"],
            }
            for vw, vh, vtag in [(1280, 900, "데스크톱"), (390, 844, "모바일")]:
                sctx = browser.new_context(viewport={"width": vw, "height": vh}, locale="ko-KR")
                spg = sctx.new_page()
                attach(spg, f"adslot-{vw}")
                spg.route("**/*", make_router(base))
                for pg, n_slots in SLOT_PAGES.items():
                    spg.goto(f"{base}/{pg}", wait_until="load")
                    spg.wait_for_timeout(150)
                    ov = spg.evaluate("() => ({doc: document.documentElement.scrollWidth, body: document.body.scrollWidth, w: window.innerWidth})")
                    check(ov["doc"] <= ov["w"] and ov["body"] <= ov["w"], f"{vtag} {pg}: 가로 넘침 0 ({ov['doc']}/{ov['body']}/{ov['w']})")
                    check("최종 검토일 2027-01-02" in spg.locator(".footer-bottom").inner_text() and "© 2027 모두닷." in spg.locator(".footer-bottom").inner_text(),
                          f"{vtag} {pg}: 푸터 © 2027 · 최종 검토일 2027-01-02")
                    n = spg.locator(".ad-slot").count()
                    check(n == n_slots, f"{vtag} {pg}: 광고 슬롯 {n_slots}개 ({n})")
                    if n_slots:
                        state = spg.evaluate("""() => Array.from(document.querySelectorAll('.ad-slot')).map(el => {
                            const cs = getComputedStyle(el);
                            return {id: el.dataset.adSlot, display: cs.display, h: el.getBoundingClientRect().height, marginTop: cs.marginTop};
                        })""")
                        check(all(s["display"] == "none" and s["h"] == 0 for s in state), f"{vtag} {pg}: 빈 광고 슬롯은 display:none · 높이 0 (빈 칸 노출 0)")
                        check(all(s["marginTop"] == "26px" for s in state), f"{vtag} {pg}: 광고 슬롯 여백 26px (≥24px)")
                        styled = spg.evaluate("""() => {
                            const el = document.querySelector('.ad-slot');
                            el.textContent = '광고 테스트';
                            const cs = getComputedStyle(el);
                            const before = getComputedStyle(el, '::before');
                            return {display: cs.display, minH: cs.minHeight, h: Math.round(el.getBoundingClientRect().height), label: before.content};
                        }""")
                        check(styled["display"] != "none" and styled["minH"] == "90px" and styled["h"] >= 90, f"{vtag} {pg}: 광고 삽입 시 표시·min-height 90px ({styled})")
                        check(styled["label"] == '"광고"', f"{vtag} {pg}: 광고 삽입 시 상단 '광고' 라벨")
                        spg.evaluate("() => { document.querySelector('.ad-slot').textContent = ''; }")
                        check(spg.evaluate("() => getComputedStyle(document.querySelector('.ad-slot')).display") == "none", f"{vtag} {pg}: 광고 다시 비우면 숨김")
                    if pg in CONTEXT_HREFS:
                        links = spg.evaluate("""() => Array.from(document.querySelectorAll('.context-links a')).map(a => ({href: a.getAttribute('href'), vis: a.offsetParent !== null, h: Math.round(a.getBoundingClientRect().height), text: a.textContent.trim()}))""")
                        check([l["href"] for l in links] == CONTEXT_HREFS[pg], f"{vtag} {pg}: 문맥 상호 링크 {[l['text'] for l in links]}")
                        check(all(l["vis"] and l["h"] >= 28 for l in links), f"{vtag} {pg}: 상호 링크 모두 보임·터치 28px+")
                        cl = spg.evaluate("() => { const n = document.querySelector('.context-links'); const r = n.getBoundingClientRect(); return {one: Math.round(r.height), w: Math.round(r.width), title: n.querySelector('.context-links-title').textContent.trim()}; }")
                        check(cl["title"] == "함께 쓰면 좋은 도구" and cl["w"] > 0, f"{vtag} {pg}: 상호 링크 1줄 카드 제목·표시 ({cl})")
                sctx.close()
            check(not console_errors, f"광고 슬롯·상호 링크 페이지 콘솔 오류 0 ({console_errors[:3]})")

            browser.close()

            print("== 11. 외부 요청 차단 기록 ==")
            hosts = sorted(set(urllib.parse.urlparse(u).netloc for u in blocked_external))
            allowed_hosts = [h for h in hosts if h.endswith("googlesyndication.com") or h.endswith("google.com") or "doubleclick" in h or h == "seotool.modudot.com"]
            check(hosts == allowed_hosts, f"차단된 외부 요청은 광고 도메인·미리보기 이미지뿐 ({hosts})")
            print(f"  · 차단된 요청 {len(blocked_external)}건: {hosts}")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()

    print(f"\n결과: {checks - len(errors)}/{checks} 통과")
    print(f"스크린샷: {VERIFY}")
    if errors:
        for e in errors:
            print(" -", e)
        sys.exit(1)


if __name__ == "__main__":
    main()
