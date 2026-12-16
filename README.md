# BIDGUARD 3호 봇 프로그램 (검수용)

이 저장소는 BIDGUARD 3호 봇 세 프로그램을 외부 검수자(Claude, ChatGPT 등)가 소스와 실제 출력 샘플로 검토할 수 있게 모아 둔 공개 저장소다. 운영 비밀은 없다. API 키, 토큰, 비밀번호, 쿠키는 들어 있지 않다.

세 프로그램은 Windows PC `tvpc-samsung`에서 돈다. 공통 설치 루트는 `C:\BIDGUARD\`이고, 파이썬은 관리자 권한 없이 쓰는 임베디드 Python 3.12다. 스케줄은 작업 스케줄러를 쓰지 않는다. 로그인하면 Startup 폴더의 `.bat`이 숨김 PowerShell 루프를 띄우고, 루프가 한국시간(KST) 슬롯을 본다.

수집 결과를 서비스에 바로 넣는 경로는 아직 없다. 노래방 곡은 게임 저장소 [jijuclub-tech/Jiju-01](https://github.com/jijuclub-tech/Jiju-01)의 `songs.js`를 PR로 고치는 방식이다. 실시간 반영을 서비스 쪽에 요청하는 문서는 [REQUEST_REALTIME_PATH.md](REQUEST_REALTIME_PATH.md)다. 검수할 때 어디부터 볼지는 [REVIEW_GUIDE.md](REVIEW_GUIDE.md)다.

| 프로그램 | 폴더 | 하는 일 | 상태 |
| --- | --- | --- | --- |
| 노래방 곡 수집·링크 점검 | `karaoke/` | 하루 20곡 수집, 기존 곡 100곡 링크 점검 | Linux에서 시뮬레이션까지 완료. PC 설치는 전. 첫 PC 실행 예정 **2026-12-14 03:00 KST** |
| 부동산 업체 뉴스 | `realestate_news/` | 주요 업체·부동산 사기 기사를 무료 구글 뉴스 RSS로 수집 | **개발·시험 중 (2026-12-13 기준 스냅샷)** |
| 부동산 유튜버·블로거 | `realestate_creators/` | 채널·블로그 활동을 모아 규칙과 선택적 Chrome AI로 분류 | **개발·시험 중 (2026-12-13 기준 스냅샷)** |

데이터 소스는 모두 무료다. YouTube Data API, 유료 뉴스 API, 유료 AI API는 쓰지 않는다.

---

## 1. 노래방 (`karaoke/`)

### 목적

BIDGUARD 노래방 게임에 넣을 곡을 하루 20곡 모으고, 이미 들어가 있는 곡의 영상 링크가 살아 있는지 하루 100곡씩 릴레이로 확인한다. 죽은 링크를 바로 지우지 않는다. 제안만 파일로 남긴다. `songs.js`는 수정하지 않는다.

### 동작

런타임 배치는 `C:\BIDGUARD\karaoke\` 아래다. 검수 스냅샷은 `app\` 안 스크립트를 `karaoke\` 루트에 펼쳐 두었다. PC에 넣을 때는 파이썬 스크립트와 `kara_loop.ps1`을 `app\`으로 두고, `pools\`, `state\`, `out\`, `logs\`, `python\`은 `karaoke\` 바로 아래에 둔다. `kara_daily_pc.py`는 자기 위치의 한 단계 위를 설치 루트로 본다.

```
C:\BIDGUARD\karaoke\
  python\python.exe          임베디드 Python 3.12
  app\                       kara_daily_pc.py, kara_linkcheck_pc.py, net.py, proc.py, kara_loop.ps1
  pools\                     pool_*.json, 추가분은 extra_<장르>*.json
  state\                     done.json, 잠금, 링크 점검 커서·제안, dedupe\ (songs_a.js / songs_b.js 읽기 전용 사본)
  out\batches\               karaoke_songs_YYYYMMDD.json
  out\linkcheck\             linkcheck_YYYYMMDD.json
  logs\
