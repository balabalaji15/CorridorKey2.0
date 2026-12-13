@echo off
setlocal EnableExtensions
chcp 65001 >nul
title Build CorridorKey Windows EXE
cd /d "%~dp0"

echo.
echo ============================================================
echo             CorridorKey 2.2 - Windows EXE Build
echo ============================================================
echo This build must be run on Windows x64.
echo.

where py >nul 2>&1
if errorlevel 1 (
  echo ERROR: Python Launcher 'py' was not found. Install Python 3.12 for the build computer.
  goto :FAIL
)
py -3.12 -c "import sys; raise SystemExit(0 if sys.version_info[:2] == (3,12) else 1)" >nul 2>&1
if errorlevel 1 (
  echo ERROR: Python 3.12 is required for the EXE build environment.
  goto :FAIL
)

if not exist ".build_venv\Scripts\python.exe" (
  echo Creating isolated EXE build environment...
  py -3.12 -m venv ".build_venv"
  if errorlevel 1 goto :FAIL
)

set "PYTHON_EXE=%CD%\.build_venv\Scripts\python.exe"
echo Installing pinned build dependencies...
"%PYTHON_EXE%" -m pip install --upgrade pip
if errorlevel 1 goto :FAIL
"%PYTHON_EXE%" -m pip install -r "requirements-exe-build.txt"
if errorlevel 1 goto :FAIL

echo Building standalone GUI and setup helper...
"%PYTHON_EXE%" -m PyInstaller --noconfirm --clean "CorridorKey.spec"
if errorlevel 1 goto :FAIL

if not exist "dist\CorridorKey\CorridorKey.exe" (
  echo ERROR: CorridorKey.exe was not produced.
  goto :FAIL
)
if not exist "dist\CorridorKey\CorridorKeySetup.exe" (
  echo ERROR: CorridorKeySetup.exe was not produced.
  goto :FAIL
)

echo.
echo Build completed:
echo   dist\CorridorKey\CorridorKey.exe
echo   dist\CorridorKey\CorridorKeySetup.exe
echo.
echo Distribute the COMPLETE dist\CorridorKey folder, not only the EXE.
echo.
pause
endlocal
exit /b 0

:FAIL
echo.
echo BUILD FAILED. Review the messages above.
pause
endlocal
exit /b 1
