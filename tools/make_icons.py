"""Render the remote's button icons into stv_remote/resources/icons/*.png.

Generic icons come from Google's Material Symbols Rounded font (Apache-2.0):
https://github.com/google/material-design-icons/tree/master/variablefont

    python tools/make_icons.py MaterialSymbolsRounded[...].ttf MaterialSymbolsRounded[...].codepoints
    python tools/make_icons.py --android     # only refresh the Android widget copies

The Netflix and YouTube marks are drawn here with simple shapes. Needs Pillow.
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parents[1] / "stv_remote" / "resources" / "icons"
SIZE = 128  # drawn larger than shown so they stay sharp on high-DPI screens

# icon file name -> Material Symbols glyph name
MATERIAL = {
    "power": "power_settings_new",
    "volume_up": "volume_up",
    "volume_down": "volume_down",
    "mute": "volume_off",
    "plus": "add",
    "minus": "remove",
    "up": "keyboard_arrow_up",
    "down": "keyboard_arrow_down",
    "left": "keyboard_arrow_left",
    "right": "keyboard_arrow_right",
    "home": "home",
    "back": "arrow_back",
    "menu": "menu",
    "settings": "settings",
    "hdmi": "settings_input_hdmi",
    "source": "input",
    "tv": "tv",
    "apps": "apps",
    "play": "play_arrow",
    "pause": "pause",
    "play_pause": "play_pause",
    "stop": "stop",
    "rewind": "fast_rewind",
    "forward": "fast_forward",
    "info": "info",
    "guide": "list_alt",
    "list": "format_list_bulleted",
    "browser": "language",
    "gamepad": "sports_esports",
    "console": "videogame_asset",
    "music": "music_note",
    "movie": "movie",
    "search": "search",
    "close": "close",
    "star": "star",
    "subtitles": "subtitles",
    "history": "history",
    "circle": "circle",
}


def material_icons(font_path: Path, codepoints_path: Path) -> None:
    codes: dict[str, int] = {}
    for line in codepoints_path.read_text(encoding="utf-8").splitlines():
        name, _, code = line.partition(" ")
        codes.setdefault(name, int(code, 16))
    font = ImageFont.truetype(str(font_path), int(SIZE * 0.82))
    axes = {a["name"]: a for a in font.get_variation_axes()}
    wanted = {b"FILL": 1, b"GRAD": 0, b"Optical size": 48, b"Weight": 500}
    values = []
    for name, axis in axes.items():
        key = name if isinstance(name, bytes) else str(name).encode()
        values.append(wanted.get(key, axis["default"]))
    font.set_variation_by_axes(values)

    for out_name, glyph in MATERIAL.items():
        img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        char = chr(codes[glyph])
        left, top, right, bottom = draw.textbbox((0, 0), char, font=font)
        x = (SIZE - (right - left)) / 2 - left
        y = (SIZE - (bottom - top)) / 2 - top
        draw.text((x, y), char, font=font, fill=(255, 255, 255, 255))
        img.save(OUT / f"{out_name}.png")
        # Dark copy for light button colours (yellow, light grey).
        dark = Image.new("RGBA", img.size, (32, 33, 36, 255))
        dark.putalpha(img.getchannel("A"))
        dark.save(OUT / "dark" / f"{out_name}.png")


def netflix() -> None:
    """Red 'N' ribbon."""
    s = SIZE * 4  # supersample, then shrink for smooth edges
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    w, top, bot = s * 0.17, s * 0.1, s * 0.9
    lx, rx = s * 0.27, s * 0.73 - w
    dark, red = (177, 6, 15, 255), (229, 9, 20, 255)
    d.rectangle([lx, top, lx + w, bot], fill=dark)
    d.rectangle([rx, top, rx + w, bot], fill=dark)
    d.polygon([(lx, top), (lx + w, top), (rx + w, bot), (rx, bot)], fill=red)
    img.resize((SIZE, SIZE), Image.LANCZOS).save(OUT / "netflix.png")


def youtube() -> None:
    """Red rounded rectangle with a white play triangle."""
    s = SIZE * 4
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    h = s * 0.7
    top = (s - h) / 2
    d.rounded_rectangle([s * 0.02, top, s * 0.98, top + h], radius=s * 0.2, fill=(255, 0, 0, 255))
    cx, cy, r = s * 0.53, s / 2, s * 0.17
    d.polygon([(cx - r, cy - r * 1.1), (cx - r, cy + r * 1.1), (cx + r * 1.2, cy)], fill="white")
    img.resize((SIZE, SIZE), Image.LANCZOS).save(OUT / "youtube.png")


ANDROID = OUT.parents[2] / "android" / "res" / "drawable-nodpi"


def android_copies() -> None:
    """Same icons as Android drawables for the home-screen widget (stv_<name>[_dark].png)."""
    ANDROID.mkdir(parents=True, exist_ok=True)
    for png in OUT.glob("*.png"):
        (ANDROID / f"stv_{png.stem}.png").write_bytes(png.read_bytes())
    for png in (OUT / "dark").glob("*.png"):
        (ANDROID / f"stv_{png.stem}_dark.png").write_bytes(png.read_bytes())


def main() -> None:
    if sys.argv[1:] == ["--android"]:
        android_copies()
        return
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    (OUT / "dark").mkdir(parents=True, exist_ok=True)
    material_icons(Path(sys.argv[1]), Path(sys.argv[2]))
    netflix()
    youtube()
    android_copies()
    print(f"Wrote {len(list(OUT.glob('**/*.png')))} icons to {OUT}")


if __name__ == "__main__":
    main()
