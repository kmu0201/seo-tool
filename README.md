# 🌐 SEO·마케팅 도구 (seo-tool)

`https://seotool.modudot.com/` — 카톡·구글 공유 미리보기와 메타태그(OG), UTM 광고 추적 링크, robots.txt·sitemap.xml, JSON-LD 구조화 데이터, 검색 결과 잘림(SERP)을 **브라우저 안에서만** 만드는 무료 정적 웹앱입니다. 빌드 도구·프레임워크·외부 CDN 없이 HTML/CSS/바닐라 JS로 동작하며 GitHub Pages에 그대로 배포할 수 있습니다.

- 배포 주소(예정): <https://seotool.modudot.com/>
- 저장소: <https://github.com/kmu0201/seo-tool>
- 기준일: 2026-12-28

## 주요 기능 (5종 탭)

| 기능 | 내용 |
| --- | --- |
| 💬 OG 미리보기 & 메타태그 | URL·제목·설명·이미지 URL·사이트명·유형(`website`/`article`) 입력 → **카카오톡 / 슬랙 / 디스코드 / 구글 검색(PC·모바일)** 카드형 실시간 미리보기, `<title>`·`description`·`canonical`·`og:*`·`twitter:*` HTML 즉시 복사 |
| 🔗 UTM 빌더 | 기본 URL + `utm_source`(인스타·네이버·구글·카카오·뉴스레터 등 프리셋 칩)·`utm_medium`·`utm_campaign`·`utm_term`·`utm_content`, 소문자 통일, 기존 utm 값 정리, 최근 생성 이력(`localStorage`, 최대 20건, 불러오기·삭제·초기화), CSV 내보내기 |
| 🤖 robots.txt · sitemap.xml | robots: `전체 허용`·`관리자 차단`·`AI 봇 차단` 프리셋, AI 크롤러 10종 차단 블록, Allow/Disallow 경로 추가, `Sitemap:` 줄 자동 포함. sitemap: 도메인 + URL 목록 여러 줄 → `lastmod`·`changefreq`·`priority` 일괄 지정 → 유효한 XML. 둘 다 복사·다운로드 |
| 📋 JSON-LD | `FAQPage`(질문·답변 동적 추가/삭제) · `Article` · `LocalBusiness`(영업시간 동적 추가/삭제) → `<script type="application/ld+json">` 코드 실시간 생성·복사, `JSON.parse` 유효성 배지 |
| ✂️ SERP 잘림 체크 | 제목·설명 글자수·픽셀 근사치(한글 2배 가중) + 구글/네이버 PC·모바일 `…` 잘림 여부 경고와 미리보기 |

## 구성

```
index.html                         메인 도구(5개 탭) + 접힌 사용 가이드·FAQ(FAQPage JSON-LD)
guide-seo-meta.html                가이드 글 — 카톡 링크 미리보기 안 바뀔 때 해결법 · OG 태그 & UTM 실전 설정
about.html / privacy.html / terms.html / 404.html
styles.css                         모두닷 공통 스타일 + SEO 도구 컴포넌트 (화이트 + 네이비 + 에메랄드, 320~1280px 반응형)
core.js                            순수 함수 코어 — OG·UTM·robots·sitemap·JSON-LD·SERP 계산
app.js                             화면 동작 — 탭·미리보기·복사·다운로드·동적 항목·UTM 이력
favicon.svg                        돋보기 + 막대그래프 아이콘
sw.js / pwa.js                     오프라인 캐시 서비스 워커(v1)·등록 스크립트 (앱 설치는 모두닷 통합 앱)
icon-192.png · icon-512.png · icon-maskable-*.png · apple-touch-icon.png    홈 화면 앱 아이콘
CNAME robots.txt sitemap.xml ads.txt _config.yml   (GitHub Pages Jekyll exclude: tests/·README.md 등 개발 파일 미배포)
tests/
  check-site.py                    메타·SEO·FAQ JSON-LD 일치·3그룹 메뉴·보안 위생 정적 검사
  browser-check.py                 Playwright Chromium 실동작 검사 (OG 미리보기·UTM·CSV·다운로드·JSON-LD·SERP·반응형)
```

## 상단 이동 바 (최종 3그룹 9개 서비스)

`모두닷 서비스` 드롭다운을 최종 카테고리 구조로 맞췄습니다.