```

`BIDGUARD_karaoke_daily.bat`을 Startup 폴더에 두면 로그인 때 숨김 PowerShell이 `kara_loop.ps1`을 실행한다. 루프는 5분마다 깨어나, KST 03:00 이후 그날 완료 플래그(`logs\done_YYYYMMDD.flag`)가 없으면 수집을 하루 최대 3번 시도한다. 수집이 끝났거나 3번을 다 쓰면 링크 점검을 하루 최대 2번 시도한다. 루프 잠금 파일과 각 스크립트의 잠금 파일로 같은 작업을 겹쳐 돌리지 않는다. 결과 JSON 사본은 `C:\Users\<USER>\BIDGUARD_karaoke_out\`에 복사한다. 2026-12-17 갱신에서 사용자 폴더 구간을 `C:\Users\<USER>`로 바꿨다.

하루 20곡의 칸은 아래와 같다. 칸을 못 채우면 외국곡, 가곡·클래식, 신곡, 옛노래, 동요 순으로 보충한다. `event`와 `military`는 날짜 순번에 따라 그날 하나만 1곡이다.

| 칸 | 목표 | 풀 |
| --- | --- | --- |
| new | 4 | `pool_new.json` |
| old (trot, 7080, 90s, 2000s) | 4 | `pool_old.json` |
| foreign JP / US / CN / VN | 각 1 | `pool_foreign.json` |
| ai | 2 | `pool_ai.json` |
| kids | 2 | `pool_kids.json` |
| gagok, classic, ost | 각 1 | `pool_classical.json` |
| event 또는 military | 1 | `pool_classical.json` |

후보 수(이 스냅샷): new 742, old 636, foreign 582, kids 195, classical 142, ai 12.

곡 하나의 처리:

1. 모드가 `kytj` 또는 `auto`이면 금영(KY) 공식 채널을 먼저 찾고, 이어서 태진(TJ) 공식 채널을 찾는다. 제목의 `(KY.번호)` / `[TJ노래방]` 형식이 곡·가수와 맞을 때만 인정한다. KY 대표 영상은 oEmbed 200이고 작성자 URL이 금영 채널일 때 `kyv`로 둔다. TJ는 oEmbed 200 또는 401(임베드 금지)이면 받는다.
2. 공식 반주가 없고 모드가 `auto` 또는 `view`이면 감상용으로 넘어간다. Invidious 검색 뒤 조회수 순으로 최대 11개를 oEmbed 200으로 확인하고, 첫 영상을 대표로, 나머지를 대체 영상으로 둔다.
3. 대체 영상(`alts`)은 조회수 내림차순, 최대 10개, 길이 60–720초(감상용 후보는 풀의 `maxlen`). 제목에 곡명과 가수 키가 있고, 노래방·커버·리액션·쇼츠·재생목록 등 제외어가 없어야 한다. oEmbed가 200인 것만 남긴다. 제목에 한국 휴대폰 번호 패턴이 있으면 버린다.
4. 대표 영상은 KY가 있으면 KY, 없으면 TJ, 둘 다 없으면 감상용이다.
5. 이미 `songs.js` 사본이나 이전 배치에 있는 제목·가수, 이미 쓴 영상 ID, `bad_ids`·차단 목록은 건너뛴다. 네트워크가 연속 5번 실패하면 그날 수집을 멈춘다.

링크 점검(`kara_linkcheck_pc.py`)은 `songs.js` 사본과 이전 배치를 이어서 커서로 하루 100곡을 고른다. 곡마다 대표 링크(`ky`, `kyv`, `tj` 또는 감상용 `video_id`)와 대체 영상을 oEmbed로만 확인한다.

- HTTP 400, 401, 403, 404는 하드 실패다. 서로 다른 날에 하드 실패가 두 번 쌓이면 `deleted_confirmed`다.
- 금영 `ky`와 태진 `tj`의 401은 임베드 금지로 보고 정상(`ok`)이다. 게임은 `kyv` 또는 바깥 링크를 쓴다. `kyv`와 대체 영상의 401은 재생 불가다.
- 그 외 오류와 시간 초과는 일시 실패다. 같은 실행에서 60초 뒤, 다시 60초 뒤에 한 번씩 재시도한다(시험 모드는 5초).
- oEmbed 429가 연속 5번이면 그날 점검을 중단한다.
- 삭제가 확정된 곡은 하루 최대 10곡만 제안으로 기록한다. 같은 내용이면 다시 쓰지 않는다. 제안 동작은 `replace`(다른 공식 링크), `replace_with_alt_as_감상용`, `remove_song_or_re-search`, `remove_alt`다. 곡과 링크는 지우지 않는다.

### 데이터 소스 (무료)

| 소스 | 용도 | 간격 |
| --- | --- | --- |
| Invidious `https://yt.chocolatemoo53.com/api/v1` | 금영 채널 `UCDqaUIUSJP5EVMEI178Zfag`, 태진 채널 `UCZUhx8ClCv6paFW7qi3qljg` 검색, 일반 검색 | 요청 사이 1.2초. 429는 점점 길게(최대 약 90초), 그 외 오류는 재시도 3번 |
| YouTube oEmbed `https://www.youtube.com/oembed` | 영상 존재·제목·작성자 확인. Data API는 쓰지 않음 | 성공 후 0.4초. 429면 30·60·90초 |

풀 생성 스크립트 `build_pools.py`와 손목록 `hand_foreign.txt`, `hand_other.txt`는 후보 JSON을 만들 때 쓴 재료다. `build_pools.py` 안의 경로는 빌드 머신 경로라서 PC 실행 경로가 아니다. 매일 도는 코드는 `pools\pool_*.json`만 읽는다. 나중에 후보를 보태려면 `pools\extra_<장르>*.json`을 넣으면 수집기가 합친다.

