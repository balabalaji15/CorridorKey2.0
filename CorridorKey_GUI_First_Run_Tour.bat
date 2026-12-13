@echo off
setlocal EnableExtensions
chcp 65001 >nul
title CorridorKey 2.1.2 - Start and Setup
cd /d "%~dp0"
set "ROOT=%~dp0"
set "RUNTIME=%ROOT%.corridorkey_runtime"
set "PYTHON_EXE="
set "PYTHON_ARGS="
set "BASE_PYTHON="
set "BASE_ARGS="

echo.
echo ============================================================
echo       CorridorKey 2.1.2 - Start and Setup
echo ============================================================
echo Project folder: %ROOT%
echo.
echo Startup installs only the files needed to open the desktop interface.
echo AI engine dependencies and model weights are optional and can be installed
echo later from Settings - Download Models.
echo.

if not exist "%RUNTIME%" mkdir "%RUNTIME%"

REM 1. Reuse a working project virtual environment when possible.
if exist "%ROOT%venv\Scripts\python.exe" (
    "%ROOT%venv\Scripts\python.exe" -c "import sys; raise SystemExit(0 if (3,10) <= sys.version_info[:2] <= (3,12) else 1)" >nul 2>&1
    if not errorlevel 1 (
        set "PYTHON_EXE=%ROOT%venv\Scripts\python.exe"
        echo [1/3] Using the existing project venv.
    )
)

REM 2. Reuse the dedicated local setup venv.
if not defined PYTHON_EXE if exist "%RUNTIME%\venv\Scripts\python.exe" (
    "%RUNTIME%\venv\Scripts\python.exe" -c "import sys; raise SystemExit(0 if (3,10) <= sys.version_info[:2] <= (3,12) else 1)" >nul 2>&1
    if not errorlevel 1 (
        set "PYTHON_EXE=%RUNTIME%\venv\Scripts\python.exe"
        echo [1/3] Reusing CorridorKey's local Python environment.
    )
)

REM 3. Find any compatible system Python.
if not defined PYTHON_EXE (
    where python >nul 2>&1
    if not errorlevel 1 (
        python -c "import sys; raise SystemExit(0 if (3,10) <= sys.version_info[:2] <= (3,12) else 1)" >nul 2>&1
        if not errorlevel 1 set "BASE_PYTHON=python"
    )
)
if not defined PYTHON_EXE if not defined BASE_PYTHON (
    where py >nul 2>&1
    if not errorlevel 1 (
        py -3.12 -c "import sys" >nul 2>&1
        if not errorlevel 1 (
            set "BASE_PYTHON=py"
            set "BASE_ARGS=-3.12"
        ) else (
            py -3.11 -c "import sys" >nul 2>&1
            if not errorlevel 1 (
                set "BASE_PYTHON=py"
                set "BASE_ARGS=-3.11"
            ) else (
                py -3.10 -c "import sys" >nul 2>&1
                if not errorlevel 1 (
                    set "BASE_PYTHON=py"
                    set "BASE_ARGS=-3.10"
                )
            )
        )
    )
)

REM 4. If needed, install Python 3.12 privately inside the project folder.
if not defined PYTHON_EXE if not defined BASE_PYTHON (
    echo [1/3] Python 3.10-3.12 not found. Downloading official Python 3.12.10...
    if not exist "%RUNTIME%\python312" mkdir "%RUNTIME%\python312"
    if not exist "%RUNTIME%\python-3.12.10-amd64.exe" (
        powershell -NoProfile -ExecutionPolicy Bypass -Command "$ProgressPreference='SilentlyContinue'; [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -Uri 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe' -OutFile '%RUNTIME%\python-3.12.10-amd64.exe'"
        if errorlevel 1 goto :PYTHON_DOWNLOAD_FAILED
    )
    "%RUNTIME%\python-3.12.10-amd64.exe" /quiet InstallAllUsers=0 TargetDir="%RUNTIME%\python312" Include_exe=1 Include_pip=1 Include_tcltk=1 Include_test=0 Include_launcher=0 PrependPath=0 AppendPath=0 Shortcuts=0
    if errorlevel 1 goto :PYTHON_INSTALL_FAILED
    if not exist "%RUNTIME%\python312\python.exe" goto :PYTHON_INSTALL_FAILED
    set "BASE_PYTHON=%RUNTIME%\python312\python.exe"
)

REM Create the dedicated local venv if no usable venv was found.
if not defined PYTHON_EXE (
    if not defined BASE_PYTHON goto :PYTHON_NOT_FOUND
    if exist "%RUNTIME%\venv" rmdir /s /q "%RUNTIME%\venv"
    echo Creating CorridorKey's local Python environment...
    "%BASE_PYTHON%" %BASE_ARGS% -m venv "%RUNTIME%\venv"
    if errorlevel 1 goto :VENV_FAILED
    set "PYTHON_EXE=%RUNTIME%\venv\Scripts\python.exe"
)
if not exist "%PYTHON_EXE%" goto :PYTHON_NOT_FOUND