1. 💰 생활·금융 — 생활·금융 계산기 · 계약·서류 점검 · 오늘 환율
2. 📁 문서·이미지 — 이미지 편집기 · PDF 생성·편집기 · 엑셀·CSV 변환기
3. 💼 비즈니스 — QR 생성기 · **SEO·마케팅 도구(현재 페이지)** · 네트워크·보안 도구

## 광고 슬롯 사전 예약 · 문맥 상호 링크 (2027-01-02)

- 콘텐츠 페이지(`index.html` 3개, `guide-seo-meta.html` 2개)에 표준 `.ad-slot` 빈 컨테이너를 미리 둡니다. `:empty{display:none}`이라 애드센스 승인 전에는 빈 칸이 전혀 보이지 않고, 광고를 넣으면 `min-height:90px`·상단 `광고` 라벨과 26px 여백이 자동으로 붙습니다(인쇄 시 숨김). 정책 3종(`about`·`privacy`·`terms`)에는 넣지 않습니다.
- 도구와 가이드 하단에 `함께 쓰면 좋은 도구` 1줄 카드로 **`qrtool`의 QR 코드 생성기**와 **`networktool`의 피싱 문자·의심 링크 진단기**를 연결합니다.
- 전 페이지 푸터는 `© 2027 모두닷.` + `최종 검토일 2027-01-02`, 캐시 버스팅은 `?v=12`·`sw v12`입니다.

## 보안 위생

- 모든 DOM 렌더링은 `createElement` + `textContent`로만 하며 `innerHTML`/`outerHTML`/`document.write`를 쓰지 않습니다.
- `core.js`·`app.js`는 `fetch`/`XMLHttpRequest`/`sendBeacon`/`eval`/`new Function`을 사용하지 않습니다. 입력값은 기기 밖으로 나가지 않습니다.
- `localStorage`는 UTM 최근 이력(`modudot-seotool-utm-history-v1`, 최대 20건)에만 사용하며 ‘초기화’로 삭제됩니다.
- 이미지 미리보기는 이용자가 입력한 이미지 URL만 브라우저가 직접 불러옵니다. 이미지를 비우면 외부 요청이 없습니다.
- CSV 내보내기는 수식 주입(`=`, `+`, `-`, `@`)을 막는 셀 이스케이프와 UTF-8 BOM을 적용합니다.
- JSON-LD 출력은 `</script>` 문자열을 `<\/`로 이스케이프해 태그 탈출을 막습니다.
- 페이지의 외부 스크립트는 Google AdSense 하나뿐이며, `target="_blank"` 링크에는 `rel="noopener noreferrer"`를 붙였습니다.

## 검증 실행

```bash
# 정적 검사
python3 tests/check-site.py

# 로컬 서버 + Playwright(Chromium) 실동작 검사 (서버는 스크립트가 직접 띄우고 내립니다)
PLAYWRIGHT_BROWSERS_PATH=/workspace/.cache/ms-playwright \
LD_LIBRARY_PATH=/workspace/.browser-libs/usr/lib/x86_64-linux-gnu \
python3 tests/browser-check.py
```

브라우저 검사는 OG 미리보기(카카오·슬랙·디스코드·구글 PC/모바일), UTM 생성·이력(최대 20건)·초기화·CSV 다운로드, robots.txt·sitemap.xml 복사·다운로드(XML 파싱), JSON-LD 3종 생성과 `JSON.parse` 검증, SERP 잘림 계산, 네이비 버튼 `rgb(11, 37, 69)`, 320/390/1080/1280px 가로 넘침 0, 콘솔 오류 0을 확인하며 스크린샷을 `/workspace/modudot-verify/seotool-desktop.png`, `seotool-mobile.png`로 저장합니다.

## 배포

`main` 브랜치에 푸시한 뒤 GitHub Pages를 켜면 `https://seotool.modudot.com/`로 배포됩니다(GitHub Pages API 토큰 권한이 없으면 저장소 Settings → Pages에서 `main` / root를 지정). Cloudflare DNS에 `seotool` CNAME → `kmu0201.github.io` 레코드를 추가하면 서브도메인이 연결됩니다. `CNAME`·`sitemap.xml`·`robots.txt`·`canonical`·`og:url`의 주소를 바꿀 때는 함께 수정하세요.
