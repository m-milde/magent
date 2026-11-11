@echo off
rem Copyright (c) 2026 M.Milde <m.milde@gmail.com>
rem mAgent — local LM Studio coding agent — See LICENSE.
cd /d "%~dp0"
chcp 65001 >nul 2>&1
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
if not exist ".venv\Scripts\python.exe" (
  echo Creating virtual environment...
  python -m venv .venv
  call .venv\Scripts\pip install -r requirements.txt
)
call .venv\Scripts\activate.bat
python main.py %*
rem mAgent — Textual UI default; add --classic for Rich mode.
