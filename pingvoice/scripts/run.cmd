@echo off
rem Launcher: python3, then python, then uv. Passes every argument through.
set "PV_SCRIPT=%~dp0pingvoice.py"
where python3 >nul 2>nul
if %errorlevel%==0 python3 -c "import sys; sys.exit(sys.version_info < (3, 8))" >nul 2>nul
if %errorlevel%==0 goto py3
where python >nul 2>nul
if %errorlevel%==0 python -c "import sys; sys.exit(sys.version_info < (3, 8))" >nul 2>nul
if %errorlevel%==0 goto py
where uv >nul 2>nul
if %errorlevel%==0 goto uv
echo PingVoice needs Python 3.8+ (python3, python or uv) on PATH. 1>&2
exit /b 127
:py3
python3 "%PV_SCRIPT%" %*
exit /b %errorlevel%
:py
python "%PV_SCRIPT%" %*
exit /b %errorlevel%
:uv
uv run --no-project "%PV_SCRIPT%" %*
exit /b %errorlevel%
