# 부동산 유튜버·블로거 수집·분류 (BIDGUARD realestate_creators)

- 설치 경로: C:\BIDGUARD\realestate_creators (DB: data\creators.db, 출력: C:\Users\<USER>\BIDGUARD_creators_out\creators_YYYYMMDD.csv / .md)
- 하루 1회 11:00(KST) 이후 숨김 PowerShell 루프(run_loop.ps1)가 run_daily.py 실행. Startup 의 rc_creators_loop.bat 가 루프를 시작. 작업 스케줄러 사용 안 함.
- 단계: 시드(제작자 61곳) → 수집 → 규칙 기반 분류 → Chrome AI 모드(하루 최대 40건, 11~13시) → CSV/MD 내보내기. 단계별 시각·시간은 logs\rc_YYYYMMDD.log 와 data\last_run.json.
- 무료 소스만: Invidious 공개 API(yt.chocolatemoo53.com), 시청 페이지 HTML(Invidious 상세가 500일 때 대체), 네이버 블로그 RSS. 유료 API·키 없음. 요청 사이 1~2초.
  (youtube.com/feeds/videos.xml RSS 는 robots.txt 가 Disallow 라 쓰지 않음)
- 표: creators, items, comments, classifications(reviewer = rule | bot | chrome_ai), duplicates(같은 내용은 처음 항목에 연결만, 내용 미저장), runs.
- 중복: content_hash(설명 60자 이상이면 설명 앞 400자 정규화, 아니면 같은 제작자+제목)가 같으면 duplicates 에만 기록.
- Chrome AI: chrome_profile 전용 프로필 + 127.0.0.1:9333 디버그 포트 + 화면 밖 창. 캡차/비정상 트래픽/로그인 벽/AI 모드 미제공이면 그날 AI 중단·화면 저장(shots\)·규칙 기반만 사용. 풀거나 우회하지 않음.
- 한계: 규칙 기반 분류는 단어 신호만 보므로 풍자·맥락을 못 읽고 오분류가 있다. 블로그는 RSS 요약만(본문·댓글 없음) → 댓글수준 '판정불가'. 좋아요 수는 Invidious 가 0을 주는 경우가 많아 비워 둠.
