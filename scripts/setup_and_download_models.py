#!/usr/bin/env python3
"""Opt-in CorridorKey engine/bootstrap and model downloader.

In the PyInstaller distribution this runs as CorridorKeySetup.exe (console app).
It installs a project-local Python 3.12 environment only after the user chooses
Settings > Model downloads > Download Models. The main GUI stays self-contained
and does not need a system Python installation.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

os.environ.setdefault("PIP_DEFAULT_TIMEOUT", "120")
os.environ.setdefault("PIP_RETRIES", "5")
os.environ.setdefault("PIP_DISABLE_PIP_VERSION_CHECK", "1")

PYTHON_VERSION = "3.12.10"
PYTHON_INSTALLER_URL = (
    f"https://www.python.org/ftp/python/{PYTHON_VERSION}/"
    f"python-{PYTHON_VERSION}-amd64.exe"
)
PYTHON_EMBED_URL = (
    f"https://www.python.org/ftp/python/{PYTHON_VERSION}/"
    f"python-{PYTHON_VERSION}-embed-amd64.zip"
)
GET_PIP_URL = "https://bootstrap.pypa.io/get-pip.py"
UTILS3D_ARCHIVE = (
    "https://codeload.github.com/EasternJournalist/utils3d/zip/"
    "83bfa5bda008803f6521ce9547f94023b8afeddd"
)


def _clean_python_env(extra_env=None) -> dict[str, str]:
    """Return a child environment free of PyInstaller/frozen-app variables."""
    env = os.environ.copy()
    for var in ("PYTHONHOME", "PYTHONPATH", "TCL_LIBRARY", "TK_LIBRARY", "_MEIPASS2"):
        env.pop(var, None)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env.setdefault("PYTHONNOUSERSITE", "1")
    if extra_env:
        env.update(extra_env)
    return env


def stream_command(title: str, command: list[str], *, cwd: Path,
                   optional: bool = False, env=None) -> bool:
    print(f"\n=== {title} ===", flush=True)
    print("$ " + subprocess.list2cmdline(command), flush=True)
    try:
        proc = subprocess.Popen(
            command, cwd=str(cwd), env=_clean_python_env(env), stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, encoding="utf-8",
            errors="replace", bufsize=1)
        assert proc.stdout is not None
        for line in proc.stdout:
            print(line.rstrip("\r\n"), flush=True)
        code = proc.wait()
    except Exception as exc:
        print(f"[ERROR] {type(exc).__name__}: {exc}", flush=True)
        code = -1
    if code == 0:
        print(f"[OK] {title}", flush=True)
        return True
    print(f"[{'WARNING' if optional else 'ERROR'}] {title} failed with exit code {code}.", flush=True)
    return optional


def python_compatible(command: list[str], *, require_pip: bool = False) -> bool:
    check_code = (
        "import sys; "
        "ok = (3,11) <= sys.version_info[:2] <= (3,12); "
        + ("import pip; " if require_pip else "")
        + "raise SystemExit(0 if ok else 1)"
    )
    try:
        result = subprocess.run(
            command + ["-c", check_code],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            env=_clean_python_env(), check=False, timeout=15)
        return result.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def download_python_installer(destination: Path) -> None:
    """Download the official Python installer safely, retrying interrupted transfers."""
    temporary = destination.with_suffix(destination.suffix + ".part")
    request = urllib.request.Request(
        PYTHON_INSTALLER_URL,
        headers={"User-Agent": "CorridorKey-Model-Setup/2.5"},
    )
    for attempt in range(1, 4):
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                with temporary.open("wb") as output:
                    shutil.copyfileobj(response, output, length=1 << 20)
            if not temporary.is_file() or temporary.stat().st_size < 5_000_000:
                raise RuntimeError("The Python installer download is incomplete.")
            temporary.replace(destination)
            print(
                f"[Python] Installer downloaded and verified: {destination.stat().st_size / (1024 ** 2):.1f} MiB",
                flush=True,
            )
            return
        except Exception as exc:
            temporary.unlink(missing_ok=True)
            if attempt >= 3:
                raise RuntimeError(
                    f"Could not download the official Python {PYTHON_VERSION} installer after 3 attempts: "
                    f"{type(exc).__name__}: {exc}"
                ) from exc
            delay = 5 * attempt
            print(
                f"[Python] Installer download failed ({type(exc).__name__}: {exc}); "
                f"retrying in {delay}s ({attempt + 1}/3)...",
                flush=True,
            )
            time.sleep(delay)



def discover_compatible_python(runtime_dir: Path) -> Path | None:
    """Find a usable Python 3.11/3.12 runtime, including registered Windows installs."""
    candidates: list[Path] = [
        runtime_dir / "python312" / "python.exe",
    ]

    local_app_data = os.environ.get("LOCALAPPDATA")
    program_files = os.environ.get("ProgramFiles", r"C:\Program Files")
    program_files_x86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    if local_app_data:
        candidates.append(Path(local_app_data) / "Programs" / "Python" / "Python312" / "python.exe")
    candidates.extend([
        Path(program_files) / "Python312" / "python.exe",
        Path(program_files_x86) / "Python312" / "python.exe",
        Path(r"C:\Python312") / "python.exe",
    ])

    # The traditional Windows installer registers its true install path here.
    # In maintenance mode it may leave an existing install in its original
    # location even when a different TargetDir was supplied on the command line.
    if os.name == "nt":
        try:
            import winreg
            registry_views = [0]
            for view_name in ("KEY_WOW64_64KEY", "KEY_WOW64_32KEY"):
                view = getattr(winreg, view_name, 0)
                if view and view not in registry_views:
                    registry_views.append(view)
            for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
                for view in registry_views:
                    try:
                        with winreg.OpenKey(
                            hive,
                            r"Software\Python\PythonCore\3.12\InstallPath",
                            0,
                            winreg.KEY_READ | view,
                        ) as key:
                            try:
                                executable = winreg.QueryValueEx(key, "ExecutablePath")[0]
                                candidates.append(Path(executable))
                            except OSError:
                                install_dir = winreg.QueryValue(key, None)
                                if install_dir:
                                    candidates.append(Path(install_dir) / "python.exe")
                    except OSError:
                        continue
        except (ImportError, OSError):
            pass

    # Also ask the Python launcher for its selected 3.12 executable. This is
    # useful when the install is registered but not on PATH.
    launcher = shutil.which("py")
    if launcher and python_compatible([launcher, "-3.12"]):
        try:
            result = subprocess.run(
                [launcher, "-3.12", "-c", "import sys; print(sys.executable)"],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                text=True, encoding="utf-8", errors="replace",
                check=False, timeout=15,
            )
            if result.returncode == 0 and result.stdout.strip():
                candidates.append(Path(result.stdout.strip().splitlines()[-1]))
        except (OSError, subprocess.SubprocessError):
            pass

    for cmd_name in ("python3.12", "python3", "python"):
        found = shutil.which(cmd_name)
        if found:
            candidates.append(Path(found))

    seen: set[str] = set()
    for candidate in candidates:
        key = str(candidate).casefold()
        if key in seen:
            continue
        seen.add(key)
        if candidate.is_file() and python_compatible([str(candidate)]):
            return candidate
    return None


def _bootstrap_embedded_python(root: Path, runtime_dir: Path) -> Path:
    """Fallback: extract official Windows embeddable Python 3.12 + pip."""
    embed_dir = runtime_dir / "python312_embed"
    embed_python = embed_dir / "python.exe"
    if embed_python.is_file() and python_compatible([str(embed_python)], require_pip=True):
        print(f"[Python] Reusing embedded Python runtime: {embed_python}", flush=True)
        return embed_python

    zip_path = runtime_dir / f"python-{PYTHON_VERSION}-embed-amd64.zip"
    get_pip_path = runtime_dir / "get-pip.py"
    print(f"[Python] Downloading portable Python {PYTHON_VERSION} embeddable archive...", flush=True)
    req = urllib.request.Request(PYTHON_EMBED_URL, headers={"User-Agent": "CorridorKey-Model-Setup/2.5"})
    with urllib.request.urlopen(req, timeout=120) as resp, zip_path.open("wb") as out:
        shutil.copyfileobj(resp, out, length=1 << 20)

    if embed_dir.exists():
        shutil.rmtree(embed_dir, ignore_errors=True)
    embed_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(embed_dir)

    pth_file = embed_dir / "python312._pth"
    if pth_file.is_file():
        text = pth_file.read_text(encoding="utf-8", errors="replace")
        text = text.replace("#import site", "import site")
        pth_file.write_text(text, encoding="utf-8")

    print("[Python] Installing pip into portable Python...", flush=True)
    pip_req = urllib.request.Request(GET_PIP_URL, headers={"User-Agent": "CorridorKey-Model-Setup/2.5"})
    with urllib.request.urlopen(pip_req, timeout=120) as resp, get_pip_path.open("wb") as out:
        shutil.copyfileobj(resp, out, length=1 << 20)

    if not stream_command("Bootstrap pip in portable Python", [str(embed_python), str(get_pip_path), "--no-warn-script-location"], cwd=root):
        raise RuntimeError("Could not bootstrap pip in portable Python.")
    if not python_compatible([str(embed_python)], require_pip=True):
        raise RuntimeError(f"Portable Python setup failed: {embed_python}")
    return embed_python


def ensure_engine_python(root: Path, runtime_dir: Path) -> Path:
    """Create/reuse a project-local venv; install Python locally if required."""
    venv_python = runtime_dir / "venv" / "Scripts" / "python.exe"
    runtime_dir.mkdir(parents=True, exist_ok=True)

    if venv_python.is_file() and python_compatible([str(venv_python)], require_pip=True):
        print(f"[Python] Reusing project engine interpreter: {venv_python}", flush=True)
        return venv_python

    # Source-mode installs can reuse the active Python when it is compatible.
    if not getattr(sys, "frozen", False) and python_compatible([sys.executable]):
        base_command = [sys.executable]
    else:
        local_python = runtime_dir / "python312" / "python.exe"
        discovered_python = discover_compatible_python(runtime_dir)
        if discovered_python is not None:
            print(f"[Python] Reusing detected Python runtime: {discovered_python}", flush=True)
            base_command = [str(discovered_python)]
        else:
            if os.name != "nt":
                raise RuntimeError("Automatic Python bootstrap currently supports Windows x64 only.")
            installer = runtime_dir / f"python-{PYTHON_VERSION}-amd64.exe"
            installer_log = runtime_dir / f"python-{PYTHON_VERSION}-installer.log"
            local_python.parent.mkdir(parents=True, exist_ok=True)
            if not installer.is_file():
                print(f"[Python] Downloading official Python {PYTHON_VERSION} installer...", flush=True)
                download_python_installer(installer)
            print("[Python] Installing private Python into the CorridorKey project folder...", flush=True)
            result = subprocess.run(
                [str(installer), "/quiet", "/log", str(installer_log),
                 "InstallAllUsers=0", f"TargetDir={local_python.parent}",
                 "Include_exe=1", "Include_lib=1", "Include_dev=1",
                 "Include_pip=1", "Include_tcltk=1", "Include_test=0",
                 "Include_launcher=0", "PrependPath=0", "AppendPath=0",
                 "Shortcuts=0"],
                cwd=str(root), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace", check=False,
            )
            if result.stdout:
                print(result.stdout.rstrip(), flush=True)

            # Do not assume TargetDir was honoured: an existing Python install
            # can put the installer into maintenance mode and retain its
            # previously registered location even though the process exits 0.
            discovered_python = discover_compatible_python(runtime_dir)
            if discovered_python is None and shutil.which("winget"):
                print("[Python] Trying winget fallback for Python 3.12...", flush=True)
                subprocess.run(
                    ["winget", "install", "--id", "Python.Python.3.12", "-e",
                     "--silent", "--accept-source-agreements", "--accept-package-agreements"],
                    cwd=str(root), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, encoding="utf-8", errors="replace", check=False,
                )
                discovered_python = discover_compatible_python(runtime_dir)
            if discovered_python is None:
                print("[Python] Installer entered maintenance mode or did not register a new path; using portable embeddable Python...", flush=True)
                return _bootstrap_embedded_python(root, runtime_dir)
            print(f"[Python] Using verified interpreter: {discovered_python}", flush=True)
            base_command = [str(discovered_python)]

    venv_dir = runtime_dir / "venv"
    if venv_dir.exists():
        print("[Python] Rebuilding an incomplete project virtual environment...", flush=True)
        shutil.rmtree(venv_dir, ignore_errors=True)
    command = base_command + ["-m", "venv", str(venv_dir)]
    if not stream_command("Create CorridorKey engine environment", command, cwd=root):
        raise RuntimeError("Could not create the project-local Python environment.")
    if not venv_python.is_file():
        raise RuntimeError(f"Python virtual environment was not created: {venv_python}")
    return venv_python


def pip_step(python: Path, title: str, args: list[str], root: Path,
             optional: bool = False) -> bool:
    return stream_command(title, [str(python), "-m", "pip", "--no-input", *args],
                          cwd=root, optional=optional)


def install_downloader_requirements(root: Path, python: Path) -> None:
    """Install only the small client needed to fetch model files."""
    if not pip_step(
        python,
        "Install model download client",
        ["install", "--upgrade", "--prefer-binary", "huggingface-hub>=0.36,<1.0"],
        root,
    ):
        raise RuntimeError(
            "Could not install huggingface-hub. Check the internet connection and access to pypi.org."
        )

    check = subprocess.run(
        [str(python), "-c",
         "from huggingface_hub import hf_hub_download, snapshot_download; print('Hugging Face download client ready')"],
        cwd=str(root), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace", check=False,
    )
    print(check.stdout or "", end="", flush=True)
    if check.returncode != 0:
        raise RuntimeError(
            "huggingface-hub installed but could not be imported. "
            + (check.stdout or "Check the setup log for details.")
        )


def install_engine_requirements(root: Path, runtime_dir: Path, python: Path) -> None:
    """Install rendering dependencies after the model files have been downloaded."""
    requirements = root / "requirements.txt"
    if not requirements.is_file():
        raise FileNotFoundError(f"Missing {requirements}")

    runtime_dir.mkdir(parents=True, exist_ok=True)
    filtered = runtime_dir / "requirements-model-runtime.txt"
    lines = requirements.read_text(encoding="utf-8").splitlines()
    lines = [line for line in lines
             if not line.strip().lower().startswith(("utils3d @", "timm"))]
    filtered.write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Pin NumPy/OpenCV to a compatible Windows wheel pair. Avoid a dependency
    # resolver choosing an OpenCV release that requires NumPy 2.x.
    if not pip_step(
        python, "Install compatible NumPy wheel",
        ["install", "--upgrade", "--only-binary=numpy", "numpy==1.26.4"], root
    ):
        raise RuntimeError("The compatible NumPy wheel could not be installed.")

    if not pip_step(
        python, "Install CorridorKey render dependencies",
        ["install", "--upgrade", "--prefer-binary", "--only-binary=numpy",
         "-r", str(filtered)],
        root,
    ):
        raise RuntimeError(
            "CorridorKey render dependencies could not be installed. "
            "Model files have already been downloaded; check the setup log."
        )

    utils_check = subprocess.run(
        [str(python), "-c",
         "import importlib.util,sys; raise SystemExit(0 if importlib.util.find_spec('utils3d') else 1)"],
        cwd=str(root), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
    )
    if utils_check.returncode != 0:
        if not pip_step(
            python, "Install the repository-pinned utils3d dependency",
            ["install", "--upgrade", UTILS3D_ARCHIVE], root
        ):
            raise RuntimeError(
                "The pinned utils3d dependency could not be installed. "
                "Model files have already been downloaded."
            )
    else:
        print("[Dependencies] Pinned utils3d is already installed.", flush=True)

    verify_code = (
        "import transformers, safetensors, huggingface_hub, einops, scipy, numpy, cv2, PIL; "
        "print('CorridorKey render packages imported successfully')"
    )
    verify = subprocess.run(
        [str(python), "-c", verify_code], cwd=str(root),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace", check=False,
    )
    print(verify.stdout or "", end="", flush=True)
    if verify.returncode != 0:
        raise RuntimeError(
            "One or more CorridorKey render packages failed their import check. "
            + (verify.stdout or "Check the setup log for details.")
        )

    print("[Dependencies] Render packages are installed and import checks pass.", flush=True)


def find_nvidia_smi() -> str | None:
    candidates = [
        shutil.which("nvidia-smi"),
        str(Path(os.environ.get("WINDIR", r"C:\Windows")) / "System32" / "nvidia-smi.exe"),
        str(Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
            / "NVIDIA Corporation" / "NVSMI" / "nvidia-smi.exe"),
    ]
    for candidate in candidates:
        if not candidate:
            continue
        try:
            result = subprocess.run(
                [candidate, "-L"], stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, check=False, timeout=10)
            if result.returncode == 0:
                return candidate
        except (OSError, subprocess.SubprocessError):
            continue
    return None


def prepare_cuda_torch(root: Path, python: Path) -> None:
    """Install the GPU-only inference stack only when an NVIDIA GPU is available."""
    smi = find_nvidia_smi()
    if not smi:
        print(
            "\\n[GPU] No working NVIDIA driver was detected. Model files can still be "
            "downloaded without installing PyTorch or timm; AI inference needs a supported "
            "NVIDIA CUDA GPU and driver.",
            flush=True,
        )
        return

    def cuda_torch_works() -> bool:
        check = subprocess.run(
            [str(python), "-c",
             "import torch; raise SystemExit(0 if torch.cuda.is_available() else 1)"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
        )
        return check.returncode == 0

    if not cuda_torch_works():
        pip_step(
            python, "Install tested CUDA 12.8 PyTorch runtime",
            ["install", "--upgrade", "--force-reinstall",
             "torch==2.9.1", "torchvision==0.24.1",
             "--index-url", "https://download.pytorch.org/whl/cu128",
             "--extra-index-url", "https://pypi.org/simple"],
            root, optional=True,
        )

    if not cuda_torch_works():
        print(
            "[WARNING] CUDA-enabled PyTorch is not available. Model files can still be "
            "downloaded, but AI rendering will remain unavailable until the GPU runtime is fixed.",
            flush=True,
        )
        return

    timm_check = subprocess.run(
        [str(python), "-c",
         "import importlib.util,sys; raise SystemExit(0 if importlib.util.find_spec('timm') else 1)"],
        cwd=str(root), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
    )
    if timm_check.returncode != 0:
        pip_step(
            python, "Install GPU inference package timm",
            ["install", "--upgrade", "timm>=1.0"], root, optional=True,
        )
    else:
        print("[GPU] CUDA PyTorch and timm are already installed.", flush=True)


def prepare_ffmpeg(root: Path) -> None:
    local_bin = root / ".corridorkey_runtime" / "ffmpeg" / "bin"
    local_exe = local_bin / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
    if shutil.which("ffmpeg") or local_exe.is_file():
        print("\n[FFmpeg] FFmpeg is already available.", flush=True)
        return
    if os.name != "nt":
        print("\n[FFmpeg] Install FFmpeg separately before video rendering.", flush=True)
        return

    powershell = shutil.which("powershell") or shutil.which("pwsh")
    if not powershell:
        print("[WARNING] PowerShell not found; install FFmpeg separately.", flush=True)
        return

    runtime = root / ".corridorkey_runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    command_text = (
        "$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; "
        f"$rt='{runtime}'; "
        "$zip=Join-Path $rt 'ffmpeg-essentials.zip'; "
        "$extract=Join-Path $rt 'ffmpeg-extract'; "
        "[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; "
        "Invoke-WebRequest -Uri 'https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip' -OutFile $zip; "
        "if(Test-Path $extract){Remove-Item $extract -Recurse -Force}; "
        "Expand-Archive -LiteralPath $zip -DestinationPath $extract -Force; "
        "$bin=(Get-ChildItem -Path $extract -Filter ffmpeg.exe -Recurse | Select-Object -First 1).DirectoryName; "
        "if(-not $bin){throw 'ffmpeg.exe was not in the downloaded archive'}; "
        f"$dest='{local_bin}'; "
        "New-Item -ItemType Directory -Path $dest -Force | Out-Null; "
        "Copy-Item -Path (Join-Path $bin '*') -Destination $dest -Recurse -Force; "
        "Remove-Item $zip -Force; Remove-Item $extract -Recurse -Force"
    )
    try:
        result = subprocess.run(
            [powershell, "-NoProfile", "-ExecutionPolicy", "Bypass",
             "-Command", command_text],
            cwd=str(root), check=False)
        if result.returncode == 0 and local_exe.is_file():
            print(f"[OK] FFmpeg installed in {local_bin}", flush=True)
        else:
            print("[WARNING] FFmpeg setup did not complete. Install FFmpeg separately before video rendering.", flush=True)
    except Exception as exc:
        print(f"[WARNING] FFmpeg setup failed: {exc}", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package_root", required=True)
    args = parser.parse_args()

    root = Path(args.package_root).resolve()
    if not (root / "corridorkey_gui.py").is_file():
        print(f"[ERROR] {root} does not look like a CorridorKey distribution.", flush=True)
        return 2
    if not (root / "infer.py").is_file():
        print(f"[ERROR] Render entry point not found: {root / 'infer.py'}", flush=True)
        return 2

    runtime_dir = root / ".corridorkey_runtime"
    runtime_dir.mkdir(parents=True, exist_ok=True)
    free_gb = shutil.disk_usage(root).free / (1024 ** 3)
    print(f"Project: {root}", flush=True)
    print(f"Free disk space: {free_gb:.1f} GB", flush=True)
    if free_gb < 8:
        print("[ERROR] At least 8 GB free space is recommended before model setup.", flush=True)
        return 3

    # Stage 1: bootstrap Python and the tiny Hugging Face client only. This
    # prevents unrelated GPU/render dependencies from blocking model downloads.
    try:
        print("[PROGRESS] 4.0 Preparing Python 3.12 runtime...", flush=True)
        engine_python = ensure_engine_python(root, runtime_dir)
        print("[PROGRESS] 12.0 Installing Hugging Face download client...", flush=True)
        install_downloader_requirements(root, engine_python)
    except Exception as exc:
        print(
            f"[ERROR] Could not prepare the model download client: {type(exc).__name__}: {exc}",
            flush=True,
        )
        return 4

    downloader = root / "scripts" / "download_weights.py"
    if not downloader.is_file():
        print(f"[ERROR] Model downloader not found: {downloader}", flush=True)
        return 5

    # Stage 2: fetch and verify the model files before attempting optional
    # rendering dependencies. A render-package issue can no longer leave every
    # model folder empty.
    print("[PROGRESS] 18.0 Downloading CorridorKey and foundation models...", flush=True)
    if not stream_command(
        "Download CorridorKey checkpoint and foundation models",
        [str(engine_python), "-u", str(downloader), "--package_root", str(root)],
        cwd=root,
    ):
        return 6

    # Stage 3: set up the render environment. If this fails, preserve the
    # downloaded weights and report the distinct exit code to the GUI.
    try:
        print("[PROGRESS] 86.0 Installing CorridorKey render dependencies...", flush=True)
        install_engine_requirements(root, runtime_dir, engine_python)
    except Exception as exc:
        print(
            f"[ERROR] Model files are downloaded, but render dependencies are incomplete: "
            f"{type(exc).__name__}: {exc}",
            flush=True,
        )
        return 7

    print("[PROGRESS] 93.0 Preparing CUDA PyTorch runtime...", flush=True)
    prepare_cuda_torch(root, engine_python)
    print("[PROGRESS] 97.0 Checking FFmpeg...", flush=True)
    prepare_ffmpeg(root)
    print("[PROGRESS] 100.0 Model files and engine ready.", flush=True)

    print("\n[COMPLETE] Model assets are saved under the project's weights/ and vfms/ folders.", flush=True)
    if not find_nvidia_smi():
        print("[NOTE] The models are downloaded, but AI rendering needs a supported NVIDIA GPU and driver.", flush=True)
    print("[COMPLETE] Return to CorridorKey. The AI engine is ready for its preflight check.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
