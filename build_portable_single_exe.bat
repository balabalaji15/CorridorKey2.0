@echo off
setlocal EnableExtensions
chcp 65001 >nul
title Build CorridorKey 2.4 Single EXE Portable
cd /d "%~dp0"

echo.
echo ============================================================
echo       CorridorKey 2.4 - Single EXE Portable Build
echo ============================================================
echo Build must run on Windows x64 with Python 3.12.
echo.

where py >nul 2>&1
if errorlevel 1 (
  echo ERROR: Python Launcher 'py' was not found.
  goto :FAIL
)
py -3.12 -c "import sys; raise SystemExit(0 if sys.version_info[:2] == (3,12) else 1)" >nul 2>&1
if errorlevel 1 (
  echo ERROR: Python 3.12 is required for the build.
  goto :FAIL
)

if not exist ".build_venv\Scripts\python.exe" (
  py -3.12 -m venv ".build_venv"
  if errorlevel 1 goto :FAIL
)
set "PYTHON_EXE=%CD%\.build_venv\Scripts\python.exe"

echo Installing pinned build dependencies...
"%PYTHON_EXE%" -m pip install --upgrade pip
if errorlevel 1 goto :FAIL
"%PYTHON_EXE%" -m pip install -r "requirements-exe-build.txt"
if errorlevel 1 goto :FAIL
"%PYTHON_EXE%" "scripts\generate_app_icon.py"
if errorlevel 1 goto :FAIL

echo.
echo [1/3] Building the internal CorridorKey payload...
"%PYTHON_EXE%" -m PyInstaller --noconfirm --clean "CorridorKey.spec"
if errorlevel 1 goto :FAIL
if not exist "dist\CorridorKey\CorridorKey.exe" goto :PAYLOAD_FAILED
if not exist "dist\CorridorKey\CorridorKeySetup.exe" goto :PAYLOAD_FAILED
if not exist "dist\CorridorKey\infer.py" goto :PAYLOAD_FAILED

echo.
echo [2/3] Bundling the entire portable folder into one self-extracting EXE...
"%PYTHON_EXE%" -m PyInstaller --noconfirm --clean --onefile --windowed --name "CorridorKey_Portable" --distpath "dist" --workpath "build\portable-single" --specpath "build\portable-single" --add-data "%CD%\dist\CorridorKey;payload\CorridorKey" --icon "%CD%\resources\corridorkey.ico" "corridorkey_portable_installer.py"
if errorlevel 1 goto :FAIL
if not exist "dist\CorridorKey_Portable.exe" goto :SINGLE_EXE_FAILED

echo.
echo [3/3] Checking the single EXE's embedded payload...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$marker=Join-Path $env:TEMP 'corridorkey-portable-self-test.txt'; if(Test-Path $marker){Remove-Item $marker -Force}; $env:CORRIDORKEY_PORTABLE_SELFTEST_MARKER=$marker; $p=Start-Process -FilePath (Resolve-Path 'dist\\CorridorKey_Portable.exe').Path -ArgumentList '--self-test' -Wait -PassThru; Remove-Item Env:CORRIDORKEY_PORTABLE_SELFTEST_MARKER -ErrorAction SilentlyContinue; if(-not(Test-Path $marker)){exit 1}; $result=Get-Content -Raw $marker; Remove-Item $marker -Force; if($result -ne 'OK'){Write-Error $result; exit 1}"
if errorlevel 1 goto :SELF_TEST_FAILED

echo.
echo Creating ZIP with exactly one file...
powershell -NoProfile -ExecutionPolicy Bypass -Command "Compress-Archive -Path 'dist\CorridorKey_Portable.exe' -DestinationPath 'CorridorKey-2.4-Portable-Single-EXE.zip' -Force"
if errorlevel 1 goto :FAIL

echo.
echo SUCCESS:
echo   dist\CorridorKey_Portable.exe
echo   CorridorKey-2.4-Portable-Single-EXE.zip
echo.
echo The ZIP contains only CorridorKey_Portable.exe.
pause
endlocal
exit /b 0

:PAYLOAD_FAILED
echo ERROR: The internal portable payload is incomplete.
goto :FAIL
:SINGLE_EXE_FAILED
echo ERROR: The single-file EXE was not produced.
goto :FAIL
:SELF_TEST_FAILED
echo ERROR: The embedded portable payload failed its self-test.
goto :FAIL
:FAIL
echo.
echo BUILD FAILED. Review the messages above.
pause
endlocal
exit /b 1
