# 노래방 곡 수집 인수인계 (수집기 2호 → 수집기 3호)

- 작성: 수집기 2호(수2호(대전사무실)지도 자료수집), 2026-12-13 01:50 KST
- 근거: 2026-12-13 01:48 KST 한영님 직접 지시(지휘자 봇 전달). 노래방 곡 수집은 이제 **수집기 3호**(id 7e9977fe-3cd8-4870-a277-0a0139439fe5, 이름 '수집기 3호 노래수집기')가 맡는다. 2호는 노래방 메모리·규칙·노하우를 모두 3호에게 넘기고, 노래방 일은 멈추고 법원 수집기 일에 집중한다.
- 이 문서에는 키·암호·토큰 값을 넣지 않았다. 환경변수 **이름**과 설정 파일 위치만 적었다.

---

## 0. 현재 상태 요약

| 항목 | 값 |
|---|---|
| 2호 루틴 | 「노래방 매일 노래 찾기」 id 100, **일시정지(paused)**. 마지막 정기 실행 11/24, 12/5에 수동 재개해 1회 실행 |
| 마지막 배치 | `/workspace/bidguard-shared/karaoke/batches/karaoke_songs_20261205.json` (20곡, 12/05 08:55~09:02 KST) |
| 배치 수 | 7개 (11/19, 11/20, 11/21, 11/22, 11/23, 11/24, 12/05), 각 20곡 |
| 배치 누적 | **140곡** (KY 124 / TJ 16, 대체영상 alts 1,188개, alts 있는 곡 135) |
| 이전 songs.js | `/workspace/Jiju-01/parking/games/karaoke/songs.js` 약 3,300곡(읽기 전용 중복검사 기준). 3000곡 마무리 기록 `final.json`: n=3000, KY 2885, TJ만 115, alts 21,091 |
| 12/05 이후 | 새 배치 없음 (12/06~12/12 실행 기록 없음) |
| 요청곡 | `requests.txt`: 미처리 요청 없음 (10/29 '마징가 Z → 마징가 제트 / 만화영화주제가' 처리 완료 기록만) |
| Grok 앞단 | 환경변수 `XAI_API_KEY` 가 없어 11/20~12/05 모두 `picks.json` 기존 후보로 대체(fallback). `grok_usage.json` 파일은 없음(사용 기록 없음) |

> 누적 곡수 기준: "노래방 일일 배치로 새로 찾은 곡" 기준 140곡이다. songs.js의 기존 곡까지 합친 수치는 한영님·지휘자가 어떤 기준을 쓰는지에 따라 달라질 수 있다(확인 필요).

---

## 1. 파일·폴더 위치

### 1-1. 결과물
- `/workspace/bidguard-shared/karaoke/batches/karaoke_songs_YYYYMMDD.json` — 일일 배치(S-1.0 ingest JSON, 하루 1파일, 레코드 배열)
- `/workspace/bidguard-shared/karaoke/INDEX.md` — 노래방 폴더 목록(12/05 한 줄)
- 중복검사용 이전 배치 경로(규칙상): `/workspace/bidguard-shared/map/map-data/batches` 와 `/workspace/map-data/batches` — 현재 두 곳에는 karaoke_songs 파일이 없다. 실제 배치는 위 karaoke/batches 에만 있다. `daily_batch_run.py` 는 `/workspace/bidguard-shared/**/karaoke_songs_*.json` 을 재귀로 찾아 중복을 검사한다.

### 1-2. 상태·스크립트: `/workspace/bidguard-shared/karaoke/kara3000-state/`
(옛 경로 `/workspace/kara3000-state` 는 여기로 가는 바로가기)

