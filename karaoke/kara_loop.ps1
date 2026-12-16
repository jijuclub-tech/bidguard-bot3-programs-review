# kara_loop.ps1 v2 — BIDGUARD 노래방 하루 1회 자동 수집 루프 (Task Scheduler 없음, Startup 폴더 .bat 이 숨김 실행)
# 매일 한국시간 03:00 이후 그날 배치(20곡)가 없으면 1회 실행하고, 아니면 쉰다. 한 번에 하나만(뮤텍스 + 잠금 파일).
# v2 (2026-12-13): 상태 파일 state\status.json 기록(상태 모니터 창용), 뮤텍스로 중복 실행 방지 강화.
$ErrorActionPreference='Continue'
$base='C:\BIDGUARD\karaoke'; $py="$base\python\python.exe"; $app="$base\app\kara_daily_pc.py"; $logs="$base\logs"
New-Item -ItemType Directory -Force -Path $logs | Out-Null
$tz=[TimeZoneInfo]::FindSystemTimeZoneById('Korea Standard Time')
function Kst { [TimeZoneInfo]::ConvertTimeFromUtc([DateTime]::UtcNow,$tz) }
function Iso($d){ if ($d -eq $null) { return $null }; return $d.ToString("yyyy-MM-dd'T'HH:mm:ss") + '+09:00' }
function Log($m){ Add-Content -Path "$logs\loop.log" -Value ((Kst).ToString('yyyy-MM-dd HH:mm:ss') + ' ' + $m) -Encoding UTF8 }
# ---- 중복 실행 방지: 전역 뮤텍스 ----
$created=$false
$mutex=New-Object System.Threading.Mutex($true, 'Local\BIDGUARD_karaoke_loop', [ref]$created)
if (-not $created) { Log ('다른 루프가 이미 실행 중(뮤텍스) - 종료 PID ' + $PID); exit 0 }
$lock="$base\state\loop.lock"
if (Test-Path $lock) {
  $old=0; try { $old=[int](Get-Content $lock -ErrorAction Stop | Select-Object -First 1) } catch {}
  if ($old -gt 0 -and $old -ne $PID) {
    $op=Get-CimInstance Win32_Process -Filter ("ProcessId=" + $old) -ErrorAction SilentlyContinue
    if ($op -and $op.CommandLine -match 'kara_loop\.ps1') { Log ('다른 루프가 이미 실행 중(PID ' + $old + ') - 종료'); exit 0 }
  }
}
Set-Content -Path $lock -Value $PID
Log ('루프 시작 PID ' + $PID)
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
# ---- 상태 파일 (C:\BIDGUARD\karaoke\state\status.json) ----
$SJF="$base\state\status.json"
$ST=@{program='karaoke'; state='idle'; stage='대기'; last_start=$null; last_end=$null; last_result=$null; next_run=$null; updated_at=$null; loop_pid=$PID; heartbeat_at=$null}
if (Test-Path $SJF) {
  try {
    $prev=Get-Content -Raw -Encoding UTF8 $SJF | ConvertFrom-Json
    foreach ($k in @('last_start','last_end','last_result')) { if ($prev.$k) { $ST[$k]=$prev.$k } }
  } catch {}
}
function NextRun($day) {
  $now=Kst
  $f="$logs\done_" + $day + ".flag"; $lf="$logs\linkdone_" + $day + ".flag"
  if ($now.Hour -ge 3 -and -not ((Test-Path $f) -and (Test-Path $lf))) { return (Iso $now) }
  $t=$now.Date.AddHours(3); if ($now.Hour -ge 3) { $t=$t.AddDays(1) }
  return (Iso $t)
}
function WriteStatus($state,$stage,$day) {
  try {
    $ST['state']=$state; $ST['stage']=$stage; $ST['loop_pid']=$PID
    $ST['next_run']=NextRun $day; $ST['updated_at']=Iso (Kst); $ST['heartbeat_at']=$ST['updated_at']
    $o=[ordered]@{}
    foreach ($k in @('program','state','stage','last_start','last_end','last_result','next_run','updated_at','loop_pid','heartbeat_at')) { $o[$k]=$ST[$k] }
    $parts=@()
    foreach ($k in $o.Keys) { $v=$o[$k]; if ($v -eq $null) { $parts += ('"' + $k + '":null') } elseif ($v -is [int]) { $parts += ('"' + $k + '":' + $v) } else { $parts += ('"' + $k + '":"' + ([string]$v).Replace('\','\\').Replace('"','\"') + '"') } }
    $json='{' + ($parts -join ',') + '}'
    $tmp=$SJF + '.tmp'
    [IO.File]::WriteAllText($tmp, $json, (New-Object Text.UTF8Encoding($false)))
    Move-Item -Force $tmp $SJF
  } catch { Log ('상태 파일 오류: ' + $_.Exception.Message) }
}
function CountSongs($f) { try { return @((Get-Content -Raw -Encoding UTF8 $f | ConvertFrom-Json) | ForEach-Object { $_ }).Count } catch { return -1 } }
$lastBeat=Get-Date
while ($true) {
  try {
    $now=Kst; $day=$now.ToString('yyyyMMdd')
    $flag="$logs\done_" + $day + ".flag"; $attf="$logs\attempts_" + $day + ".txt"
    $att=0; if (Test-Path $attf) { try { $att=[int](Get-Content $attf | Select-Object -First 1) } catch {} }
    if ($now.Hour -ge 3 -and -not (Test-Path $flag) -and $att -lt 3) {
      $att++; Set-Content -Path $attf -Value $att
      Log ('수집 시작 ' + $day + ' (시도 ' + $att + '/3)')
      $ST['last_start']=Iso (Kst); WriteStatus 'running' ('곡 수집 중 (시도 ' + $att + '/3)') $day
      $out="$logs\run_" + $day + "_" + $att + ".out.txt"; $err="$logs\run_" + $day + "_" + $att + ".err.txt"
      $p=Start-Process -FilePath $py -ArgumentList ('"' + $app + '"') -WorkingDirectory "$base\app" -WindowStyle Hidden -Wait -PassThru -RedirectStandardOutput $out -RedirectStandardError $err
      Log ('수집 끝 ' + $day + ' exit=' + $p.ExitCode)
      $ST['last_end']=Iso (Kst)
      $n=CountSongs ("$base\out\batches\karaoke_songs_" + $day + ".json")
      if (Test-Path $flag) { $ST['last_result']=$n.ToString() + '곡 수집'; WriteStatus 'idle' ('수집 완료 ' + $n + '곡 · 링크점검 대기') $day }
      else { $ST['last_result']='수집 실패(종료코드 ' + $p.ExitCode + ', ' + $n + '곡)'; WriteStatus 'error' ('수집 실패 · 재시도 대기 (시도 ' + $att + '/3)') $day }
      if ($p.ExitCode -ne 0 -and -not (Test-Path $flag)) { Start-Sleep -Seconds 1800 }
    }
    # 수집이 끝난 뒤(또는 3회 시도를 다 쓴 뒤) 같은 날 링크 유효성 점검 1회 (하루 100곡 릴레이)
    $lflag="$logs\linkdone_" + $day + ".flag"; $latt="$logs\linkattempts_" + $day + ".txt"
    $la=0; if (Test-Path $latt) { try { $la=[int](Get-Content $latt | Select-Object -First 1) } catch {} }
    if ($now.Hour -ge 3 -and ((Test-Path $flag) -or $att -ge 3) -and -not (Test-Path $lflag) -and $la -lt 2) {
      $la++; Set-Content -Path $latt -Value $la
      Log ('링크점검 시작 ' + $day + ' (시도 ' + $la + '/2)')
      $ls0=Iso (Kst)
      WriteStatus 'running' ('링크 점검 중 (시도 ' + $la + '/2)') $day
      $lout="$logs\link_" + $day + "_" + $la + ".out.txt"; $lerr="$logs\link_" + $day + "_" + $la + ".err.txt"
      $lp=Start-Process -FilePath $py -ArgumentList ('"' + "$base\app\kara_linkcheck_pc.py" + '"') -WorkingDirectory "$base\app" -WindowStyle Hidden -Wait -PassThru -RedirectStandardOutput $lout -RedirectStandardError $lerr
      Log ('링크점검 끝 ' + $day + ' exit=' + $lp.ExitCode)
      $ST['last_start']=$ls0; $ST['last_end']=Iso (Kst)
      $sc='?'; $pr=0
      try { $rj=Get-Content -Raw -Encoding UTF8 ("$base\out\linkcheck\linkcheck_" + $day + ".json") | ConvertFrom-Json; $sc=$rj.songs_checked; $pr=@($rj.proposals).Count } catch {}
      $prevRes=$ST['last_result']; if (-not $prevRes) { $prevRes='' }
      if ($lp.ExitCode -eq 0 -and (Test-Path $lflag)) { $ST['last_result']=(($prevRes + ' · 링크 ' + $sc + '곡 점검, 제안 ' + $pr + '건').Trim(' ','·')); WriteStatus 'idle' '오늘 완료' $day }
      else { $ST['last_result']='링크 점검 실패(종료코드 ' + $lp.ExitCode + ')'; WriteStatus 'error' ('링크 점검 실패 (시도 ' + $la + '/2)') $day }
    }
    # 결과 사본: 박스 반출용(CopyToBox 는 홈 폴더만 읽음) -> C:\Users\<USER>\BIDGUARD_karaoke_out\
    $dest='C:\Users\<USER>\BIDGUARD_karaoke_out'
    New-Item -ItemType Directory -Force -Path $dest | Out-Null
    foreach ($f in @(("$base\out\batches\karaoke_songs_" + $day + ".json"), ("$base\out\linkcheck\linkcheck_" + $day + ".json"), ("$base\logs\timing_" + $day + ".json"), $SJF, "$logs\loop.log")) {
      if (Test-Path $f) { Copy-Item $f $dest -Force }
    }
    # 대기 상태 기록
    $done=(Test-Path $flag); $ldone=(Test-Path $lflag)
    if ($now.Hour -lt 3) { WriteStatus 'idle' '대기 (다음 03:00)' $day }
    elseif ($done -and $ldone) { WriteStatus 'idle' '오늘 완료' $day }
    elseif ($done) { if ($la -ge 2) { WriteStatus 'error' '링크 점검 실패 (오늘 시도 끝)' $day } else { WriteStatus 'idle' '수집 완료 · 링크점검 대기' $day } }
    elseif ($att -ge 3) { WriteStatus 'error' '오늘 수집 실패 (3회 시도 끝)' $day }
    else { WriteStatus 'idle' '오늘 수집 대기' $day }
    if (((Get-Date)-$lastBeat).TotalMinutes -ge 60) { Log ('대기 중 (오늘 ' + $day + ', flag=' + (Test-Path $flag) + ', 시도=' + $att + ')'); $lastBeat=Get-Date }
  } catch { Log ('루프 오류: ' + $_.Exception.Message) }
  Start-Sleep -Seconds 300
}
