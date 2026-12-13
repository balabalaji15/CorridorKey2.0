#!/usr/bin/env python3
"""CorridorKey single-file portable self-extracting installer.

The distributable is one EXE. It contains the complete lightweight CorridorKey
application folder and extracts it to a user-selected portable directory.
No registry entries, services, PATH changes, or administrator access are used.
"""
from __future__ import annotations

import os
import queue
import shutil
import subprocess
import sys
import threading
from pathlib import Path

APP_NAME = "CorridorKey"
DEFAULT_FOLDER_NAME = "CorridorKeyPortable"
PERSISTENT_DIRS = {
    "weights",
    "vfms",
    "outputs",
    ".corridorkey_runtime",
}
REQUIRED_FILES = (
    "CorridorKey.exe",
    "CorridorKeySetup.exe",
    "corridorkey_gui.py",
    "infer.py",
    "requirements.txt",
    "scripts/download_weights.py",
    "scripts/setup_and_download_models.py",
    "corridorkey/runtime.py",
    "resources/corridorkey.ico",
    "weights/.gitkeep",
    "vfms/cradio/.gitkeep",
    "vfms/moge/.gitkeep",
    "vfms/rvm/.gitkeep",
)
PORTABLE_README = """CorridorKey Portable
===================

Run CorridorKey.exe to open the application.

This is a portable folder. Move the complete folder to another Windows PC or
drive; do not move CorridorKey.exe by itself.

AI models are optional. Open Settings > Model downloads > Download Models
inside CorridorKey when you want to prepare the AI rendering engine.

User data folders:
  weights/                  downloaded CorridorKey checkpoint
  vfms/                     downloaded foundation models
  outputs/                  rendered outputs
  .corridorkey_runtime/     optional local AI engine and Python environment

No Windows registry entries or system PATH changes are made by this package.
"""

def bundled_payload() -> Path:
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
        return base / "payload" / "CorridorKey"
    # Source-mode convenience for development/testing.
    return Path(__file__).resolve().parent / "dist" / "CorridorKey"


def missing_payload_files(payload: Path) -> list[str]:
    return [name for name in REQUIRED_FILES if not (payload / name).is_file()]


def self_test() -> int:
    payload = bundled_payload()
    missing = missing_payload_files(payload) if payload.is_dir() else ["payload root missing"]
    result = "OK" if not missing else "MISSING: " + "; ".join(missing)
    marker = os.environ.get("CORRIDORKEY_PORTABLE_SELFTEST_MARKER", "").strip()
    if marker:
        try:
            marker_path = Path(marker).expanduser()
            marker_path.parent.mkdir(parents=True, exist_ok=True)
            marker_path.write_text(result, encoding="utf-8")
        except OSError:
            return 32
    return 0 if not missing else 31


def user_data_path(folder: str) -> bool:
    parts = Path(folder).parts
    return bool(parts) and parts[0].casefold() in {
        name.casefold() for name in PERSISTENT_DIRS
    }


def list_payload_files(payload: Path) -> list[Path]:
    files: list[Path] = []
    for current, dirs, names in os.walk(payload):
        current_path = Path(current)
        relative_dir = current_path.relative_to(payload)
        if not relative_dir.parts:
            dirs[:] = [d for d in dirs if not user_data_path(d)]
        else:
            dirs[:] = [d for d in dirs if not user_data_path(str(relative_dir / d))]
        for name in names:
            source = current_path / name
            relative = source.relative_to(payload)
            if user_data_path(str(relative)):
                continue
            files.append(source)
    return files


def copy_payload(payload: Path, destination: Path, progress_callback) -> None:
    """Merge app files into the target without touching user model/output folders."""
    files = list_payload_files(payload)
    total = sum(max(1, item.stat().st_size) for item in files)
    copied = 0
    destination.mkdir(parents=True, exist_ok=True)

    for source in files:
        relative = source.relative_to(payload)
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        copied += max(1, source.stat().st_size)
        progress_callback(copied, total, relative.as_posix())

    # Create the writable portable data tree on a fresh install.
    for folder in (
        "weights",
        "vfms/cradio",
        "vfms/moge",
        "vfms/rvm",
        "outputs",
        ".corridorkey_runtime",
    ):
        (destination / folder).mkdir(parents=True, exist_ok=True)

    readme = destination / "PORTABLE_README.txt"
    if not readme.exists():
        readme.write_text(PORTABLE_README, encoding="utf-8")


