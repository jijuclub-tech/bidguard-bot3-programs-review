@echo off
rem Startup 에 복사해 두면 로그인 때 숨김 PowerShell 루프를 시작한다(작업 스케줄러 사용 안 함).
start "" /min powershell.exe -WindowStyle Hidden -NoProfile -ExecutionPolicy Bypass -File "C:\BIDGUARD\realestate_creators\run_loop.ps1"