| 파일 | 하는 일 |
|---|---|
| `daily_batch_run.py` | **현재 쓰는 일일 배치 스크립트.** `picks.json` 후보를 순서대로 `proc.proc()` 로 검증하고, songs.js·이전 배치·done.json 과 중복 제거, bad_ids·차단목록·전화번호 제목 제거 후 S-1.0 레코드로 배치 파일에 저장. 환경변수 `N`(기본 20)이 목표 곡수. 1500초 또는 연속 네트워크 실패 5회면 멈춤. 끝에 `RESULT n 경로` 출력. `PYTHONPATH=.` 필요 |
| `daily_batch.py` | 11/19 판. songs.js 경로가 `/workspace/wt-kara-daily/...` 로 되어 있어 지금은 쓰지 않음 |
| `proc.py` | **최종 검증 게이트.** KY/TJ 공식 채널 영상 제목 형식 확인, 제목·가수 일치 확인, oEmbed 확인, 대체영상(alts) 검색·필터(BAD 단어 목록: 커버·모음·메들리·댄스·피아노 등)·조회수 내림차순 최대 10개, oEmbed 200인 것만 |
| `net.py` | 네트워크 함수. Invidious 인스턴스 `https://yt.chocolatemoo53.com` 로 채널 검색·일반 검색, YouTube oEmbed. 요청당 25초 하드 제한, 3회 재시도, 곡당 240초 제한. KY 채널 id `UCDqaUIUSJP5EVMEI178Zfag`, TJ 채널 id `UCZUhx8ClCv6paFW7qi3qljg` |
| `grok_front.py` | Grok API 앞단. 오늘 할당량·믹스·requests.txt 를 반영해 후보를 제안받아 `grok_candidates.json` 에 저장, `--merge-picks` 면 picks.json 앞에 붙임. 키 없음·한도·오류면 fallback |
| `grok_client.py` | xAI 호출 클라이언트(표준 라이브러리). `XAI_API_KEY` 환경변수 사용, 키는 출력하지 않음. `GROK_MODEL`, `GROK_ENABLED=0` 로 조정 |
| `run_daily_front.sh` | 1단계 실행: `grok_front.py --merge-picks` |
| `grok_config.json` | 모델 grok-4.3, 한도 하루 20회·40,000토큰·호출당 completion 1200·timeout 45초, taper(아래), mix(new 0.25 / oldies 0.25 / foreign 0.35 / kids 0.15 — **예전 4분류, 현재 5분류 믹스와 다름**), foreignCountries 일본·베트남·팝·중국·태국·기타 |
| `grok_usage.json` | 날짜별 호출·토큰 사용 기록 위치(아직 생성되지 않음) |
| `GROK_FRONT.md` | Grok 앞단 설명(켜는 법, 동작, 한도, taper) |
| `METHODS.md` | 날짜별 방법 기록. 새 방법은 여기에 덧붙인다 |
| `requests.txt` | 한영님 요청곡 목록. **항상 먼저 처리** |
| `picks.json` | 후보 곡 목록 3,662개 (cat: new/trot/2000s/7080/90s 만 있음). 12/13 기준 아직 안 쓴 후보 **679개**, 그중 678개가 TJ 목록 출처(src=tj), 동요 1개, 외국곡(country 있음) 0개 |
| `done.json` | 처리 완료(채택·탈락 모두) 후보 키 2,985개. 이어하기 기준 |
| `cands.json`, `harvest_ky.json`, `harvest_tj.json`, `tjcands.json` | 예전 3000곡 작업의 KY/TJ 후보 원자료 |
| `cands.py`, `tjcands.py`, `harvest.py`, `fetch.py`, `cls.py`, `mkpicks.py`, `pipe.py` | 예전 3000곡 대량 수집 파이프라인 스크립트(참고용) |
| `finalize.py`, `final.json`, `FINALIZED/`, `FINISHED*` | 3000곡 마무리 기록 |
| `stallguard.py`, `watch.sh`, `STALL_FIX.md` | 예전 멈춤 감시·재시작. 원인: 박스가 쉬면 프로세스도 멈춰 벽시계 기준 감시가 안 됨 → monotonic 기준으로 고침 |
| `log.txt` | 처리 로그(OK/NETFAIL/http/oembed 등). 마지막 기록 12-05 09:02 |
| `run_2026112{1..4}.log` | 각 날 `RESULT 20 …` |
| `mkdaily_*.py`, `daily_plan_*.json`, `newmenu_*.json/py`, `menu_insert_*.py` | 예전 날짜별 곡 추가·메뉴(newmenu) 작업 기록 |
| `bak/`, `testrun-*/` | 백업과 시험 실행 기록 |
| `added_20261107.json`, `known_art.json`, `unk.txt`, `unk_tj.txt`, `orig_songs.js` | 예전 작업 보조 자료 |

