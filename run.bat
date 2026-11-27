@echo off
cd /d "%~dp0"
where python >nul 2>nul && (python main.py & goto :eof)
where py >nul 2>nul && (py main.py & goto :eof)
echo Python 3 was not found. Install it from python.org and tick "Add python.exe to PATH".
pause
