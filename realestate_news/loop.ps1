$ErrorActionPreference = 'SilentlyContinue'
$root = 'C:\BIDGUARD\realestate_news'
$created = $false
$mutex = New-Object System.Threading.Mutex($false, 'BIDGUARD_realestate_news_loop', [ref]$created)
if (-not $mutex.WaitOne(0)) { exit }   # see README
$env:PYTHONUTF8 = '1'; $env:PYTHONIOENCODING = 'utf-8'
$py = 'C:\BIDGUARD\karaoke\python\python.exe'   # see README
if (-not (Test-Path $py)) { $py = Join-Path $root 'python\python.exe' }
New-Item -ItemType Directory -Force -Path (Join-Path $root 'logs') | Out-Null
"[loop] start $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') py=$py" | Add-Content -Encoding UTF8 (Join-Path $root 'logs\loop.log')
while ($true) {
  try { & $py (Join-Path $root 'news_collector.py') --auto 2>&1 | Out-Null } catch { "[loop] error $_" | Add-Content -Encoding UTF8 (Join-Path $root 'logs\loop.log') }
  Start-Sleep -Seconds 300   # see README
}
