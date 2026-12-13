# CorridorKey 2.1.2 — UI-first startup and opt-in model setup

## The startup behavior has changed

The screenshot's earlier failure showed that OpenColorIO could be installed as a Python package but still fail to load its native Windows DLL. OpenColorIO is optional in the desktop GUI and must not prevent the interface from opening.

The launcher has therefore been changed to:

1. Reuse a compatible Python 3.10–3.12 environment, or install Python 3.12.10 locally inside the project if needed.
2. Install only the essential desktop UI packages: CustomTkinter and Pillow.
3. Try NumPy/OpenCV preview support and TkinterDnD2 as optional add-ons. Failure to install these optional packages is logged as a warning and does not stop the UI.
4. Never import or require PyOpenColorIO during launcher preflight. The GUI already handles a missing/unloadable OpenColorIO binding as an optional color-management state.
5. Skip model weights, Transformers, timm, PyTorch/CUDA and FFmpeg during startup.
6. Open `corridorkey_gui.py` once the essential desktop UI imports pass.

The launcher does not run a model-missing prompt. The interface opens normally even when the model folders are empty.

## Where model installation lives

Open **Settings → Model downloads → Download Models** when you are ready to use AI rendering.

This explicit action runs `scripts/setup_and_download_models.py`. It prepares the heavier Python runtime dependencies, installs the repository-pinned utils3d dependency, checks for an NVIDIA driver, installs the tested CUDA 12.8 PyTorch wheels only when an NVIDIA driver is found and CUDA PyTorch is not already available, attempts a project-local FFmpeg setup, then runs the repository's existing `scripts/download_weights.py`.

Model assets remain in the paths expected by the engine:

- `weights/corridorkey_v2.safetensors`
- `weights/foundation_stats.safetensors`
- `vfms/cradio/C-RADIOv4-SO400M/`
- `vfms/moge/model.pt`
- `vfms/rvm/pretrain_rvm_small16_256_204031069.npz`

If dependencies or weights are already present, the setup helper skips those completed parts where it can and the Hugging Face downloader reuses existing files. The process runs in a background thread and streams progress into the app log.

## Important hardware and optional components

- The CorridorKey AI video inference engine requires a supported NVIDIA CUDA GPU and a working NVIDIA driver. Downloading model files does not make a non-NVIDIA GPU compatible.
- If no NVIDIA driver is found, the helper can still prepare Python packages and download model assets. Its log reports that AI inference remains unavailable until compatible NVIDIA hardware/driver is present.
- FFmpeg is not downloaded during startup. The opt-in Settings workflow attempts to install a portable FFmpeg build under `.corridorkey_runtime/ffmpeg/bin`; if that step fails, install FFmpeg separately and add it to PATH.
- OpenColorIO is optional for opening the application. If its native DLL cannot load, the rest of the UI should still open; OCIO color transforms will remain unavailable until the native runtime is repaired.

## Install / test

1. Update from branch `v2.1-auto-setup-model-downloader`.
2. Keep the existing project folders and files, including `corridorkey/`, `scripts/`, `weights/`, `vfms/`, `resources/`, `venv/` (when present), outputs and preferences.
3. Run `CorridorKey_GUI.bat`.
4. Confirm CorridorKey opens without model files or a working OpenColorIO DLL.
5. Open Settings and click **Download Models** only when you want to prepare AI rendering.

## Validation scope

The modified GUI and helper were checked for expected code paths and the launchers were reviewed statically. The native Windows app, optional OpenColorIO DLL fallback, model downloads, FFmpeg setup and actual NVIDIA GPU render still require testing on the target Windows machine.