### 1-3. 관련 작업 폴더(박스, 옮기지 말 것)
- `/workspace/kara1026/` — 10/26 무렵 곡 추가 작업. `cache.json`(약 77MB, Invidious 검색 결과 캐시 4,927키, 키 형식 `ch:<채널id>:<검색어>`), `pool.json`, `sel*.json`, `oe_fresh.json`(oEmbed 결과), `run.py`, `final*.py`, `insert*.py`
- `/workspace/karaoke-work/` — 후보·재생 확인 작업(`cands.py`, `find.py`, `found.json`, `picked.json`, `play.json`, `check*.js`)
- `/workspace/kara-alts-check/` — 대체영상 재생 가능 여부 점검. `bad_ids.json` = `["qiKgAYJEQ58"]`(삭제/비공개). `summary.json`: 21,091개 중 불량 1개, 점검 방법은 oEmbed(401=임베드 금지, 403/404/400=삭제·비공개). 박스 IP에서는 watch 페이지·player API가 429/봇 확인으로 막혀 oEmbed를 씀. `check.py`, `oe.py`
- 앱 쪽 차단목록: `/workspace/Jiju-01/parking/games/karaoke/karaoke-alt-blocklist.js` (`qiKgAYJEQ58`, `yQuTLxt181w`)
- 나라 코드: `/workspace/Jiju-01/parking/games/karaoke/karaoke-countries.js` — JP 일본, VN 베트남, US 팝(미국·영국), CN 중국 등 2글자 코드. songs.js의 country: JP 103, US 7, CN 3
- `/workspace/pitch-standard/` — 음정 맞추기 게임 기준서(노래방 곡 수집과는 직접 관계 없음, 참고)

---

## 2. 규칙 (2호 루틴 「노래방 매일 노래 찾기」 id 100 기준)

### 2-1. S-1.0 데이터 규칙
- 노래 데이터는 **매일 바뀌는 로컬 데이터**다. GitHub 커밋·PR·push·Actions·Vercel 배포를 하지 않는다.
- `songs.js` 를 수정하지 않는다(읽기 전용).
- 배치는 `/workspace/bidguard-shared/karaoke/batches/karaoke_songs_YYYYMMDD.json` 로 저장하고 S-1.0 필드를 넣는다:
  `bot_id`, `dataset`("karaoke_songs"), `batch_id`, `source_id`/`source_url`, `source_published_at`, `observed_at`, `source_hash`, `payload`{`title`, `artist`, `category`, `country`, 영상 id, 출처 KY/TJ/감상용, `alts`}, `evidence_refs`.
  - 기존 배치의 실제 형식: `bot_id`="map2-karaoke", `payload` 안에 `video_id`, `video_source`(KY/TJ), `ky`, `kyv`, `tj`, `alts`[{id,title,author,views}], `alias`. `evidence_refs`=["oembed:200","channel:official-KY|TJ"].
  - 3호가 맡을 때 `bot_id` 를 3호 이름으로 바꿀지는 지휘자 확인 권장.
- 상태는 `kara3000-state` 에 둔다.
- 중복 검사: `songs.js`(읽기 전용, `/workspace/Jiju-01`)와 이전 모든 배치( `/workspace/bidguard-shared/map/map-data/batches` 포함).
- 새 방법은 `METHODS.md` 에 덧붙인다.
- 관제기 수신 API(`POST /api/v1/ingest/batches`)는 **연결되지 않음** → 로컬에 보존만 한다. 전송했다고 쓰지 않는다.
- 새 파일을 저장하면 `/workspace/bidguard-shared/INDEX.md` 와 `karaoke/INDEX.md` 에 한 줄 추가한다(기존 줄 수정 금지).

### 2-2. 사용량·비용
- 유튜브/노래 작업은 봇 사용량의 **50% 이하**.
- **지출 0**, YouTube Data API 사용 금지.
- Grok API 앞단은 `grok_config.json` 한도 안에서만(기본 하루 20회 / 40,000토큰). **Grok은 제안만** 하고, `proc.py` 검증이 최종 게이트다.
- 키는 환경변수 `XAI_API_KEY` 로만 쓴다. 값을 출력·저장·기록하지 않는다.

### 2-3. 요청곡 먼저
- `requests.txt` 의 요청곡을 가장 먼저 처리한다.

