#!/usr/bin/env python3
"""Download CorridorKey and its pinned foundation-model weights.

Downloads are retried on transient network failures and verified before the
application reports that setup is complete. All assets stay in the portable
application folder.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import io
import os
import shutil
import sys
import time
import urllib.request
from pathlib import Path
from typing import Callable, TypeVar

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

# Large model files are downloaded from Hugging Face/Xet. The Hub defaults
# are short for slow consumer connections, so allow metadata and file transfers
# enough time to complete. Respect explicit user overrides.
os.environ.setdefault("HF_HUB_ETAG_TIMEOUT", "60")
os.environ.setdefault("HF_HUB_DOWNLOAD_TIMEOUT", "1800")

from huggingface_hub import hf_hub_download, snapshot_download
from tqdm.auto import tqdm

T = TypeVar("T")
DOWNLOAD_ATTEMPTS = 5
DOWNLOAD_TIMEOUT_SECONDS = 300

CORRIDORKEY_REPO = "nikopueringer/CorridorKey2.0"
CORRIDORKEY_FILES = ("corridorkey_v2.safetensors", "foundation_stats.safetensors")

CRADIO_REPO = "nvidia/C-RADIOv4-SO400M"
CRADIO_REVISION = "c0457f5dc26ca145f954cd4fc5bb6114e5705ad8"

MOGE_REPO = "Ruicheng/moge-2-vitb-normal"
MOGE_REVISION = "ca5f0e07ff01d3e5a364c1d954ed12ee1814b368"

RVM_FILE = "pretrain_rvm_small16_256_204031069.npz"
RVM_URL = f"https://storage.googleapis.com/representations4d/checkpoints/{RVM_FILE}"
RVM_MD5_B64 = "ZJb6kj8+tasiJbVeplXu7Q=="


def _emit_progress(percent: float, label: str) -> None:
    clamped = max(0.0, min(100.0, float(percent)))
    print(f"[PROGRESS] {clamped:.1f} {label}", flush=True)


def _make_hf_tqdm_class(start_pct: float, end_pct: float, label: str):
    """Create a quiet tqdm subclass that emits clean [PROGRESS] lines."""
    class _ProgressTqdm(tqdm):
        def __init__(self, *args, **kwargs):
            kwargs.setdefault("file", io.StringIO())
            kwargs.setdefault("disable", False)
            super().__init__(*args, **kwargs)
            self._last_reported_pct = -5.0
            self._last_report_time = 0.0

        def display(self, msg=None, pos=None):
            return

        def update(self, n=1):
            res = super().update(n)
            total = getattr(self, "total", None) or 0
            if total > 0:
                frac = min(1.0, max(0.0, float(self.n) / float(total)))
                local_pct = frac * 100.0
                now = time.monotonic()
                if local_pct - self._last_reported_pct >= 2.0 or (now - self._last_report_time >= 1.0 and local_pct > self._last_reported_pct):
                    self._last_reported_pct = local_pct
                    self._last_report_time = now
                    overall = start_pct + (end_pct - start_pct) * frac
                    _emit_progress(overall, f"{label} ({local_pct:.0f}%)")
            return res

    return _ProgressTqdm


def _md5_b64(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return base64.b64encode(digest.digest()).decode("ascii")


def _retry_download(label: str, operation: Callable[[], T], attempts: int = DOWNLOAD_ATTEMPTS) -> T:
    """Retry transient CDN/network errors while failing fast on access/URL errors."""
    for attempt in range(1, attempts + 1):
        try:
            return operation()
        except Exception as exc:
            response = getattr(exc, "response", None)
            status = (
                getattr(response, "status_code", None)
                or getattr(exc, "status_code", None)
                or getattr(exc, "code", None)
            )
            # A 403 can be a temporary expired CDN/Xet signed URL. Retry it like
            # other transient transfer errors; permanent access failures still
            # return a detailed error after the retry budget is exhausted.
            if status in (400, 401, 404, 410):
                raise RuntimeError(
                    f"{label} could not be accessed (HTTP {status}). "
                    "The source may be unavailable or the network may block its download host. "
                    f"Details: {type(exc).__name__}: {exc}"
                ) from exc

            if attempt >= attempts:
                raise RuntimeError(
                    f"{label} failed after {attempts} attempts. "
                    f"Last error: {type(exc).__name__}: {exc}"
                ) from exc

            delay = min(30, 4 * (2 ** (attempt - 1)))
            print(
                f"[retry] {label} failed ({type(exc).__name__}: {exc}). "
                f"Retrying in {delay}s ({attempt + 1}/{attempts})...",
                flush=True,
            )
            time.sleep(delay)

    raise RuntimeError(f"{label} failed unexpectedly.")


def _require_file(path: Path, label: str) -> Path:
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"{label} was not created: {path}")
    size = path.stat().st_size
    if size <= 0:
        raise RuntimeError(f"{label} is empty: {path}")
    print(f"[verified] {label}: {size / (1024 ** 2):.1f} MiB", flush=True)
    return path


def download_corridorkey(root: Path, repo: str, revision: str | None) -> None:
    target = root / "weights"
    target.mkdir(parents=True, exist_ok=True)
    ranges = [(18.0, 34.0), (34.0, 38.0)]
    for idx, name in enumerate(CORRIDORKEY_FILES):
        start_pct, end_pct = ranges[min(idx, len(ranges) - 1)]
        _emit_progress(start_pct, f"Downloading {name}...")
        print(f"[corridorkey] Downloading {repo}/{name}", flush=True)
        downloaded = _retry_download(
            f"CorridorKey checkpoint {name}",
            lambda name=name, s=start_pct, e=end_pct: hf_hub_download(
                repo_id=repo,
                filename=name,
                revision=revision,
                local_dir=target,
                tqdm_class=_make_hf_tqdm_class(s, e, f"Downloading {name}"),
            ),
        )
        _require_file(Path(downloaded), f"CorridorKey checkpoint {name}")
        _emit_progress(end_pct, f"Verified {name}")


def download_cradio(root: Path) -> None:
    target = root / "vfms" / "cradio" / "C-RADIOv4-SO400M"
    _emit_progress(38.0, "Downloading C-RADIO foundation model...")
    print(f"[c-radio] Downloading {CRADIO_REPO}@{CRADIO_REVISION[:7]}", flush=True)
    _retry_download(
        "C-RADIO foundation model",
        lambda: snapshot_download(
            repo_id=CRADIO_REPO,
            revision=CRADIO_REVISION,
            local_dir=target,
            ignore_patterns=["*.pth.tar"],
            max_workers=2,
            tqdm_class=_make_hf_tqdm_class(38.0, 68.0, "Downloading C-RADIO"),
        ),
    )
    # The app loads the publisher's model class locally, so both code and
    # safetensors weights must be present in the downloaded snapshot.
    for name in ("config.json", "hf_model.py", "model.safetensors"):
        _require_file(target / name, f"C-RADIO {name}")
    _emit_progress(68.0, "Verified C-RADIO foundation model")


def download_moge(root: Path) -> None:
    target = root / "vfms" / "moge"
    target.mkdir(parents=True, exist_ok=True)
    _emit_progress(68.0, "Downloading MoGe foundation model...")
    print(f"[moge] Downloading {MOGE_REPO}@{MOGE_REVISION[:7]}", flush=True)
    downloaded = _retry_download(
        "MoGe foundation model",
        lambda: hf_hub_download(
            repo_id=MOGE_REPO,
            filename="model.pt",
            revision=MOGE_REVISION,
            local_dir=target,
            tqdm_class=_make_hf_tqdm_class(68.0, 80.0, "Downloading MoGe"),
        ),
    )
    _require_file(Path(downloaded), "MoGe model.pt")
    _emit_progress(80.0, "Verified MoGe foundation model")


def _download_rvm_once(destination: Path) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".part")
    request = urllib.request.Request(
        RVM_URL,
        headers={"User-Agent": "CorridorKey-Model-Downloader/2.5"},
    )
    try:
        with urllib.request.urlopen(request, timeout=DOWNLOAD_TIMEOUT_SECONDS) as response:
            total_bytes = int(response.headers.get("Content-Length") or 0)
            downloaded_bytes = 0
            last_pct = -5.0
            with temporary.open("wb") as output:
                while True:
                    chunk = response.read(1 << 20)
                    if not chunk:
                        break
                    output.write(chunk)
                    downloaded_bytes += len(chunk)
                    if total_bytes > 0:
                        local_pct = min(100.0, downloaded_bytes * 100.0 / total_bytes)
                        if local_pct - last_pct >= 2.0 or local_pct >= 100.0:
                            last_pct = local_pct
                            overall = 80.0 + 5.0 * (local_pct / 100.0)
                            _emit_progress(overall, f"Downloading RVM ({local_pct:.0f}%)")
        if not temporary.is_file() or temporary.stat().st_size <= 0:
            raise RuntimeError("The RVM download returned an empty file.")
        if _md5_b64(temporary) != RVM_MD5_B64:
            raise RuntimeError("RVM checkpoint checksum mismatch; the download may be incomplete.")
        temporary.replace(destination)
        return destination
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def download_rvm(root: Path) -> None:
    destination = root / "vfms" / "rvm" / RVM_FILE
    if destination.is_file() and _md5_b64(destination) == RVM_MD5_B64:
        print(f"[rvm] {RVM_FILE} already present and checksum verified", flush=True)
        return
    print(f"[rvm] Downloading official checkpoint: {RVM_URL}", flush=True)
    result = _retry_download(
        "RVM foundation model",
        lambda: _download_rvm_once(destination),
    )
    _require_file(result, "RVM checkpoint")


def verify_model_set(root: Path) -> None:
    """Prevent a partial download from being reported as ready."""
    _require_file(root / "weights" / "corridorkey_v2.safetensors", "CorridorKey weights")
    _require_file(root / "weights" / "foundation_stats.safetensors", "Foundation statistics")
    _require_file(
        root / "vfms" / "cradio" / "C-RADIOv4-SO400M" / "model.safetensors",
        "C-RADIO weights",
    )
    _require_file(root / "vfms" / "moge" / "model.pt", "MoGe weights")
    rvm = root / "vfms" / "rvm" / RVM_FILE
    _require_file(rvm, "RVM weights")
    if _md5_b64(rvm) != RVM_MD5_B64:
        raise RuntimeError("RVM checkpoint checksum verification failed.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--package_root", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--corridorkey_repo", default=CORRIDORKEY_REPO)
    parser.add_argument("--corridorkey_revision", default=None)
    parser.add_argument(
        "--skip_corridorkey",
        action="store_true",
        help="Only fetch the third-party foundation models.",
    )
    args = parser.parse_args()

    root = Path(args.package_root).resolve()
    if not args.skip_corridorkey:
        download_corridorkey(root, args.corridorkey_repo, args.corridorkey_revision)
    download_cradio(root)
    download_moge(root)
    download_rvm(root)
    verify_model_set(root)
    print(f"[complete] All model files are verified under {root}", flush=True)


if __name__ == "__main__":
    main()
