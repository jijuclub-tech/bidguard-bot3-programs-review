@echo off
rem BIDGUARD status monitor (small always-on-top window + tray). Started at logon from Startup folder.
start "" "%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -STA -WindowStyle Hidden -ExecutionPolicy Bypass -File "C:\BIDGUARD\monitor\monitor.ps1"
