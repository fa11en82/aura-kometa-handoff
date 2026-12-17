@echo off
rem AURA -> Kometa hand-off for Windows. Schedule this file (Task Scheduler); it runs the script once.
rem Without arguments the output goes to aura-handoff.log next to this file (for Task Scheduler).
rem With arguments it shows the output here:  aura-handoff.bat --check   aura-handoff.bat --dry-run
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
set "PY=python"
where py >nul 2>nul && set "PY=py -3"
if "%~1"=="" (
  %PY% aura-kometa-handoff.py >> aura-handoff.log 2>&1
) else (
  %PY% aura-kometa-handoff.py %*
)
