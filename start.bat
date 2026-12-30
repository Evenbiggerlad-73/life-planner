@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" py -m venv --without-pip .venv
if errorlevel 1 goto failed
.venv\Scripts\python.exe -c "import flask, recurring_ical_events" 2>nul
if not errorlevel 1 goto run
echo Setting up, this happens once...
py -m pip --python .venv\Scripts\python.exe install --no-compile -r requirements.txt
if errorlevel 1 goto failed
:run
echo.
echo Life planner is opening in your browser.
echo Keep this window open while you use it. Close it to stop the app.
echo.
.venv\Scripts\python.exe app.py --open
if errorlevel 1 goto failed
exit /b
:failed
pause