echo.
echo Python selected:
"%PYTHON_EXE%" %PYTHON_ARGS% --version
if errorlevel 1 goto :PYTHON_NOT_FOUND

REM 5. Install only the Python packages required to display the GUI.
echo.
echo [2/3] Checking essential desktop UI packages...
set "NEED_UI_SETUP=1"
set "SETUP_PYTHON="
if exist "%RUNTIME%\setup-ui-v1.done" (
    for /f "usebackq delims=" %%P in ("%RUNTIME%\setup-ui-v1.done") do set "SETUP_PYTHON=%%P"
    if /I "%SETUP_PYTHON%"=="%PYTHON_EXE%" (
        "%PYTHON_EXE%" -c "import customtkinter; from PIL import Image, ImageTk" >nul 2>&1
        if not errorlevel 1 set "NEED_UI_SETUP=0"
    )
)

if "%NEED_UI_SETUP%"=="1" (
    echo Installing CustomTkinter and Pillow...
    "%PYTHON_EXE%" -m ensurepip --upgrade >nul 2>&1
    "%PYTHON_EXE%" -m pip install customtkinter Pillow
    if errorlevel 1 goto :ESSENTIAL_PACKAGES_FAILED
    >"%RUNTIME%\setup-ui-v1.done" echo %PYTHON_EXE%
) else (
    echo Essential UI packages are already installed.
)

REM 6. Preview and drag-drop packages are optional. Their failure must not block the UI.
"%PYTHON_EXE%" -c "import numpy, cv2" >nul 2>&1
if errorlevel 1 (
    echo Installing optional NumPy/OpenCV preview support using Windows wheels...
    "%PYTHON_EXE%" -m pip install --only-binary=numpy,opencv-python "numpy==1.26.4" "opencv-python>=4.11"
    if errorlevel 1 echo WARNING: OpenCV preview support is unavailable. CorridorKey will still open.
)
"%PYTHON_EXE%" -c "import tkinterdnd2" >nul 2>&1
if errorlevel 1 (
    echo Installing optional Explorer drag-and-drop support...
    "%PYTHON_EXE%" -m pip install "tkinterdnd2>=0.7.0"
    if errorlevel 1 echo WARNING: File-picker import remains available; Explorer drag-and-drop is disabled.
)

REM 7. OpenColorIO is optional at startup. The GUI has a safe unavailable state.
REM Do not import PyOpenColorIO here: a missing native DLL must never block the UI.

echo.
echo [3/3] Final desktop startup check...
"%PYTHON_EXE%" -c "import customtkinter; from PIL import Image, ImageTk; print('Desktop UI: READY')"
if errorlevel 1 goto :ESSENTIAL_PACKAGES_FAILED
if not exist "%ROOT%corridorkey_gui.py" (
    echo ERROR: corridorkey_gui.py was not found in the project root.
    pause
    exit /b 1
)

REM Use a project-local FFmpeg if it was installed later from Settings.
if exist "%RUNTIME%\ffmpeg\bin\ffmpeg.exe" set "PATH=%RUNTIME%\ffmpeg\bin;%PATH%"
where ffmpeg >nul 2>&1
if errorlevel 1 echo NOTE: FFmpeg is not installed. The interface will open; video rendering needs FFmpeg.

echo.
echo Startup checks passed. Opening CorridorKey...
echo Use Settings - Download Models when you want to prepare AI rendering.
echo.
"%PYTHON_EXE%" %PYTHON_ARGS% -u "%ROOT%corridorkey_gui.py"
set "ERR=%ERRORLEVEL%"
if not "%ERR%"=="0" (
    echo.
    echo CorridorKey closed with error code %ERR%.
    pause
)
endlocal
exit /b %ERR%

:PYTHON_DOWNLOAD_FAILED
echo ERROR: Could not download Python from python.org. Check internet access.
goto :FAIL
:PYTHON_INSTALL_FAILED
echo ERROR: The local Python installer did not complete.
goto :FAIL
:PYTHON_NOT_FOUND
echo ERROR: No compatible Python 3.10-3.12 interpreter is available.
goto :FAIL
:VENV_FAILED
echo ERROR: Could not create CorridorKey's local virtual environment.
goto :FAIL
:ESSENTIAL_PACKAGES_FAILED
echo ERROR: Could not install CustomTkinter/Pillow, which are needed to open the UI.
echo Check your internet access and Python pip configuration.
goto :FAIL
:FAIL
echo.
pause
endlocal
exit /b 1
