"""The remote's button layout: what each button does, how it looks, where it sits.

Pure Python (no Toga) so it can be tested and reused by any front end.
The layout is saved as ``remote_layout.json`` next to ``config.json``.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import asdict, dataclass, fields, replace
from pathlib import Path
from typing import Any

# --------------------------------------------------------------- vocabulary
KIND_KEY = "key"  # send a remote key (value = KEY_...)
KIND_APP = "app"  # launch an app (value = Tizen app ID or friendly name)
KIND_POWER = "power"  # on/off; wakes the TV when it is off
KIND_DPAD = "dpad"  # arrow ring with OK in the middle, always on its own row
KIND_BREAK = "break"  # start a new row
KINDS = (KIND_KEY, KIND_APP, KIND_POWER, KIND_DPAD, KIND_BREAK)

STYLE_ICON = "icon"  # icon only, compact
STYLE_WIDE = "wide"  # icon + name, wide
STYLE_TEXT = "text"  # name only
STYLES = (STYLE_ICON, STYLE_WIDE, STYLE_TEXT)

SHAPE_CIRCLE = "circle"  # circle; a pill when wide
SHAPE_ROUNDED = "rounded"
SHAPE_SQUARE = "square"
SHAPES = (SHAPE_CIRCLE, SHAPE_ROUNDED, SHAPE_SQUARE)

SIZES = {"s": 48.0, "m": 62.0, "l": 80.0}  # named button heights in layout units
SIZE_MIN, SIZE_MAX = 36, 120  # free sizes: any whole number in this range

# Background colours; "" = the theme's normal button colour.
COLORS = {
    "": None,
    "red": "#d93025",
    "green": "#1e8e3e",
    "yellow": "#f9ab00",
    "blue": "#1a73e8",
    "purple": "#7b1fa2",
    "dark": "#000000",
    "light": "#e8eaed",
}
HEX_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")  # any other colour, e.g. "#ff8800"

ROW_WIDTH = 360.0  # rows wrap past this many layout units
GAP = 14.0
DPAD_SIZE = 230.0
WIDE_RATIO = 2.4
MAX_LABEL = 24


@dataclass(frozen=True)
class RemoteButton:
    kind: str
    value: str = ""
    label: str = ""
    icon: str = ""  # file name in resources/icons without .png, "" for none
    style: str = STYLE_ICON
    shape: str = SHAPE_CIRCLE
    size: str = "m"
    color: str = ""

    def validate(self) -> RemoteButton:
        if self.kind not in KINDS:
            raise ValueError(f"Unknown button kind {self.kind!r}")
        if self.kind in (KIND_KEY, KIND_APP) and not self.value.strip():
            raise ValueError("Bu tuş için bir işlev seçin.")
        if self.style not in STYLES:
            raise ValueError(f"Unknown style {self.style!r}")
        if self.shape not in SHAPES:
            raise ValueError(f"Unknown shape {self.shape!r}")
        if self.size not in SIZES and not (
            self.size.isdigit() and SIZE_MIN <= int(self.size) <= SIZE_MAX
        ):
            raise ValueError(f"Boyut {SIZE_MIN}-{SIZE_MAX} arasında olmalı ({self.size!r}).")
        if self.color not in COLORS and not HEX_COLOR.match(self.color):
            raise ValueError(f"Renk #RRGGBB biçiminde olmalı ({self.color!r}).")
        if len(self.label) > MAX_LABEL:
            raise ValueError(f"Ad en fazla {MAX_LABEL} karakter olabilir.")
        if self.style == STYLE_TEXT and not self.label.strip() and self.kind not in (
            KIND_DPAD,
            KIND_BREAK,
        ):
            raise ValueError("'Sadece yazı' görünümü için bir ad girin.")
        return self

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RemoteButton:
        known = {f.name for f in fields(cls)}
        clean = {k: str(v) for k, v in data.items() if k in known}
        return cls(**clean).validate()

    def to_dict(self) -> dict[str, str]:
        return asdict(self)

    @property
    def title(self) -> str:
        """Name for lists in the settings screen."""
        if self.kind == KIND_DPAD:
            return "Yön tuşları + OK"
        if self.kind == KIND_BREAK:
            return "── satır sonu ──"
        return self.label or self.value or self.kind


def size_units(size: str) -> float:
    """Button height in layout units for a named ("m") or free ("70") size."""
    if size in SIZES:
        return SIZES[size]
    try:
        return float(min(SIZE_MAX, max(SIZE_MIN, int(size))))
    except ValueError:
        return SIZES["m"]


def color_hex(color: str) -> str | None:
    """Background colour as #rrggbb, None for the theme's default."""
    if color in COLORS:
        return COLORS[color]
    return color.lower() if HEX_COLOR.match(color) else None


