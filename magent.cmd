@echo off
rem Global CLI shim — add this folder to PATH (see install-cli.bat).
rem Remember where the user ran magent from (run.bat cds to the install folder).
if not defined MAGENT_START_DIR set "MAGENT_START_DIR=%CD%"
cd /d "%~dp0"
call "%~dp0run.bat" %*