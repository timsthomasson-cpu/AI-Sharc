@echo off
REM AI Sharc: send PC reader runs that are not yet in the database (16 Dec 2026)
cd /d "%~dp0"
py -3.13 pc_reader.py --upload-only
pause
