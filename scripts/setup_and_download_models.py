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
import urllib.request
from pathlib import Path

PYTHON_VERSION = "3.12.10"
PYTHON_INSTALLER_URL = (
    f"https://www.python.org/ftp/python/{PYTHON_VERSION}/"
    f"python-{PYTHON_VERSION}-amd64.exe"
)
UTILS3D_ARCHIVE = (
    "https://codeload.github.com/EasternJournalist/utils3d/zip/"
    "83bfa5bda008803f6521ce9547f94023b8afeddd"
)


def stream_command(title: str, command: list[str], *, cwd: Path,
                   optional: bool = False, env=None) -> bool:
    print(f"\n=== {title} ===", flush=True)
    print("$ " + subprocess.list2cmdline(command), flush=True)
    try:
        proc = subprocess.Popen(
            command, cwd=str(cwd), env=env, stdout=subprocess.PIPE,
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


def python_compatible(command: list[str]) -> bool:
    try:
        result = subprocess.run(
            command + ["-c", "import sys; raise SystemExit(0 if (3,10) <= sys.version_info[:2] <= (3,12) else 1)"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            check=False, timeout=15)
        return result.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def ensure_engine_python(root: Path, runtime_dir: Path) -> Path:
    """Create/reuse a project-local venv; install Python locally if required."""
    venv_python = runtime_dir / "venv" / "Scripts" / "python.exe"
    runtime_dir.mkdir(parents=True, exist_ok=True)

    if venv_python.is_file() and python_compatible([str(venv_python)]):
        print(f"[Python] Reusing project engine interpreter: {venv_python}", flush=True)
        return venv_python

    # Source-mode installs can reuse the active Python when it is compatible.
    if not getattr(sys, "frozen", False) and python_compatible([sys.executable]):
        base_command = [sys.executable]
    else:
        local_python = runtime_dir / "python312" / "python.exe"
        if local_python.is_file() and python_compatible([str(local_python)]):
            base_command = [str(local_python)]
        else:
            launcher = shutil.which("py")
            system_python = shutil.which("python")
            if launcher and python_compatible([launcher, "-3.12"]):
                base_command = [launcher, "-3.12"]
            elif system_python and python_compatible([system_python]):
                base_command = [system_python]
            else:
                if os.name != "nt":
                    raise RuntimeError("Automatic Python bootstrap currently supports Windows x64 only.")
                installer = runtime_dir / f"python-{PYTHON_VERSION}-amd64.exe"
                local_python.parent.mkdir(parents=True, exist_ok=True)
                if not installer.is_file():
                    print(f"[Python] Downloading official Python {PYTHON_VERSION} installer...", flush=True)
                    urllib.request.urlretrieve(PYTHON_INSTALLER_URL, installer)
                print("[Python] Installing private Python into the CorridorKey project folder...", flush=True)
                result = subprocess.run(
                    [str(installer), "/quiet", "InstallAllUsers=0",
                     f"TargetDir={local_python.parent}", "Include_exe=1",
                     "Include_pip=1", "Include_tcltk=1", "Include_test=0",
                     "Include_launcher=0", "PrependPath=0", "AppendPath=0",
                     "Shortcuts=0"],
                    cwd=str(root), check=False)
                if result.returncode != 0 or not local_python.is_file():
                    raise RuntimeError(
                        f"Python {PYTHON_VERSION} private installation failed (exit code {result.returncode}).")
                base_command = [str(local_python)]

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
    return stream_command(title, [str(python), "-m", "pip", *args],
                          cwd=root, optional=optional)


def install_engine_requirements(root: Path, runtime_dir: Path, python: Path) -> None:
    requirements = root / "requirements.txt"
    if not requirements.is_file():
        raise FileNotFoundError(f"Missing {requirements}")

    runtime_dir.mkdir(parents=True, exist_ok=True)
    filtered = runtime_dir / "requirements-model-runtime.txt"
    lines = requirements.read_text(encoding="utf-8").splitlines()
    lines = [line for line in lines
             if not line.strip().lower().startswith(("utils3d @", "timm"))]
    filtered.write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Torch is intentionally optional here. Model files can be downloaded on
    # machines without an NVIDIA GPU; CUDA PyTorch is prepared separately.
    modules = (
        "transformers", "safetensors", "huggingface_hub",
        "einops", "scipy", "numpy", "cv2",
    )
    check_code = (
        "import importlib.util,sys; "
        f"names={modules!r}; "
        "missing=[n for n in names if importlib.util.find_spec(n) is None]; "
        "print('Missing engine modules:', ', '.join(missing) if missing else 'none'); "
        "raise SystemExit(1 if missing else 0)"
    )

    def check_required_modules():
        return subprocess.run(
            [str(python), "-c", check_code], cwd=str(root),
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", check=False)

    def check_dependency_consistency():
        return subprocess.run(
            [str(python), "-m", "pip", "check"], cwd=str(root),
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", check=False)

    installed = check_required_modules()
    print(installed.stdout or "", end="", flush=True)
    consistency = check_dependency_consistency()
    if consistency.stdout:
        print("[Dependencies] " + consistency.stdout, end="", flush=True)

    if installed.returncode != 0 or consistency.returncode != 0:
        print(
            "[Dependencies] Repairing missing packages and incompatible package versions...",
            flush=True,
        )
        if not pip_step(python, "Install prebuilt NumPy 1.26.4 wheel",
                        ["install", "--only-binary=numpy", "numpy==1.26.4"], root):
            raise RuntimeError("NumPy wheel could not be installed.")
        if not pip_step(
            python, "Install or repair CorridorKey render requirements",
            ["install", "--upgrade", "--only-binary=numpy", "-r", str(filtered)],
            root,
        ):
            raise RuntimeError("CorridorKey render dependencies could not be installed.")

        installed = check_required_modules()
        print(installed.stdout or "", end="", flush=True)
        consistency = check_dependency_consistency()
        if consistency.stdout:
            print("[Dependencies] " + consistency.stdout, end="", flush=True)
        if installed.returncode != 0:
            raise RuntimeError("One or more required render packages are still missing.")
        if consistency.returncode != 0:
            raise RuntimeError(
                "The render environment still has incompatible packages. "
                + (consistency.stdout or "Run pip check for details.")
            )
    else:
        print("[Dependencies] Required packages are installed and dependency checks pass.", flush=True)

    utils_check = subprocess.run(
        [str(python), "-c",
         "import importlib.util,sys; raise SystemExit(0 if importlib.util.find_spec('utils3d') else 1)"],
        cwd=str(root), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    if utils_check.returncode != 0:
        if not pip_step(python, "Install the repository-pinned utils3d dependency",
                        ["install", UTILS3D_ARCHIVE], root):
            raise RuntimeError("The pinned utils3d dependency could not be installed.")
    else:
        print("[Dependencies] Pinned utils3d is already installed.", flush=True)

    # Check the final environment again after the repository-pinned dependency
    # is installed, so a broken environment cannot be reported as ready.
    consistency = check_dependency_consistency()
    if consistency.stdout:
        print("[Dependencies] " + consistency.stdout, end="", flush=True)
    if consistency.returncode != 0:
        raise RuntimeError(
            "The final render environment has incompatible packages. "
            + (consistency.stdout or "Run pip check for details.")
        )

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

    try:
        engine_python = ensure_engine_python(root, runtime_dir)
        stream_command(
            "Upgrade pip in the project environment",
            [str(engine_python), "-m", "pip", "install", "--upgrade", "pip"],
            cwd=root)
        install_engine_requirements(root, runtime_dir, engine_python)
    except Exception as exc:
        print(f"[ERROR] Could not prepare Python render dependencies: {type(exc).__name__}: {exc}", flush=True)
        return 4

    prepare_cuda_torch(root, engine_python)
    prepare_ffmpeg(root)

    downloader = root / "scripts" / "download_weights.py"
    if not downloader.is_file():
        print(f"[ERROR] Model downloader not found: {downloader}", flush=True)
        return 5

    if not stream_command(
        "Download CorridorKey checkpoint and foundation models",
        [str(engine_python), "-u", str(downloader), "--package_root", str(root)],
        cwd=root):
        return 6

    print("\n[COMPLETE] Model assets are saved under the project's weights/ and vfms/ folders.", flush=True)
    if not find_nvidia_smi():
        print("[NOTE] The models are downloaded, but AI rendering needs a supported NVIDIA GPU and driver.", flush=True)
    print("[COMPLETE] Return to CorridorKey. The AI engine is ready for its preflight check.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
