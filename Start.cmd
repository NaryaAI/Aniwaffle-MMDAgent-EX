@echo off
setlocal
where py >nul 2>&1
if errorlevel 1 (
    python -IB "%~dp0demo.py" --online --gui --sample
) else (
    py -3 -IB "%~dp0demo.py" --online --gui --sample
)
if errorlevel 1 pause
