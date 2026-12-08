@echo off
cd /d "%~dp0"
where py >nul 2>nul && (py -3 verificar.py) || (python verificar.py)
pause