def is_light(hex_color: str) -> bool:
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return 0.299 * r + 0.587 * g + 0.114 * b > 150


def wants_dark_text(b: RemoteButton) -> bool:
    bg = color_hex(b.color)
    return bg is not None and is_light(bg)


def key(value: str, label: str, icon: str = "", **kw: str) -> RemoteButton:
    return RemoteButton(KIND_KEY, value, label, icon, **kw)


def app(value: str, label: str, icon: str = "", **kw: str) -> RemoteButton:
    return RemoteButton(KIND_APP, value, label, icon, **kw)


BREAK = RemoteButton(KIND_BREAK)

DEFAULT_LAYOUT: tuple[RemoteButton, ...] = (
    RemoteButton(KIND_POWER, "", "Güç", "power", color="red"),
    key("KEY_HDMI", "HDMI", "hdmi"),
    key("KEY_MUTE", "Sessiz", "mute"),
    RemoteButton(KIND_DPAD),
    key("KEY_RETURN", "Geri", "back"),
    key("KEY_HOME", "Ana sayfa", "home"),
    key("KEY_MENU", "Menü", "menu"),
    BREAK,
    key("KEY_VOLDOWN", "Ses −", "volume_down"),
    key("KEY_VOLUP", "Ses +", "volume_up"),
    key("KEY_CHDOWN", "CH−", style=STYLE_TEXT),
    key("KEY_CHUP", "CH+", style=STYLE_TEXT),
    BREAK,
    app("3201907018807", "Netflix", "netflix", style=STYLE_WIDE, shape=SHAPE_ROUNDED, color="dark"),
    app("111299001912", "YouTube", "youtube", style=STYLE_WIDE, shape=SHAPE_ROUNDED, color="light"),
)


def default_layout() -> list[RemoteButton]:
    return list(DEFAULT_LAYOUT)


def from_shortcuts(shortcuts: list[dict[str, str]]) -> list[RemoteButton]:
    """Buttons for the shortcuts of the previous version that the default layout lacks."""
    have = {(b.kind, b.value) for b in DEFAULT_LAYOUT}
    out: list[RemoteButton] = []
    for sc in shortcuts:
        kind = KIND_APP if sc.get("kind") == "app" else KIND_KEY
        value = str(sc.get("value", ""))
        label = str(sc.get("label", ""))[:MAX_LABEL]
        if not value or (kind, value) in have:
            continue
        icon = "hdmi" if value.startswith("KEY_HDMI") else ("apps" if kind == KIND_APP else "")
        out.append(RemoteButton(kind, value, label, icon, style=STYLE_WIDE, shape=SHAPE_ROUNDED))
    return out


# ------------------------------------------------------------- persistence
LAYOUT_FILE = "remote_layout.json"