def launch_app(destination: Path) -> None:
    executable = destination / "CorridorKey.exe"
    if not executable.is_file():
        raise FileNotFoundError(f"CorridorKey.exe was not found in {destination}")
    flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) if os.name == "nt" else 0
    subprocess.Popen(
        [str(executable)],
        cwd=str(destination),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        close_fds=(os.name != "nt"),
        creationflags=flags,
    )


def run_installer() -> int:
    # tkinter is imported only after --self-test, keeping CI smoke tests headless.
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    payload = bundled_payload()
    missing = missing_payload_files(payload)
    if missing:
        messagebox.showerror(
            "CorridorKey package is incomplete",
            "The embedded CorridorKey files are incomplete:\n\n"
            + "\n".join(missing[:12])
            + "\n\nDownload the portable package again.",
        )
        return 31

    root = tk.Tk()
    root.title("CorridorKey Portable Setup")
    root.geometry("620x390")
    root.minsize(560, 360)
    root.configure(bg="#111318")
    try:
        app_icon = payload / "resources" / "corridorkey.ico"
        if app_icon.is_file():
            root.iconbitmap(str(app_icon))
    except Exception:
        pass
    root.columnconfigure(0, weight=1)

    title = tk.Label(
        root, text="CorridorKey", bg="#111318", fg="#F3F4F6",
        font=("Segoe UI", 22, "bold"))
    title.grid(row=0, column=0, sticky="w", padx=26, pady=(22, 2))

    subtitle = tk.Label(
        root, text="Portable application setup  ·  No admin rights required",
        bg="#111318", fg="#A9AFBA", font=("Segoe UI", 10))
    subtitle.grid(row=1, column=0, sticky="w", padx=28, pady=(0, 18))

    info = tk.Label(
        root,
        text=("This single EXE contains the CorridorKey application. "
              "Choose where to create its portable folder. "
              "The setup will extract the app files and can launch CorridorKey when finished."),
        bg="#111318", fg="#D5D8DE", font=("Segoe UI", 10),
        wraplength=550, justify="left")
    info.grid(row=2, column=0, sticky="ew", padx=28, pady=(0, 18))

    default_destination = Path(sys.executable).resolve().parent / DEFAULT_FOLDER_NAME
    target_var = tk.StringVar(value=str(default_destination))
    path_frame = tk.Frame(root, bg="#111318")
    path_frame.grid(row=3, column=0, sticky="ew", padx=26)
    path_frame.columnconfigure(0, weight=1)

    tk.Label(path_frame, text="Portable folder location", bg="#111318",
             fg="#E5E7EB", font=("Segoe UI", 10, "bold")).grid(
                 row=0, column=0, columnspan=2, sticky="w", pady=(0, 7))
    entry = ttk.Entry(path_frame, textvariable=target_var)
    entry.grid(row=1, column=0, sticky="ew", ipady=5)

    def browse() -> None:
        current = Path(target_var.get()).expanduser()
        initial = current.parent if current.parent.is_dir() else Path.home()
        selected = filedialog.askdirectory(
            title="Choose the parent folder for CorridorKey",
            initialdir=str(initial),
            mustexist=True,
            parent=root)
        if selected:
            target_var.set(str(Path(selected) / DEFAULT_FOLDER_NAME))

    browse_button = ttk.Button(path_frame, text="Browse…", command=browse)
    browse_button.grid(row=1, column=1, padx=(8, 0), ipady=3)

    status_var = tk.StringVar(value="Ready to create your portable CorridorKey folder.")
    status = tk.Label(root, textvariable=status_var, bg="#111318", fg="#A9AFBA",
                      font=("Segoe UI", 9), anchor="w")
    status.grid(row=4, column=0, sticky="ew", padx=28, pady=(18, 6))

    progress = ttk.Progressbar(root, mode="determinate", maximum=100)
    progress.grid(row=5, column=0, sticky="ew", padx=28, pady=(0, 16))

    buttons = tk.Frame(root, bg="#111318")
    buttons.grid(row=6, column=0, sticky="e", padx=26, pady=(0, 22))

    def destination_from_entry() -> Path | None:
        raw = target_var.get().strip().strip('"')
        if not raw:
            messagebox.showwarning("Choose a folder", "Enter a portable folder location.", parent=root)
            return None
        target = Path(raw).expanduser()
        if not target.is_absolute():
            target = (Path.cwd() / target)
        try:
            target = target.resolve()
        except OSError as exc:
            messagebox.showerror("Invalid folder", str(exc), parent=root)
            return None
        if target.exists() and not target.is_dir():
            messagebox.showerror("Invalid folder", "The selected location is a file, not a folder.", parent=root)
            return None
        if target == payload or payload in target.parents:
            messagebox.showerror("Invalid folder", "Choose a folder outside the temporary setup files.", parent=root)
            return None
        try:
            target.mkdir(parents=True, exist_ok=True)
            probe = target / ".corridorkey_write_test"
            probe.write_text("ok", encoding="ascii")
            probe.unlink()
        except OSError as exc:
            messagebox.showerror(
                "Folder is not writable",
                f"CorridorKey cannot write to this location:\n{target}\n\n{exc}",
                parent=root)
            return None
        return target

    busy = {"value": False}
    progress_events: queue.Queue = queue.Queue()

    def poll_progress() -> None:
        try:
            while True:
                event, *values = progress_events.get_nowait()
                if event == "progress":
                    copied, total, relative = values
                    progress.configure(value=(copied / max(total, 1)) * 100)
                    status_var.set(f"Extracting: {relative}")
                elif event == "finished":
                    destination, launch_when_done, error = values
                    finish_install(destination, launch_when_done, error)
        except queue.Empty:
            pass
        if busy["value"]:
            root.after(100, poll_progress)

    def finish_install(destination: Path, launch_when_done: bool, error) -> None:
        busy["value"] = False
        install_button.configure(state="normal")
        extract_button.configure(state="normal")
        browse_button.configure(state="normal")
        entry.configure(state="normal")
        if error is not None:
            status_var.set("Setup did not complete.")
            messagebox.showerror(
                "CorridorKey setup failed",
                f"Could not create the portable folder:\n{destination}\n\n{type(error).__name__}: {error}",
                parent=root)
            return

        progress.configure(value=100)
        status_var.set(f"Portable folder ready: {destination}")
        if launch_when_done:
            try:
                launch_app(destination)
                root.destroy()
            except Exception as exc:
                messagebox.showerror(
                    "Could not launch CorridorKey",
                    f"The files were extracted successfully, but the app could not start:\n{exc}",
                    parent=root)
        else:
            messagebox.showinfo(
                "CorridorKey is ready",
                f"Portable files were extracted to:\n{destination}\n\n"
                "Run CorridorKey.exe in that folder whenever you want to use the app.",
                parent=root)

    def begin_install(launch_when_done: bool) -> None:
        if busy["value"]:
            return
        destination = destination_from_entry()
        if destination is None:
            return
        existing_app = destination / "CorridorKey.exe"
        if existing_app.exists():
            if not messagebox.askyesno(
                "Update portable folder?",
                "A CorridorKey application already exists here.\n\n"
                "Update its application files? Existing weights, foundation models, "
                "outputs and local AI runtime folders will be preserved.",
                parent=root):
                return
        elif any(destination.iterdir()):
            if not messagebox.askyesno(
                "Use existing folder?",
                "The selected folder is not empty. CorridorKey will add its application files "
                "without deleting other files or folders.\n\nContinue?",
                parent=root):
                return

        busy["value"] = True
        install_button.configure(state="disabled")
        extract_button.configure(state="disabled")
        browse_button.configure(state="disabled")
        entry.configure(state="disabled")
        progress.configure(value=0)
        status_var.set("Extracting CorridorKey portable files…")

        def report(copied: int, total: int, relative: str) -> None:
            progress_events.put(("progress", copied, total, relative))

        def worker() -> None:
            error = None
            try:
                copy_payload(payload, destination, report)
            except Exception as exc:
                error = exc
            progress_events.put(("finished", destination, launch_when_done, error))

        root.after(100, poll_progress)
        threading.Thread(target=worker, daemon=True, name="CorridorKeyPortableExtractor").start()

    install_button = ttk.Button(
        buttons, text="Extract & Launch", command=lambda: begin_install(True))
    install_button.pack(side="right", padx=(8, 0))
    extract_button = ttk.Button(
        buttons, text="Extract Only", command=lambda: begin_install(False))
    extract_button.pack(side="right")

    root.mainloop()
    return 0


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        raise SystemExit(self_test())
    raise SystemExit(run_installer())
