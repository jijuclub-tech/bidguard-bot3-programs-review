@echo off
rem BIDGUARD karaoke daily loop (hidden). Started from the Startup folder at logon.
start "" /min "%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "C:\BIDGUARD\karaoke\app\kara_loop.ps1"
