@echo off
chcp 65001 >nul 2>&1
setlocal EnableExtensions
title PY Launcher - Portable Python 3.11
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "HERE=%~dp0"

rem NOTE: keep this file ASCII-only. On a Chinese Windows, a UTF-8 .bat
rem without BOM is parsed as GBK and Chinese text may be mangled into
rem command separators. All Chinese messages are printed by py_launcher.py.

rem ============ 1. Pick interpreter: bundled portable Python first ============
set "PYEXE="
if /i not "%PY_LAUNCHER_USE_SYSTEM%"=="1" (
  if exist "%HERE%python-portable\python.exe" set "PYEXE=%HERE%python-portable\python.exe"
)
if defined PY_LAUNCHER_PYTHON if exist "%PY_LAUNCHER_PYTHON%" set "PYEXE=%PY_LAUNCHER_PYTHON%"
if not defined PYEXE (
  echo.
  echo   [Note] Bundled Python not used, trying system Python.
  for /f "delims=" %%P in ('py -3 -c "import sys;print(sys.executable)" 2^>nul') do if not defined PYEXE set "PYEXE=%%P"
)
if not defined PYEXE (
  for /f "delims=" %%P in ('python -c "import sys;print(sys.executable)" 2^>nul') do if not defined PYEXE set "PYEXE=%%P"
)
if not defined PYEXE (
  echo.
  echo   [Error] No usable Python found.
  echo   Keep the python-portable\ folder, or install Python 3.8+ with
  echo   "Add Python to PATH" checked.
  echo.
  pause
  exit /b 1
)

rem ============ 2. Sanity check ============
set "PYVER=unknown"
for /f "delims=" %%V in ('"%PYEXE%" -c "import sys;print(sys.version.split()[0])" 2^>nul') do set "PYVER=%%V"
echo.
echo   PY Launcher   ^|   Python %PYVER%
"%PYEXE%" -c "import pip" >nul 2>&1
if errorlevel 1 (
  echo.
  echo   [Error] pip is missing, cannot install requirements.txt.
  echo   Re-extract the full python-portable\ folder from the zip.
  echo.
  pause
  exit /b 1
)
if not exist "%HERE%python-portable\Lib\site-packages\sitecustomize.py" (
  if /i not "%PY_LAUNCHER_USE_SYSTEM%"=="1" (
    echo   [Warning] sitecustomize.py missing - project modules like backend.* may fail to import.
  )
)
if not exist "%HERE%web_ui.html" (
  echo   [Warning] web_ui.html missing - the visual console will not open.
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

rem ============ 3. No argument -^> visual console in browser ============
rem Drag and drop passes an argument -^> keep the original CLI behaviour.
rem Run web_ui.py directly: it inserts this folder into sys.path itself,
rem which the bundled embeddable Python does NOT do via python311._pth.
set "UIMODE="
if "%~1"=="" (
  set "UIMODE=1"
  "%PYEXE%" "%HERE%web_ui.py"
) else (
  "%PYEXE%" "%HERE%py_launcher.py" %*
)
set "RC=%ERRORLEVEL%"

rem UI mode closes the window by itself from the web page; CLI mode pauses
rem so the user can read the log before the window disappears.
if not defined UIMODE (
  echo.
  pause
)
endlocal & exit /b %RC%
