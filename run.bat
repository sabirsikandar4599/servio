@echo off
REM Double-click this file to start the project on Windows.
cd /d %~dp0
py -m pip install -r requirements.txt
start "" http://localhost:8000
py -m uvicorn backend.main:app --reload
pause
