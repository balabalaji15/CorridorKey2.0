@echo off
setlocal EnableExtensions
chcp 65001 >nul
title CorridorKey 2.1 - Automatic Setup and Launcher
cd /d "%~dp0"
set "ROOT=%~dp0"
set "RUNTIME=%ROOT%.corridorkey_runtime"
set "PYTHON_EXE="
set "PYTHON_ARGS="
set "BASE_PYTHON="
set "BASE_ARGS="

echo.
echo ============================================================
echo       CorridorKey 2.1 - Automatic Setup and Launcher
echo ============================================================
echo Project folder: %ROOT%
echo.
echo First run automatically prepares Python, app dependencies and FFmpeg when missing.
echo Model weights are downloaded from inside Model Brain when you choose Download Model.
echo.

if not exist "%RUNTIME%" mkdir "%RUNTIME%"

REM 1. Reuse a working existing project venv when possible.
if exist "%ROOT%venv\Scripts\python.exe" (
    "%ROOT%venv\Scripts\python.exe" -c "import sys; raise SystemExit(0 if (3,10) <= sys.version_info[:2] <= (3,12) else 1)" >nul 2>&1
    if not errorlevel 1 (
        set "PYTHON_EXE=%ROOT%venv\Scripts\python.exe"
        echo [1/5] Using the existing project venv.
    )
)

REM 2. Reuse the dedicated automatic-setup venv if it is valid.
if not defined PYTHON_EXE if exist "%RUNTIME%\venv\Scripts\python.exe" (
    "%RUNTIME%\venv\Scripts\python.exe" -c "import sys; raise SystemExit(0 if (3,10) <= sys.version_info[:2] <= (3,13) else 1)" >nul 2>&1
    if not errorlevel 1 (
        set "PYTHON_EXE=%RUNTIME%\venv\Scripts\python.exe"
        echo [1/5] Reusing the CorridorKey local venv.
    )
)

