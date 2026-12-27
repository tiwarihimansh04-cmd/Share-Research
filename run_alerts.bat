@echo off
cd /d "%~dp0"
echo %date% %time% >> alerts_log.txt
C:\stockenv\Scripts\python alerts.py >> alerts_log.txt 2>&1
