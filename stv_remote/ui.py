"""Canvas-drawn controls shared by the remote and the settings screens.

Native Toga widgets look different on every platform (and mostly light), so
everything that should look like the remote is drawn on small canvases:
buttons, chips, colour swatches, icon grids and the layout editor.
Only text entry and the size slider stay native.
"""

from __future__ import annotations

import asyncio
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import toga
from toga.constants import Baseline
from toga.fonts import BOLD, SANS_SERIF
from toga.style import Pack

from . import layout as lay

ICON_DIR = Path(__file__).parent / "resources" / "icons"


def rgba(r: float, g: float, b: float, a: float = 1.0) -> str:
    """Colour as #rrggbbaa (Toga does not parse rgba() strings)."""
    return "#" + "".join(f"{max(0, min(255, round(v))):02x}" for v in (r, g, b, a * 255))


# ------------------------------------------------------------------ theme
BG = "#101216"
CARD = "#181b20"
FIELD = "#22262d"
BUTTON = "#262a31"
LINE = "#2f343c"
DPAD_RING = "#1d2026"
TEXT = "#eef0f3"
MUTED = "#9aa0a6"
FAINT = "#5f656d"
DARK_TEXT = "#202124"
ACCENT = "#3d7bfd"
RED = "#e53935"
OK_COLOR = "#34a853"
PRESS = rgba(255, 255, 255, 0.16)

_images: dict[str, toga.Image | None] = {}

# Called on every tap; the app points it at a short vibration.
_feedback: Callable[[], None] = lambda: None


def set_feedback(fn: Callable[[], None]) -> None:
    global _feedback
    _feedback = fn


def feedback() -> None:
    _feedback()


def image(name: str, dark: bool = False) -> toga.Image | None:
    if not name:
        return None
    path = ICON_DIR / f"{name}.png"
    dark_path = ICON_DIR / "dark" / f"{name}.png"
    if dark and dark_path.exists():
        path = dark_path
    key = str(path)
    if key not in _images:
        _images[key] = toga.Image(path) if path.exists() else None
    return _images[key]


def font(size: float, bold: bool = False) -> toga.Font:
    return toga.Font(SANS_SERIF, max(6, round(size, 1)), weight=BOLD if bold else "normal")


def run_handler(result: Any) -> None:
    """Handlers may be plain functions or coroutines."""
    if asyncio.iscoroutine(result):
        asyncio.ensure_future(result)


