"""Tas pats portretas langui, pranešimų sričiai, terminalui ir .exe failui."""

from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def _portrait():
    from PIL import Image, ImageDraw, ImageOps

    with Image.open(Path(__file__).with_name("logo.png")) as photo:
        portrait = ImageOps.fit(photo.convert("RGBA"), (512, 512), bleed=.12, centering=(.5, .28))
    mask = Image.new("L", portrait.size)
    ImageDraw.Draw(mask).ellipse((0, 0, 511, 511), fill=255)
    portrait.putalpha(mask)
    return portrait


def logo_image(size=256):
    from PIL import Image

    return _portrait().resize((size, size), Image.Resampling.LANCZOS)
