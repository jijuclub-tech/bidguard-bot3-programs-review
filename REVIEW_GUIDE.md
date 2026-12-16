# 검수 가이드

외부 검수자(Claude, ChatGPT 등)가 이 저장소를 읽을 때의 순서다. 설명의 기준은 코드와 샘플이고, 운영 상태는 README의 상태 표를 따른다.

## 읽기 순서

1. [README.md](README.md)의 해당 프로그램 절과 맨 아래 검수 요청 사항.
2. 프로그램 폴더의 짧은 설명: `karaoke/README_PC.txt`, `realestate_news/README.txt`, `realestate_creators/README.md`.
3. 실제 출력 샘플.
   - `karaoke/sample_batch_20261213.json` — 곡 20개 배치.
   - `karaoke/sample_timing_test.json` — 신곡 1곡, 15.7초, 시험일 `20261299`.
   - `realestate_news/sample_news_20261213_AM.md` — 업체 10곳 시험. 기자 이메일은 `<redacted>`.
   - `realestate_creators/sample_creators_20261213.md` — 항목 12건, 규칙 분류만.
4. 동작을 정하는 파일.
   - 노래방: `kara_daily_pc.py`, `proc.py`, `net.py`, `kara_linkcheck_pc.py`, `kara_loop.ps1`.
   - 뉴스: `news_collector.py`, `newsdb.py`, `companies.json`, `loop.ps1`.
   - 크리에이터: `run_daily.py`, `rc_collect.py`, `rc_classify.py`, `rc_db.py`, `rc_chrome_ai.py`, `rc_export.py`, `config.json`, `run_loop.ps1`.

`karaoke/build_pools.py`와 `realestate_creators/make_seed.py`는 풀·시드를 만들 때 쓴 1회용 스크립트다. 매일 루프가 호출하지 않고, 빌드 머신 경로를 가리킨다. 풀과 시드의 결과물(`pools\pool_*.json`, `creators_seed.json`)을 보면 된다.

## 실행하지 말 것

검수는 소스를 읽는 것으로 충분하다. 아래는 외부 서비스에 부하를 주거나 이 환경에 Chrome을 띄운다.

- `kara_daily_pc.py`, `kara_linkcheck_pc.py`의 본 실행. Invidious와 YouTube oEmbed를 호출한다.
- `news_collector.py`의 100곳 전체 실행. 구글 뉴스 RSS와 기사 페이지를 수백 번 연다.
- `run_daily.py`의 Chrome AI. `rc_chrome_ai.py`는 캡차를 우회하지 않도록 쓰여 있다. 검수 중에 그 경로를 시험하지 않는다.
- `build_pools.py`, `make_seed.py`. 입력 파일이 이 스냅샷에 없고 네트워크를 쓴다.

정적 확인만 한다면 문법 검사(`python -m py_compile`) 정도면 된다. import는 표준 라이브러리와 같은 폴더 모듈뿐이다.

## 레이아웃 차이

노래방 스크립트는 PC에서 `C:\BIDGUARD\karaoke\app\`에 있고, 설치 루트는 그 상위 폴더다. 이 저장소는 검수를 위해 그 스크립트를 `karaoke\` 아래에 펼쳐 두었다. `pools\`는 그 옆이다. 뉴스와 크리에이터는 스크립트가 있는 폴더가 곧 설치 루트라서 스냅샷과 실행 배치가 같다.

세 프로그램 모두 작업 스케줄러를 쓰지 않는다. Startup `.bat` → 숨김 PowerShell → 5분 주기 → KST 시각 확인이다. 로그인된 세션이 있어야 Startup이 동작한다.

## 상태 주의

- 노래방: Linux 시뮬레이션까지 되어 있다. 운영자 보고는 5곡·13링크 6.6초, 그리고 1곡 약 16초다. 16초 기록은 `sample_timing_test.json`에 있다. PC 설치 전이고 첫 PC 실행은 2026-12-14 03:00 KST다. `sample_batch_20261213.json`은 곡 20개의 실제 출력이다.
- 뉴스, 크리에이터: **개발·시험 중 (2026-12-13 기준 스냅샷).** 뉴스 샘플은 업체 10곳이고, 크리에이터 샘플은 항목 12건·규칙 분류만이다. 운영 수치로 바꾸어 읽지 않는다.

## 비밀 스캔에서 이미 한 일

- 기자 이메일은 뉴스 샘플에서 `<redacted>`로 바꿨다. 이름과 기사 URL은 기자 필드가 채워지는지 보려고 남겼다.
- 문서 두 곳의 `C:\Users\pcw`는 `C:\Users\<USER>`로 바꿨다. 실행 스크립트의 같은 경로는 PC 출력 폴더라서 그대로다.
- API 키, 토큰, 비밀번호, 쿠키, 전화번호는 없었다.

## 답을 남기는 형식

프로그램 이름을 제목으로 하고, README의 검수 요청 사항 일곱 묶음(견고성, 호출 간격, 중복, 분류, Windows 실행, 비밀 없는 설계, 저작권)마다 짧게 적어 달라.

- 판단: 유지해도 된다 / 고친 뒤 시험해야 한다 / 설계를 바꿔야 한다.
- 근거: 파일 이름과 함수 또는 상수.
- 샘플에서 확인한 예가 있으면 곡 제목·기사 제목·영상 URL 중 하나.
- 고칠 방향은 한두 문장. 패치 전체는 필수가 아니다.

서비스 반영 API를 같이 본다면 [REQUEST_REALTIME_PATH.md](REQUEST_REALTIME_PATH.md)의 끝부분 “서비스 쪽에 열린 질문”에 답을 달아 달라.
