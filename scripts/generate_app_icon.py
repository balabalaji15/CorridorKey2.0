#!/usr/bin/env python3
"""Generate the shared Windows icon from CorridorKey's embedded brand mark."""
from __future__ import annotations

import base64
import io
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "corridorkey_gui.py"
OUTPUT = ROOT / "resources" / "corridorkey.ico"


def main() -> int:
    source = SOURCE.read_text(encoding="utf-8")
    marker = '_LOGO_B64 = "'
    start = source.find(marker)
    if start < 0:
        raise RuntimeError("Could not find the embedded CorridorKey logo in corridorkey_gui.py")
    start += len(marker)
    end = source.find('"', start)
    if end < 0:
        raise RuntimeError("The embedded CorridorKey logo is not terminated correctly")

    image_bytes = base64.b64decode(source[start:end], validate=True)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(io.BytesIO(image_bytes)) as source_image:
        logo = source_image.convert("RGBA")
        if logo.width != logo.height:
            side = max(logo.width, logo.height)
            canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
            canvas.alpha_composite(logo, ((side - logo.width) // 2, (side - logo.height) // 2))
            logo = canvas
        logo.save(
            OUTPUT, format="ICO",
            sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])

    with Image.open(OUTPUT) as check:
        if check.format != "ICO":
            raise RuntimeError("Generated application icon is not a valid ICO file")
    print(f"Created shared app icon: {OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
