#!/usr/bin/env python3
"""Opt-in CorridorKey runtime preparation and model downloader.

This helper is deliberately called only from Settings > Model downloads.
The desktop UI does not need Transformers, PyTorch, the large model weights,
FFmpeg, or OpenColorIO to open.
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

UTILS3D_ARCHIVE = (
    "https://codeload.github.com/EasternJournalist/utils3d/zip/"
    "83bfa5bda008803f6521ce9547f94023b8afeddd"
)


def run_step(title: str, command: list[str], *, cwd: Path, env=None,
             optional: bool = False) -> bool:
    print(f"\n=== {title} ===", flush=True)
    print("$ " + subprocess.list2cmdline(command), flush=True)
    try:
        proc = subprocess.Popen(
            command,
            cwd=str(cwd),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )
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
    label = "WARNING" if optional else "ERROR"
    print(f"[{label}] {title} failed with exit code {code}.", flush=True)
    return optional


def install_engine_requirements(root: Path, runtime_dir: Path) -> None:
    requirements = root / "requirements.txt"
    if not requirements.is_file():
        raise FileNotFoundError(f"Missing {requirements}")

    runtime_dir.mkdir(parents=True, exist_ok=True)
    filtered = runtime_dir / "requirements-model-runtime.txt"
    lines = requirements.read_text(encoding="utf-8").splitlines()
    lines = [
        line for line in lines
        if not line.strip().lower().startswith("utils3d @")
    ]
    filtered.write_text("\n".join(lines) + "\n", encoding="utf-8")

    modules = (
        "transformers", "timm", "safetensors", "huggingface_hub",
        "einops", "scipy", "numpy", "cv2",
    )
    missing_modules = [
        name for name in modules
        if importlib.util.find_spec(name) is None
    ]
    if missing_modules:
        print(
            "[Dependencies] Missing engine modules: " + ", ".join(missing_modules),
            flush=True,
        )
        if not run_step(
            "Install CorridorKey render dependencies",
            [sys.executable, "-m", "pip", "install", "--only-binary=numpy",
             "-r", str(filtered)],
            cwd=root,
        ):
            raise RuntimeError("The CorridorKey render requirements could not be installed.")
    else:
        print("[Dependencies] Render Python packages are already installed.", flush=True)

    if importlib.util.find_spec("utils3d") is None:
        if not run_step(
            "Install pinned utils3d dependency",
            [sys.executable, "-m", "pip", "install", UTILS3D_ARCHIVE],
            cwd=root,
        ):
            raise RuntimeError("The pinned utils3d dependency could not be installed.")
    else:
        print("[Dependencies] Pinned utils3d dependency is already installed.", flush=True)


def has_nvidia_driver() -> bool:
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
                stderr=subprocess.DEVNULL, check=False, timeout=10,
            )
            if result.returncode == 0:
                return True
        except (OSError, subprocess.SubprocessError):
            continue
    return False


def prepare_cuda_torch(root: Path) -> None:
    if not has_nvidia_driver():
        print(
            "\n[GPU] No working NVIDIA driver was detected. Model files can still "
            "be downloaded, but CorridorKey AI inference requires a compatible "
            "NVIDIA CUDA GPU and driver.",
            flush=True,
        )
        return

    check = subprocess.run(
        [sys.executable, "-c",
         "import torch; raise SystemExit(0 if torch.cuda.is_available() else 1)"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
    )
    if check.returncode == 0:
        print("\n[GPU] CUDA-enabled PyTorch is already available.", flush=True)
        return

    run_step(
        "Install tested CUDA 12.8 PyTorch runtime",
        [sys.executable, "-m", "pip", "install", "--upgrade",
         "torch==2.9.1", "torchvision==0.24.1",
         "--index-url", "https://download.pytorch.org/whl/cu128"],
        cwd=root,
        optional=True,
    )


def prepare_ffmpeg(root: Path) -> None:
    local_bin = root / ".corridorkey_runtime" / "ffmpeg" / "bin"
    local_exe = local_bin / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
    if shutil.which("ffmpeg") or local_exe.is_file():
        print("\n[FFmpeg] FFmpeg is already available.", flush=True)
        return
    if os.name != "nt":
        print("\n[FFmpeg] FFmpeg is missing. Install it separately before video rendering.", flush=True)
        return

    print("\n=== Optional FFmpeg setup ===", flush=True)
    powershell = shutil.which("powershell") or shutil.which("pwsh")
    if not powershell:
        print("[WARNING] PowerShell was not found; install FFmpeg separately for video rendering.", flush=True)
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
            cwd=str(root), check=False,
        )
        if result.returncode == 0 and local_exe.is_file():
            print(f"[OK] FFmpeg installed in {local_bin}", flush=True)
        else:
            print("[WARNING] FFmpeg setup did not complete. Install FFmpeg separately before video rendering.", flush=True)
    except Exception as exc:
        print(f"[WARNING] FFmpeg setup failed: {exc}", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package_root", default=str(Path(__file__).resolve().parents[1]))
    args = parser.parse_args()

    root = Path(args.package_root).resolve()
    if not (root / "corridorkey_gui.py").is_file():
        print(f"[ERROR] {root} does not look like a CorridorKey project root.", flush=True)
        return 2

    runtime_dir = root / ".corridorkey_runtime"
    free_gb = shutil.disk_usage(root).free / (1024 ** 3)
    print(f"Project: {root}", flush=True)
    print(f"Free disk space: {free_gb:.1f} GB", flush=True)
    if free_gb < 8:
        print("[ERROR] At least 8 GB free disk space is recommended before model setup.", flush=True)
        return 3

    try:
        install_engine_requirements(root, runtime_dir)
    except Exception as exc:
        print(f"[ERROR] Could not prepare Python render dependencies: {exc}", flush=True)
        return 4

    prepare_cuda_torch(root)
    prepare_ffmpeg(root)

    downloader = root / "scripts" / "download_weights.py"
    if not downloader.is_file():
        print(f"[ERROR] Model downloader not found: {downloader}", flush=True)
        return 5

    ok = run_step(
        "Download CorridorKey checkpoint and foundation models",
        [sys.executable, "-u", str(downloader), "--package_root", str(root)],
        cwd=root,
    )
    if not ok:
        return 6

    print("\n[COMPLETE] Model assets are saved in the project weights/ and vfms/ folders.", flush=True)
    if not has_nvidia_driver():
        print("[NOTE] Model files are ready, but AI rendering still needs NVIDIA CUDA hardware and its driver.", flush=True)
    print("[COMPLETE] You can close Settings and continue using CorridorKey.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
