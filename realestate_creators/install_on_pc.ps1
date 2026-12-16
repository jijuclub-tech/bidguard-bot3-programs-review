# C:\BIDGUARD\realestate_creators 에 풀어 놓은 뒤 1회 실행: 파이썬 확인, Startup .bat 설치, 루프 시작.
$base = 'C:\BIDGUARD\realestate_creators'
New-Item -ItemType Directory -Force -Path "$base\logs","$base\data","$base\shots","C:\Users\<USER>\BIDGUARD_creators_out" | Out-Null
$kpy = 'C:\BIDGUARD\karaoke\python\python.exe'
if (Test-Path $kpy) { "python: karaoke 것을 읽기 전용으로 사용" } else {
  "python: 자체 폴더에 3.12 embed 설치"
  $zip = "$base\python312.zip"
  Invoke-WebRequest -UseBasicParsing -Uri 'https://www.python.org/ftp/python/3.12.8/python-3.12.8-embed-amd64.zip' -OutFile $zip
  Expand-Archive -Force $zip "$base\python"; Remove-Item $zip
}
$startup = "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Startup"
Copy-Item "$base\start_loop.bat" "$startup\rc_creators_loop.bat" -Force
"Startup: $startup\rc_creators_loop.bat"
Start-Process -FilePath "$startup\rc_creators_loop.bat" -WindowStyle Hidden
"루프 시작 요청 완료"
