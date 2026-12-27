@echo off
cd /d "%~dp0"
> start_app.bat echo @echo off
>> start_app.bat echo cd /d "%%~dp0"
>> start_app.bat echo C:\stockenv\Scripts\python -m streamlit run app.py
> run_alerts.bat echo @echo off
>> run_alerts.bat echo cd /d "%%~dp0"
>> run_alerts.bat echo echo %%date%% %%time%% ^>^> alerts_log.txt
>> run_alerts.bat echo C:\stockenv\Scripts\python alerts.py ^>^> alerts_log.txt 2^>^&1
> "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\stockapp.bat" echo start "Share research" /min "%~dp0start_app.bat"
schtasks /create /f /sc weekly /d MON,TUE,WED,THU,FRI /st 16:00 /tn StockAlerts /tr "\"%~dp0run_alerts.bat\""
echo.
echo Setup finished. If you see an ERROR above, send it to Claude.
pause
