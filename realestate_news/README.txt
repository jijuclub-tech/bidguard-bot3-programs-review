부동산 업체 뉴스 수집기
- 무료 공개 RSS(구글뉴스)만 사용, 파이썬 표준 라이브러리만 사용
- 매일 09:00(AM) / 15:00(PM) KST, 작업 스케줄러 없이 시작프로그램 .bat + 숨김 PowerShell 루프
- 결과: C:\BIDGUARD\realestate_news\out, 복사본: C:\Users\<USER>\BIDGUARD_news_out
- DB: C:\BIDGUARD\realestate_news\data\news.db (articles / duplicates / reporters / sources)
- 수동 실행: python news_collector.py --slot AM [--limit 10] [--hours 12]
