@echo off
setlocal
set "APP_DIR=%~dp0.."
if exist "%APP_DIR%\python-embed\python.exe" (
  "%APP_DIR%\python-embed\python.exe" "%~dp0zdm_native_host.py" %*
) else (
  python "%~dp0zdm_native_host.py" %*
)