REM 3. If no usable venv exists, find a compatible base interpreter.
if not defined PYTHON_EXE (
    where python >nul 2>&1
    if not errorlevel 1 (
        python -c "import sys; raise SystemExit(0 if (3,10) <= sys.version_info[:2] <= (3,13) else 1)" >nul 2>&1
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

REM 4. Install a project-local Python 3.12 if Windows has no compatible Python.
if not defined PYTHON_EXE if not defined BASE_PYTHON (
    echo [1/5] Python 3.10-3.12 was not found. Downloading official Python 3.12.10...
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

REM 5. Create a local venv only when no valid one was found.
if not defined PYTHON_EXE (
    echo Creating CorridorKey project environment...
    if not defined BASE_PYTHON goto :PYTHON_NOT_FOUND
    if exist "%RUNTIME%\venv" rmdir /s /q "%RUNTIME%\venv"
    "%BASE_PYTHON%" %BASE_ARGS% -m venv "%RUNTIME%\venv"
    if errorlevel 1 goto :VENV_FAILED
    set "PYTHON_EXE=%RUNTIME%\venv\Scripts\python.exe"
)

if not exist "%PYTHON_EXE%" goto :PYTHON_NOT_FOUND

echo.
echo Python selected:
"%PYTHON_EXE%" --version
if errorlevel 1 goto :PYTHON_NOT_FOUND

echo.
echo [2/5] Checking CorridorKey Python packages...
set "NEED_SETUP=1"
set "SETUP_PYTHON="
if exist "%RUNTIME%\setup-v3.done" (
    for /f "usebackq delims=" %%P in ("%RUNTIME%\setup-v2.done") do set "SETUP_PYTHON=%%P"
    if /I "%SETUP_PYTHON%"=="%PYTHON_EXE%" (
        "%PYTHON_EXE%" -c "import customtkinter, tkinterdnd2, PyOpenColorIO, numpy, cv2, transformers, timm, safetensors, huggingface_hub, einops, scipy, PIL, tqdm, utils3d" >nul 2>&1
        if not errorlevel 1 set "NEED_SETUP=0"
    )
)
if "%NEED_SETUP%"=="1" (
    echo First-run or incomplete setup detected. Installing dependencies...
    "%PYTHON_EXE%" -m ensurepip --upgrade >nul 2>&1
    "%PYTHON_EXE%" -m pip install --upgrade pip
    if errorlevel 1 goto :PIP_FAILED

    REM Exclude the pinned VCS row; install that exact GitHub commit archive below.
    if exist "%ROOT%requirements.txt" (
        findstr /V /I /C:"utils3d @" "%ROOT%requirements.txt" > "%RUNTIME%\requirements_no_vcs.txt"
        "%PYTHON_EXE%" -m pip install --only-binary=numpy "numpy==1.26.4"
        if errorlevel 1 goto :DEPENDENCIES_FAILED
        "%PYTHON_EXE%" -m pip install --only-binary=numpy -r "%RUNTIME%\requirements_no_vcs.txt"
        if errorlevel 1 goto :DEPENDENCIES_FAILED
    ) else (
        "%PYTHON_EXE%" -m pip install --only-binary=numpy "numpy==1.26.4" "opencv-python>=4.11" "transformers>=4.57,<5" "timm>=1.0" "safetensors>=0.6" "huggingface-hub>=0.36" "einops>=0.8" "scipy>=1.16" "pillow>=11" "tqdm>=4.67"
        if errorlevel 1 goto :DEPENDENCIES_FAILED
    )

    "%PYTHON_EXE%" -m pip install customtkinter "tkinterdnd2>=0.7.0" "opencolorio>=2.5,<2.7"
    if errorlevel 1 goto :DEPENDENCIES_FAILED

    "%PYTHON_EXE%" -m pip install "https://codeload.github.com/EasternJournalist/utils3d/zip/83bfa5bda008803f6521ce9547f94023b8afeddd"
    if errorlevel 1 goto :DEPENDENCIES_FAILED
    >"%RUNTIME%\setup-v2.done" echo %PYTHON_EXE%
) else (
    echo Existing dependency setup is verified. Skipping package downloads.
)

echo.
echo [3/5] Checking NVIDIA driver and CUDA PyTorch...
set "NVIDIA_SMI="
where nvidia-smi >nul 2>&1
if not errorlevel 1 set "NVIDIA_SMI=nvidia-smi"
if not defined NVIDIA_SMI if exist "%WINDIR%\System32\nvidia-smi.exe" set "NVIDIA_SMI=%WINDIR%\System32\nvidia-smi.exe"
if not defined NVIDIA_SMI if exist "%ProgramFiles%\NVIDIA Corporation\NVSMI\nvidia-smi.exe" set "NVIDIA_SMI=%ProgramFiles%\NVIDIA Corporation\NVSMI\nvidia-smi.exe"
if defined NVIDIA_SMI (
    "%NVIDIA_SMI%" -L >nul 2>&1
    if not errorlevel 1 (
        "%PYTHON_EXE%" -c "import torch; raise SystemExit(0 if torch.cuda.is_available() else 1)" >nul 2>&1
        if errorlevel 1 (
            echo NVIDIA driver detected. Installing the repository's tested CUDA 12.8 PyTorch build...
            "%PYTHON_EXE%" -m pip install --upgrade --force-reinstall "torch==2.9.1" "torchvision==0.24.1" --index-url https://download.pytorch.org/whl/cu128
            if errorlevel 1 echo WARNING: CUDA PyTorch setup failed. The GUI can still open, but AI rendering will not work until repaired.
        ) else (
            echo CUDA-enabled PyTorch is already working.
        )
    ) else (
        echo NVIDIA driver query failed. CUDA package install skipped.
    )
) else (
    echo No NVIDIA driver found. UI will open, but CUDA AI rendering needs an NVIDIA GPU and driver.
)

echo.
echo [4/5] Checking FFmpeg...
if not exist "%RUNTIME%\ffmpeg\bin\ffmpeg.exe" (
    where ffmpeg >nul 2>&1
    if errorlevel 1 (
        echo FFmpeg is missing. Downloading a portable essentials build...
        powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; $rt='%RUNTIME%'; $zip=Join-Path $rt 'ffmpeg-essentials.zip'; $extract=Join-Path $rt 'ffmpeg-extract'; [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -Uri 'https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip' -OutFile $zip; if(Test-Path $extract){Remove-Item $extract -Recurse -Force}; Expand-Archive -LiteralPath $zip -DestinationPath $extract -Force; $bin=(Get-ChildItem -Path $extract -Filter ffmpeg.exe -Recurse | Select-Object -First 1).DirectoryName; if(-not $bin){throw 'ffmpeg.exe was not in the downloaded archive'}; $dest=Join-Path $rt 'ffmpeg\bin'; New-Item -ItemType Directory -Path $dest -Force | Out-Null; Copy-Item -Path (Join-Path $bin '*') -Destination $dest -Recurse -Force; Remove-Item $zip -Force; Remove-Item $extract -Recurse -Force"
        if errorlevel 1 (
            echo WARNING: Portable FFmpeg setup failed. Add ffmpeg.exe to PATH before rendering.
        )
    )
)
if exist "%RUNTIME%\ffmpeg\bin\ffmpeg.exe" set "PATH=%RUNTIME%\ffmpeg\bin;%PATH%"

echo.
echo [5/5] Verifying CorridorKey files...
"%PYTHON_EXE%" -c "import customtkinter, tkinterdnd2, PyOpenColorIO, numpy, cv2; print('GUI dependencies: READY')"
if errorlevel 1 goto :DEPENDENCIES_FAILED
if not exist "%ROOT%corridorkey_gui.py" (
    echo ERROR: corridorkey_gui.py was not found in the project root.
    pause
    exit /b 1
)
"%PYTHON_EXE%" -c "import importlib.util; import corridorkey; assert importlib.util.find_spec('corridorkey.color_utils'); assert importlib.util.find_spec('corridorkey.video_io')" >nul 2>&1
if errorlevel 1 goto :ENGINE_IMPORT_FAILED

echo.
echo All setup checks passed. Starting CorridorKey...
echo Model files can be installed from Queue Studio - Model Brain - Download Model.
echo.
"%PYTHON_EXE%" -u "%ROOT%corridorkey_gui.py"
set "ERR=%ERRORLEVEL%"
echo.
if not "%ERR%"=="0" (
    echo CorridorKey closed with error code %ERR%.
    pause
) else (
    echo CorridorKey closed normally.
)
endlocal
exit /b %ERR%

:PYTHON_DOWNLOAD_FAILED
echo ERROR: Could not download Python from python.org. Check internet access / proxy settings.
goto :FAIL
:PYTHON_INSTALL_FAILED
echo ERROR: The local Python installer did not complete.
goto :FAIL
:PYTHON_NOT_FOUND
echo ERROR: No compatible Python 3.10-3.12 interpreter is available.
goto :FAIL
:VENV_FAILED
echo ERROR: Could not create the project virtual environment.
goto :FAIL
:PIP_FAILED
echo ERROR: pip could not be prepared or upgraded.
goto :FAIL
:DEPENDENCIES_FAILED
echo ERROR: One or more CorridorKey packages could not be installed.
echo Check internet access. Existing project files and model folders were not deleted.
goto :FAIL
:ENGINE_IMPORT_FAILED
echo ERROR: CorridorKey engine modules could not be imported.
echo Confirm corridorkey\__init__.py, color_utils.py and video_io.py are in the project package.
goto :FAIL
:FAIL
echo.
pause
endlocal
exit /b 1