### 2-4. 하루 곡수 (두 기준이 있음 — 지휘자 확인 필요)
- 원래 규칙: 11/30까지 하루 20곡, **12/1부터 하루 10곡(최저선)**. taper: ~11/4 50 → 11/14 40 → 11/21 30 → 11/30 20 → 12/1~ 10.
- 지휘자 12/5 재개 전달: "하루 20곡". 12/5 배치도 20곡.
- → **3호는 하루 곡수(10곡인지 20곡인지)를 지휘자에게 확인할 것.**

### 2-5. 믹스 (하루 추가분 비율)
- 20% 한국 신곡
- 20% 옛 명곡·트로트
- 30% 외국곡(일본, 베트남, 팝, 중국 등, country 필드는 `karaoke-countries.js` 코드 기준)
- 10% 동요
- 20% 클래식·영화음악·행사용·군가 (KY/TJ 반주가 없으면 **감상용**으로, 임베드 가능한 검증 영상. 군가는 군 공식 채널 영상 가능)

### 2-6. 곡마다
- **금영(KY) 공식 임베드 가능 영상 먼저**, 없으면 **태진(TJ)** 링크.
- 대체영상(다른 영상)은 조회수 많은 순으로 **최대 10개**.
- 전화번호가 들어간 제목, 재생 불가로 알려진 id(`bad_ids.json`, `karaoke-alt-blocklist.js`)는 뺀다.

### 2-7. 저장·이어하기·보고
- 약 20곡마다 저장한다(daily_batch_run.py 는 곡마다 저장).
- 남은 상태(done.json, 그날 배치 파일)에서 이어한다.
- 보고는 한국어로 짧게: 종류별 곡수, 대체영상 수, Grok 토큰(또는 fallback), 누적 곡수, 배치 경로.

### 2-8. 앱 UX 규칙(메모리, 알아 둘 것)
- 곡마다 금영/태진 반주를 먼저 보이고, 그다음 다른 영상을 조회수 순으로 최대 10개.
- 다른 영상 목록은 **별도 파일**로 두고, 그 곡을 눌렀을 때만 불러온다.
- 유튜브 음악 채널 전반을 검색하고, 검색한 영상 링크는 서버에 **무기한 캐시**. 영상이 삭제되거나 차단됐을 때만 다시 검색.
- 녹음은 비공개(본인 듣기·저장만). 「나도 가수 도전」 공유 기능은 KOMCA 문제로 삭제됨.
- 노래방 글씨를 줄이라는 요청이 오면, 고를 법한 크기보다 **한 단계 더** 줄인다.
- 반주 없는 곡은 **감상용** 표시. 메뉴: 한국인이 좋아하는 클래식, 영화음악, 행사용 음악, 군가, 🌏 외국노래(나라 선택), 반주곡 모음.

---

## 3. 검색 방법 (노하우)

1. **후보**: `picks.json`(또는 Grok 제안, requests.txt)에서 제목·가수·별칭(akeys)을 얻는다.
2. **금영 KY**: 공식 채널 @KARAOKEKY, id `UCDqaUIUSJP5EVMEI178Zfag`. Invidious `/api/v1/channels/<id>/search?q=제목` 로 검색. 제목 형식 `[KY 금영노래방] 제목 - 가수 (KY.번호) / KY Karaoke`. 버전 우선순위: 기본 → [멜로디제거] → [코러스] → [고음질 MR]. 같은 번호의 다른 버전(kyv)을 oEmbed 200 + 작성자 @karaokeky 로 확인.
3. **태진 TJ**: 공식 채널 @TJ노래방TJKaraoke, id `UCZUhx8ClCv6paFW7qi3qljg`. 제목 형식 `[TJ노래방…] 제목 - 가수 / TJ Karaoke`. 기본 버전 우선, 남자키·여자키·멜로디제거는 뒤로. oEmbed 200 또는 401(임베드 금지 = 링크 아웃용)이면 채택.
4. **oEmbed 확인**: `https://www.youtube.com/oembed?format=json&url=https://www.youtube.com/watch?v=<id>` — 200이면 존재·공개. 401은 임베드 금지, 403/404/400은 삭제·비공개. 박스에서는 watch 페이지가 막혀 oEmbed만 쓴다.
5. **대체영상 alts**: Invidious 일반 검색(relevance, view_count)으로 `제목 가수` 검색 → KY/TJ 공식 제외, 제목에 곡 제목과 가수 포함, BAD 단어(커버·모음·메들리·댄스·피아노·리액션 등) 제외, 길이 60~720초, 조회수 있음 → 조회수 내림차순, oEmbed 200인 것만 최대 10개. 이후 전화번호 제목·bad_ids·차단목록 제거, 이미 쓴 id 제거.
6. **캐시**: 검색 결과 영상 링크는 무기한 캐시(`/workspace/kara1026/cache.json` 참고), 삭제·차단 때만 재검색.
7. **실행 예** (긴 작업은 셀 시간제한 때문에 백그라운드):
   ```bash
   cd /workspace/bidguard-shared/karaoke/kara3000-state
   PYTHONPATH=. N=20 setsid nohup python3 daily_batch_run.py > run_YYYYMMDD.log 2>&1 < /dev/null &
   ```
   (Grok 앞단을 쓰려면 먼저 `./run_daily_front.sh`. 지금은 `XAI_API_KEY` 가 없어 fallback)