### PC에서 설치·실행

1. 임베디드 Python 3.12를 `C:\BIDGUARD\karaoke\python\python.exe`에 둔다.
2. `kara_daily_pc.py`, `kara_linkcheck_pc.py`, `net.py`, `proc.py`, `kara_loop.ps1`을 `C:\BIDGUARD\karaoke\app\`에 둔다.
3. `pools\`를 `C:\BIDGUARD\karaoke\pools\`에 둔다.
4. `state\dedupe\`에 읽기 전용 `songs_a.js` 또는 `songs_b.js`, 필요하면 `bad_ids.json`, `karaoke-alt-blocklist.js`를 둔다. 이 스냅샷에는 그 사본이 없다.
5. `BIDGUARD_karaoke_daily.bat`을 Startup 폴더에 복사하고 로그인한다. 루프가 KST 03:00 이후에 하루 1회 수집과 링크 점검을 돌린다.

시험(상태 파일을 본 실행용으로 덮지 않음):

```bat
set TEST=1
set N=2
python app\kara_daily_pc.py
set LC_SONGS=5
set LC_SELFTEST=1
python app\kara_linkcheck_pc.py
```

### 출력 파일과 레코드

수집 결과는 JSON 배열이다. 원소 하나의 겉 필드와 `payload`는 아래와 같다. 실제 20곡은 `karaoke/sample_batch_20261213.json`이다.

| 필드 | 의미 |
| --- | --- |
| `bot_id` | `map2-karaoke` |
| `dataset` | `karaoke_songs` |
| `batch_id` | `karaoke_songs_YYYYMMDD` |
| `source_id` | `youtube:` + 대표 영상 ID |
| `source_url` | `https://www.youtube.com/watch?v=` + 대표 영상 ID |
| `source_published_at` | 현재는 항상 `null` |
| `observed_at` | 수집 시각, KST ISO 8601 |
| `source_hash` | payload를 정렬한 SHA-256 |
| `evidence_refs` | `oembed:200`, `channel:official-KY` 또는 `channel:official-TJ`, 감상용이면 `video:감상용`과 `author:...` |
| `payload.title`, `artist`, `alias` | 곡명, 가수, 별칭 |
| `payload.category` | `new`, `trot`, `7080`, `90s`, `2000s`, `foreign`, `ai`, `kids`, `gagok`, `classic`, `ost`, `event`, `military` |
| `payload.country` | 외국곡·일부 AI곡의 국가 코드. 없으면 `null` |
| `payload.video_id`, `video_source` | 대표 영상과 출처 `KY` / `TJ` / `감상용` |
| `payload.ky`, `kyv`, `tj` | 공식 영상 ID. 없으면 `null` |
| `payload.alts[]` | `{id, title, author, views}` 최대 10개 |

링크 점검 보고서 `linkcheck_YYYYMMDD.json`에는 날짜, 단계별 시각, 곡별 링크 수, `checked`, `ok`, `temp_fail`, `hard_fail_today`, `deleted_confirmed`, `proposals`가 있다. 곡별 상태는 `state\linkcheck_state.json`의 `ids`에 `ok` / `temp` / `suspect` / `deleted_confirmed`로 남고, 제안은 `state\linkcheck_proposals.json`에 쌓인다. 시간 기록은 `logs\timing_YYYYMMDD.json`이다. `karaoke/sample_timing_test.json`은 시험일 `20261299`에 신곡 1곡을 15.7초에 받은 기록이다.

### 현재 상태

Linux 박스에서 시뮬레이션까지 했다. 운영자가 보고한 결과는 5곡·13링크를 6.6초에 처리한 실행과, 곡 1개를 약 16초에 수집한 실행이다. 후자는 `sample_timing_test.json`에 있다. `sample_batch_20261213.json`은 곡 20개의 실제 출력이다. PC 설치는 아직이고, 첫 PC 실행은 **2026-12-14 03:00 KST**로 잡혀 있다.

### 알려진 한계

