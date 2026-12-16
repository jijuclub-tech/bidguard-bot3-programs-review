@echo off
chcp 65001 >nul
set DEST=C:\BIDGUARD\realestate_news
set OUTD=C:\Users\<USER>\BIDGUARD_news_out
if not exist "%DEST%" mkdir "%DEST%"
if /I not "%~dp0"=="%DEST%\" xcopy /Y /E /I "%~dp0*" "%DEST%\" >nul
for %%D in (logs out state data) do if not exist "%DEST%\%%D" mkdir "%DEST%\%%D"
if not exist "%OUTD%" mkdir "%OUTD%"
if not exist "C:\BIDGUARD\karaoke\python\python.exe" if not exist "%DEST%\python\python.exe" (
  echo karaoke python not found - downloading portable Python 3.12 embed
  powershell -NoProfile -Command "Invoke-WebRequest https://www.python.org/ftp/python/3.12.8/python-3.12.8-embed-amd64.zip -OutFile '%DEST%\py.zip'; Expand-Archive -Force '%DEST%\py.zip' '%DEST%\python'; Remove-Item '%DEST%\py.zip'"
)
set SU=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup
> "%SU%\realestate_news_loop.bat" echo @echo off
>> "%SU%\realestate_news_loop.bat" echo start "" /min powershell.exe -WindowStyle Hidden -NoProfile -ExecutionPolicy Bypass -File "%DEST%\loop.ps1"
start "" /min powershell.exe -WindowStyle Hidden -NoProfile -ExecutionPolicy Bypass -File "%DEST%\loop.ps1"
echo installed: %DEST%  startup: %SU%\realestate_news_loop.bat