def load_layout(path: Path, old_shortcuts: list[dict[str, str]] | None = None) -> list[RemoteButton]:
    """Read the layout; on first run build it from the defaults (+ old shortcuts)."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return [RemoteButton.from_dict(item) for item in data["buttons"]]
    except FileNotFoundError:
        extra = from_shortcuts(old_shortcuts or [])
        return default_layout() + ([BREAK] + extra if extra else [])
    except (OSError, ValueError, KeyError, TypeError):
        return default_layout()  # unreadable file: start clean rather than crash


def save_layout(path: Path, buttons: list[RemoteButton]) -> None:
    for b in buttons:
        b.validate()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(
        json.dumps({"buttons": [b.to_dict() for b in buttons]}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    tmp.replace(path)


def move_to(buttons: list[RemoteButton], src: int, dst: int) -> list[RemoteButton]:
    """Move one button so it ends up at index ``dst`` of the new list."""
    if not 0 <= src < len(buttons):
        return list(buttons)
    items = list(buttons)
    item = items.pop(src)
    items.insert(max(0, min(dst, len(items))), item)
    return items


def break_after(buttons: list[RemoteButton], index: int) -> bool:
    return index + 1 < len(buttons) and buttons[index + 1].kind == KIND_BREAK


def toggle_break_after(buttons: list[RemoteButton], index: int) -> list[RemoteButton]:
    """Start (or stop starting) a new row after this button."""
    items = list(buttons)
    if break_after(items, index):
        del items[index + 1]
    elif 0 <= index < len(items):
        items.insert(index + 1, BREAK)
    return items


def move(buttons: list[RemoteButton], index: int, offset: int) -> list[RemoteButton]:
    new = index + offset
    if not 0 <= index < len(buttons) or not 0 <= new < len(buttons):
        return list(buttons)
    items = list(buttons)
    items.insert(new, items.pop(index))
    return items


# ------------------------------------------------------------------ geometry
@dataclass(frozen=True)
class Placed:
    """A button's box in layout units."""

    index: int
    button: RemoteButton
    x: float
    y: float
    w: float
    h: float

    @property
    def cx(self) -> float:
        return self.x + self.w / 2

    @property
    def cy(self) -> float:
        return self.y + self.h / 2

    def scaled(self, scale: float, dx: float, dy: float) -> Placed:
        return replace(
            self, x=self.x * scale + dx, y=self.y * scale + dy, w=self.w * scale, h=self.h * scale
        )


def button_size(b: RemoteButton) -> tuple[float, float]:
    if b.kind == KIND_DPAD:
        side = DPAD_SIZE * size_units(b.size) / SIZES["m"]
        return side, side
    h = size_units(b.size)
    return (h * WIDE_RATIO if b.style == STYLE_WIDE else h), h


def flow(buttons: list[RemoteButton], width: float = ROW_WIDTH) -> tuple[list[Placed], float, float]:
    """Place buttons in centred rows. Returns (boxes, total width, total height)."""
    rows: list[list[tuple[int, RemoteButton]]] = [[]]

    def row_width(row: list[tuple[int, RemoteButton]]) -> float:
        return sum(button_size(b)[0] for _, b in row) + GAP * max(0, len(row) - 1)

    for i, b in enumerate(buttons):
        if b.kind == KIND_BREAK:
            if rows[-1]:
                rows.append([])
            continue
        if b.kind == KIND_DPAD:
            if rows[-1]:
                rows.append([])
            rows[-1].append((i, b))
            rows.append([])
            continue
        if rows[-1] and row_width(rows[-1] + [(i, b)]) > width:
            rows.append([])
        rows[-1].append((i, b))
    rows = [r for r in rows if r]

    total_w = max([row_width(r) for r in rows] + [0.0])
    placed: list[Placed] = []
    y = 0.0
    for r in rows:
        rh = max(button_size(b)[1] for _, b in r)
        x = (total_w - row_width(r)) / 2
        for i, b in r:
            w, h = button_size(b)
            placed.append(Placed(i, b, x, y + (rh - h) / 2, w, h))
            x += w + GAP
        y += rh + GAP * 1.4
    total_h = max(0.0, y - GAP * 1.4)
    return placed, total_w, total_h


def corner_radius(p: Placed) -> float:
    if p.button.shape == SHAPE_CIRCLE:
        return p.h / 2
    if p.button.shape == SHAPE_ROUNDED:
        return p.h * 0.28
    return p.h * 0.1


DPAD_CENTER = 0.34  # OK circle radius, as a share of the d-pad radius


def dpad_part(p: Placed, x: float, y: float) -> str | None:
    """Which part of a d-pad box a point hits: KEY_UP/DOWN/LEFT/RIGHT/ENTER or None."""
    r = p.w / 2
    dx, dy = x - p.cx, y - p.cy
    dist = math.hypot(dx, dy)
    if dist > r:
        return None
    if dist <= r * DPAD_CENTER:
        return "KEY_ENTER"
    if abs(dx) > abs(dy):
        return "KEY_RIGHT" if dx > 0 else "KEY_LEFT"
    return "KEY_DOWN" if dy > 0 else "KEY_UP"


def hit(placed: list[Placed], x: float, y: float) -> tuple[Placed, str | None] | None:
    """The box under a point, plus the d-pad key when the box is the d-pad."""
    for p in placed:
        if p.button.kind == KIND_DPAD:
            part = dpad_part(p, x, y)
            if part:
                return p, part
            continue
        if p.x <= x <= p.x + p.w and p.y <= y <= p.y + p.h:
            return p, None
    return None