- 공개 Invidious 인스턴스 한 곳에 의존한다. 그 호스트가 막히면 수집이 멈춘다.
- oEmbed는 임베드 가능 여부만 알려 준다. 지역 제한·연령 제한·나중에 비공개로 바뀌는 경우는 401/403 재시도 규칙에 기대야 한다.
- 잠금이 살아 있는지는 Windows `tasklist`로 본다. PC 밖에서 그 명령이 없으면 잠금을 살아 있는 것으로 본다.
- `source_published_at`은 채우지 않는다.
- 풀 생성기와 손목록은 검수 편의를 위한 재료이고, 매일 루프는 풀 JSON만 읽는다.
- `state\dedupe\`의 `songs.js` 사본이 없으면 기존 곡과의 중복 제거가 약해진다.

---

## 2. 부동산 뉴스 (`realestate_news/`)

상태: **개발·시험 중 (2026-12-13 기준 스냅샷).**

### 목적

주요 부동산 관련 업체 약 100곳과 부동산 사기 주제를, 무료 구글 뉴스 RSS로 하루 두 번 모아 SQLite에 넣는다. 기사마다 언론사와 담당 기자를 남긴다. 기자를 페이지에서 확인하지 못하면 `미확인`이고, 이름을 추측해서 채우지 않는다. 본문은 저장하지 않는다. 같은 기사는 첫 기사에 링크만 건다.

### 동작

`install.bat`이 폴더를 `C:\BIDGUARD\realestate_news`로 복사하고, Startup에 `realestate_news_loop.bat`을 만든다. 파이썬은 `C:\BIDGUARD\karaoke\python\python.exe`를 쓰고, 없으면 이 폴더에 Python 3.12 embed를 받는다. `loop.ps1`은 이름 있는 뮤텍스로 루프를 하나만 두고, 5분마다 `news_collector.py --auto`를 호출한다.

`--auto`는 KST 09:00(AM), 15:00(PM)이 지났고 그날 그 슬롯이 아직 `done`이 아니면 돈다. 슬롯 실패는 최대 3번, 시도 사이 30분이다. 더 늦은 슬롯이 성공하면 그날의 더 이른 슬롯도 덮인 것으로 표시한다. PC가 꺼져 있었으면 다음 루프가 놓친 슬롯을 따라잡는다. 검색 창은 기본 12시간이고, 마지막 성공과의 간격이 더 길면 최대 72시간까지 늘린다.

업체는 `companies.json` 100곳이다. 분야별 수는 건설사·시공사 12, 중개·감정평가·신탁사 12, 금융(주담대·PF) 12, 인테리어·자재 12, 디벨로퍼·시행사 11, 리츠·자산운용 11, 부동산 플랫폼·프롭테크 11, 공공기관 10, 경매·공매 정보업체 9다. 질의는 업체명과 별칭 최대 3개를 OR로 묶고, 제목에 이름·별칭이 있을 때만 받는다. `exclude` 문자열이 제목에 있으면 버린다.

이어서 주제 6개를 검색한다. `부동산 사기`, `전세사기`, `깡통전세`, `분양사기`, `기획부동산`, `경매 사기`.

위험어는 제목에만 표시한다. 예: 사기, 소송, 부도, PF, 압수수색, 횡령, 회생, 파산, 깡통전세, 미분양, 피해자. 주제 검색으로 들어온 기사도 위험 표시를 단다. 위험어는 분류 꼬리표이고, 기사 내용의 사실 판단이 아니다.

그다음 구글 뉴스 링크를 원문 URL로 푼다. 옛 링크는 base64에서 주소를 읽고, 새 링크는 구글 뉴스 페이지의 서명으로 batchexecute를 한 번 호출한다. 원문이 풀린 뒤에만 기사 페이지를 한 번 받아 기자 이름을 찾는다. 순서는 meta 작성자, JSON-LD `author`, 본문 앞 1500자와 뒤 1500자의 `OOO 기자` 형태다. 이메일는 그 이름 근처에서만 읽는다. 못 찾으면 비운다.

중복은 제목을 다듬은 뒤(양 끝의 짧은 대괄호·괄호 꼬리표를 벗기고 공백과 기호를 지운 문자열) 2-gram Jaccard다. 임계값은 약 0.6, 비교 시각 차이는 48시간, 최근 대표 기사는 최대 3000건·60시간이다. 점수가 0.6 이상이면 `duplicates`에만 넣고 본문·스니펫을 다시 저장하지 않는다. 대표 기사의 `dup_count`만 올린다. 0.4 이상 0.6 미만은 로그에만 남기고 새 기사로 저장한다. 먼저 게시된 기사가 대표가 되도록 후보를 게시 시각 순으로 처리한다.

요청 사이 대기는 1.5초다. 429와 5xx는 20초 뒤, 60초 뒤에 재시도한다. 원문 해석이 연속 3번 실패하면 30초를 더 쉰다. 보강 단계 예산은 2400초이고, 넘으면 나머지 후보의 원문 풀기와 기자 확인을 건너뛴다. 검색 실패 비율이 절반 미만일 때만 그 실행을 성공으로 보고 스케줄을 갱신한다.

위험 기사 최대 10건은 `C:\BIDGUARD\realestate_creators\ai_summary_cli.py`가 있을 때만 Chrome AI 요약 훅을 탄다. 그 파일이 없으면 훅은 아무 것도 하지 않는다. 캡차 등으로 멈추면 그날은 다시 부르지 않는다.

수동 실행: `python news_collector.py --slot AM [--limit 10] [--hours 12]`. `--limit`은 업체 목록을 듬성듬성 줄인다.

결과 복사 위치의 기본값은 `C:\Users\<USER>\BIDGUARD_news_out`이다. 2026-12-17 갱신에서 코드의 실행 기본값도 `C:\Users\<USER>`로 바꿨다.

### 데이터 소스 (무료)

구글 뉴스 RSS `https://news.google.com/rss/search` (`hl=ko`, `gl=KR`, `ceid=KR:ko`, 질의에 `when:<시간>h`). 표준 라이브러리만 사용한다. 유료 뉴스 API는 없다.