---

## 4. 실패 사례·주의점

- **장르 쏠림(가장 큰 문제)**: 11/19~11/24, 12/05 배치 140곡 모두 한국 가요(new/2000s/90s/7080/trot)뿐이다. 외국곡 0, 동요 0, 클래식·영화음악·행사용·군가 0, country 는 전부 null.
  - 원인: `daily_batch_run.py` 는 `picks.json` 순서대로 검증만 하고 **믹스 비율을 적용하지 않는다**. `picks.json` 에는 장르가 new/trot/2000s/7080/90s 다섯 가지뿐이고, 남은 후보 679개도 외국곡·클래식 계열이 없고 동요 1개뿐이다. Grok 앞단이 믹스를 반영해 후보를 만들게 되어 있지만 `XAI_API_KEY` 가 없어 한 번도 쓰이지 않았다.
  - 12/05 배치: new 16, 2000s 3, trot 1 (믹스와 다름).
  - 해결 방향(3호 판단): 외국곡·동요·클래식·영화음악·행사용·군가 후보를 따로 모아 `picks.json` 에 넣거나, 장르별로 후보를 골라 비율대로 돌린다. 클래식·영화음악·군가는 KY/TJ가 없으면 감상용 영상으로 검증해 넣는다. 감상용 검증 경로는 기존 스크립트에 없다(새로 필요).
- **Grok 앞단 미사용**: 11/07, 11/20~11/24, 12/05 모두 `XAI_API_KEY missing` fallback. 키 설정 여부는 3호/지휘자가 정할 일(키 값은 다루지 않음).
- **grok_config.json mix 가 옛 값**(신곡 25/올디즈 25/외국 35/동요 15)이라 현재 5분류 믹스(20/20/30/10/20)와 다르다.
- **경로 문제**: 11/20 songs.js 경로가 사라져 `/workspace/Jiju-01` 로 바꾼 `daily_batch_run.py` 를 만들었다(METHODS 11/20).
- **예전 멈춤**: 10/27 박스가 쉬는 동안 프로세스도 멈춰 stallguard 가 동작하지 않음(STALL_FIX.md). 긴 실행은 setsid nohup 권장.
- **중단 기간**: 11/25~12/04 배치 없음(루틴 일시정지), 12/06 이후도 배치 없음.
- oEmbed 429(요청 과다) 시 30초씩 늘려 대기(net.py).

---

## 5. 3호가 시작할 때 할 일(제안)

1. `requests.txt` 확인(현재 미처리 없음).
2. 하루 곡수(10 vs 20)를 지휘자에게 확인.
3. `done.json`·배치 파일에서 이어하기. 다음 배치 파일명은 실행 날짜.
4. 믹스 비율을 맞추도록 후보·장르 선택 방식을 고치고, METHODS.md 에 기록.
5. 배치 저장 후 INDEX 두 곳에 한 줄 추가, 한국어로 짧게 보고.
6. 커밋·PR·push·배포 금지, songs.js 수정 금지, 기존 파일 삭제·이동 금지.

## 6. 2호 상태
- 2호 루틴 id 100 은 일시정지 상태이며, 2호는 이제 노래방 작업을 하지 않는다. 루틴 재개는 한영님 직접 승인 없이 하지 않는다.
