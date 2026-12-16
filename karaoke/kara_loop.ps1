# kara_loop.ps1 — BIDGUARD 노래방 하루 1회 자동 수집 루프 (Task Scheduler 없음, Startup 폴더 .bat 이 숨김 실행)
# 매일 한국시간 03:00 이후 그날 배치(20곡)가 없으면 1회 실행하고, 아니면 쉰다. 한 번에 하나만(잠금 파일).
$ErrorActionPreference='Continue'
$base='C:\BIDGUARD\karaoke'; $py="$base\python\python.exe"; $app="$base\app\kara_daily_pc.py"; $logs="$base\logs"
New-Item -ItemType Directory -Force -Path $logs | Out-Null
$tz=[TimeZoneInfo]::FindSystemTimeZoneById('Korea Standard Time')
function Kst { [TimeZoneInfo]::ConvertTimeFromUtc([DateTime]::UtcNow,$tz) }
function Log($m){ Add-Content -Path "$logs\loop.log" -Value ((Kst).ToString('yyyy-MM-dd HH:mm:ss') + ' ' + $m) -Encoding UTF8 }
$lock="$base\state\loop.lock"
if (Test-Path $lock) {
  $old=0; try { $old=[int](Get-Content $lock -ErrorAction Stop | Select-Object -First 1) } catch {}
  if ($old -gt 0 -and $old -ne $PID -and (Get-Process -Id $old -ErrorAction SilentlyContinue)) { Log ('다른 루프가 이미 실행 중(PID ' + $old + ') - 종료'); exit 0 }
}
Set-Content -Path $lock -Value $PID
Log ('루프 시작 PID ' + $PID)
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$lastBeat=Get-Date
while ($true) {
  try {
    $now=Kst; $day=$now.ToString('yyyyMMdd')
    $flag="$logs\done_" + $day + ".flag"; $attf="$logs\attempts_" + $day + ".txt"
    $att=0; if (Test-Path $attf) { try { $att=[int](Get-Content $attf | Select-Object -First 1) } catch {} }
    if ($now.Hour -ge 3 -and -not (Test-Path $flag) -and $att -lt 3) {
      $att++; Set-Content -Path $attf -Value $att
      Log ('수집 시작 ' + $day + ' (시도 ' + $att + '/3)')
      $out="$logs\run_" + $day + "_" + $att + ".out.txt"; $err="$logs\run_" + $day + "_" + $att + ".err.txt"
      $p=Start-Process -FilePath $py -ArgumentList ('"' + $app + '"') -WorkingDirectory "$base\app" -WindowStyle Hidden -Wait -PassThru -RedirectStandardOutput $out -RedirectStandardError $err
      Log ('수집 끝 ' + $day + ' exit=' + $p.ExitCode)
      if ($p.ExitCode -ne 0 -and -not (Test-Path $flag)) { Start-Sleep -Seconds 1800 }
    }
    # 수집이 끝난 뒤(또는 3회 시도를 다 쓴 뒤) 같은 날 링크 유효성 점검 1회 (하루 100곡 릴레이)
    $lflag="$logs\linkdone_" + $day + ".flag"; $latt="$logs\linkattempts_" + $day + ".txt"
    $la=0; if (Test-Path $latt) { try { $la=[int](Get-Content $latt | Select-Object -First 1) } catch {} }
    if ($now.Hour -ge 3 -and ((Test-Path $flag) -or $att -ge 3) -and -not (Test-Path $lflag) -and $la -lt 2) {
      $la++; Set-Content -Path $latt -Value $la
      Log ('링크점검 시작 ' + $day + ' (시도 ' + $la + '/2)')
      $lout="$logs\link_" + $day + "_" + $la + ".out.txt"; $lerr="$logs\link_" + $day + "_" + $la + ".err.txt"
      $lp=Start-Process -FilePath $py -ArgumentList ('"' + "$base\app\kara_linkcheck_pc.py" + '"') -WorkingDirectory "$base\app" -WindowStyle Hidden -Wait -PassThru -RedirectStandardOutput $lout -RedirectStandardError $lerr
      Log ('링크점검 끝 ' + $day + ' exit=' + $lp.ExitCode)
    }
    # 결과 사본: 박스 반출용(CopyToBox 는 홈 폴더만 읽음) -> C:\Users\pcw\BIDGUARD_karaoke_out\
    $dest='C:\Users\pcw\BIDGUARD_karaoke_out'
    New-Item -ItemType Directory -Force -Path $dest | Out-Null
    foreach ($f in @(("$base\out\batches\karaoke_songs_" + $day + ".json"), ("$base\out\linkcheck\linkcheck_" + $day + ".json"), ("$base\logs\timing_" + $day + ".json"))) {
      if (Test-Path $f) { Copy-Item $f $dest -Force }
    }
    if (((Get-Date)-$lastBeat).TotalMinutes -ge 60) { Log ('대기 중 (오늘 ' + $day + ', flag=' + (Test-Path $flag) + ', 시도=' + $att + ')'); $lastBeat=Get-Date }
  } catch { Log ('루프 오류: ' + $_.Exception.Message) }
  Start-Sleep -Seconds 300
}