# ------------------------------------------------------------------ painter
class Painter:
    """Drawing helpers on one canvas."""

    def __init__(self, canvas: toga.Canvas) -> None:
        self.c = canvas

    def clear(self, width: float, height: float, color: str = BG) -> None:
        # Toga 0.6 has no public "erase drawing" call (Canvas.clear removes children).
        self.c.root_state.drawing_actions.clear()
        with self.c.fill(color=color):
            self.c.rect(0, 0, width, height)

    def shape(self, x: float, y: float, w: float, h: float, r: float, color: str) -> None:
        with self.c.fill(color=color):
            self.c.round_rect(x, y, w, h, max(0.0, min(r, w / 2, h / 2)))

    def outline(self, x: float, y: float, w: float, h: float, r: float, color: str,
                width: float = 2.0) -> None:
        with self.c.stroke(color=color, line_width=width):
            self.c.round_rect(x, y, w, h, max(0.0, min(r, w / 2, h / 2)))

    def circle(self, cx: float, cy: float, r: float, color: str) -> None:
        with self.c.fill(color=color):
            self.c.arc(cx, cy, r)

    def ring(self, cx: float, cy: float, r: float, color: str, width: float = 2.0) -> None:
        with self.c.stroke(color=color, line_width=width):
            self.c.arc(cx, cy, r)

    def text(
        self, text: str, x: float, y: float, size: float, color: str, *,
        bold: bool = False, align: str = "center", max_width: float | None = None,
    ) -> float:
        """Draw one line, vertically centred on ``y``; shrink/cut it to ``max_width``."""
        f = font(size, bold)
        width, _ = self.c.measure_text(text, f)
        if max_width is not None:
            while width > max_width and size > 7:
                size -= 0.5
                f = font(size, bold)
                width, _ = self.c.measure_text(text, f)
            while width > max_width and len(text) > 2:
                text = text[:-2] + "…"
                width, _ = self.c.measure_text(text, f)
        if align == "center":
            x -= width / 2
        elif align == "right":
            x -= width
        with self.c.state(fill_style=color):
            self.c.fill_text(text, x, y, font=f, baseline=Baseline.MIDDLE)
        return width

    def icon(self, name: str, cx: float, cy: float, size: float, dark: bool = False) -> bool:
        img = image(name, dark)
        if img is None:
            return False
        self.c.draw_image(img, cx - size / 2, cy - size / 2, size, size)
        return True

    # ---------------------------------------------------- remote buttons
    def button(self, p: lay.Placed, *, pressed: bool = False, color: str | None = None) -> None:
        b = p.button
        bg = color or lay.color_hex(b.color) or BUTTON
        radius = lay.corner_radius(p)
        self.shape(p.x, p.y, p.w, p.h, radius, bg)
        if pressed:
            self.shape(p.x, p.y, p.w, p.h, radius, PRESS)

        dark = lay.wants_dark_text(b)
        fg = DARK_TEXT if dark else TEXT
        img = image(b.icon, dark=dark) if b.style != lay.STYLE_TEXT else None
        label = b.label or b.value
        font_size = p.h * 0.2
        if b.style == lay.STYLE_ICON and img is not None:
            s = p.h * 0.5
            self.c.draw_image(img, p.cx - s / 2, p.cy - s / 2, s, s)
        elif b.style == lay.STYLE_WIDE and img is not None:
            s = p.h * 0.5
            gap = p.h * 0.18
            tw, _ = self.c.measure_text(label, font(font_size, True))
            tw = min(tw, p.w - s - gap - p.h * 0.4)
            x = p.cx - (s + gap + tw) / 2
            self.c.draw_image(img, x, p.cy - s / 2, s, s)
            self.text(label, x + s + gap, p.cy, font_size, fg, bold=True, align="left",
                      max_width=tw + 1)
        else:  # text only, or the icon file is missing
            size = font_size * (1.15 if len(label) <= 4 else 1.0)
            self.text(label, p.cx, p.cy, size, fg, bold=True, max_width=p.w * 0.84)

    def dpad(self, p: lay.Placed, part: str | None = None) -> None:
        r = p.w / 2
        cx, cy = p.cx, p.cy
        self.circle(cx, cy, r, DPAD_RING)
        arrows = {"KEY_UP": (0, -1, "up"), "KEY_DOWN": (0, 1, "down"),
                  "KEY_LEFT": (-1, 0, "left"), "KEY_RIGHT": (1, 0, "right")}
        for code, (ax, ay, icon_name) in arrows.items():
            px, py = cx + ax * r * 0.68, cy + ay * r * 0.68
            if part == code:
                self.circle(px, py, r * 0.28, PRESS)
            self.icon(icon_name, px, py, r * 0.42)
        inner = r * lay.DPAD_CENTER
        self.circle(cx, cy, inner, BUTTON)
        if part == "KEY_ENTER":
            self.circle(cx, cy, inner, PRESS)
        self.text("OK", cx, cy, inner * 0.42, TEXT, bold=True)

    def remote(self, placed: list[lay.Placed]) -> None:
        for p in placed:
            if p.button.kind == lay.KIND_DPAD:
                self.dpad(p)
            else:
                self.button(p)


def fit_layout(buttons: list[lay.RemoteButton], x: float, y: float, w: float, h: float,
               max_scale: float = 1.7) -> list[lay.Placed]:
    """The layout scaled and centred into a box."""
    placed, total_w, total_h = lay.flow(buttons)
    if not placed:
        return []
    scale = min(w / max(total_w, 1), h / max(total_h, 1), max_scale)
    dx = x + (w - total_w * scale) / 2
    dy = y + (h - total_h * scale) / 2
    return [p.scaled(scale, dx, dy) for p in placed]


