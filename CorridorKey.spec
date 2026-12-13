# -*- mode: python ; coding: utf-8 -*-
"""Windows one-directory CorridorKey build.

Produces:
  dist/CorridorKey/CorridorKey.exe       - windowed standalone GUI
  dist/CorridorKey/CorridorKeySetup.exe  - console setup/model bootstrapper

The large AI engine/model packages are deliberately NOT frozen into the GUI.
They are installed on-demand into .corridorkey_runtime/ after the user clicks
Settings > Model downloads > Download Models.
"""
from pathlib import Path
from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = Path.cwd().resolve()
APP_ICON = ROOT / "resources" / "corridorkey.ico"
if not APP_ICON.is_file():
    raise FileNotFoundError(
        f"Shared CorridorKey application icon missing: {APP_ICON}. "
        "Run scripts/generate_app_icon.py before building."
    )

datas = []
binaries = []
hiddenimports = []

def add_data(source_rel: str, destination: str | None = None) -> None:
    source = ROOT / source_rel
    if not source.exists():
        raise FileNotFoundError(f"Required CorridorKey build input missing: {source}")
    if destination is None:
        destination = str(Path(source_rel).parent).replace("\\", "/")
        if destination == ".":
            destination = "."
    datas.append((str(source), destination))

# Runtime files used by the source-mode render engine in the project-local venv.
for source, destination in (
    ("corridorkey_gui.py", "."),
    ("infer.py", "."),
    ("requirements.txt", "."),
    ("corridorkey", "corridorkey"),
    ("third_party/MoGe", "third_party/MoGe"),
    ("scripts/download_weights.py", "scripts"),
    ("scripts/setup_and_download_models.py", "scripts"),
    ("resources", "resources"),
    ("weights/.gitkeep", "weights"),
    ("vfms/cradio/.gitkeep", "vfms/cradio"),
    ("vfms/moge/.gitkeep", "vfms/moge"),
    ("vfms/rvm/.gitkeep", "vfms/rvm"),
):
    add_data(source, destination)

# Keep the existing Sony LUT installation workflow portable in the EXE folder.
for source in ("Install_Sony_LUTs.bat", "Install_Sony_LUTs.ps1", "sony_lut_download.py"):
    if (ROOT / source).is_file():
        add_data(source, ".")

for package in ("customtkinter", "tkinterdnd2", "PIL", "numpy", "cv2"):
    package_datas, package_binaries, package_hidden = collect_all(package)
    datas += package_datas
    binaries += package_binaries
    hiddenimports += package_hidden
    try:
        hiddenimports += collect_submodules(package)
    except Exception:
        pass

hiddenimports += [
    "PIL.Image",
    "PIL.ImageTk",
    "PIL.ImageDraw",
    "PIL.ImageFont",
    "PIL.ImageFilter",
    "PIL.ImageOps",
    "tkinterdnd2",
    "tkinterdnd2.TkinterDnD",
]

# GUI: keep the large inference stack out of the startup executable.
app_analysis = Analysis(
    ["corridorkey_gui.py"],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "torch", "torchvision", "torchaudio", "transformers", "timm",
        "safetensors", "huggingface_hub", "einops", "scipy",
        "PyOpenColorIO", "OpenEXR",
    ],
    noarchive=False,
    optimize=0,
)
app_pyz = PYZ(app_analysis.pure)
app_exe = EXE(
    app_pyz,
    app_analysis.scripts,
    [],
    exclude_binaries=True,
    name="CorridorKey",
    contents_directory=".",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=str(APP_ICON),
)

# The companion console helper bootstraps a separate Python venv on demand.
setup_analysis = Analysis(
    ["scripts/setup_and_download_models.py"],
    pathex=[str(ROOT)],
    binaries=[],
    datas=[],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
setup_pyz = PYZ(setup_analysis.pure)
setup_exe = EXE(
    setup_pyz,
    setup_analysis.scripts,
    [],
    exclude_binaries=True,
    name="CorridorKeySetup",
    contents_directory=".",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
    icon=str(APP_ICON),
)

bundle = COLLECT(
    app_exe,
    setup_exe,
    app_analysis.binaries,
    app_analysis.datas,
    setup_analysis.binaries,
    setup_analysis.datas,
    strip=False,
    upx=False,
    name="CorridorKey",
)