### 출력 파일

한 슬롯마다:

- `out\news_YYYYMMDD_AM.json` 또는 `_PM.json` (같은 파일이 있으면 `_2`처럼 번호를 붙인다)
- 같은 이름의 `.md`
- `out\news_db_YYYYMMDD.csv` (그날 수집분, 중복 URL을 대표 기사 행에 붙임)
- DB `data\news.db`
- 상태 `state\schedule.json`, `seen.json`, `last_success.json`

JSON 겉모양은 `{ "meta", "articles", "duplicates_of_older" }`다. `articles[]`의 주요 필드는 `title`, `link`(구글 뉴스 링크), `url`(원문), `source`(언론사), `pub_kst`, `companies`, `sectors`, `topics`, `risk_words`, `risk`, `url_status`, `reporters`, `reporter_email`, `reporter_how`, `snippet`(meta description 최대 200자), `id`, `dups`다. 훅이 성공하면 `ai_summary`, `ai_source`가 붙는다.

`sample_news_20261213_AM.md`는 2026-12-13 02:42–03:00 KST에 업체 10곳·48시간 창으로 돌린 시험 결과다. 후보 175건, 대표 기사 140건, 중복 35건, 기자 확인 128/175(73.1%), 약 1119초. 전체 100곳 운영 실행이 아니다. 공개 저장소용으로 기자 이메일 50곳(고유 39개)은 `<redacted>`로 바꿨다.

### DB 스키마 (`newsdb.py`)

`sources`

| 열 | 설명 |
| --- | --- |
| `id` | 정수 PK |
| `press` | 언론사, UNIQUE |
| `domain` | 원문 도메인 |

`reporters`

| 열 | 설명 |
| --- | --- |
| `id` | 정수 PK |
| `name`, `press` | 기자 이름과 언론사, UNIQUE(name, press) |
| `email` | 바이라인 근처에서 읽은 주소. 없으면 빈 문자열 |
| `first_seen`, `last_seen`, `article_count` | 처음·마지막 수집 시각, 기사 수 |

`articles`

| 열 | 설명 |
| --- | --- |
| `id` | 정수 PK |
| `url` | 원문 URL, UNIQUE |
| `gnews_link` | 구글 뉴스 RSS 링크 |
| `title`, `press` | 제목, 언론사 |
| `reporter`, `reporter_email` | 이름 목록(쉼표), 이메일 |
| `reporter_status` | 이름을 찾으면 `확인`, 아니면 `미확인` |
| `reporter_source` | `meta:...`, `jsonld`, `text` 등 이름을 찾은 방법 |
| `published_at`, `collected_at` | 게시 시각, 수집 시각 (`YYYY-MM-DD HH:MM:SS` KST) |
| `run` | `AM` 또는 `PM` |
| `query`, `company`, `sector` | 주제, 업체, 분야 (쉼표 연결) |
| `risk_flags` | 위험어 또는 `사기 주제` |
| `snippet` | 설명 최대 200자. 중복 기사는 여기에 본문을 다시 넣지 않음 |
| `url_status` | `b64`, `batch`, `미해결:...` 등 |
| `dup_count` | 이 글을 대표로 가리키는 중복 수 |
| `ai_summary`, `ai_source` | 선택적 AI 요약과 출처 |

`duplicates`

| 열 | 설명 |
| --- | --- |
| `id` | 정수 PK |
| `dup_url` | 중복 기사 URL, UNIQUE |
| `dup_title`, `press`, `reporter`, `published_at`, `collected_at` | 중복 쪽 메타데이터 |
| `primary_article_id` | 첫 대표 기사 id |
| `similarity` | Jaccard 또는 제목 동일(1.0) |
| `match_kind` | `제목동일` 또는 `제목유사` |

### 알려진 한계

