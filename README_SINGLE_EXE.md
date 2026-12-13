# CorridorKey 2.4 — Single-EXE Portable Edition

## What you download

The release ZIP contains exactly one file:

`CorridorKey_Portable.exe`

That single self-extracting EXE embeds the complete CorridorKey application distribution (GUI executable, bundled GUI Python runtime and native DLLs, render entry point, engine source files, resources, model setup helper and empty model/output folder structure).

## First launch

1. Extract the ZIP. You will see only `CorridorKey_Portable.exe`.
2. Double-click it.
3. Choose a destination folder (default: a `CorridorKeyPortable` folder next to the EXE).
4. Choose **Extract & Launch** or **Extract Only**.
5. The setup creates the portable folder structure and writes the application files there.

No Windows registry entries, services, Start Menu entries, system PATH changes or administrator access are required. The destination folder can be moved to another Windows PC/drive, provided the whole folder is moved.

## What is inside the generated portable folder

- `CorridorKey.exe` — main GUI.
- `CorridorKeySetup.exe` — optional setup helper started by Settings → Model downloads.
- `infer.py`, `corridorkey/`, `third_party/`, `scripts/` — engine source and helpers.
- `resources/` — app resources.
- `weights/`, `vfms/` — model download destinations.
- `outputs/` — render output destination.
- `.corridorkey_runtime/` — optional local AI Python environment.

The updater merges application files and preserves existing `weights/`, `vfms/`, `outputs/`, and `.corridorkey_runtime/` data folders. It does not delete unrelated files from an existing target directory.

## Models and AI rendering

The large checkpoint/foundation weights are deliberately NOT bundled into the single EXE. They remain optional, consistent with the app's Settings → Model downloads flow. Clicking Download Models provisions the local Python AI engine, attempts optional FFmpeg setup, installs CUDA PyTorch when a compatible NVIDIA driver is detected, and downloads the model files.

A supported NVIDIA CUDA GPU and working driver remain required for AI inference.

## First-run experience

The first launch opens an interactive, modeless guide. It navigates to Media, launches the real footage picker, selects the first newly imported clip, returns to Setup, visits the hardware page, and can jump directly to Settings → Model downloads. The guide never starts a render or downloads models without an explicit click. Close it at any time and reopen it from Quick Tour.

The interface uses short ease-out fades for dialogs, a sliding toast for import feedback, and the existing segmented-control, workspace-dock and preview transitions. Motion is intentionally brief and restrained so it helps orientation without slowing down editing.

The same CorridorKey brand mark is generated as a multi-size Windows icon and applied to the installer, main app, taskbar and child windows.

## Build

Build on Windows x64 with Python 3.12:

```bat
build_portable_single_exe.bat
```

The build first generates the shared icon from the embedded CorridorKey logo, then creates the internal one-directory payload using `CorridorKey.spec`, and embeds that entire folder as data in a PyInstaller `--onefile --windowed` bootstrapper. GitHub Actions builds and smoke-tests the single EXE on a Windows runner.

The final ZIP is checked to contain exactly one entry: `CorridorKey_Portable.exe`.

## Validation

The GitHub Actions workflow checks Python syntax, builds the internal payload, checks all required files, runs `CorridorKey_Portable.exe --self-test`, and checks that the distributable ZIP contains one EXE only. Manual interactive installation, app startup and GPU rendering still need testing on a normal Windows PC.
