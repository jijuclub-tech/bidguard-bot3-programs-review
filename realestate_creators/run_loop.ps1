# 매일 11:00(KST) 이후 하루 1회 run_daily.py 를 돌리는 숨김 루프. 작업 스케줄러 사용 안 함.
# PC가 11시에 꺼져 있었다면 켜진 뒤 같은 날 안에 한 번 따라잡는다. 단, Chrome AI 는 11~13시 사이에만 쓴다(run_daily 가 판단).
$ErrorActionPreference = 'Continue'
$base = Split-Path -Parent $MyInvocation.MyCommand.Path
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
New-Item -ItemType Directory -Force -Path (Join-Path $base 'logs'), (Join-Path $base 'data') | Out-Null
$loopLock = Join-Path $base 'loop.lock'
if (Test-Path $loopLock) {
  $old = (Get-Content $loopLock -ErrorAction SilentlyContinue | Select-Object -First 1)
  if ($old -match '^\d+$' -and (Get-Process -Id ([int]$old) -ErrorAction SilentlyContinue)) { exit 0 }
}
Set-Content -Path $loopLock -Value $PID
$py = 'C:\BIDGUARD\karaoke\python\python.exe'      # 읽기 전용으로만 사용
if (-not (Test-Path $py)) { $py = Join-Path $base 'python\python.exe' }
$tz = [TimeZoneInfo]::FindSystemTimeZoneById('Korea Standard Time')
$stamp = Join-Path $base 'data\last_done.txt'
$retryAt = [DateTime]::MinValue
while ($true) {
  try {
    $now = [TimeZoneInfo]::ConvertTimeFromUtc([DateTime]::UtcNow, $tz)
    $today = $now.ToString('yyyy-MM-dd')
    $done = ''
    if (Test-Path $stamp) { $done = (Get-Content $stamp -Raw).Trim() }
    if ($now.Hour -ge 11 -and $done -ne $today -and [DateTime]::UtcNow -ge $retryAt) {
      Add-Content (Join-Path $base 'logs\loop.log') ("{0} run start" -f $now.ToString('yyyy-MM-dd HH:mm:ss'))
      $p = Start-Process -FilePath $py -ArgumentList ('"' + (Join-Path $base 'run_daily.py') + '"') -WorkingDirectory $base -WindowStyle Hidden -PassThru -Wait
      $end = [TimeZoneInfo]::ConvertTimeFromUtc([DateTime]::UtcNow, $tz)
      Add-Content (Join-Path $base 'logs\loop.log') ("{0} run end exit={1}" -f $end.ToString('yyyy-MM-dd HH:mm:ss'), $p.ExitCode)
      if ($p.ExitCode -eq 0) { Set-Content -Path $stamp -Value $today } else { $retryAt = [DateTime]::UtcNow.AddHours(1) }
    }
  } catch {
    Add-Content (Join-Path $base 'logs\loop.log') ("loop error: " + $_.Exception.Message)
  }
  Start-Sleep -Seconds 300
}