- 시험 스냅샷은 업체 10곳이다. 100곳 전체의 소요 시간과 실패율은 아직 PC 운영 수치가 아니다.
- 구글 뉴스 서명 해석은 페이지 형식에 묶여 있어 깨질 수 있다. 실패하면 URL은 구글 뉴스 링크인 채로 남고 `url_status`에 이유를 적는다.
- 기자 추출은 규칙이다. 샘플의 `인벤 · 미국`처럼 이름 칸에 기자가 아닌 값이 들어갈 수 있다. 확신이 없으면 `미확인`으로 비우는 쪽이 현재 정책이다.
- 제목 Jaccard 0.6은 짧은 제목에서 서로 다른 기사를 붙이거나, 제목을 크게 바꾼 같은 기사를 놓칠 수 있다.
- 스니펫은 페이지 meta description이다. 기사 전문을 저장하지는 않는다.
- `reporter_email`은 공개된 바이라인 주소다. 이 공개 저장소 샘플에서는 지웠다. DB와 CSV에는 수집기가 채울 수 있으므로 운영 반출본은 접근을 제한해야 한다.

---

## 3. 부동산 유튜버·블로거 (`realestate_creators/`)

상태: **개발·시험 중 (2026-12-13 기준 스냅샷).**

### 목적

부동산 유튜브 채널과 네이버 블로그의 새 글을 모아, 유형·평가·수준·댓글 수준을 붙이고 하루치 CSV·Markdown으로 뽑는다.

유형은 `광고성` / `홍보` / `정보전달` / `교육` / `학원` / `기사전달` / `사건전달`이다. 평가는 `객관적` / `주관적` / `사기성` / `홍보성`이다. 수준은 `상` / `중` / `하`다. 댓글 수준은 `높음` / `낮음`이고, 댓글이 3개 미만이면 `판정불가`다.

### 동작

설치 경로는 `C:\BIDGUARD\realestate_creators`다. `install_on_pc.ps1`이 로그·DB·화면저장 폴더를 만들고 Startup에 `rc_creators_loop.bat`(내용은 `start_loop.bat`)을 복사한 뒤 루프를 시작한다. 파이썬은 노래방 쪽 임베디드를 읽고, 없으면 이 폴더에 3.12 embed를 받는다.

`run_loop.ps1`은 5분마다 깨어나, KST 11:00 이후 그날 `data\last_done.txt`가 오늘이 아니면 `run_daily.py`를 한 번 돌린다. PC가 11시에 꺼져 있었으면 같은 날 안에 따라잡는다. 실패하면 1시간 뒤 재시도한다. Chrome AI는 11시 이상 13시 미만에만 호출한다. 11시 전에 끝난 수집이나 13시 이후의 재시도는 규칙 분류만 한다.

하루 단계:

1. `creators_seed.json`의 제작자 61곳을 upsert (YouTube 41, 네이버 블로그 20). 주제는 투자·종합 28, 경매·공매 10, 부동산 뉴스 9, 청약·분양 6, 부동산 학원·강사 6, 재개발·재건축 2.
2. 수집. 채널에 기존 항목이 없으면 최신 3개, 이후에는 하루 채널당 신규 최대 5개.
3. 규칙 분류(`reviewer=rule`, `rule_based=1`).
4. 선택적 Chrome AI. `config.json` 기준 하루 최대 40건, 질문 사이 20–40초. 캡차, 비정상 트래픽, 로그인 벽, AI 모드 미제공, 일반 검색으로의 이동이 보이면 그날 AI를 멈추고 `shots\`에 화면을 저장한다. 캡차를 풀거나 우회하지 않는다. 전용 `chrome_profile`, 디버그 주소는 `127.0.0.1:9333`만, 창은 화면 밖에 둔다.
5. `creators_YYYYMMDD.csv`와 `.md`를 출력 폴더에 쓴다. Windows 기본 출력 폴더는 코드상 `C:\Users\<USER>\BIDGUARD_creators_out`이다.

YouTube는 Invidious `https://yt.chocolatemoo53.com/api/v1`의 채널 최신 목록, 영상 상세, 인기 댓글 최대 20개다. 상세가 비면 공개 시청 페이지 HTML에서 `og:title`, `shortDescription`, `viewCount`만 읽는다. `youtube.com/feeds/videos.xml`은 robots.txt가 Disallow라서 쓰지 않는다. 네이버는 `https://rss.blog.naver.com/<id>.xml`이다. 일반 수집 요청 사이는 1–2초다. 로그인과 차단 우회는 없다.

중복은 `content_hash`다. 설명을 정규화한 길이가 60자 이상이면 설명 앞 400자로 해시를 만들어 채널이 달라도 같은 내용으로 본다. 설명이 그보다 짧으면 같은 제작자의 같은 제목만 같다. 같으면 `duplicates`에 URL만 연결하고 설명과 댓글은 다시 저장하지 않는다. 표시용 분류 우선순위는 `chrome_ai` > `bot` > `rule`이다. AI 응답 파싱에 실패하면 `chrome_ai_raw`로만 보관하고 표시에는 쓰지 않는다.

