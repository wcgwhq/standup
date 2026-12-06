# /// script
# requires-python = ">=3.9"
# dependencies = ["numpy", "pillow"]
# ///
"""Crop a photograph of the full moon to its disc, for public/moon.webp (read by src/lib/sun.js).

    uv run scripts/moon-texture.py <moon.png> public/moon.webp

The render was made on 2026-12-06 with GPT Image (through Amplifiers) and is not kept in the
repository. Its prompt: "Astronomical photograph of the full moon, perfectly centered, filling 92%
of a square frame, pure black background, sharp telescope detail of maria, craters and ray systems
(Tycho, Copernicus), evenly lit full phase with no shadow terminator, neutral grey tones, no stars,
no text, no halo, no glow, no border."
"""
import sys

import numpy as np
from PIL import Image

src = Image.open(sys.argv[1]).convert("L")
a = np.asarray(src).astype(np.float32)
ys, xs = np.where(a > 30)
cx, cy = (xs.min() + xs.max()) / 2, (ys.min() + ys.max()) / 2
r = max(xs.max() - xs.min(), ys.max() - ys.min()) / 2
disc = src.crop((int(cx - r), int(cy - r), int(cx + r), int(cy + r))).resize((256, 256), Image.LANCZOS)
disc.save(sys.argv[2], "WEBP", quality=86, method=6)
