# 실시간 반영 경로 요청

수신: BIDGUARD 서비스 측 (관제기 / 운영 서버)
발신: 3호 봇 프로그램 운영 (수집 PC `tvpc-samsung`, `C:\BIDGUARD\`)
관련 저장소: 게임 쪽 현재 반영 위치 [jijuclub-tech/Jiju-01](https://github.com/jijuclub-tech/Jiju-01) (노래방 `songs.js`. 풀 생성기가 읽던 경로는 `parking/games/karaoke/songs.js`)
데이터 쪽 검수 저장소: 이 저장소의 `karaoke/`, `realestate_news/`, `realestate_creators/`
기준일: 2026-12-13 스냅샷. 뉴스·크리에이터는 개발·시험 중. 노래방 PC 첫 실행은 2026-12-14 03:00 KST 예정.

## 1. 요청 요약

3호 봇이 모으는 노래방 곡, 부동산 뉴스, 부동산 유튜버·블로거 분석을 수동 PR 없이 서비스에 반영할 실시간 수집 경로를 만들어 달라.

오늘 노래방 곡은 수집 JSON을 사람이 보고 게임 저장소의 `songs.js`를 PR로 고친다. 링크 점검기도 곡을 지우지 않고 제안 JSON만 쓴다. 뉴스와 크리에이터는 SQLite와 일일 파일로만 남고, 서비스 API에 들어가는 문이 없다.

수집 PC는 키 없는 무료 소스만 쓴다. 서비스가 문을 열면, 그 문의 인증 비밀은 이 공개 저장소에 넣지 않고 PC의 운영 비밀로만 둔다.

## 2. 서비스 측에서 정해 주어야 할 것

아래가 있어야 수집기를 그 문에 연결할 수 있다.

| 항목 | 필요한 내용 |
| --- | --- |
| 수집 끝점 또는 MCP 서버 URL | 스테이징 URL과 프로덕션 URL을 각각. 호스트, TLS, 경로 prefix. |
| 인증 방식 | 수집 PC용과 읽는 사람용을 분리. 수집은 기계 자격(서명 또는 클라이언트 자격). 읽기는 아래 4절의 OAuth 2.1 PKCE. 비밀은 저장소에 커밋하지 않는 전달 방법. |
| 스키마 수용 | 아래 3절 JSON을 받을지, 거절할 필드, `data_version`을 올리는 절차. |
| 응답 | 성공 ack와 오류 본문. 재시도해도 되는 상태 코드와 `Retry-After`. |
| 호출 한도 | 일일 배치 크기와 초당 허용량. 아래 3.5의 실제 분량을 기준으로. |
| 스테이징 / 프로덕션 | 스테이징에 먼저 넣고, 프로덕션 전환 조건. |
| 롤백 | 잘못된 배치를 걷는 방법. 수집기는 삭제를 보내지 않는다. 서비스가 버전을 유지하고 되돌려야 한다. |

수집 경로는 HTTP ingest를 우선 요청한다. MCP는 사람이 조회하는 읽기 층에 두고, 수집 PC가 MCP로 쓰게 하지는 않는다. 서비스가 ingest 대신 MCP 쓰기 도구만 제공할 수 있으면, 그 도구 이름과 인증을 같은 표로 회신해 달라.

## 3. 제안하는 수집 API

공통 헤더:

- `Content-Type: application/json; charset=utf-8`
- `Authorization`: 서비스가 정한 수집 자격
- `Idempotency-Key`: 아래 각 자원의 키. 같은 키의 재전송은 중복으로 ack하고 본문을 두 번 저장하지 않는다.
- `X-Data-Version`: 스키마 버전. 이 문서의 예시는 `1`.

공통 필드:

| 필드 | 의미 |
| --- | --- |
| `collected_at` | 수집 PC가 관찰한 시각. ISO 8601, 오프셋 `+09:00` |
| `source_url` | 사람이 열어 볼 수 있는 원문 주소 |
| `data_version` | `"1"` |
| `verification_status` | 프로그램이 그 레코드에 대해 한 확인 결과. 서비스가 사실이라고 보증하는 값이 아니다 |

성공:

```json
{
  "ok": true,
  "id": "서비스가 부여한 안정 id",
  "status": "created",
  "idempotency_key": "요청과 같은 키",
  "received_at": "2026-12-14T03:10:00+09:00"
}
```

`status`는 `created`, `duplicate`, `updated` 중 하나. `updated`는 같은 업무 키의 새 버전을 저장하고 이전 payload를 롤백용으로 남길 때 쓴다.

거절:

```json
{
  "ok": false,
  "error": "validation_error",
  "fields": ["payload.video_id"],
  "message": "video_id 형식 오류"
}
```

일시 장애는 HTTP 429 또는 503과 `Retry-After`(초). 수집기는 그 시간 뒤에 같은 `Idempotency-Key`로 다시 보낸다. 400은 재시도하지 않고 그날 로그에 남긴다.

### 3.1 `POST /v1/ingest/karaoke`

한 곡씩 보낸다. 본문은 수집기 출력 원소와 같다. 아래는 `karaoke/sample_batch_20261213.json`의 금영 곡 `그리운 금강산`이다. 대체 영상은 원본 4개 중 2개만 적었다. 원본 배치는 그 파일에 20곡 있다.

`Idempotency-Key`는 `source_hash`로 한다. 같은 곡의 영상만 바뀐 갱신은 서비스가 `payload.title`+`payload.artist` 정규화 키로 알아 기존 곡을 `updated`로 매다. 정규화는 수집기와 같이 소문자화한 뒤 숫자·영문·한글 이외를 지운 문자열이다.

`verification_status`는 `video_source`가 `KY` 또는 `TJ`이고 `evidence_refs`에 `oembed:200`이 있으면 `official_accompaniment`, `감상용`이면 `listening_only`다.

```json
{
  "bot_id": "map2-karaoke",
  "dataset": "karaoke_songs",
  "batch_id": "karaoke_songs_20261213",
  "source_id": "youtube:ukOJRq_4IL8",
  "source_url": "https://www.youtube.com/watch?v=ukOJRq_4IL8",
  "source_published_at": null,
  "observed_at": "2026-12-13T01:56:09+09:00",
  "collected_at": "2026-12-13T01:56:09+09:00",
  "source_hash": "608d2368201a3328feb694f1eb3b1e4ba4248a7ff7661be0bf39f8bfb958c9cf",
  "data_version": "1",
  "verification_status": "official_accompaniment",
  "payload": {
    "title": "그리운 금강산",
    "artist": "가곡",
    "category": "gagok",
    "country": null,
    "video_id": "ukOJRq_4IL8",
    "video_source": "KY",
    "ky": "ukOJRq_4IL8",
    "kyv": null,
    "tj": "jTLtd7E7EjE",
    "alias": [],
    "alts": [
      {
        "id": "Z-qILf1w0Xg",
        "title": "소피 고르델라제 - 그리운 금강산 [K가곡 슈퍼스타] | KBS 251007 방송",
        "author": "에헤라 티비 : KBS LIFE",
        "views": 1292438
      }
    ]
  },
  "evidence_refs": ["oembed:200", "channel:official-KY"]
}
```

링크 점검 제안은 곡 본문과 분리한다. `POST /v1/ingest/karaoke-linkcheck`. 수집기는 삭제 명령을 보내지 않는다. 서비스가 제안을 검토한 뒤에만 `songs.js` 또는 곡 DB를 고친다.

```json
{
  "dataset": "karaoke_linkcheck",
  "data_version": "1",
  "collected_at": "2026-12-14T04:00:00+09:00",
  "verification_status": "deleted_confirmed",
  "source_url": "https://www.youtube.com/watch?v=AAAAAAAAAAA",
  "song_key": "js:시험용 가짜 곡|시험",
  "title": "시험용 가짜 곡",
  "artist": "시험",
  "src": "selftest",
  "dead_ids": ["AAAAAAAAAAA"],
  "hard_days": {"AAAAAAAAAAA": ["20261212", "20261214"]},
  "actions": [
    {
      "link": "AAAAAAAAAAA",
      "role": "ky",
      "action": "remove_song_or_re-search",
      "note": "살아 있는 대체 링크 없음: 금영·태진 재검색 또는 곡 삭제 검토"
    }
  ]
}
```

이 제안 예의 영상 ID는 `kara_linkcheck_pc.py`의 자체 시험용 가짜 값이다. `Idempotency-Key`는 `song_key` + 정렬한 `dead_ids`다. 동작 값은 코드와 같이 `replace`, `replace_with_alt_as_감상용`, `remove_song_or_re-search`, `remove_alt`다. `ky`/`tj`의 oEmbed 401은 수집기가 이미 정상으로 보고 제안하지 않는다.

### 3.2 `POST /v1/ingest/news`

대표 기사 한 건씩. 중복은 `duplicates` 배열로 대표에 붙이고, 중복 URL을 새 기사로 다시 보내지 않는다. `Idempotency-Key`는 원문 `url`. 구글 뉴스 링크는 `gnews_link`에만 둔다.

`verification_status`는 기자 이름을 찾으면 `reporter_confirmed`, 아니면 `reporter_unconfirmed`(DB의 `미확인`과 같다). 원문을 못 풀었으면 `url_unresolved`를 앞에 붙일 수 있다 (`url_unresolved|reporter_unconfirmed`).

아래는 시험 샘플에 있는 기사 중 기자가 `미확인`인 건이다. 필드 이름은 `news_collector.py`가 JSON으로 쓰는 기사 객체와 `newsdb.py`의 열을 합친 것이다. 샘플 파일의 기자 이메일은 공개 저장소에서 지웠으므로 이 예는 `reporter_email`을 빈 문자열로 둔다. 운영 DB에는 바이라인 옆에서 읽은 주소가 들어갈 수 있다. 그 주소는 개인정보로 보고, 공개 조회 API·MCP 결과에는 기본으로 넣지 말아 달라.

```json
{
  "dataset": "realestate_news",
  "data_version": "1",
  "collected_at": "2026-12-13T02:42:11+09:00",
  "run": "AM",
  "verification_status": "reporter_unconfirmed",
  "source_url": "http://www.yitoday.com/news/articleView.html?idxno=584443",
  "gnews_link": "https://news.google.com/rss/articles/EXAMPLE",
  "url_status": "batch",
  "title": "강성삼 의원, “믿었던 공기업 GH마저 전세사기 피해… 신혼부부의 눈물에도 사장의 해명도 사과도 없어”",
  "press": "경기시사투데이",
  "reporter": "",
  "reporter_email": "",
  "reporter_status": "미확인",
  "reporter_source": "",
  "published_at": "2026-12-12 08:56:00",
  "companies": [],
  "sectors": [],
  "topics": ["전세사기"],
  "risk_words": ["사기"],
  "risk": true,
  "snippet": "",
  "duplicates": []
}
```

`gnews_link`의 `EXAMPLE`은 이 문서에서 RSS 원문을 다시 붙이지 않은 자리다. 운영 전송에서는 수집기가 받은 구글 뉴스 링크를 그대로 넣는다. 원문을 풀지 못한 경우에는 `source_url` 자체가 그 RSS 링크이고 `verification_status`에 `url_unresolved`가 붙는다. 시험 샘플의 유스연합 기사가 그런 형태다.

같은 기사의 다른 언론사 글은 대표에만 붙인다. 아래는 시험 샘플에서 국제뉴스 캠코 기사에 붙은 FETV 중복(유사도 0.65)이다. 샘플 줄에 중복 기사의 게시 시각은 없어서 그 필드는 생략했다. 운영 JSON에는 `published_at`이 들어간다.

```json
{
  "dup_url": "https://www.fetv.co.kr/news/articleView.html?idxno=315261",
  "dup_title": "캠코, 전세사기 피해주택 공매 개선…감사원 사전컨설팅 최우수상",
  "press": "FETV",
  "reporter": "최윤석",
  "similarity": 0.65,
  "match_kind": "제목유사"
}
```

위험어와 주제는 제목·검색어 꼬리표다. 서비스 화면에는 “수집기 꼬리표”로 보이고, 사실 판단이나 평판 점수로 쓰지 말아 달라. 언론사와 기자 이름은 기사에서 읽은 값 그대로 유지하고, 비어 있으면 `미확인`을 유지한다.

### 3.3 `POST /v1/ingest/creators`

항목 한 건씩. `Idempotency-Key`는 `item_key` (`yt:<videoId>` 또는 `nb:<blogId>:<postId>`). 분류가 나중에 바뀌면 같은 키로 `updated`다.

`verification_status`는 표시에 쓴 분류자와 맞춘다. `rule`, `chrome_ai`, `bot`. 규칙 분류는 단어 규칙 결과라는 뜻이 본문에 남아야 한다. 사실과 의견을 서비스가 한 문장으로 합치지 않는다. `assessment`가 `객관적`이어도 규칙이 그렇게 본 것이다.

아래는 `sample_creators_20261213.md`의 네이버 블로그 항목을 수집 필드에 맞춘 것이다.

```json
{
  "dataset": "realestate_creators",
  "data_version": "1",
  "collected_at": "2026-12-13T02:56:00+09:00",
  "verification_status": "rule",
  "source_url": "https://blog.naver.com/jkedu2023/224510111017",
  "item_key": "nb:jkedu2023:224510111017",
  "platform": "naver_blog",
  "source": "naver_rss:rss.blog.naver.com",
  "creator": {
    "name": "법원경매전문회사",
    "url": "https://blog.naver.com/jkedu2023",
    "topic": "경매·공매"
  },
  "title": "대림동 신동아아파트 경매, 대림역 28평 5억 1,680만원! 2층 적정가격은?",
  "published_at": "2026-12-12 18:30:00",
  "views": null,
  "likes": null,
  "comment_count": null,
  "summary": "영등포구 대림동 아파트 경매, 신동아 20% 하락과 최근 6억원 실거래 비교. (샘플 요약의 앞부분)",
  "classification": {
    "reviewer": "rule",
    "rule_based": true,
    "type": "정보전달",
    "assessment": "객관적",
    "quality": "상",
    "comment_quality": "판정불가"
  }
}
```

YouTube 항목은 `source`가 `invidious:yt.chocolatemoo53.com` 또는 상세 대체 시 그 뒤에 `+youtube_watch_html(상세 대체)`가 붙는다. `source_url`은 `https://www.youtube.com/watch?v=<id>`다. 댓글 원문 전체를 기본 전송에 넣지 않는다. 댓글 수준과 개수만 보내고, 원문이 필요하면 별도 합의로 한다.

유형·평가·수준·댓글 수준의 허용 값은 README의 크리에이터 절과 같다.

### 3.4 롤백

- 수집기는 `DELETE`를 호출하지 않는다.
- 서비스는 `idempotency_key`마다 payload 이력을 남긴다.
- 운영자가 배치를 되돌릴 때는 `batch_id` 또는 `collected_at` 구간으로 그 버전의 노출을 끈다. 이력 행은 삭제하지 않는다.
- 노래방 링크 제안의 `action`은 적용 전이 기본값이다. 적용 여부는 서비스 상태이고 수집기가 추정하지 않는다.

### 3.5 예상 분량

| 경로 | 평소 | 비고 |
| --- | --- | --- |
| `/v1/ingest/karaoke` | 하루 약 20건 | 첫 백필은 풀 크기가 아니라 이미 모아 둔 배치 단위 |
| `/v1/ingest/karaoke-linkcheck` | 하루 제안 최대 10건, 보고 1회 | 제안이 0일 수 있음 |
| `/v1/ingest/news` | 하루 2회. 시험(업체 10곳)에서 대표 140건 | 업체 100곳이면 더 큼. 건당 1요청 또는 배치 배열 중 서비스가 선택 |
| `/v1/ingest/creators` | 채널당 하루 최대 5건, 시드 61곳. AI 분류는 하루 최대 40건 | 첫 실행은 채널당 3건 |

한도 제안: 수집 자격 기준 초당 1요청, 버스트 10, 429에 `Retry-After`. 배열 배치를 허용하면 한 요청에 최대 50건.

## 4. 읽기 경로 (상담에서 권한 구조)

수집 DB의 원본은 BIDGUARD가 유지한다. 수집 PC의 SQLite는 원본의 현장 사본이고, 서비스가 받은 뒤의 조회 원본은 서비스 DB다. 그 위에 통합 BIDGUARD API를 두고, MCP 서버가 그 API를 도구로 연다.

사람을 위한 클라이언트는 ChatGPT 앱(Apps SDK + MCP)을 우선한다. 이번 상담에서 Custom GPT Actions는 신규 작업 대상에서 빼 두었다. 지식 파일 업로드는 보조(설명 문서, 고정 코드표)로만 쓴다. 일일 뉴스·곡·분류를 지식 파일로 갈아 끼우는 방식은 실시간 경로가 아니다.

MCP 도구 이름(기존 경매 조회에 이번 두 데이터를 더한다. 경매 본문의 필드 정의는 이 저장소에 없고 서비스 기존 모델이다):

| 도구 | 역할 |
| --- | --- |
| `search_auctions` | 경매 검색 |
| `get_auction_detail` | 경매 1건 상세 |
| `get_auction_documents` | 경매 문서 목록 |
| `analyze_auction_document` | 문서 분석 결과 |
| `get_auction_statistics` | 경매 통계 |
| `search_real_estate_news` | 이 수집기의 뉴스. 언론사·기자(`미확인` 포함)·수집 시각·위험어 꼬리표를 유지 |
| `search_real_estate_creators` | 제작자 활동. 규칙 분류와 AI 분류를 구분하고, 사실 서술과 의견(`주관적`·`홍보성`·`사기성`)을 한 필드로 합치지 않음 |
| `recommend_auctions` | 조건에 맞는 경매 추천 |
| `get_my_subscription` | 나중 단계. 내 구독 |
| `save_favorite_auction` | 나중 단계. 관심 경매 |
| `create_auction_alert` | 나중 단계. 알림 생성 |

읽기 공통 규칙:

- 인증은 OAuth 2.1, PKCE. 공개 클라이언트와 기밀 클라이언트를 구분하고, 수집 PC 자격으로 사용자 API를 열지 않는다.
- 권한은 등급으로 나눈다. 예: 공개 메타데이터, 로그인한 조회, 유료 상세(문서 분석·알림·통계). 등급 이름은 서비스가 정한다.
- 모든 결과에 데이터 시각(`collected_at` 또는 서비스 반영 시각)과 `source_url`을 넣는다.
- 가격은 실제 값(기사·영상에 적힌 숫자, 서비스가 보유한 실거래·감정가)과 추정 값을 필드로 나눈다. 수집기는 가격을 추정하지 않는다. 추정은 서비스 분석 도구만 한다.
- 뉴스 결과에는 언론사와 기자 이름을 남긴다. 기자가 없으면 `미확인`. `reporter_email`은 기본 응답에서 뺀다.
- 크리에이터 결과에는 `reviewer`와 `rule_based`를 남긴다. `assessment`로 사실과 의견을 구분한다.
- 노래방 결과에는 `video_source`와 `verification_status`를 남겨 공식 반주와 감상용을 구분한다.

## 5. 단계

1. **API.** 스테이징에 ingest 세 경로(링크 점검 포함하면 네 경로)와 읽기 API(`search_real_estate_news`, `search_real_estate_creators`, 기존 경매 조회)를 연다. 수집 PC는 아직 붙이지 않고, 이 저장소의 샘플 JSON으로 계약 시험을 한다.
2. **MCP 서버.** 읽기 API 위에 MCP 도구를 올린다. 도구 응답은 4절의 공통 규칙을 지킨다.
3. **인증과 유료 등급.** 사용자 OAuth 2.1 PKCE, 수집 기계 자격, 등급별 필드 노출.
4. **앱 UI.** Apps SDK로 ChatGPT 앱을 만든다. 지식 파일은 코드표와 설명만.
5. **시험 후 제출.** 스테이징에서 샘플 재전송(멱등), 잘못된 배치 롤백, 캡차·429 ack를 확인한 뒤 프로덕션과 앱 제출로 넘어간다.

뉴스와 크리에이터 수집기는 아직 개발·시험 중이다. 1단계 계약 시험은 샘플 스키마로 하고, PC 상시 전송은 각 프로그램의 상태 표가 운영으로 바뀐 뒤에 연다. 노래방은 2026-12-14 03:00 KST 첫 PC 실행 이후의 배치부터 스테이징에 보낼 수 있다.

## 6. 그 사이 대체 경로

ingest URL이 생기기 전까지, 날짜별 JSON 폴더를 서비스가 가져가게 한다.

```
inbound/YYYY-MM-DD/
  karaoke_songs_YYYYMMDD.json
  karaoke_linkcheck_YYYYMMDD.json
  news_YYYYMMDD_AM.json
  news_YYYYMMDD_PM.json
  creators_YYYYMMDD.json
  MANIFEST.json
```

`MANIFEST.json`에는 파일 이름, 바이트 수, SHA-256, `collected_at`, `data_version`, 건수를 적는다. 파일은 그날 이름으로 한 번만 쓰고 덮지 않는다. 고칠 일이 있으면 `karaoke_songs_YYYYMMDD_2.json`처럼 번호를 붙이고 매니페스트에 추가한다. 서비스는 마지막으로 소화한 매니페스트 해시를 저장하고, 같은 해시는 다시 적용하지 않는다.

이 폴더는 이 공개 검수 저장소에 매일 커밋하지 않는 편이 낫다. 뉴스에는 기자 이메일이 다시 들어갈 수 있다. 위치는 둘 중 하나로 정해 달라.

- 비공개 저장소 또는 운영 서버의 수신 디렉터리. 서비스가 주기적으로 읽는다.
- 부득이하게 이 저장소를 쓸 경우, 이메일·댓글 원문·`shots\`를 뺀 파일만, 그리고 브랜치를 공개 기본 브랜치와 분리한다.

수집기 출력 파일을 그대로 넣으면 된다. 노래방은 `out\batches\karaoke_songs_YYYYMMDD.json`, 뉴스 슬롯 JSON, 크리에이터는 CSV 대신 3.3절과 같은 JSON 배열로 맞춘다. 적용 결과는 서비스가 매니페스트에 ack 파일을 남기거나, ingest가 열리는 날 같은 파일을 한 번 재생한다. 재생 때도 같은 멱등 키를 쓴다.

## 7. 서비스 쪽에 열린 질문

1. ingest URL을 이번 요청의 HTTP로 받을 수 있는가. MCP 쓰기 도구만 가능하다면 도구 이름과 인증을 회신해 달라.
2. 스테이징 호스트와, 수집 PC 자격을 저장소 밖에 전달하는 방법을 누가 언제 정하는가.
3. 노래방의 업무 키를 `source_hash`(내용)와 제목+가수(곡) 중 어디에 둘 것인가. 영상 ID만 바뀐 갱신을 `updated`로 볼 것인가.
4. 링크 점검 제안을 ingest로 받을 것인가. 당분간 `songs.js` PR로 남길 것인가.
5. 뉴스 `reporter_email`을 서비스 DB에 저장할 것인가. 저장한다면 어떤 등급만 읽는가. 공개 MCP에서는 빼 달라는 요청을 받아들이는가.
6. 기자 `미확인`과 위험어 꼬리표를 사용자 문장으로 바꿀 때 어떤 고지 문구를 붙일 것인가.
7. 크리에이터의 규칙 분류와 Chrome AI 분류를 검색 결과에서 어떻게 구분 표시할 것인가. `사기성` 꼬리표의 노출 등급은 어디인가.
8. 댓글 원문과 기사 스니펫의 보관 기간, 그리고 수집기가 삭제를 보내지 않는 전제에서 정보주체 삭제 요청을 서비스가 어떻게 처리하는가.
9. 배열 배치(최대 50건)와 단건 전송 중 어느 쪽을 1단계 계약으로 고정할 것인가.
10. 한도(초당 1요청, 429 + `Retry-After`)로 충분한가. 뉴스 100곳 운영 시 건수가 커지면 한도를 어디에 둘 것인가.
11. 롤백 단위가 `batch_id`인가, 개별 `Idempotency-Key`인가. 이력 보관 기간은 얼마인가.
12. 경매 도구는 이미 서비스에 있는가. 이 요청의 1단계에서 뉴스·크리에이터만 먼저 열어도 되는가.
13. 가격의 “실제”와 “추정”을 나누는 필드를 경매 API에 이미 가지고 있는가. 뉴스 제목에 나온 금액은 실제 인용으로 두고 추정으로 재계산하지 말아 달라.
14. 시각은 오프셋이 있는 ISO 8601로 받을 수 있는가. 뉴스 DB의 `published_at`은 타임존 문자 없는 KST 벽시계(`YYYY-MM-DD HH:MM:SS`)다. 수신 시 `+09:00`으로 해석해도 되는가.
15. 6절 대체 경로의 위치(비공개 저장소 또는 운영 서버 디렉터리)를 어디로 할 것인가. 폴링 주기는 몇 분인가.
16. `data_version`을 올릴 때 구버전이 오는 동안 신버전과 같이 받을 기간은 얼마인가.
17. 프로덕션 전환 조건(샘플 재전송, 멱등, 롤백 훈련)에 서비스 측 추가 시험이 있는가.
18. Apps SDK 앱의 제출 주체와, OAuth 권한 동의 화면에 보일 데이터 출처 문구를 누가 작성하는가.
