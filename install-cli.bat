@echo off
rem Adds the mAgent repo folder to your *user* PATH so "magent" works in any new terminal.
setlocal
cd /d "%~dp0"
set "MAGENT_DIR=%CD%"
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$dir='%MAGENT_DIR%'; $p=[Environment]::GetEnvironmentVariable('Path','User');" ^
  "if ($p.Split(';') -contains $dir) { Write-Host 'PATH already contains mAgent.' }" ^
  "else { [Environment]::SetEnvironmentVariable('Path', ($p.TrimEnd(';') + ';' + $dir), 'User'); Write-Host 'Added to user PATH:' $dir }"
echo.
echo Close this terminal and open a new one, then run:
echo   magent -w "E:\path\to\your\project"
echo.
echo Optional: pip editable install ^(magent.exe in .venv^):  .venv\Scripts\pip install -e .
pause