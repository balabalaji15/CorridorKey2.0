# CorridorKey 2.2 — Windows EXE Edition

## What the build creates

This uses PyInstaller 6.22.3 in **one-directory** mode and creates a portable Windows x64 folder:

- `CorridorKey.exe` — standalone windowed desktop application.
- `CorridorKeySetup.exe` — small console helper launched only from Settings → Model downloads.
- `_internal/` and bundled runtime/data files — required support files for the EXE.

Do not copy only `CorridorKey.exe`. Distribute the complete `dist/CorridorKey/` folder or the ZIP produced by the GitHub Actions workflow.

## Startup behavior

The main GUI EXE bundles the desktop-only dependencies (CustomTkinter, TkinterDnD2, Pillow, NumPy and OpenCV). It does not install Python, model weights, Transformers, timm, PyTorch/CUDA, FFmpeg or OpenColorIO during launch.

The application opens without AI model files. OpenColorIO is excluded from the packaged startup process because some Windows machines cannot load the native OCIO DLL; the GUI already handles OpenColorIO as an optional feature.

## Optional AI engine setup

When the user selects **Settings → Model downloads → Download Models**, the GUI starts `CorridorKeySetup.exe`.

That helper:
1. Reuses or installs a compatible Python 3.10–3.12 runtime locally in `.corridorkey_runtime/`.
2. Creates `.corridorkey_runtime/venv/`.
3. Installs the repository's render requirements and pinned utils3d dependency, using a prebuilt NumPy wheel.
4. Checks for an NVIDIA driver and installs the tested CUDA 12.8 PyTorch wheels only if a driver is detected and CUDA is not already working.
5. Attempts a project-local FFmpeg setup.
6. Downloads the model checkpoint and foundation assets into the existing `weights/` and `vfms/` directories.

The GUI uses this local venv to launch `infer.py` and run CUDA preflight. A frozen app never tries to pass Python source files to the GUI EXE itself.

AI inference still requires a supported NVIDIA CUDA GPU and a working NVIDIA driver. The setup helper cannot turn an unsupported GPU into a CUDA device.

## Build locally on Windows

Prerequisites:
- Windows 10/11 x64 build machine.
- Python 3.12 with the Windows Python Launcher (`py`).
- Internet access.

Run:

```bat
build_windows_exe.bat
```

The script creates an isolated `.build_venv`, installs the pinned EXE-build dependencies, and runs:

```bat
python -m PyInstaller --noconfirm --clean CorridorKey.spec
```

Output:

```
dist/
  CorridorKey/
    CorridorKey.exe
    CorridorKeySetup.exe
    _internal/
    resources/
    corridorkey/
    third_party/
    scripts/
    weights/
    vfms/
```

## Build using GitHub Actions

Push this branch or manually run the workflow named **Build CorridorKey Windows EXE** from the Actions tab. On success, download the `CorridorKey-Windows-EXE` artifact and extract it. The complete folder is the distributable.

## Validation status

This branch includes the PyInstaller spec, local build script and Windows CI workflow. The current workspace is not a Windows build host; the actual PE executables must be produced and smoke-tested by the Windows GitHub Actions runner or a Windows PC. The workflow uploads the complete EXE folder only after both executables and expected data files are present.
