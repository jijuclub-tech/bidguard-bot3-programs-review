# kara_loop.ps1 v3.1 — BIDGUARD 노래방 하루 자동 수집 루프 (Task Scheduler 없음, Startup 폴더 .bat 이 숨김 실행)
# 매일 한국시간 03:00 이후 그날 배치(20곡)가 없으면 1회 실행하고, 아니면 쉰다. 한 번에 하나만(뮤텍스 + 잠금 파일).
# v2 (2026-12-13): 상태 파일 state\status.json 기록(상태 모니터 창용), 뮤텍스로 중복 실행 방지 강화.
# v3 (2026-12-20): 대기 확인 5분→1분(03:00 직후 시작), 수집이 네트워크 장애(종료코드 4)로 끝나면 30분 대신 10분 뒤 재시도하고
#   하루 시도 한도를 3→6으로(장애가 풀리면 빨리 따라잡음). 3회 넘게 실패하면 링크 점검은 기존처럼 진행. 상태 파일에 loop_version 기록.
# v3.1 (2026-12-23, 한영님 지시 "조회 횟수 2배" + "봇 개입 비용 줄이기"):
#   - 하루 수집 20→40곡: 1회차 03:00 이후 20곡까지, 2회차 15:00 이후 40곡까지(같은 karaoke_songs_YYYYMMDD.json 에 이어 씀).
#   - 링크 점검 100→200곡/일 (kara_linkcheck_pc.py 기본값).
#   - 수집이 덜 찬 채 시도 한도를 다 쓰면 90분 뒤 시도 횟수를 되살려 스스로 다시 시도(하루 최대 4묶음, 봇 개입 없이 따라잡음).
#   - 링크 점검도 끝나지 않으면 60분 뒤 한 번 더 시도 묶음(최대 2묶음).
#   - 상태 파일에 songs_today·day_target·link_songs_today 기록.
# v3.2 (2026-12-23, 한영님 지시 "자동화를 최대화"):
#   - 외부 설정 config\routine.json (day_target·sessions·session1_target·linkcheck_songs·pr_mode·auto_backfill·auto_merge).
#     매 분 다시 읽으므로 설정만 바꾸면 코드 수정·재시작 없이 반영. 파일이 없으면 v3.1 기본값.
#   - 하루 수집이 끝나면(링크 점검까지) kara_pr_auto.py 를 하루 1회 자동 실행: pr_mode=create 이고 gh 가 로그인돼 있고
#     Jiju-01 에 열린 노래방 PR 이 없을 때만 PR 생성. gh 가 없거나 열린 PR 이 있으면 미리보기만. 병합은 절대 안 함.
#   - 시작할 때 물려받은 KARA_BASE 환경변수가 운영 폴더가 아니면 무시(2026-12-23 15:00 2회차가 시험용 sandbox 에 저장된 문제 수정).
#   - 상태 파일에 pr_mode·pr_result·pr_checked_at·kara_base_note 기록.
$ErrorActionPreference='Continue'
$base='C:\BIDGUARD\karaoke'; $py="$base\python\python.exe"; $app="$base\app\kara_daily_pc.py"; $logs="$base\logs"
$VER='3.2.0'
$baseNote=$null
if ($env:KARA_BASE -and ($env:KARA_BASE.TrimEnd('\') -ne $base)) { $baseNote='물려받은 KARA_BASE(' + $env:KARA_BASE + ') 무시 · 운영 폴더 사용' }
$env:KARA_BASE=$base
$CFG="$base\config\routine.json"
function LoadCfg {
  $c=@{day_target=40; s1hour=3; s2hour=15; session1_target=20; linkcheck_songs=200; pr_mode='create'; auto_backfill=$true; src='기본값'}
  if (Test-Path $CFG) {
    try {
      $j=Get-Content -Raw -Encoding UTF8 $CFG | ConvertFrom-Json
      if ($j.day_target) { $c.day_target=[int]$j.day_target }
      if ($j.session1_target) { $c.session1_target=[int]$j.session1_target }
      if ($j.linkcheck_songs) { $c.linkcheck_songs=[int]$j.linkcheck_songs }
      if ($j.pr_mode -and (@('create','preview','off') -contains [string]$j.pr_mode)) { $c.pr_mode=[string]$j.pr_mode }
      if ($j.auto_backfill -ne $null) { $c.auto_backfill=[bool]$j.auto_backfill }
      if ($j.sessions) {
        $ss=@($j.sessions)
        if ($ss.Count -ge 1 -and [string]$ss[0] -match '^\d\d:\d\d$') { $c.s1hour=[int]([string]$ss[0]).Substring(0,2) }
        if ($ss.Count -ge 2 -and [string]$ss[1] -match '^\d\d:\d\d$') { $c.s2hour=[int]([string]$ss[1]).Substring(0,2) } elseif ($ss.Count -eq 1) { $c.s2hour=24 }
      }
      $c.src='config\routine.json'
    } catch { $c.src='config\routine.json 읽기 실패 · 기본값' }
  }
  if ($c.day_target -lt 1 -or $c.day_target -gt 400) { $c.day_target=40 }
  if ($c.session1_target -lt 1 -or $c.session1_target -gt $c.day_target) { $c.session1_target=[Math]::Max(1,[int]($c.day_target/2)) }
  if ($c.s2hour -le $c.s1hour) { $c.s2hour=24 }
  return $c
}
$C0=LoadCfg
$DAYTARGET=[int]$C0.day_target; $S1TARGET=[int]$C0.session1_target; $S1HOUR=[int]$C0.s1hour; $S2HOUR=[int]$C0.s2hour; $LINKTGT=[int]$C0.linkcheck_songs
$PRMODE=[string]$C0.pr_mode; $BACKFILL=[bool]$C0.auto_backfill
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
Log ('루프 시작 PID ' + $PID + ' v' + $VER + ' 하루목표 ' + $DAYTARGET + '곡(' + $S1HOUR + ':00 ' + $S1TARGET + '곡 + ' + $S2HOUR + ':00 ' + $DAYTARGET + '곡) 링크점검 ' + $LINKTGT + '곡 설정=' + $C0.src + ' pr_mode=' + $PRMODE + ' 보충=' + $BACKFILL)
if ($baseNote) { Log $baseNote }
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
Remove-Item Env:\N -ErrorAction SilentlyContinue
$env:DAY_N="$DAYTARGET"; $env:SESSION2_HOUR="$S2HOUR"
# ---- 상태 파일 (C:\BIDGUARD\karaoke\state\status.json) ----
$SJF="$base\state\status.json"
$ST=@{pr_mode=$PRMODE; pr_result=$null; pr_checked_at=$null; kara_base_note=$baseNote; loop_version=$VER; program='karaoke'; state='idle'; stage='대기'; last_start=$null; last_end=$null; last_result=$null; next_run=$null; updated_at=$null; loop_pid=$PID; heartbeat_at=$null; songs_today=$null; day_target=$DAYTARGET; link_songs_today=$null}
if (Test-Path $SJF) {
  try {
    $prev=Get-Content -Raw -Encoding UTF8 $SJF | ConvertFrom-Json
    foreach ($k in @('last_start','last_end','last_result')) { if ($prev.$k) { $ST[$k]=$prev.$k } }
  } catch {}
}
function CountSongs($f) { try { return @((Get-Content -Raw -Encoding UTF8 $f | ConvertFrom-Json) | ForEach-Object { $_ }).Count } catch { return -1 } }
function TodayCount($day) { $f="$base\out\batches\karaoke_songs_" + $day + ".json"; if (Test-Path $f) { $n=CountSongs $f; if ($n -lt 0) { return 0 } else { return $n } } else { return 0 } }
function ReadInt($f) { $v=0; if (Test-Path $f) { try { $v=[int](Get-Content $f | Select-Object -First 1) } catch {} }; return $v }
# 시도 한도를 다 썼는데 목표 미달이면 $waitMin 분 뒤 시도 횟수를 0으로 되돌림(하루 최대 $maxRounds 묶음)
function ReviveAttempts($attf, $roundf, $day, $waitMin, $maxRounds) {
  $rf="$logs\" + $roundf + "_" + $day + ".txt"; $rd=ReadInt $rf
  if ($rd -ge ($maxRounds - 1)) { return $false }
  $age=((Kst) - (Get-Item $attf).LastWriteTime).TotalMinutes
  if ($age -ge $waitMin) { Set-Content -Path $attf -Value 0; Set-Content -Path $rf -Value ($rd + 1); Log ('재시도 묶음 되살림 ' + $roundf + ' ' + $day + ' (' + ($rd + 2) + '/' + $maxRounds + '묶음)'); return $true }
  return $false
}
function NextRun($day) {
  $now=Kst
  $n=TodayCount $day
  $lf="$logs\linkdone_" + $day + ".flag"
  if ($now.Hour -ge $S1HOUR) {
    if ($n -lt $S1TARGET) { return (Iso $now) }
    if (-not (Test-Path $lf)) { return (Iso $now) }
    if ($n -lt $DAYTARGET) { if ($now.Hour -lt $S2HOUR) { return (Iso ($now.Date.AddHours($S2HOUR))) } else { return (Iso $now) } }
    return (Iso ($now.Date.AddDays(1).AddHours($S1HOUR)))
  }
  return (Iso ($now.Date.AddHours($S1HOUR)))
}
function WriteStatus($state,$stage,$day) {
  try {
    $ST['state']=$state; $ST['stage']=$stage; $ST['loop_pid']=$PID
    $ST['songs_today']=TodayCount $day; $ST['day_target']=$DAYTARGET
    $ST['next_run']=NextRun $day; $ST['updated_at']=Iso (Kst); $ST['heartbeat_at']=$ST['updated_at']
    $o=[ordered]@{}
    foreach ($k in @('program','state','stage','last_start','last_end','last_result','next_run','updated_at','loop_pid','heartbeat_at','loop_version','songs_today','day_target','link_songs_today','pr_mode','pr_result','pr_checked_at','kara_base_note')) { $o[$k]=$ST[$k] }
    $o['loop_version']=$VER
    $parts=@()
    foreach ($k in $o.Keys) { $v=$o[$k]; if ($v -eq $null) { $parts += ('"' + $k + '":null') } elseif ($v -is [int]) { $parts += ('"' + $k + '":' + $v) } else { $parts += ('"' + $k + '":"' + ([string]$v).Replace('\','\\').Replace('"','\"') + '"') } }
    $json='{' + ($parts -join ',') + '}'
    $tmp=$SJF + '.tmp'
    [IO.File]::WriteAllText($tmp, $json, (New-Object Text.UTF8Encoding($false)))
    Move-Item -Force $tmp $SJF
  } catch { Log ('상태 파일 오류: ' + $_.Exception.Message) }
}
$lastBeat=Get-Date
while ($true) {
  try {
    $C0=LoadCfg
    $DAYTARGET=[int]$C0.day_target; $S1TARGET=[int]$C0.session1_target; $S1HOUR=[int]$C0.s1hour; $S2HOUR=[int]$C0.s2hour; $LINKTGT=[int]$C0.linkcheck_songs
    $PRMODE=[string]$C0.pr_mode; $BACKFILL=[bool]$C0.auto_backfill
    $env:DAY_N="$DAYTARGET"; $env:SESSION2_HOUR="$S2HOUR"; $env:LC_SONGS="$LINKTGT"; $ST['pr_mode']=$PRMODE
    $now=Kst; $day=$now.ToString('yyyyMMdd')
    $flag="$logs\done_" + $day + ".flag"
    $n0=TodayCount $day
    # 이번 회차 목표: 03:00~ 1회차 20곡, 15:00~ 2회차 40곡
    $sess=0; $goal=0
    if ($now.Hour -ge $S2HOUR) { $sess=2; $goal=$DAYTARGET } elseif ($now.Hour -ge $S1HOUR) { $sess=1; $goal=$S1TARGET }
    if ($sess -eq 2) { $attf="$logs\attempts2_" + $day + ".txt"; $rnd='rounds2' } else { $attf="$logs\attempts_" + $day + ".txt"; $rnd='rounds' }
    $att=ReadInt $attf
    if ($BACKFILL -and $sess -gt 0 -and $n0 -lt $goal -and $att -ge 6) { if (ReviveAttempts $attf $rnd $day 90 4) { $att=0 } }
    if ($sess -gt 0 -and $n0 -lt $goal -and $att -lt 6) {
      $att++; Set-Content -Path $attf -Value $att
      Log ('수집 시작 ' + $day + ' ' + $sess + '회차 (목표 ' + $goal + '곡, 현재 ' + $n0 + '곡, 시도 ' + $att + '/6)')
      $ST['last_start']=Iso (Kst); WriteStatus 'running' ('곡 수집 중 ' + $sess + '회차 (시도 ' + $att + '/6)') $day
      $out="$logs\run_" + $day + "_s" + $sess + "_" + $att + ".out.txt"; $err="$logs\run_" + $day + "_s" + $sess + "_" + $att + ".err.txt"
      $p=Start-Process -FilePath $py -ArgumentList ('"' + $app + '"') -WorkingDirectory "$base\app" -WindowStyle Hidden -Wait -PassThru -RedirectStandardOutput $out -RedirectStandardError $err
      Log ('수집 끝 ' + $day + ' ' + $sess + '회차 exit=' + $p.ExitCode)
      $ST['last_end']=Iso (Kst)
      $n=TodayCount $day
      if ($n -ge $goal) { $ST['last_result']='오늘 ' + $n + '/' + $DAYTARGET + '곡 수집'; WriteStatus 'idle' ('수집 ' + $sess + '회차 완료 · 오늘 ' + $n + '/' + $DAYTARGET + '곡') $day }
      else { $ST['last_result']='수집 미달(종료코드 ' + $p.ExitCode + ', 오늘 ' + $n + '/' + $DAYTARGET + '곡)'; WriteStatus 'error' ('수집 미달 · 재시도 대기 (' + $sess + '회차 시도 ' + $att + '/6)') $day }
      if ($p.ExitCode -ne 0 -and $n -lt $goal) { if ($p.ExitCode -eq 4) { Log ('네트워크 장애(종료코드 4) - 10분 뒤 재시도'); Start-Sleep -Seconds 600 } else { Start-Sleep -Seconds 1800 } }
    }
    # 1회차가 끝났거나(20곡 이상) 1회차 시도를 3회 이상 쓴 뒤 같은 날 링크 유효성 점검 (하루 200곡 릴레이)
    $n1=TodayCount $day
    $att1=ReadInt "$logs\attempts_" + $day + ".txt"
    $lflag="$logs\linkdone_" + $day + ".flag"; $latt="$logs\linkattempts_" + $day + ".txt"
    $la=ReadInt $latt
    if ($BACKFILL -and $now.Hour -ge $S1HOUR -and -not (Test-Path $lflag) -and $la -ge 2) { if (ReviveAttempts $latt 'linkrounds' $day 60 2) { $la=0 } }
    if ($now.Hour -ge $S1HOUR -and ($n1 -ge $S1TARGET -or $att1 -ge 3 -or (Test-Path $flag)) -and -not (Test-Path $lflag) -and $la -lt 2) {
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
      $ST['link_songs_today']=$sc
      $nc=TodayCount $day
      if ($lp.ExitCode -eq 0 -and (Test-Path $lflag)) { $ST['last_result']=('오늘 ' + $nc + '/' + $DAYTARGET + '곡 수집 · 링크 ' + $sc + '곡 점검, 제안 ' + $pr + '건'); WriteStatus 'idle' '링크 점검 완료' $day }
      else { $ST['last_result']='링크 점검 실패(종료코드 ' + $lp.ExitCode + ')'; WriteStatus 'error' ('링크 점검 실패 (시도 ' + $la + '/2)') $day }
    }
    # v3.2: 하루 수집(목표 곡 수)과 링크 점검이 끝나면 자동 PR 준비/생성 (하루 1회, 실패해도 루프는 계속)
    $pra="$logs\prauto_" + $day + ".flag"
    $n2=TodayCount $day
    if ($PRMODE -ne 'off' -and $n2 -ge $DAYTARGET -and (Test-Path $lflag) -and -not (Test-Path $pra)) {
      Log ('자동 PR 준비 시작 ' + $day + ' pr_mode=' + $PRMODE)
      $pout="$logs\prauto_" + $day + ".out.txt"; $perr="$logs\prauto_" + $day + ".err.txt"
      try {
        $pp=Start-Process -FilePath $py -ArgumentList ('"' + "$base\app\kara_pr_auto.py" + '"') -WorkingDirectory "$base\app" -WindowStyle Hidden -Wait -PassThru -RedirectStandardOutput $pout -RedirectStandardError $perr
        Log ('자동 PR 준비 끝 ' + $day + ' exit=' + $pp.ExitCode)
        if ($pp.ExitCode -eq 0) { Set-Content -Path $pra -Value ((Kst).ToString('s')) }
      } catch { Log ('자동 PR 준비 오류: ' + $_.Exception.Message) }
    }
    $psf="$base\state\pr_auto_status.json"
    if (Test-Path $psf) {
      try { $pj=Get-Content -Raw -Encoding UTF8 $psf | ConvertFrom-Json; $ST['pr_result']=[string]$pj.result + $(if ($pj.reason) { ' · ' + [string]$pj.reason } elseif ($pj.notes -and @($pj.notes).Count -gt 0) { ' · ' + (@($pj.notes) -join ' / ') } else { '' }) + $(if ($pj.pr_url) { ' · ' + [string]$pj.pr_url } else { '' }); $ST['pr_checked_at']=$pj.checked_at } catch {}
    }
    # 결과 사본: 박스 반출용(CopyToBox 는 홈 폴더만 읽음) -> C:\Users\pcw\BIDGUARD_karaoke_out\
    $dest='C:\Users\pcw\BIDGUARD_karaoke_out'
    New-Item -ItemType Directory -Force -Path $dest | Out-Null
    foreach ($f in @(("$base\out\batches\karaoke_songs_" + $day + ".json"), ("$base\out\linkcheck\linkcheck_" + $day + ".json"), ("$base\logs\timing_" + $day + ".json"), $SJF, "$logs\loop.log", "$base\state\pr_auto_status.json")) {
      if (Test-Path $f) { Copy-Item $f $dest -Force }
    }
    # 대기 상태 기록
    $n=TodayCount $day; $ldone=(Test-Path $lflag)
    $att1=ReadInt "$logs\attempts_" + $day + ".txt"; $att2=ReadInt "$logs\attempts2_" + $day + ".txt"
    if ($now.Hour -lt $S1HOUR) { WriteStatus 'idle' '대기 (다음 03:00)' $day }
    elseif ($n -ge $DAYTARGET -and $ldone) { WriteStatus 'idle' ('오늘 완료 ' + $n + '/' + $DAYTARGET + '곡') $day }
    elseif ($n -ge $DAYTARGET) { if ($la -ge 2) { WriteStatus 'error' '링크 점검 실패 (시도 묶음 대기)' $day } else { WriteStatus 'idle' '수집 완료 · 링크점검 대기' $day } }
    elseif ($now.Hour -lt $S2HOUR -and $n -ge $S1TARGET) { WriteStatus 'idle' ('1회차 완료 ' + $n + '/' + $DAYTARGET + '곡 · 2회차 ' + $S2HOUR + ':00 대기') $day }
    elseif ($now.Hour -lt $S2HOUR -and $att1 -ge 6) { WriteStatus 'error' ('1회차 미달 ' + $n + '곡 · 90분 뒤 스스로 재시도') $day }
    elseif ($now.Hour -ge $S2HOUR -and $att2 -ge 6) { WriteStatus 'error' ('2회차 미달 ' + $n + '/' + $DAYTARGET + '곡 · 90분 뒤 스스로 재시도') $day }
    elseif ($now.Hour -lt $S2HOUR) { WriteStatus 'idle' ('1회차 수집 대기 ' + $n + '/' + $DAYTARGET + '곡') $day }
    else { WriteStatus 'idle' ('2회차 수집 대기 ' + $n + '/' + $DAYTARGET + '곡') $day }
    if (((Get-Date)-$lastBeat).TotalMinutes -ge 60) { Log ('대기 중 (오늘 ' + $day + ', 곡=' + $n + '/' + $DAYTARGET + ', 시도1=' + $att1 + ', 시도2=' + $att2 + ', 링크완료=' + $ldone + ')'); $lastBeat=Get-Date }
  } catch { Log ('루프 오류: ' + $_.Exception.Message) }
  Start-Sleep -Seconds 60
}
