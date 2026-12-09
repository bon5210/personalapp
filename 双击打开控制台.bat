@echo off
chcp 65001 >nul 2>&1
setlocal EnableExtensions
title PY Launcher - Visual Console
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "HERE=%~dp0"

rem NOTE: keep this file ASCII-only (Chinese text in a UTF-8 .bat without BOM
rem is parsed as GBK on Chinese Windows and may break into commands).
rem Double click  -> open the visual console in your browser.
rem Drag a folder-> run that project directly in CLI mode.

set "PYEXE="
if /i not "%PY_LAUNCHER_USE_SYSTEM%"=="1" (
  if exist "%HERE%python-portable\python.exe" set "PYEXE=%HERE%python-portable\python.exe"
)
if defined PY_LAUNCHER_PYTHON if exist "%PY_LAUNCHER_PYTHON%" set "PYEXE=%PY_LAUNCHER_PYTHON%"
if not defined PYEXE (
  for /f "delims=" %%P in ('py -3 -c "import sys;print(sys.executable)" 2^>nul') do if not defined PYEXE set "PYEXE=%%P"
)
if not defined PYEXE (
  for /f "delims=" %%P in ('python -c "import sys;print(sys.executable)" 2^>nul') do if not defined PYEXE set "PYEXE=%%P"
)
if not defined PYEXE (
  echo.
  echo   [Error] No usable Python found. Keep the python-portable\ folder.
  echo.
  pause
  exit /b 1
)
if not exist "%HERE%web_ui.py" (
  echo.
  echo   [Error] web_ui.py is missing. Unzip the patch INTO this folder:
  echo   %HERE%
  echo   The files must sit next to py_launcher.py, not in the parent folder.
  echo.
  pause
  exit /b 1
)

rem Run web_ui.py directly: it inserts this folder into sys.path itself,
rem which the bundled embeddable Python does NOT do via python311._pth.
if "%~1"=="" (
  "%PYEXE%" "%HERE%web_ui.py"
) else (
  "%PYEXE%" "%HERE%py_launcher.py" %*
  echo.
  pause
)
set "RC=%ERRORLEVEL%"
endlocal & exit /b %RC%
