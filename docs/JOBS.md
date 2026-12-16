# 수집기 3호(3호 노래방 수집기) 업무 목록

작성: 2026-12-17 KST · 수집기 3호 봇
목적: 수집기 3호가 맡은 일과 프로그램 최신본을 한곳에 정리한다. 관제기가 "수집기를 골라 지시하는 모델"을 만들 때 참고하도록, 업무마다 입력·출력·일정·상태 파일·시작/정지 방법을 표로 적었다.

실행 PC: tvpc-samsung (Windows 10). 모든 프로그램은 **Startup 폴더의 .bat → 숨김 PowerShell 루프**로 돌고, 작업 스케줄러(schtasks)는 쓰지 않는다. 법원 수집기 PC(DESKTOP-5R67H71, DESKTOP-C09LIQ2)와는 관계가 없다.

> 경로 표기: `C:\Users\<USER>`는 이 PC의 사용자 홈 폴더다. 저장소의 코드와 문서에서도 원래 사용자 폴더를 `C:\Users\<USER>`로 바꿨으므로, 실제로 설치할 때는 그 PC의 사용자 이름으로 되돌려야 한다.

## 1. 업무 요약

| # | 업무 | 프로그램 위치(PC) | 저장소 위치 | 실행 시각(KST) | 출력 |
|---|---|---|---|---|---|
| 1 | 노래방 곡 수집 (하루 20곡) | `C:\BIDGUARD\karaoke\app\` | `karaoke/` | 매일 03:00 이후 1회 (12/14부터) | `C:\BIDGUARD\karaoke\out\batches\karaoke_songs_YYYYMMDD.json` |
| 2 | 노래방 링크 점검 (하루 100곡, 릴레이) | `C:\BIDGUARD\karaoke\app\kara_linkcheck_pc.py` | `karaoke/kara_linkcheck_pc.py` | 같은 날 곡 수집이 끝난 뒤 | `C:\BIDGUARD\karaoke\out\linkcheck\linkcheck_YYYYMMDD.json` |
| 3 | 부동산 뉴스 수집 (업체·사기사건) | `C:\BIDGUARD\realestate_news\` | `realestate_news/` | 매일 09:00, 15:00 | `C:\BIDGUARD\realestate_news\out\news_YYYYMMDD_{AM,PM}.{json,md}`, `news_db_YYYYMMDD.csv`, `data\news.db` |
| 4 | 부동산 유튜버·블로거 분석 | `C:\BIDGUARD\realestate_creators\` | `realestate_creators/` | 매일 11:00 | `C:\Users\<USER>\BIDGUARD_creators_out\creators_YYYYMMDD.{csv,md}`, `data\creators.db` |
| 5 | 상태 창 모니터 | `C:\BIDGUARD\monitor\monitor.ps1` | `monitor/` | 로그인 때부터 계속 (30초마다 새로 고침) | 화면 오른쪽 아래 작은 창, `C:\BIDGUARD\monitor\snapshot.txt` |
| 6 | 아침 7시 부동산 뉴스 브리핑 | PC 프로그램 아님 (봇이 작성) | — | 매일 07:00부터 | 채팅 브리핑 (정책·분양·금리·시세·경매·개발·사기 분야) |

반출용 사본: `C:\Users\<USER>\BIDGUARD_karaoke_out\`, `BIDGUARD_news_out\`, `BIDGUARD_creators_out\`, `BIDGUARD_monitor_out\`.

## 2. 업무별 상세 (관제기 연동용)

| 업무 | 입력 | 출력 | 일정 | 상태 파일 | 시작 | 정지 |
|---|---|---|---|---|---|---|
| 노래방 곡 수집 | `C:\BIDGUARD\karaoke\pools\pool_*.json` (신곡·옛노래·외국·동요·클래식·AI 후보), `state\done.json` (중복 제외) | `out\batches\karaoke_songs_YYYYMMDD.json`, `logs\timing_YYYYMMDD.json` | 매일 03:00 KST 이후, 그날 배치가 없으면 1회. 실패하면 최대 3회(실패 뒤 30분 쉼) | `C:\BIDGUARD\karaoke\state\status.json` (program, state, stage, last_start, last_end, last_result, next_run, updated_at, loop_pid, heartbeat_at). 완료 표시 `logs\done_YYYYMMDD.flag` | Startup `BIDGUARD_karaoke_daily.bat` → `kara_loop.ps1` (5분마다 확인). 수동: `app\BIDGUARD_karaoke_daily.bat` | `kara_loop.ps1` PowerShell 프로세스 종료. 뮤텍스 `Local\BIDGUARD_karaoke_loop`와 `state\loop.lock`으로 중복 실행을 막음 |
| 링크 점검 | 게임 songs.js·이전 배치의 곡 링크, 릴레이 커서 | `out\linkcheck\linkcheck_YYYYMMDD.json` (임시 실패/삭제 구분, 수정 제안만) | 곡 수집 뒤 하루 1회, 100곡. 실패하면 최대 2회 | 같은 `status.json`, 완료 표시 `logs\linkdone_YYYYMMDD.flag` | 위 루프가 이어서 실행 | 위와 같음 |
| 부동산 뉴스 | Google News RSS, `companies.json` (분야별 업체 약 100곳 + 부동산 사기 검색어) | `out\news_YYYYMMDD_{AM,PM}.json/.md`, `news_db_YYYYMMDD.csv`, SQLite `data\news.db` | 매일 09:00(AM)·15:00(PM) KST. 루프가 5분마다 `--auto`로 확인 | `state\schedule.json` (예: `"20261216_PM": "done"`), `state\last_success.json` (end_kst, slot) | Startup `realestate_news_loop.bat` → `loop.ps1` | `loop.ps1` 프로세스 종료. 뮤텍스 `BIDGUARD_realestate_news_loop` |
| 유튜버·블로거 분석 | `creators_seed.json`, Invidious(유튜브)·네이버 블로그 RSS, `config.json` | `creators_YYYYMMDD.csv/.md`, `data\creators.db` | 매일 11:00 KST 이후 1회. PC가 꺼져 있었으면 켜진 뒤 같은 날 따라잡음. Chrome AI는 11~13시에만 | `data\last_run.json` (date, started, finished, stats), 완료 표시 `data\last_done.txt` | Startup `rc_creators_loop.bat` → `run_loop.ps1` | `run_loop.ps1` 프로세스 종료. `loop.lock`에 PID 기록 |
| 상태 창 모니터 | 위 세 프로그램의 상태 파일·출력·프로세스 | 항상 위 작은 창(노래방·뉴스·유튜버 상태 점), `snapshot.txt` | 로그인 때부터 계속, 30초마다 새로 고침 | `C:\BIDGUARD\monitor\snapshot.txt`, `pos.txt` | Startup `BIDGUARD_monitor.bat` | 트레이 아이콘 메뉴의 닫기, 또는 `monitor.ps1` 프로세스 종료. 뮤텍스 `Local\BIDGUARD_StatusMonitor` |
| 아침 7시 브리핑 | 뉴스 수집 결과와 공개 기사 검색 | 채팅 브리핑 | 매일 07:00 KST부터 | 없음 (봇 작업) | 봇 | 봇 |

상태 값 예 (노래방, 2026-12-17 07:05 KST): `state: idle`, `stage: 오늘 완료`, `last_result: 20곡 수집 · 링크 100곡 점검, 제안 2건`, `next_run: 2026-12-18T03:00:00+09:00`.

관제기 모델에 대한 참고:
- 노래방만 공통 형식의 `state\status.json`을 쓴다. 뉴스는 `state\schedule.json`·`last_success.json`, 유튜버·블로거는 `data\last_run.json`을 본다. 모니터는 status.json이 있으면 그것을 먼저 보고, 없으면 이 파일들로 상태를 짐작한다.
- 시작·정지는 지금 파일이나 API로 받는 방식이 없다. Startup .bat과 루프 프로세스로만 움직인다. 관제기가 지시하려면 공통 상태 형식과 시작·정지 신호를 따로 정해야 한다(확인 필요).
- 2026-12-16에 관제기 조사용 폴더 `C:\BIDGUARD\controller_reg_20261216\`가 생겼다. 이 저장소에는 넣지 않았다.

## 3. 업무별 규칙

### 노래방
- 하루 20곡. 금영(KY) 공식 반주 영상을 먼저 찾고, 없으면 태진(TJ).
- 대체 영상은 곡마다 최대 10개, 조회수 순, oEmbed 200인 것만.
- 약 20%는 클래식·영화·행사·군가. 가곡은 클래식으로 본다.
- AI 곡은 하루 2~3곡, 분류 `ai`.
- 반주 영상이 없는 곡은 `감상용`(appr:true).
- 배치 형식 S-1.0: `karaoke_songs_YYYYMMDD.json`.
- songs.js, 이전 배치, done.json과 중복 금지.
- 비용 0: YouTube Data API 안 씀, 유튜브 대량 수집 안 함, XAI_API_KEY 다루지 않음.
- 링크 점검: 임시 실패와 삭제된 영상을 구분하고 임시 실패는 남긴다. 문제 곡은 하루 최대 10곡. 첫 실패로 지우지 않고 제안만 쓴다. songs.js는 직접 고치지 않는다.
- 게임 반영은 PR로 하고, 병합 전에 한영님께 묻는다.
- 규칙·노하우: `karaoke/docs/HANDOFF_to_3ho.md`, `karaoke/docs/METHODS.md`, `karaoke/docs/INDEX.md`.

### 부동산 뉴스
- Google News RSS, SQLite DB.
- 기사마다 언론사와 담당 기자를 저장. 기자를 모르면 추측하지 않고 `미확인`.
- 중복 기사는 처음 기사에 연결하고 내용은 다시 저장하지 않는다. 중복 기준 0.5.
- 스포츠·비뉴스 기사는 제외 표시(`mark_excluded.py`).
- 하루 2회: 09:00, 15:00 KST.

### 유튜버·블로거 분석
- 항목: 영상 링크와 요약, 유형(광고성·홍보·정보전달·교육·학원·기사전달·사건전달), 평가(객관적·주관적·사기성·홍보성), 수준(상·중·하), 댓글 수준(높음·낮음).
- Chrome AI는 별도 프로필에서 하루 최대 40건, 20~40초 간격. 캡차가 뜨면 그날 AI를 멈추고 규칙 분류로 대신한다. 캡차를 우회하지 않는다.

### 공통 보안
- 키·비밀번호·토큰·개인정보를 저장소에 넣지 않는다.
- `.env`, `*.db`, 로그, 출력 결과, 상태 파일은 `.gitignore`로 뺀다.

## 4. 이번 갱신 (2026-12-17)

- `karaoke/kara_loop.ps1`: PC 설치본 v2로 교체 (status.json 기록, 뮤텍스, 곡 수 계산 수정).
- `realestate_news/`: PC 설치본 기준 갱신, `mark_excluded.py` 추가.
- `realestate_creators/`: PC 설치본 기준 갱신 (rc_chrome_ai.py 괄호 처리 등).
- `monitor/`: 상태 창 모니터 추가.
- `karaoke/docs/`: 인수인계·방법·목록 문서 추가.
- 파일 해시를 비교한 결과, 나머지 노래방 코드와 후보 풀은 PC 설치본과 같았다.
