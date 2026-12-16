# C:\BIDGUARD\karaoke (노래방 곡 하루 수집 + 링크 점검, PC 백그라운드)
- python\ 파이썬 3.12 휴대용(관리자 권한 없음)
- app\ kara_daily_pc.py(하루 20곡 수집) kara_linkcheck_pc.py(링크 점검 100곡/일) net.py proc.py kara_loop.ps1(하루 1회 루프)
- pools\ 장르별 후보 pool_*.json (추가 후보는 extra_<장르>.json 로 넣으면 자동 합침: new old foreign kids classical ai)
- state\ done.json, linkcheck_state.json(커서·링크별 상태), linkcheck_proposals.json, dedupe\(songs_a/b.js, bad_ids.json, 차단목록 읽기 전용 사본)
- out\batches\ 결과 karaoke_songs_YYYYMMDD.json, out\linkcheck\ linkcheck_YYYYMMDD.json, out\test\ 시험 결과
- logs\ karaoke_YYYYMMDD.log, timing_YYYYMMDD.json, linkcheck_YYYYMMDD.log, loop.log, done_/linkdone_YYYYMMDD.flag
- 시작: Startup 폴더 BIDGUARD_karaoke_daily.bat -> 숨김 PowerShell 루프. 한국시간 03:00 이후 그날 배치가 없으면 수집 1회, 그 뒤 링크 점검 1회. 잠금 파일로 중복 실행 방지.
- 시험: set TEST=1 & set N=2 & python app\kara_daily_pc.py ; set TEST=1 & set LC_SONGS=5 & set LC_SELFTEST=1 & python app\kara_linkcheck_pc.py
- 키·암호 없음. 지출 0. YouTube Data API 안 씀. songs.js 수정 없음.
