"""Tas pats portretas langui, pranešimų sričiai, terminalui ir .exe failui."""

from functools import lru_cache
from pathlib import Path

PICTURE = Path(__file__).with_name("logo.png")

# Herojė šoninėje juostoje: kuri paveikslėlio dalis rodoma ir kur joje robotiška akis (paveikslėlio taškais)
HERO_BOX = (240, 0, 1830, 1560)
EYE, EYE_SIZE = (808, 795), (122, 96)
EYE_AT = ((EYE[0] - HERO_BOX[0]) / (HERO_BOX[2] - HERO_BOX[0]), (EYE[1] - HERO_BOX[1]) / (HERO_BOX[3] - HERO_BOX[1]))


@lru_cache(maxsize=1)
def _portrait():
    from PIL import Image, ImageDraw, ImageOps

    with Image.open(PICTURE) as photo:
        portrait = ImageOps.fit(photo.convert("RGBA"), (512, 512), bleed=.12, centering=(.5, .28))
    mask = Image.new("L", portrait.size)
    ImageDraw.Draw(mask).ellipse((0, 0, 511, 511), fill=255)
    portrait.putalpha(mask)
    return portrait


def logo_image(size=256):
    from PIL import Image

    return _portrait().resize((size, size), Image.Resampling.LANCZOS)


@lru_cache(maxsize=1)
def _heroine(width):
    """Iškirpta herojė (apačia ištirpsta, kad tiktų bet koks fonas) ir akies kaukės tuo pačiu masteliu."""
    from PIL import Image, ImageChops, ImageDraw, ImageFilter

    left, top, right, bottom = HERO_BOX
    scale = width / (right - left)
    height = round((bottom - top) * scale)
    with Image.open(PICTURE) as photo:
        person = photo.convert("RGBA").resize((width, height), Image.Resampling.LANCZOS, box=HERO_BOX)
    fade = Image.new("L", (1, height))
    for y in range(height):
        fade.putpixel((0, y), round(255 * min(1, max(0, (.98 - y / height) / .33)) ** 1.3))
    person.putalpha(ImageChops.multiply(person.getchannel("A"), fade.resize(person.size)))
    x, y = (EYE[0] - left) * scale, (EYE[1] - top) * scale
    rx, ry = EYE_SIZE[0] * scale, EYE_SIZE[1] * scale
    socket, streak = Image.new("L", person.size), Image.new("L", person.size)
    ImageDraw.Draw(socket).ellipse((x - rx, y - ry, x + rx, y + ry), fill=255)
    ImageDraw.Draw(streak).rectangle((x - 500 * scale, y - 13 * scale, x + 420 * scale, y + 13 * scale), fill=255)
    soft = ImageFilter.GaussianBlur(max(1, 7 * scale))
    return person, socket.filter(soft), streak.filter(soft), round(30 * scale)


def heroine(width, eye=None, light=1.0):
    """Herojė, kurios akis šviečia spalva eye (r, g, b); None – tokia, kokia nupiešta (raudona).
    light < 1 – akis priblėsusi: 0 – užgesusi."""
    from PIL import Image, ImageChops

    person, socket, streak, aside = _heroine(width)
    if eye is None:
        return person
    r, g, b, alpha = person.split()
    rgb = Image.merge("RGB", (r, g, b))
    # raudonas spindulys per plaukus ir skruostą užtapomas tuo, kas nupiešta šiek tiek aukščiau
    rgb = Image.composite(ImageChops.offset(rgb, 0, aside), rgb, streak)
    whites = ImageChops.darker(g, b)                      # metalas ir baltas akies centras – be spalvos
    glow = ImageChops.subtract(r, whites)                 # tik tai, kas akyje raudona
    parts = [ImageChops.add(whites.point(lambda v: round(v * (.35 + .65 * light))),
                            glow.point(lambda v, c=c: round(v * c / 255 * light))) for c in eye]
    out = Image.composite(Image.merge("RGB", parts), rgb, socket).convert("RGBA")
    out.putalpha(alpha)
    return out
