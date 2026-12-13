# CorridorKey 2.1 — Automatic First-Run Setup + Model Download

## What changed

The old launcher only searched for an existing Python interpreter. If it could not find `venv\\Scripts\\python.exe`, `python`, or `py -3`, it printed `Python 3 was not found` and stopped before installing anything.

This branch replaces that stop with a first-run setup:

- Reuses an existing compatible project virtual environment.
- Otherwise reuses the local `.corridorkey_runtime\\venv`.
- Otherwise uses compatible system Python 3.10–3.12.
- If no compatible Python exists, downloads the official Python 3.12.10 Windows x64 installer from python.org and installs it inside the project folder. It does not modify system PATH or require an administrator-wide installation.
- Creates a project-local virtual environment and installs the repository Python requirements plus the GUI dependencies.
- Installs the pinned `utils3d` commit from its immutable GitHub archive, so Git for Windows is not required.
- Detects an NVIDIA driver and installs the project's tested `torch==2.9.1` + `torchvision==0.24.1` CUDA 12.8 wheels when CUDA PyTorch is missing.
- Attempts a portable FFmpeg install when `ffmpeg.exe` is missing.
- Saves a setup marker so the full dependency installation is not repeated on every launch. If the environment becomes damaged, delete `.corridorkey_runtime\\setup-v2.done` and launch again to repair it.

## In-app model downloader

Queue Studio → **Model Brain** now contains a **Download Model** button. When the required assets are missing, opening Model Brain offers to download them. You can also click the button later to resume or repair the download.

The downloader uses the repository's existing `scripts/download_weights.py` and saves to the folders already required by `corridorkey.runtime.RuntimePaths`:

- `weights/corridorkey_v2.safetensors`
- `weights/foundation_stats.safetensors`
- `vfms/cradio/C-RADIOv4-SO400M/`
- `vfms/moge/model.pt`
- `vfms/rvm/pretrain_rvm_small16_256_204031069.npz`

Downloads run in the background, stream messages to the app log, and do not overwrite your outputs, preferences or preview cache. Stop any active render before starting a model download.

## Install / test this branch

1. Download or check out the branch `v2.1-auto-setup-model-downloader`.
2. Keep the existing repository files and model downloader script.
3. Run `CorridorKey_GUI.bat` (or `CorridorKey_GUI_First_Run_Tour.bat`).
4. Open Queue Studio → Model Brain and choose **Download Model** if assets are missing.

## Hardware, network and storage

- First-run dependency setup and model downloads require internet access.
- The complete model set is several GB. Keep at least 8 GB free before starting.
- This CorridorKey engine's AI video inference requires a supported NVIDIA CUDA GPU and working NVIDIA driver. Python packages cannot install a missing Windows graphics driver or make a non-NVIDIA GPU compatible.
- The automatic Python fallback targets Windows x64 and Python 3.12.10. Existing compatible Python 3.10–3.12 environments are reused. Python 3.13 is deliberately excluded because this repository pins NumPy below 2.0 and NumPy 1.26.4 does not provide the compatible Windows/Python 3.13 wheel required by this setup. The installer pins NumPy 1.26.4 and uses `--only-binary=numpy`, so it fails cleanly rather than trying to compile NumPy with a missing Visual Studio C/C++ toolchain.
- If the portable FFmpeg download is blocked, install FFmpeg separately and add its `bin` folder to PATH.

## Validation scope

The updated GUI and downloader workflow were syntax-checked, and the launcher's setup logic was statically reviewed. The Windows Python installer, multi-GB model downloads, real NVIDIA CUDA probe and full Windows GUI/render workflow still need to be exercised on the target Windows computer.
