@echo off
rem Copyright (c) 2026 M.Milde <m.milde@gmail.com>
rem mAgent — local LM Studio coding agent — See LICENSE.
if not defined MAGENT_START_DIR set "MAGENT_START_DIR=%CD%"
cd /d "%~dp0"
chcp 65001 >nul 2>&1
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
if exist ".venv\pyvenv.cfg" (
  findstr /C:"Local agent" ".venv\pyvenv.cfg" >nul 2>&1 && (
    echo Recreating .venv after folder rename ^(old path: Local agent^)...
    rmdir /s /q ".venv"
  )
)
if not exist ".venv\Scripts\python.exe" (
  echo Creating virtual environment...
  python -m venv .venv
  call .venv\Scripts\pip install -r requirements.txt
  echo One-time: installing Playwright Chromium for built-in web smoke...
  call .venv\Scripts\python -m playwright install chromium
)
call .venv\Scripts\activate.bat
python main.py %*
rem mAgent — Textual UI default; add --classic for Rich mode.