# ------------------------------------------------------------- base control
class CanvasControl:
    """A canvas that paints itself and turns press + release into taps.

    A press that moves more than a finger's width is a scroll, not a tap.
    """

    TAP_SLOP = 12.0

    def __init__(self, height: float | None = 48, *, bg: str = BG,
                 margin: tuple[int, int, int, int] = (0, 0, 0, 0)) -> None:
        style = Pack(background_color=bg, margin=margin)
        if height is None:
            style.flex = 1
        else:
            style.height = height
        self.bg = bg
        self.canvas = toga.Canvas(
            style=style,
            on_resize=self._on_resize,
            on_press=self._on_press,
            on_drag=self._on_drag,
            on_release=self._on_release,
        )
        self.p = Painter(self.canvas)
        self.width = 0.0
        self.height = float(height or 0)
        self.hot: Any = None
        self._down: tuple[float, float] | None = None
        self._moved = False

    @property
    def widget(self) -> toga.Canvas:
        return self.canvas

    # subclasses
    def wanted_height(self, width: float) -> float | None:
        return None

    def paint(self) -> None:
        pass

    def hit(self, x: float, y: float) -> Any:
        return None

    def tap(self, target: Any) -> Any:
        return None

    # plumbing
    def _on_resize(self, widget: Any, width: float, height: float, **kw: Any) -> None:
        self.width, self.height = float(width), float(height)
        self._fit_height()
        self.redraw()

    def _fit_height(self) -> None:
        want = self.wanted_height(self.width) if self.width > 0 else None
        if want is not None and abs(want - self.height) > 0.5:
            self.canvas.style.height = want
            self.height = want

    def refresh(self) -> None:
        self._fit_height()
        self.redraw()

    def redraw(self) -> None:
        if self.width <= 0 or self.height <= 0:
            return
        self.p.clear(self.width, self.height, self.bg)
        self.paint()

    def _on_press(self, widget: Any, x: float, y: float, **kw: Any) -> None:
        self._down, self._moved = (x, y), False
        self.hot = self.hit(x, y)
        if self.hot is not None:
            self.redraw()

    def _on_drag(self, widget: Any, x: float, y: float, **kw: Any) -> None:
        if self._down and not self._moved:
            if math.hypot(x - self._down[0], y - self._down[1]) > self.TAP_SLOP:
                self._moved = True
                if self.hot is not None:
                    self.hot = None
                    self.redraw()

    def _on_release(self, widget: Any, x: float, y: float, **kw: Any) -> None:
        target = None if self._moved else self.hot
        self._down, self.hot = None, None
        self.redraw()
        if target is not None:
            feedback()
            run_handler(self.tap(target))


# ------------------------------------------------------------------ chips
@dataclass(frozen=True)
class Choice:
    value: Any
    label: str = ""
    icon: str = ""
    swatch: str | None = None  # colour sample instead of text
    sub: str = ""  # second, dimmer line (list rows)


