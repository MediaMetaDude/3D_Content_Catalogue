@echo off
cd /d "%~dp0"
echo Starting DAZ 3D Content Catalogue in diagnostic mode...
echo A full log will be written to debug_startup.log
echo.
python -B -u debug_start.py
set "APP_EXIT_CODE=%ERRORLEVEL%"
echo.
echo Diagnostic launcher finished with exit code %APP_EXIT_CODE%.
echo Log file: "%~dp0debug_startup.log"
echo If the app did not start, please share the text from that log.
pause
exit /b %APP_EXIT_CODE%