`make_seed.py`는 시드를 다시 만들 때 쓰는 1회용 스크립트다. 이 스냅샷에는 그 스크립트가 읽는 `verify_channels.json`이 없고, 결과물 `creators_seed.json`은 들어 있다.

시험 샘플 `sample_creators_20261213.md`는 2026-12-13 02:56 KST, 제작자 61명, 항목 12건, 전부 규칙 분류다. YouTube 쪽은 설명이 거의 없어 요약이 제목 근거로 남고 수준이 `하`인 경우가 많다. 블로그 RSS는 요약문이 있어 수준 `상`이 있고 댓글은 `판정불가`다.

### DB 스키마 (`rc_db.py`)

`creators`: `id`, `platform`(`youtube`|`naver_blog`), `name`, `url` UNIQUE, `channel_id`, `blog_id`, `subscribers`, `topic`, `active`, `verified_at`, `note`.

`items`: `id`, `creator_id`, `platform`, `item_key` UNIQUE (`yt:<videoId>` 또는 `nb:<blogId>:<postId>`), `url` UNIQUE, `title`, `published_at`, `views`, `likes`, `comment_count`, `description`, `content_hash`, `source`, `author`, `collected_at`, `updated_at`.

`comments`: `id`, `item_id`, `comment_id`, `author`, `text`, `likes`, `published_text`, `collected_at`. UNIQUE(`item_id`, `comment_id`).

`classifications`: `id`, `item_id`, `reviewer`(`rule`|`bot`|`chrome_ai`, 파싱 실패 보관은 `chrome_ai_raw`), `rule_based`, `type`, `assessment`, `quality`, `comment_quality`, `summary`, `signals`(JSON), `prompt`, `raw_answer`, `created_at`. UNIQUE(`item_id`, `reviewer`).

`duplicates`: `id`, `dup_url` UNIQUE, `dup_title`, `creator_id`, `published_at`, `original_item_id`, `reason`, `source`, `detected_at`.

`runs`: `id`, `started_at`, `finished_at`, `stats`(JSON), `notes`.

CSV 열: 제작자, 플랫폼, 주제, 제목, 링크, 게시일(KST), 조회수, 좋아요, 댓글수, 출처, 요약, 유형, 평가, 수준, 댓글수준, 분류자, 규칙기반, 수집시각(KST).

### 알려진 한계

- 규칙 분류는 단어 횟수다. 풍자, 반어, 맥락을 읽지 못한다. 임계값은 `rc_classify.py`에 그대로 있다. 광고 표식이 1번이면 `광고성`, 사건 단어 가중치 3 이상이면 `사건전달`, 학원 3 이상이면서 교육보다 크면 `학원`, 홍보 6 이상이면서 뉴스·교육이 3 미만이면 `홍보`, 뉴스 3 이상이면서 교육 이상이면 `기사전달`, 교육 3 이상이면 `교육`, 나머지는 `정보전달`이다.
- 사기성 평가는 확정수익, 원금보장, 리딩방, 선입금 같은 문구가 1번이라도 있을 때다. 정상적인 위험 고지와 구분하지 못한다.
- Invidious가 좋아요를 0으로 주는 경우가 있어 좋아요는 비울 수 있다. 조회수가 있는데 좋아요가 없으면 수준 가산도 하지 않는다.
- 블로그는 RSS 요약만 있다. 본문 전체와 댓글은 없다.
- Chrome AI는 구글 검색 AI 모드 화면을 읽는 자동화다. 캡차에서 멈추도록 되어 있고, 우회 코드는 없다. 이용약관 적합성은 아래 검수 항목이다.
- 샘플 12건은 시드 61곳의 하루치 전체가 아니다.

---

## 검수 요청 사항

코드를 읽고, 가능하면 샘플(`sample_batch_20261213.json`, `sample_news_20261213_AM.md`, `sample_creators_20261213.md`, `sample_timing_test.json`)과 맞춰 봐 달라. 라이브 사이트에 대량 요청을 보내지 말고 검토해 달라. 답은 프로그램별로, 문제·근거(파일과 함수)·고쳐야 할 방향 순으로 주면 된다.

### 견고성

- Invidious 단일 호스트, 구글 뉴스 batchexecute 서명 해석, oEmbed만으로 삭제와 일시 장애를 나누는 규칙이 실사용에서 버틸 수 있는가.
- 노래방 수집의 연속 5회 네트워크 실패 중단, 링크 점검의 429 연속 5회 중단, 뉴스의 2400초 예산과 검색 실패 50% 성공 판정이 데이터를 조용히 빼먹거나 반대로 나쁜 데이터를 성공으로 남기는가.
- Windows `tasklist` 잠금, Startup 루프, 뮤텍스, `run.lock` 유효 시간(뉴스 2시간, 크리에이터 4시간)이 죽은 프로세스 뒤에도 복구되는가.
- 뉴스 기자 규칙이 샘플의 `미국` 같은 오탐을 얼마나 내는가. `미확인`으로 남기는 분기와 이름을 채우는 분기 중 어디를 더 조여야 하는가.

