@echo off
cd /d "%~dp0"
set "PY="
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do if exist "%%D\python.exe" set "PY=%%D\python.exe"
if not defined PY (
  where py >nul 2>nul && set "PY=py"
)
if not defined PY (
  echo Python nao encontrado. Instale em https://www.python.org/downloads/ e rode de novo.
  pause
  exit /b 1
)
if not exist .venv\Scripts\python.exe (
  "%PY%" -m venv .venv
  .venv\Scripts\python -m pip install -r requirements.txt
)
start "" http://127.0.0.1:8050
.venv\Scripts\python app.py
pause