class Chips(CanvasControl):
    """Tappable options: a segmented control, a grid, swatches or a list.

    ``show`` is "text" (label, optional icon), "icon", "swatch" or "row".
    """

    def __init__(
        self,
        choices: Sequence[Choice],
        selected: Any = None,
        on_select: Callable[[Any], Any] | None = None,
        *,
        show: str = "text",
        columns: int = 0,
        min_width: float = 96,
        item_height: float = 44,
        gap: float = 8,
        bg: str = CARD,
        margin: tuple[int, int, int, int] = (0, 14, 12, 14),
    ) -> None:
        self.choices = list(choices)
        self.selected = selected
        self.on_select = on_select
        self.show = show
        self.columns = columns
        self.min_width = min_width
        self.item_height = item_height
        self.gap = gap
        super().__init__(self._height_for(360), bg=bg, margin=margin)

    def set_choices(self, choices: Sequence[Choice], selected: Any = None) -> None:
        self.choices = list(choices)
        self.selected = selected
        self.refresh()

    def select(self, value: Any) -> None:
        self.selected = value
        self.redraw()

    def _cols(self, width: float) -> int:
        if self.columns:
            return self.columns
        return max(1, int((width + self.gap) // (self.min_width + self.gap)))

    def _height_for(self, width: float) -> float:
        rows = max(1, math.ceil(len(self.choices) / self._cols(width)))
        return rows * self.item_height + (rows - 1) * self.gap

    def wanted_height(self, width: float) -> float | None:
        return self._height_for(width)

    def _boxes(self) -> list[tuple[float, float, float, float]]:
        cols = self._cols(self.width)
        w = (self.width - self.gap * (cols - 1)) / cols
        out = []
        for i in range(len(self.choices)):
            r, c = divmod(i, cols)
            out.append((c * (w + self.gap), r * (self.item_height + self.gap), w, self.item_height))
        return out

    def hit(self, x: float, y: float) -> Any:
        for i, (bx, by, bw, bh) in enumerate(self._boxes()):
            if bx <= x <= bx + bw and by <= y <= by + bh:
                return i
        return None

    def tap(self, target: Any) -> Any:
        choice = self.choices[target]
        self.selected = choice.value
        self.redraw()
        if self.on_select:
            return self.on_select(choice.value)
        return None

    def paint(self) -> None:
        for i, (x, y, w, h) in enumerate(self._boxes()):
            ch = self.choices[i]
            on = ch.value == self.selected
            hot = i == self.hot
            if self.show == "swatch":
                self._paint_swatch(ch, x, y, w, h, on, hot)
            elif self.show == "row":
                self._paint_row(ch, x, y, w, h, on, hot)
            else:
                self.p.shape(x, y, w, h, 12, ACCENT if on else FIELD)
                if hot:
                    self.p.shape(x, y, w, h, 12, PRESS)
                if self.show == "icon":
                    if not self.p.icon(ch.icon, x + w / 2, y + h / 2, h * 0.52):
                        self.p.text(ch.label or "—", x + w / 2, y + h / 2, 10, MUTED)
                elif ch.icon:
                    s = h * 0.44
                    tw = min(self.p.c.measure_text(ch.label, font(10.5, on))[0], w - s - 22)
                    left = x + (w - s - 6 - tw) / 2
                    self.p.icon(ch.icon, left + s / 2, y + h / 2, s)
                    self.p.text(ch.label, left + s + 6, y + h / 2, 10.5, TEXT, bold=on,
                                align="left", max_width=tw + 1)
                else:
                    self.p.text(ch.label, x + w / 2, y + h / 2, 10.5, TEXT, bold=on,
                                max_width=w - 12)

    def _paint_swatch(self, ch: Choice, x: float, y: float, w: float, h: float,
                      on: bool, hot: bool) -> None:
        r = min(w, h) / 2 - 3
        cx, cy = x + w / 2, y + h / 2
        if on:
            self.p.ring(cx, cy, r + 1, TEXT, 2.5)
        self.p.circle(cx, cy, r - 3, ch.swatch or BUTTON)
        if ch.swatch is None:  # theme default
            self.p.ring(cx, cy, r - 3, LINE, 1.5)
            self.p.text("A", cx, cy, 10, MUTED, bold=True)
        if hot:
            self.p.circle(cx, cy, r - 3, PRESS)

    def _paint_row(self, ch: Choice, x: float, y: float, w: float, h: float,
                   on: bool, hot: bool) -> None:
        self.p.shape(x, y, w, h, 12, "#1f2a44" if on else FIELD)
        if hot:
            self.p.shape(x, y, w, h, 12, PRESS)
        left = x + 14
        if ch.icon and self.p.icon(ch.icon, left + 12, y + h / 2, 24):
            left += 36
        if ch.sub:
            self.p.text(ch.label, left, y + h * 0.36, 11, TEXT, bold=on, align="left",
                        max_width=w - (left - x) - 40)
            self.p.text(ch.sub, left, y + h * 0.7, 8.5, MUTED, align="left",
                        max_width=w - (left - x) - 40)
        else:
            self.p.text(ch.label, left, y + h / 2, 11, TEXT, bold=on, align="left",
                        max_width=w - (left - x) - 40)
        if on:
            self.p.text("✓", x + w - 20, y + h / 2, 13, ACCENT, bold=True)


# ------------------------------------------------------------------ buttons
@dataclass(frozen=True)
class Action:
    label: str
    handler: Callable[[], Any] | None
    color: str = FIELD
    icon: str = ""
    enabled: bool = True


class Actions(CanvasControl):
    """A row of equal-width pill buttons."""

    def __init__(self, actions: Sequence[Action], *, height: float = 46, gap: float = 8,
                 bg: str = CARD, margin: tuple[int, int, int, int] = (0, 14, 12, 14)) -> None:
        self.actions = list(actions)
        self.gap = gap
        super().__init__(height, bg=bg, margin=margin)

    def set_actions(self, actions: Sequence[Action]) -> None:
        self.actions = list(actions)
        self.redraw()

    def _boxes(self) -> list[tuple[float, float, float, float]]:
        n = max(1, len(self.actions))
        w = (self.width - self.gap * (n - 1)) / n
        return [(i * (w + self.gap), 0.0, w, self.height) for i in range(len(self.actions))]

    def hit(self, x: float, y: float) -> Any:
        for i, (bx, _, bw, _) in enumerate(self._boxes()):
            if bx <= x <= bx + bw and self.actions[i].enabled and self.actions[i].handler:
                return i
        return None

    def tap(self, target: Any) -> Any:
        handler = self.actions[target].handler
        return handler() if handler else None

    def paint(self) -> None:
        for i, (x, y, w, h) in enumerate(self._boxes()):
            a = self.actions[i]
            self.p.shape(x, y, w, h, h / 2, a.color if a.enabled else CARD)
            if not a.enabled:
                self.p.outline(x + 1, y + 1, w - 2, h - 2, h / 2, LINE, 1.5)
            if i == self.hot:
                self.p.shape(x, y, w, h, h / 2, PRESS)
            fg = TEXT if a.enabled else FAINT
            if a.icon and not a.label:
                self.p.icon(a.icon, x + w / 2, y + h / 2, h * 0.5)
            elif a.icon:
                s = h * 0.42
                tw = min(self.p.c.measure_text(a.label, font(10.5, True))[0], w - s - 24)
                left = x + (w - s - 6 - tw) / 2
                self.p.icon(a.icon, left + s / 2, y + h / 2, s)
                self.p.text(a.label, left + s + 6, y + h / 2, 10.5, fg, bold=True,
                            align="left", max_width=tw + 1)
            else:
                self.p.text(a.label, x + w / 2, y + h / 2, 10.5, fg, bold=True,
                            max_width=w - 14)


class Header(CanvasControl):
    """Page title with a back button on the left and an optional action on the right."""

    def __init__(self, title: str, back: Callable[[], Any] | None,
                 action: tuple[str, Callable[[], Any]] | None = None) -> None:
        self.title = title
        self.back = back
        self.action = action
        super().__init__(64, bg=BG)

    def _action_box(self) -> tuple[float, float, float, float] | None:
        if not self.action:
            return None
        w = max(84.0, self.p.c.measure_text(self.action[0], font(10.5, True))[0] + 32)
        return (self.width - 14 - w, 14.0, w, 38.0)

    def hit(self, x: float, y: float) -> Any:
        if self.back and x <= 60:
            return "back"
        box = self._action_box()
        if box and x >= box[0] - 6:
            return "action"
        return None

    def tap(self, target: Any) -> Any:
        if target == "back" and self.back:
            return self.back()
        if target == "action" and self.action:
            return self.action[1]()
        return None

    def paint(self) -> None:
        left = 20.0
        if self.back:
            self.p.circle(34, 33, 20, BUTTON)
            if self.hot == "back":
                self.p.circle(34, 33, 20, PRESS)
            self.p.icon("back", 34, 33, 22)
            left = 66.0
        box = self._action_box()
        right = (box[0] - 10) if box else self.width - 14
        self.p.text(self.title, left, 33, 15, TEXT, bold=True, align="left",
                    max_width=right - left)
        if box:
            x, y, w, h = box
            self.p.shape(x, y, w, h, h / 2, ACCENT)
            if self.hot == "action":
                self.p.shape(x, y, w, h, h / 2, PRESS)
            self.p.text(self.action[0], x + w / 2, y + h / 2, 10.5, TEXT, bold=True)


# ------------------------------------------------------------- previews
class ButtonPreview(CanvasControl):
    """One remote button drawn at its real size."""

    def __init__(self, button: lay.RemoteButton | None = None, height: float = 170) -> None:
        self.button = button
        super().__init__(height, bg=BG)

    def show(self, button: lay.RemoteButton | None) -> None:
        self.button = button
        self.redraw()

    def paint(self) -> None:
        b = self.button
        if b is None:
            return
        w, h = lay.button_size(b)
        scale = min(1.4, (self.height - 36) / h, (self.width - 40) / w)
        w, h = w * scale, h * scale
        p = lay.Placed(0, b, (self.width - w) / 2, (self.height - h) / 2, w, h)
        if b.kind == lay.KIND_DPAD:
            self.p.dpad(p)
        else:
            self.p.button(p)


class RemotePreview(CanvasControl):
    """A small picture of the whole remote; tapping it opens the layout editor."""

    def __init__(self, buttons: list[lay.RemoteButton], on_tap: Callable[[], Any],
                 height: float = 300) -> None:
        self.buttons = buttons
        self.on_tap = on_tap
        super().__init__(height, bg=CARD, margin=(0, 14, 12, 14))

    def hit(self, x: float, y: float) -> Any:
        return "open"

    def tap(self, target: Any) -> Any:
        return self.on_tap()

    def paint(self) -> None:
        self.p.shape(0, 0, self.width, self.height, 16, BG)
        self.p.remote(fit_layout(self.buttons, 16, 14, self.width - 32, self.height - 50))
        self.p.text("Düzenlemek için dokunun", self.width / 2, self.height - 18, 9.5, MUTED)
        if self.hot:
            self.p.shape(0, 0, self.width, self.height, 16, PRESS)


class LayoutEditor(CanvasControl):
    """The remote as it looks; tap to select a button, drag to move it."""

    DRAG_START = 10.0

    def __init__(self, buttons: list[lay.RemoteButton],
                 on_change: Callable[[list[lay.RemoteButton], int | None], Any]) -> None:
        self.buttons = list(buttons)
        self.selected: int | None = None
        self.on_change = on_change  # (new buttons, selected index)
        self.placed: list[lay.Placed] = []
        self.drag: dict[str, Any] | None = None
        super().__init__(None, bg=BG)

    def set_buttons(self, buttons: list[lay.RemoteButton], selected: int | None) -> None:
        self.buttons = list(buttons)
        self.selected = selected
        self.redraw()

    def _place(self) -> None:
        self.placed = fit_layout(self.buttons, 18, 14, self.width - 36, self.height - 28, 1.5)

    def _at(self, x: float, y: float) -> lay.Placed | None:
        for p in self.placed:
            if p.button.kind == lay.KIND_DPAD:
                if math.hypot(x - p.cx, y - p.cy) <= p.w / 2:
                    return p
            elif p.x - 4 <= x <= p.x + p.w + 4 and p.y - 4 <= y <= p.y + p.h + 4:
                return p
        return None

    def _drop_index(self, x: float, y: float, src: int) -> tuple[int, lay.Placed | None, bool]:
        """Where a dragged button lands: (insert index in the current list, neighbour, after?)."""
        others = [p for p in self.placed if p.index != src]
        if not others:
            return src, None, False
        best = min(others, key=lambda p: (max(0.0, abs(y - p.cy) - p.h / 2)) * 3
                   + abs(x - p.cx))
        if best.button.kind == lay.KIND_DPAD:
            after = y > best.cy
        else:
            after = x > best.cx
        return best.index + (1 if after else 0), best, after

    def _on_press(self, widget: Any, x: float, y: float, **kw: Any) -> None:
        p = self._at(x, y)
        self.drag = {"start": (x, y), "pos": (x, y), "src": p.index if p else None,
                     "moving": False}

    def _on_drag(self, widget: Any, x: float, y: float, **kw: Any) -> None:
        d = self.drag
        if not d or d["src"] is None:
            return
        d["pos"] = (x, y)
        if not d["moving"] and math.hypot(x - d["start"][0], y - d["start"][1]) > self.DRAG_START:
            d["moving"] = True
            self.selected = d["src"]
            feedback()  # picked up
        if d["moving"]:
            self.redraw()

    def _on_release(self, widget: Any, x: float, y: float, **kw: Any) -> None:
        d, self.drag = self.drag, None
        if not d:
            return
        src = d["src"]
        if d["moving"] and src is not None:
            dst, _, _ = self._drop_index(x, y, src)
            new_index = dst - 1 if dst > src else dst
            buttons = lay.move_to(self.buttons, src, new_index)
            self.buttons, self.selected = buttons, new_index
            feedback()  # dropped
            self.redraw()
            run_handler(self.on_change(buttons, new_index))
            return
        self.selected = src
        if src is not None:
            feedback()
        self.redraw()
        run_handler(self.on_change(self.buttons, src))

    def paint(self) -> None:
        self._place()
        moving = self.drag and self.drag.get("moving")
        for p in self.placed:
            if moving and p.index == self.drag["src"]:
                # leave a ghost where it was
                r = p.w / 2 if p.button.kind == lay.KIND_DPAD else lay.corner_radius(p)
                self.p.outline(p.x, p.y, p.w, p.h, r, LINE, 2)
                continue
            if p.button.kind == lay.KIND_DPAD:
                self.p.dpad(p)
            else:
                self.p.button(p)
            if p.index == self.selected and not moving:
                r = p.w / 2 if p.button.kind == lay.KIND_DPAD else lay.corner_radius(p)
                self.p.outline(p.x - 5, p.y - 5, p.w + 10, p.h + 10, r + 5, ACCENT, 3)
        if moving:
            x, y = self.drag["pos"]
            src = self.drag["src"]
            _, near, after = self._drop_index(x, y, src)
            if near is not None:
                if near.button.kind == lay.KIND_DPAD:
                    ly = near.y + near.h + 6 if after else near.y - 6
                    self.p.shape(near.x, ly - 2, near.w, 4, 2, ACCENT)
                else:
                    lx = near.x + near.w + 5 if after else near.x - 5
                    self.p.shape(lx - 2, near.y - 4, 4, near.h + 8, 2, ACCENT)
            orig = next((p for p in self.placed if p.index == src), None)
            if orig is not None:
                ghost = lay.Placed(src, orig.button, x - orig.w / 2, y - orig.h / 2,
                                   orig.w, orig.h)
                if ghost.button.kind == lay.KIND_DPAD:
                    self.p.dpad(ghost)
                else:
                    self.p.button(ghost)
                    self.p.shape(ghost.x, ghost.y, ghost.w, ghost.h,
                                 lay.corner_radius(ghost), PRESS)
        if not self.placed:
            self.p.text("Kumandada tuş yok. '+ Ekle' ile başlayın.", self.width / 2,
                        self.height / 2, 11, MUTED)