### 호출 간격과 예의

- 노래방 Invidious 1.2초·oEmbed 0.4초, 뉴스 1.5초와 429 대기(20초·60초), 크리에이터 1–2초, Chrome AI 하루 40건·20–40초 간격이 공개 인스턴스와 구글·네이버에 대한 예의로 충분한가.
- 링크 점검이 곡 100개 × (대표 수개 + 대체 최대 10)라서 oEmbed가 하루 수백 번이 될 수 있다. 간격을 더 벌려야 하는가.
- 캡차·429·5xx에서 멈추고 우회하지 않는 현재 동작으로 충분한가. 재시도 횟수를 줄여야 할 곳이 있는가.

### 중복 판정 품질

- 뉴스 제목 2-gram Jaccard 0.6, 48시간, 대괄호 꼬리표 제거가 샘플 35/175 수준에서 타당한가. 0.4–0.6 로그 구간을 대표로 승격하거나 버려야 하는가.
- 크리에이터 `content_hash`(설명 400자 또는 같은 채널+제목)가 전재·클립과 진짜 다른 영상을 가르는가.
- 노래방의 정규화 제목+가수 키가 같은 곡의 표기 차이(공백, 괄호 영어 제목)를 놓치거나 다른 곡을 합치는가.

### 분류 규칙

- `rc_classify.py`의 단어 목록과 임계값이 유형 7개, 평가 4개, 수준 3개, 댓글 수준에 맞는가. 설명이 비어 제목만 있을 때 대부분 `정보전달`·`객관적`·`하`가 되는 샘플 결과를 받아들일 수 있는가.
- Chrome AI 프롬프트(약 420자)와 “마지막에 나온 허용 값만 채택” 파서가 에코와 실제 답을 가르는가.
- 사기성·홍보성 꼬리표를 서비스에 보여줄 때 규칙 기반임을 항상 붙여야 하는가.

### Windows 백그라운드 실행

- 작업 스케줄러 없이 Startup + 숨김 PowerShell + 5분 슬립으로, 로그인된 세션에서 03:00 / 09:00 / 15:00 / 11:00 KST가 안정적으로 도는지.
- 로그오프·절전·자정 넘김·파이썬 embed를 세 프로그램이 같이 쓸 때의 실패 모드.
- 노래방 수집 3회·링크 점검 2회, 뉴스 슬롯 3회, 크리에이터 1시간 재시도가 PC가 꺼져 있던 날을 메우기에 충분한지.

### 비밀 없는 설계의 보안

- 저장소와 기본 설정에 API 키가 없는 상태가 유지되는가. 새 연동이 키를 소스에 넣도록 만들고 있지는 않은가.
- Chrome 디버그 포트를 `127.0.0.1`로 묶은 것, 전용 프로필, 캡차 화면을 `shots\`에 남기는 것이 PC 안에서 안전한가. `shots\`와 `chrome_profile\`은 `.gitignore`에 있다.
- 기자 이메일, 댓글 작성자 표시 이름을 DB에 두는 것이 이 프로그램의 목적에 필요한가. 공개 산출물과 운영 DB의 경계를 어디에 둘 것인가.
- 코드에 남은 `C:\Users\<USER>` 출력 경로는 그 PC의 계정 이름이다. 검수 관점에서 더 가릴 필요가 있는지.

### 뉴스·영상 메타데이터의 법적·저작권 문제

- 저장하는 것이 기사 전문이 아니라 제목, URL, 언론사, 기자 이름, 200자 이내 설명, 위험어 꼬리표라는 점이 뉴스 저작권과 구글 뉴스 RSS 이용 조건에서 수용 가능한가.
- 영상 파일을 받지 않고 YouTube 영상 ID, oEmbed 제목·작성자, Invidious가 준 조회수, 네이버 RSS 요약만 저장하는 것이 YouTube·네이버 약관에서 수용 가능한가.
- 금영·태진 공식 반주 영상을 게임에서 링크로 여는 구조(파일을 다시 호스팅하지 않음)에서 검수자가 보는 저작권 리스크는 무엇인가.
- 구글 검색 AI 모드를 별도 Chrome 프로필로 하루 40건, 캡차 시 중단하는 자동화가 약관상 어디에 걸리는가. 규칙 분류만 남기는 현재의 중단 동작으로 충분한가.

검수 답변은 이 저장소의 이슈나 PR 리뷰로 남겨 달라. 서비스가 수집 데이터를 받을 실시간 경로의 제안은 [REQUEST_REALTIME_PATH.md](REQUEST_REALTIME_PATH.md)에 있다.
