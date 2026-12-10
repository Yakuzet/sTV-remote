"""sTV-remote: a touch-friendly remote for Samsung TVs (Windows / Android).

The remote is drawn on one canvas, so buttons can have any shape, size and
icon, and the whole screen can dim when the TV is off or not connected.
Settings (TV address, pairing, button editor) are ordinary widgets.

Every TV command runs on one background thread, so the UI never freezes and
commands reach the TV in the order they were pressed. A second thread polls
the TV's power state.
"""

from __future__ import annotations

import asyncio
import logging
import math
import os
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from typing import Any, TypeVar

import toga
from toga.constants import Baseline
from toga.fonts import BOLD, SANS_SERIF
from toga.style import Pack

from . import catalog
from . import layout as lay

T = TypeVar("T")

APP_NAME = "sTV-remote"
ICON_DIR = Path(__file__).parent / "resources" / "icons"



def rgba(r: float, g: float, b: float, a: float = 1.0) -> str:
    """Colour string Toga's parser accepts (#rrggbbaa)."""
    return "#" + "".join(f"{max(0, min(255, round(v))):02x}" for v in (r, g, b, a * 255))


# Theme
BG = "#101216"
BUTTON = "#262a31"
DPAD_RING = "#1d2026"
TEXT = "#eef0f3"
MUTED = "#9aa0a6"
DARK_TEXT = "#202124"
ACCENT = "#3d7bfd"
RED = "#e53935"
OK_COLOR = "#34a853"
DIM = rgba(16, 18, 22, 0.78)
DIM_STRONG = rgba(16, 18, 22, 0.9)
PRESS = rgba(255, 255, 255, 0.16)
LIGHT_BACKGROUNDS = {"light", "yellow"}

TOP_BAR = 76.0
BOTTOM_BAR = 40.0
GEAR_R = 22.0

# Connection states
SETUP = "setup"  # no TV chosen or not paired yet
CONNECTING = "connecting"
UNREACHABLE = "unreachable"  # paired, but the TV does not answer and cannot be woken
OFF = "off"  # standby, or not answering but wakeable (MAC known)
ON = "on"

POLL_SECONDS = 3.0
POLL_TIMEOUT = 1.5
EXPECT_SECONDS = 10.0  # trust a power command over the TV's lagging report this long


def _android_multicast_lock() -> Any | None:
    """Android drops multicast (SSDP) packets unless the app holds this lock."""
    try:
        from java import jclass  # type: ignore[import-not-found]  # Chaquopy only
    except ImportError:
        return None
    try:
        context = jclass("android.content.Context")
        activity = jclass("org.beeware.android.MainActivity").singletonThis
        wifi = activity.getApplicationContext().getSystemService(context.WIFI_SERVICE)
        lock = wifi.createMulticastLock("stv-remote")
        lock.setReferenceCounted(False)
        lock.acquire()
        return lock
    except Exception as exc:  # discovery still works on some devices without it
        logging.getLogger(__name__).debug("No multicast lock: %s", exc)
        return None


def _android_chrome(color: str) -> None:
    """Hide Toga's Android title bar and paint the system bars in the app colour."""
    try:
        from java import jclass  # type: ignore[import-not-found]  # Chaquopy only
    except ImportError:
        return
    try:
        activity = jclass("org.beeware.android.MainActivity").singletonThis
        bar = activity.getSupportActionBar()
        if bar is not None:
            bar.hide()
        window = activity.getWindow()
        native = jclass("android.graphics.Color").parseColor(color)
        window.setStatusBarColor(native)
        window.setNavigationBarColor(native)
    except Exception as exc:  # cosmetic only
        logging.getLogger(__name__).debug("No Android chrome change: %s", exc)


def next_state(
    *, host: str | None, paired: bool, info: Any | None, mac: str | None
) -> str:
    """Connection state from the latest probe of the TV (``info`` None = no answer)."""
    if not host or not paired:
        return SETUP
    if info is not None:
        return ON if info.is_on else OFF
    return OFF if mac else UNREACHABLE


def _invert(mapping: dict[str, str]) -> dict[str, str]:
    return {v: k for k, v in mapping.items()}


class STVRemote(toga.App):
    def startup(self) -> None:
        if toga.platform.current_platform == "android":
            # Keep config/token inside the app's private storage.
            os.environ.setdefault("SAMSUNG_TV_CONFIG_DIR", str(self.paths.config))
        logging.getLogger("samsungtvws").setLevel(logging.WARNING)  # it logs tokens

        # Imported after the config dir is set.
        from samsung_tv_controller import config as tvconfig

        self.tvconfig = tvconfig
        self.cfg = tvconfig.load_config()
        self.layout_path = tvconfig.config_dir() / lay.LAYOUT_FILE
        self.buttons = lay.load_layout(self.layout_path, self.cfg.shortcuts)
        self.tv: Any | None = None
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="tv")
        self.poll_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="poll")

        self.state = SETUP if not self._paired() else (OFF if self.cfg.mac else UNREACHABLE)
        self.tv_name = ""
        self.message = ""
        self.message_color = MUTED
        self.message_until = 0.0
        self.expect: tuple[str, float] | None = None  # (state, until) after power commands
        self.pressed: Any = None
        self.phase = 0.0
        self.size = (420.0, 780.0)
        self.placed: list[lay.Placed] = []
        self.connect_box: tuple[float, float, float, float] | None = None
        self.images: dict[str, toga.Image | None] = {}
        self.poll_now = asyncio.Event()

        self.canvas = toga.Canvas(
            style=Pack(flex=1, background_color=BG),
            on_press=self.on_canvas_press,
            on_release=self.on_canvas_release,
            on_resize=self.on_canvas_resize,
        )
        self.remote_view = toga.Box(
            children=[self.canvas], style=Pack(direction="column", flex=1, background_color=BG)
        )
        self.settings_view: toga.Widget | None = None

        self.main_window = toga.MainWindow(title=APP_NAME, size=(420, 780))
        self.main_window.content = self.remote_view
        self.main_window.show()
        if toga.platform.current_platform == "android":
            _android_chrome(BG)
        self.on_exit = self._on_exit
        self.draw()

        self.loop.create_task(self._animate())
        self.loop.create_task(self._poll_loop())

    # ============================================================ helpers
    def _paired(self) -> bool:
        host = self.cfg.host
        if not host:
            return False
        if self.cfg.port == 8001:  # older TVs without token auth
            return True
        try:
            return bool(self.tvconfig.TokenStore().get(host))
        except Exception:
            return False

    def _say(self, text: str, color: str = MUTED, seconds: float = 5.0) -> None:
        self.message, self.message_color = text, color
        self.message_until = time.monotonic() + seconds
        self.draw()

    def _set_state(self, state: str) -> None:
        if state != self.state:
            self.state = state
            self.pressed = None
            self.draw()

    async def _run(self, fn: Callable[[], T]) -> T:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(self.executor, fn)

    def _controller(self) -> Any:
        """Controller for the configured TV. Call on the UI thread only.

        Only the returned controller may be handed to the worker thread;
        touching widgets from there deadlocks WinForms and crashes Android.
        """
        from samsung_tv_controller import TVConfigError, TVController

        host = self.cfg.host
        if not host:
            raise TVConfigError("Önce Ayarlar'dan TV'yi bulun ya da IP girin.")
        if self.tv is None or self.tv.host != host or self.tv.mac != self.cfg.mac:
            if self.tv is not None:
                self.executor.submit(self.tv.close)  # may wait on the network
            self.tv = TVController.from_config(self.cfg)
        return self.tv

    def _save_cfg(self, cfg: Any) -> None:
        self.cfg = cfg
        self.tvconfig.save_config(cfg)

    async def _command(self, label: str, fn: Callable[[Any], Any]) -> bool:
        from samsung_tv_controller import (
            TVConfigError,
            TVError,
            TVPairingError,
            TVUnreachableError,
        )

        try:
            tv = self._controller()  # UI thread
            await self._run(lambda: fn(tv))
        except TVPairingError:
            self._say("Eşleşme gerekli: 'Bağlan'a dokunun", RED)
            self._set_state(SETUP)
        except TVConfigError as exc:
            self._say(str(exc), RED)
        except TVUnreachableError:
            self._say("TV'ye ulaşılamadı", RED)
            self.poll_now.set()
        except (TVError, ValueError) as exc:
            self._say(f"Hata: {exc}", RED)
        else:
            if label:
                self._say(f"✓ {label}", OK_COLOR, 2.0)
            return True
        return False

    # ============================================================ polling
    async def _poll_loop(self) -> None:
        while True:
            try:
                await self._poll()
            except Exception as exc:  # never let the loop die
                logging.getLogger(__name__).debug("Poll failed: %s", exc)
            self.poll_now.clear()
            try:
                await asyncio.wait_for(self.poll_now.wait(), POLL_SECONDS)
            except asyncio.TimeoutError:
                pass

    async def _poll(self) -> None:
        from samsung_tv_controller import discovery

        if self.state == CONNECTING:
            return
        host = self.cfg.host
        paired = self._paired()
        info = None
        if host and paired:
            loop = asyncio.get_running_loop()
            info = await loop.run_in_executor(
                self.poll_executor, lambda: discovery.probe(host, timeout=POLL_TIMEOUT)
            )
        if self.state == CONNECTING or host != self.cfg.host:
            return  # things changed while we waited
        if info is not None and info.name:
            self.tv_name = info.name
        state = next_state(host=host, paired=paired, info=info, mac=self.cfg.mac)
        if self.expect and time.monotonic() < self.expect[1] and state in (ON, OFF):
            if state != self.expect[0]:
                return  # the TV still reports the old state for a few seconds
            self.expect = None
        self._set_state(state)

    async def _animate(self) -> None:
        while True:
            await asyncio.sleep(0.06)
            self.phase += 0.06
            animating = self.state != ON
            message_expired = self.message and time.monotonic() > self.message_until
            if message_expired:
                self.message = ""
            if self.main_window.content is self.remote_view and (animating or message_expired):
                self.draw()

    # ============================================================ drawing
    def _image(self, name: str, dark: bool = False) -> toga.Image | None:
        if not name:
            return None
        path = ICON_DIR / f"{name}.png"
        dark_path = ICON_DIR / "dark" / f"{name}.png"
        if dark and dark_path.exists():
            path = dark_path
        cache_key = str(path)
        if cache_key not in self.images:
            self.images[cache_key] = toga.Image(path) if path.exists() else None
        return self.images[cache_key]

    @staticmethod
    def _font(size: float, bold: bool = False) -> toga.Font:
        return toga.Font(SANS_SERIF, max(6, round(size, 1)), weight=BOLD if bold else "normal")

    def _fill_shape(self, x: float, y: float, w: float, h: float, r: float, color: str) -> None:
        with self.canvas.fill(color=color):
            self.canvas.round_rect(x, y, w, h, min(r, w / 2, h / 2))

    def _circle(self, cx: float, cy: float, r: float, color: str) -> None:
        with self.canvas.fill(color=color):
            self.canvas.arc(cx, cy, r)

    def _text(
        self, text: str, x: float, y: float, size: float, color: str,
        bold: bool = False, align: str = "center",
    ) -> float:
        font = self._font(size, bold)
        width, _ = self.canvas.measure_text(text, font)
        if align == "center":
            x -= width / 2
        elif align == "right":
            x -= width
        with self.canvas.state(fill_style=color):
            self.canvas.fill_text(text, x, y, font=font, baseline=Baseline.MIDDLE)
        return width

    def _layout_frame(self) -> tuple[float, float, float]:
        """Scale and offset that fit the button layout under the top bar."""
        width, height = self.size
        self.placed_raw, total_w, total_h = lay.flow(self.buttons)
        avail_w = max(50.0, width - 32)
        avail_h = max(50.0, height - TOP_BAR - BOTTOM_BAR - 26)
        scale = min(avail_w / max(total_w, 1), avail_h / max(total_h, 1), 1.7)
        dx = (width - total_w * scale) / 2
        dy = TOP_BAR + 18 + max(0.0, (avail_h - 18 - total_h * scale) / 2) * 0.6
        return scale, dx, dy

    def draw(self) -> None:
        c = self.canvas
        # Toga 0.6 has no public "erase drawing" call (Canvas.clear removes children).
        c.root_state.drawing_actions.clear()
        width, height = self.size
        with c.fill(color=BG):
            self.canvas.rect(0, 0, width, height)

        scale, dx, dy = self._layout_frame()
        self.placed = [p.scaled(scale, dx, dy) for p in self.placed_raw]
        for p in self.placed:
            if p.button.kind == lay.KIND_DPAD:
                self._draw_dpad(p)
            else:
                self._draw_button(p)

        if self.state != ON:
            with c.fill(color=DIM if self.state == OFF else DIM_STRONG):
                self.canvas.rect(0, TOP_BAR - 8, width, height)
            if self.state == OFF:
                for p in self.placed:
                    if p.button.kind == lay.KIND_POWER:
                        self._draw_power_blink(p)
        self._draw_top_bar()
        self._draw_message()
        self.connect_box = None
        if self.state in (SETUP, UNREACHABLE, CONNECTING):
            self._draw_connect()

    def _draw_top_bar(self) -> None:
        width, _ = self.size
        self._text(APP_NAME, 20, 28, 15, TEXT, bold=True, align="left")
        sub, color = {
            SETUP: ("Bağlı değil", MUTED),
            CONNECTING: ("Bağlanıyor…", ACCENT),
            UNREACHABLE: ("TV'ye ulaşılamıyor", RED),
            OFF: ("TV kapalı", RED),
            ON: ("Bağlı", OK_COLOR),
        }[self.state]
        name = self.tv_name or self.cfg.host or ""
        self._circle(24, 53, 4, color)
        self._text(f"{sub}{'  ·  ' + name if name and self.state != SETUP else ''}",
                   34, 53, 9, MUTED, align="left")
        gx, gy = width - 20 - GEAR_R, 38
        self._circle(gx, gy, GEAR_R, BUTTON)
        if self.pressed == "gear":
            self._circle(gx, gy, GEAR_R, PRESS)
        icon = self._image("settings")
        if icon:
            s = GEAR_R * 1.1
            c = self.canvas
            c.draw_image(icon, gx - s / 2, gy - s / 2, s, s)

    def _draw_message(self) -> None:
        if not self.message:
            return
        width, height = self.size
        self._text(self.message, width / 2, height - BOTTOM_BAR / 2, 10, self.message_color)

    def _draw_button(self, p: lay.Placed, *, color: str | None = None) -> None:
        b = p.button
        bg = color or lay.COLORS.get(b.color) or BUTTON
        radius = lay.corner_radius(p)
        self._fill_shape(p.x, p.y, p.w, p.h, radius, bg)
        if self.pressed == (p.index, None):
            self._fill_shape(p.x, p.y, p.w, p.h, radius, PRESS)

        dark = b.color in LIGHT_BACKGROUNDS
        fg = DARK_TEXT if dark else TEXT
        icon = self._image(b.icon, dark=dark) if b.style != lay.STYLE_TEXT else None
        label = b.label or b.value
        font_size = p.h * 0.2
        if b.style == lay.STYLE_ICON and icon is not None:
            s = p.h * 0.5
            self.canvas.draw_image(icon, p.cx - s / 2, p.cy - s / 2, s, s)
        elif b.style == lay.STYLE_WIDE and icon is not None:
            s = p.h * 0.5
            tw, _ = self.canvas.measure_text(label, self._font(font_size, True))
            gap = p.h * 0.18
            x = p.cx - (s + gap + tw) / 2
            self.canvas.draw_image(icon, x, p.cy - s / 2, s, s)
            self._text(label, x + s + gap, p.cy, font_size, fg, bold=True, align="left")
        else:  # text only, or the icon file is missing
            size = font_size * (1.15 if len(label) <= 4 else 1.0)
            while size > 6 and self.canvas.measure_text(label, self._font(size, True))[0] > p.w * 0.84:
                size -= 0.5
            self._text(label, p.cx, p.cy, size, fg, bold=True)

    def _draw_power_blink(self, p: lay.Placed) -> None:
        t = (math.sin(self.phase * 4.5) + 1) / 2  # 0..1, ~0.7 s period
        glow = p.h * (0.55 + 0.2 * t)
        self._circle(p.cx, p.cy, glow, rgba(229, 57, 53, 0.12 + 0.25 * t))
        red = int(110 + 119 * t)
        self._draw_button(p, color=rgba(red, 20 + 37 * t, 20 + 33 * t))

    def _draw_dpad(self, p: lay.Placed) -> None:
        r = p.w / 2
        cx, cy = p.cx, p.cy
        self._circle(cx, cy, r, DPAD_RING)
        part = self.pressed[1] if isinstance(self.pressed, tuple) and self.pressed[0] == p.index else None
        arrows = {"KEY_UP": (0, -1, "up"), "KEY_DOWN": (0, 1, "down"),
                  "KEY_LEFT": (-1, 0, "left"), "KEY_RIGHT": (1, 0, "right")}
        for code, (ax, ay, icon_name) in arrows.items():
            px, py = cx + ax * r * 0.68, cy + ay * r * 0.68
            if part == code:
                self._circle(px, py, r * 0.28, PRESS)
            icon = self._image(icon_name)
            if icon:
                s = r * 0.42
                self.canvas.draw_image(icon, px - s / 2, py - s / 2, s, s)
        inner = r * lay.DPAD_CENTER
        self._circle(cx, cy, inner, BUTTON)
        if part == "KEY_ENTER":
            self._circle(cx, cy, inner, PRESS)
        self._text("OK", cx, cy, inner * 0.42, TEXT, bold=True)

    def _draw_connect(self) -> None:
        width, height = self.size
        bob = math.sin(self.phase * 2.2) * 6  # gentle floating motion
        w, h = 210.0, 64.0
        x, y = (width - w) / 2, height / 2 - h / 2 + bob
        self._fill_shape(x + 2, y + 8, w, h, h / 2, rgba(0, 0, 0, 0.45))  # shadow
        busy = self.state == CONNECTING
        self._fill_shape(x, y, w, h, h / 2, "#2b4fd8" if busy else ACCENT)
        if self.pressed == "connect":
            self._fill_shape(x, y, w, h, h / 2, PRESS)
        dots = "." * (1 + int(self.phase * 3) % 3)
        self._text(f"Bağlanıyor{dots}" if busy else "Bağlan", width / 2, y + h / 2, 15, TEXT,
                   bold=True)
        hint = {
            SETUP: "TV'yi ağda bulur ve eşleştirir" if not self.cfg.host
            else f"{self.cfg.host} ile eşleştir",
            UNREACHABLE: "TV açık ve aynı Wi-Fi'da mı?",
            CONNECTING: "",
        }.get(self.state, "")
        if hint:
            self._text(hint, width / 2, y + h + 26, 10, MUTED)
        self.connect_box = (x, y, w, h)

    # ============================================================ touch
    def on_canvas_resize(self, widget: toga.Widget, width: float, height: float, **kw: Any) -> None:
        self.size = (float(width), float(height))
        self.draw()

    def _target(self, x: float, y: float) -> Any:
        width, _ = self.size
        if math.hypot(x - (width - 20 - GEAR_R), y - 38) <= GEAR_R + 6:
            return "gear"
        if self.connect_box:
            bx, by, bw, bh = self.connect_box
            if bx <= x <= bx + bw and by - 10 <= y <= by + bh + 10:
                return "connect"
            return None
        found = lay.hit(self.placed, x, y)
        if found is None:
            return None
        placed, part = found
        if self.state == OFF and placed.button.kind != lay.KIND_POWER:
            return None
        if self.state not in (ON, OFF):
            return None
        return (placed.index, part)

    async def on_canvas_press(self, widget: toga.Widget, x: float, y: float, **kw: Any) -> None:
        target = self._target(x, y)
        self.pressed = target
        self.draw()
        if target == "gear":
            self.show_settings()
        elif target == "connect":
            await self.on_connect()
        elif isinstance(target, tuple):
            await self._press_button(self.buttons[target[0]], target[1])

    def on_canvas_release(self, widget: toga.Widget, x: float, y: float, **kw: Any) -> None:
        if self.pressed is not None:
            self.pressed = None
            self.draw()

    async def _press_button(self, b: lay.RemoteButton, part: str | None) -> None:
        if b.kind == lay.KIND_DPAD and part:
            await self._command("", lambda tv: tv.send_key(part))
        elif b.kind == lay.KIND_KEY:
            await self._command("", lambda tv: tv.send_key(b.value))
        elif b.kind == lay.KIND_APP:
            await self._command(b.label or "Uygulama", lambda tv: tv.launch_app(b.value))
        elif b.kind == lay.KIND_POWER:
            await self._power()

    async def _power(self) -> None:
        if self.state == ON:
            if await self._command("Kapatılıyor", lambda tv: tv.power_off()):
                self.expect = (OFF, time.monotonic() + EXPECT_SECONDS)
                self._set_state(OFF)
        else:
            if await self._command("Açılıyor…", lambda tv: tv.power_on()):
                self.expect = (ON, time.monotonic() + EXPECT_SECONDS * 3)
                self._say("Açılıyor… (birkaç saniye sürebilir)", ACCENT, 8)
        self.poll_now.set()

    # ============================================================ connecting
    async def on_connect(self, widget: Any = None) -> None:
        from samsung_tv_controller import TVController, TVError, discovery, wol

        if self.state == CONNECTING:
            return
        self._set_state(CONNECTING)
        try:
            host = self.cfg.host
            if not host:
                tvs = await self._run(self._discover)
                if not tvs:
                    self._say("Ağda TV bulunamadı. Ayarlar'dan IP girin.", RED, 8)
                    return
                self._use_found_tv(tvs[0])
                host = tvs[0].host
            info = await self._run(lambda: discovery.probe(host, timeout=self.cfg.timeout))
            if info is None:
                self._say(f"{host} yanıt vermedi. TV açık mı?", RED, 8)
                return
            cfg = self.cfg
            if info.token_auth is False:
                cfg = replace(cfg, port=8001)
            if info.mac and not cfg.mac:
                try:
                    cfg = replace(cfg, mac=wol.normalize_mac(info.mac))
                except ValueError:
                    pass
            self._save_cfg(cfg)
            self.tv_name = info.name or ""
            if not self._paired():
                self._say("TV ekranındaki izin isteğini onaylayın (30 sn)", ACCENT, 30)
                if self.tv is not None:
                    await self._run(self.tv.close)
                    self.tv = None
                tv = TVController.from_config(cfg)
                try:
                    await self._run(lambda: tv.pair(timeout=30))
                except TVError as exc:
                    tv.close()
                    self._say(f"Eşleşme başarısız: {exc}", RED, 10)
                    return
                self.tv = tv
            self._say("Bağlandı", OK_COLOR, 3)
        except OSError as exc:
            self._say(f"Bağlantı hatası: {exc}", RED, 8)
        finally:
            self.state = SETUP  # let the poll decide the real state
            self.poll_now.set()
            self.draw()

    @staticmethod
    def _discover() -> list[Any]:
        from samsung_tv_controller import discovery

        lock = _android_multicast_lock()
        try:
            return discovery.discover(timeout=3.0)
        finally:
            if lock is not None:
                lock.release()

    def _use_found_tv(self, found: Any) -> None:
        from samsung_tv_controller import wol

        mac = None
        if found.mac:
            try:
                mac = wol.normalize_mac(found.mac)
            except ValueError:
                pass
        cfg = replace(self.cfg, host=found.host, mac=mac or self.cfg.mac)
        if found.token_auth is False:
            cfg = replace(cfg, port=8001)
        self._save_cfg(cfg)
        self.tv_name = found.name or ""

    # ============================================================ settings
    def show_settings(self) -> None:
        self.pressed = None
        self.settings_view = self._build_settings()
        self.main_window.content = self.settings_view

    def show_remote(self, widget: Any = None) -> None:
        self.editing = None
        self.main_window.content = self.remote_view
        self.poll_now.set()
        self.draw()

    @staticmethod
    def _row(*children: toga.Widget, margin_bottom: int = 6) -> toga.Box:
        return toga.Box(children=list(children),
                        style=Pack(direction="row", margin_bottom=margin_bottom))

    @staticmethod
    def _btn(text: str, handler: Callable[..., Any], *, flex: int = 1,
             width: int | None = None) -> toga.Button:
        style = Pack(flex=flex, height=40, margin=2, font_size=11)
        if width:
            style.width = width
        return toga.Button(text, on_press=handler, style=style)

    @staticmethod
    def _heading(text: str) -> toga.Label:
        return toga.Label(text, style=Pack(font_size=13, font_weight="bold", margin=(14, 2, 4, 2)))

    @staticmethod
    def _hint(text: str) -> toga.Label:
        return toga.Label(text, style=Pack(font_size=9, margin=(0, 2, 6, 2), color="#5f6368"))

    def _build_settings(self) -> toga.Widget:
        self.editing: int | None = None  # index being edited, len(buttons) = new
        self.tv_apps: dict[str, str] = {}
        self.settings_status = toga.Label("", style=Pack(font_size=10, margin=(4, 2)))

        self.host_input = toga.TextInput(value=self.cfg.host or "",
                                         placeholder="TV IP (ör. 192.168.1.50)",
                                         style=Pack(flex=1, margin=2))
        self.mac_input = toga.TextInput(value=self.cfg.mac or "",
                                        placeholder="MAC (kapalıyken açmak için)",
                                        style=Pack(flex=1, margin=2))
        self.list_box = toga.Box(style=Pack(direction="column"))
        self.editor = self._build_editor()

        content = toga.Box(
            children=[
                self._row(self._btn("← Kumanda", self.show_remote, flex=0, width=120),
                          toga.Label(f"Ayarlar  v{self.version or ''}", style=Pack(flex=1, font_size=15,
                                                           font_weight="bold", margin=(8, 10)))),
                self.settings_status,
                self._heading("Televizyon"),
                self._row(self.host_input, self._btn("Bul", self.on_discover, flex=0, width=70)),
                self._row(self.mac_input),
                self._row(self._btn("Kaydet", self.on_save_tv),
                          self._btn("Eşleştir", self.on_pair),
                          self._btn("Bilgi", self.on_info)),
                self._hint("MAC adresi eşleşirken otomatik alınır.\n"
                           "TV kapalıyken açabilmek için TV'de şunu açın:"),
                self._hint("Ayarlar → Genel → Ağ → Uzman Ayarları → Mobil ile Aç"),
                self._heading("Tuşlar"),
                self._hint("↑ ↓ sırayı değiştirir, ✎ işlevi, simgeyi, şekli ve boyutu\n"
                           "düzenler. 'Satır sonu' sonraki tuşları alt satıra iter."),
                self.list_box,
                self._row(self._btn("+ Tuş ekle", self.on_add_button),
                          self._btn("+ Satır sonu", self.on_add_break)),
                self._row(self._btn("Varsayılan düzene dön", self.on_reset_layout)),
                *self._widget_help(),
            ],
            style=Pack(direction="column", margin=10),
        )
        self._render_list()
        return toga.ScrollContainer(content=content, horizontal=False, style=Pack(flex=1))

    def _widget_help(self) -> list[toga.Widget]:
        if toga.platform.current_platform != "android":
            return []
        return [
            self._heading("Ana ekran widget'ı"),
            self._hint("Ana ekranda boş bir yere uzun basın → Widget'lar →\n"
                       "sTV-remote. 1x1 tek tuş, 2x2 dört tuş gösterir; eklerken\n"
                       "hangi tuşların görüneceğini seçersiniz. Değiştirmek için\n"
                       "widget'a uzun basıp 'Yeniden yapılandır'ı seçin."),
        ]

    def _settings_say(self, text: str, color: str = "#202124") -> None:
        self.settings_status.text = text
        self.settings_status.style.color = color

    # ---------------------------------------------------------- list
    def _render_list(self) -> None:
        for child in list(self.list_box.children):
            self.list_box.remove(child)
        n = len(self.buttons)
        for i, b in enumerate(self.buttons):
            summary = self._summary(b)
            row = self._row(
                toga.Label(f"{b.title}\n{summary}" if summary else b.title,
                           style=Pack(flex=1, margin=(4, 4), font_size=10)),
                self._btn("↑", self._move_handler(i, -1), flex=0, width=38),
                self._btn("↓", self._move_handler(i, 1), flex=0, width=38),
                self._btn("✎", self._edit_handler(i), flex=0, width=38),
                self._btn("✕", self._remove_handler(i), flex=0, width=38),
                margin_bottom=2,
            )
            row.style.background_color = "#e8f0fe" if self.editing == i else "transparent"
            self.list_box.add(row)
            if self.editing == i:
                self.list_box.add(self.editor)
        if self.editing == n:
            self.list_box.add(self.editor)

    @staticmethod
    def _summary(b: lay.RemoteButton) -> str:
        if b.kind in (lay.KIND_BREAK, lay.KIND_DPAD):
            return ""
        what = {lay.KIND_KEY: "tuş", lay.KIND_APP: "uygulama", lay.KIND_POWER: "güç"}[b.kind]
        look = {lay.STYLE_ICON: "simge", lay.STYLE_WIDE: "geniş", lay.STYLE_TEXT: "yazı"}[b.style]
        shape = {lay.SHAPE_CIRCLE: "yuvarlak", lay.SHAPE_ROUNDED: "yuv. kare",
                 lay.SHAPE_SQUARE: "kare"}[b.shape]
        return f"{what} · {look} · {shape} · {catalog.SIZE_LABELS[b.size].lower()}"

    def _save_layout(self, buttons: list[lay.RemoteButton]) -> None:
        lay.save_layout(self.layout_path, buttons)
        self.buttons = buttons
        self._render_list()

    def _move_handler(self, index: int, offset: int) -> Callable[..., Any]:
        def handler(widget: toga.Widget) -> None:
            self.editing = None
            self._save_layout(lay.move(self.buttons, index, offset))

        return handler

    def _remove_handler(self, index: int) -> Callable[..., Any]:
        async def handler(widget: toga.Widget) -> None:
            b = self.buttons[index]
            ok = await self.main_window.dialog(
                toga.ConfirmDialog("Tuşu sil", f"'{b.title}' silinsin mi?"))
            if ok:
                self.editing = None
                self._save_layout(self.buttons[:index] + self.buttons[index + 1:])
                self._settings_say(f"'{b.title}' silindi")

        return handler

    def _edit_handler(self, index: int) -> Callable[..., Any]:
        def handler(widget: toga.Widget) -> None:
            b = self.buttons[index]
            if b.kind == lay.KIND_BREAK:
                self._settings_say("Satır sonunun ayarı yok; taşıyabilir ya da silebilirsiniz.")
                return
            self.editing = index
            self._load_editor(b)
            self._render_list()

        return handler

    def on_add_button(self, widget: toga.Widget) -> None:
        self.editing = len(self.buttons)
        self._load_editor(lay.RemoteButton(lay.KIND_KEY, "KEY_SOURCE", "Kaynak", "source"))
        self._render_list()

    def on_add_break(self, widget: toga.Widget) -> None:
        self.editing = None
        self._save_layout(self.buttons + [lay.BREAK])
        self._settings_say("Satır sonu en alta eklendi; ↑ ile yerine taşıyın.")

    async def on_reset_layout(self, widget: toga.Widget) -> None:
        ok = await self.main_window.dialog(
            toga.ConfirmDialog("Varsayılan düzen", "Tüm tuşlar varsayılan düzene dönsün mü?"))
        if ok:
            self.editing = None
            self._save_layout(lay.default_layout())

    # ---------------------------------------------------------- editor
    def _build_editor(self) -> toga.Box:
        def sel(items: list[str], on_change: Callable[..., Any] | None = None) -> toga.Selection:
            return toga.Selection(items=items, on_change=on_change, style=Pack(flex=1, margin=2))

        def field(label: str, widget: toga.Widget) -> toga.Box:
            return self._row(toga.Label(label, style=Pack(width=90, margin=(8, 4), font_size=10)),
                             widget, margin_bottom=2)

        self.kind_sel = sel(list(catalog.KIND_LABELS.values()), self.on_kind_change)
        self.value_sel = sel([], self.on_value_change)
        self.app_id_input = toga.TextInput(placeholder="veya uygulama ID'si",
                                           style=Pack(flex=1, margin=2))
        self.fetch_btn = self._btn("TV'den uygulamaları getir", self.on_fetch_apps)
        self.label_input = toga.TextInput(placeholder="Tuşta görünecek ad",
                                          style=Pack(flex=1, margin=2))
        self.icon_sel = sel(list(catalog.ICONS.values()))
        self.style_sel = sel(list(catalog.STYLE_LABELS.values()))
        self.shape_sel = sel(list(catalog.SHAPE_LABELS.values()))
        self.size_sel = sel(list(catalog.SIZE_LABELS.values()))
        self.color_sel = sel(list(catalog.COLOR_LABELS.values()))
        self.value_row = field("İşlev", self.value_sel)
        self.app_row = self._row(self.app_id_input, self.fetch_btn, margin_bottom=2)
        self.look_rows = toga.Box(
            children=[
                field("Ad", self.label_input),
                field("Simge", self.icon_sel),
                field("Görünüm", self.style_sel),
                field("Şekil", self.shape_sel),
                field("Boyut", self.size_sel),
                field("Renk", self.color_sel),
            ],
            style=Pack(direction="column"),
        )
        self._auto = ("", "")  # (label, icon) last filled in automatically
        return toga.Box(
            children=[
                field("Tür", self.kind_sel),
                self.value_row,
                self.app_row,
                self.look_rows,
                self._row(self._btn("Kaydet", self.on_editor_save),
                          self._btn("İptal", self.on_editor_cancel)),
            ],
            style=Pack(direction="column", margin=(4, 6, 10, 6), background_color="#f1f3f4"),
        )

    def _value_options(self) -> dict[str, str]:
        """Label -> value for the current kind."""
        kind = _invert(catalog.KIND_LABELS).get(str(self.kind_sel.value), lay.KIND_KEY)
        if kind == lay.KIND_KEY:
            return {label: code for code, (label, _) in catalog.KEYS.items()}
        if kind == lay.KIND_APP:
            options = {label: app_id for app_id, (label, _) in catalog.APPS.items()}
            options.update(self.tv_apps)
            return options
        return {}

    def _load_editor(self, b: lay.RemoteButton) -> None:
        self.kind_sel.value = catalog.KIND_LABELS.get(b.kind, catalog.KIND_LABELS[lay.KIND_KEY])
        self.on_kind_change(self.kind_sel, keep_value=True)
        options = _invert(self._value_options())
        self.app_id_input.value = ""
        if b.value in options:
            self.value_sel.value = options[b.value]
        elif b.kind == lay.KIND_APP:
            self.app_id_input.value = b.value
        self.label_input.value = b.label
        self.icon_sel.value = catalog.ICONS.get(b.icon, catalog.ICONS[""])
        self.style_sel.value = catalog.STYLE_LABELS[b.style]
        self.shape_sel.value = catalog.SHAPE_LABELS[b.shape]
        self.size_sel.value = catalog.SIZE_LABELS[b.size]
        self.color_sel.value = catalog.COLOR_LABELS.get(b.color, catalog.COLOR_LABELS[""])
        self._auto = (b.label, b.icon)

    def on_kind_change(self, widget: toga.Widget, keep_value: bool = False) -> None:
        kind = _invert(catalog.KIND_LABELS).get(str(self.kind_sel.value), lay.KIND_KEY)
        options = list(self._value_options())
        self.value_sel.items = options
        self.value_row.style.display = "pack" if options else "none"
        is_app = kind == lay.KIND_APP
        self.app_row.style.display = "pack" if is_app else "none"
        self.look_rows.style.display = "none" if kind == lay.KIND_DPAD else "pack"
        if not keep_value:
            if kind == lay.KIND_POWER:
                self._autofill("Güç", "power")
            self.on_value_change(self.value_sel)

    def on_value_change(self, widget: toga.Widget) -> None:
        value = self._value_options().get(str(self.value_sel.value or ""), "")
        if value in catalog.KEYS:
            self._autofill(*catalog.KEYS[value])
        elif value in catalog.APPS:
            self._autofill(*catalog.APPS[value])
        elif value:
            label = next((k for k, v in self.tv_apps.items() if v == value), "")
            self._autofill(label, "apps")

    def _autofill(self, label: str, icon: str) -> None:
        """Suggest a name and icon unless the user already changed them."""
        auto_label, auto_icon = self._auto
        current_icon = _invert(catalog.ICONS).get(str(self.icon_sel.value), "")
        if (self.label_input.value or "") in ("", auto_label):
            self.label_input.value = label.split(" (")[0][: lay.MAX_LABEL]
        if current_icon in ("", auto_icon):
            self.icon_sel.value = catalog.ICONS.get(icon, catalog.ICONS[""])
        self._auto = (str(self.label_input.value), icon)

    def _editor_button(self) -> lay.RemoteButton:
        kind = _invert(catalog.KIND_LABELS)[str(self.kind_sel.value)]
        value = ""
        if kind in (lay.KIND_KEY, lay.KIND_APP):
            value = self._value_options().get(str(self.value_sel.value or ""), "")
            if kind == lay.KIND_APP and (self.app_id_input.value or "").strip():
                value = self.app_id_input.value.strip()
        if kind == lay.KIND_DPAD:
            return lay.RemoteButton(lay.KIND_DPAD)
        return lay.RemoteButton(
            kind,
            value,
            (self.label_input.value or "").strip(),
            _invert(catalog.ICONS).get(str(self.icon_sel.value), ""),
            _invert(catalog.STYLE_LABELS)[str(self.style_sel.value)],
            _invert(catalog.SHAPE_LABELS)[str(self.shape_sel.value)],
            _invert(catalog.SIZE_LABELS)[str(self.size_sel.value)],
            _invert(catalog.COLOR_LABELS)[str(self.color_sel.value)],
        ).validate()

    def on_editor_save(self, widget: toga.Widget) -> None:
        if self.editing is None:
            return
        try:
            new = self._editor_button()
        except ValueError as exc:
            self._settings_say(str(exc), RED)
            return
        items = list(self.buttons)
        if self.editing >= len(items):
            items.append(new)
        else:
            items[self.editing] = new
        self.editing = None
        self._save_layout(items)
        self._settings_say(f"'{new.title}' kaydedildi", OK_COLOR)

    def on_editor_cancel(self, widget: toga.Widget) -> None:
        self.editing = None
        self._render_list()

    async def on_fetch_apps(self, widget: toga.Widget) -> None:
        from samsung_tv_controller import TVError

        self._settings_say("TV'deki uygulamalar alınıyor…")
        try:
            tv = self._controller()
            apps = await self._run(tv.app_list)
        except TVError as exc:
            self._settings_say(f"Uygulama listesi alınamadı: {exc}", RED)
            return
        if not apps:
            self._settings_say("TV uygulama listesini vermedi; ID'yi elle girebilirsiniz.", RED)
            return
        self.tv_apps = {a.name: a.app_id
                        for a in sorted(apps, key=lambda a: a.name.lower()) if a.name}
        self.on_kind_change(self.kind_sel)
        self._settings_say(f"{len(self.tv_apps)} uygulama bulundu", OK_COLOR)

    # ---------------------------------------------------------- TV section
    def _apply_tv_inputs(self) -> bool:
        from samsung_tv_controller import wol

        host = (self.host_input.value or "").strip() or None
        mac_text = (self.mac_input.value or "").strip()
        try:
            mac = wol.normalize_mac(mac_text) if mac_text else None
        except ValueError:
            self._settings_say("MAC adresi geçersiz (ör. AA:BB:CC:DD:EE:FF)", RED)
            return False
        if host != self.cfg.host:
            self.tv_name = ""
        self._save_cfg(replace(self.cfg, host=host, mac=mac))
        return True

    def on_save_tv(self, widget: toga.Widget) -> None:
        if self._apply_tv_inputs():
            self._settings_say("Kaydedildi", OK_COLOR)
            self.poll_now.set()

    async def on_discover(self, widget: toga.Widget) -> None:
        self._settings_say("Ağda TV aranıyor…")
        try:
            tvs = await self._run(self._discover)
        except OSError as exc:
            self._settings_say(f"Arama başarısız: {exc}", RED)
            return
        if not tvs:
            self._settings_say("TV bulunamadı. IP adresini elle yazın.", RED)
            return
        self._use_found_tv(tvs[0])
        self.host_input.value = self.cfg.host or ""
        self.mac_input.value = self.cfg.mac or ""
        first = tvs[0]
        self._settings_say(f"Bulundu: {first.name or first.host} ({first.model or '?'})", OK_COLOR)
        if len(tvs) > 1:
            others = "\n".join(f"• {t.host}  {t.model or ''}  {t.name or ''}" for t in tvs)
            await self.main_window.dialog(toga.InfoDialog(
                "Birden fazla TV bulundu",
                f"İlki seçildi. Başka birini kullanmak için IP'sini yazın:\n\n{others}"))

    async def on_pair(self, widget: toga.Widget) -> None:
        if not self._apply_tv_inputs():
            return
        if not self.cfg.host:
            self._settings_say("Önce IP girin ya da 'Bul'a dokunun.", RED)
            return
        # Forget the old token so the TV asks once and issues a fresh one.
        try:
            self.tvconfig.TokenStore().delete(self.cfg.host)
        except Exception:
            pass
        self.show_remote()
        await self.on_connect()

    async def on_info(self, widget: toga.Widget) -> None:
        from samsung_tv_controller import TVError

        try:
            tv = self._controller()
            info = await self._run(tv.info)
        except TVError as exc:
            self._settings_say(f"Hata: {exc}", RED)
            return
        lines = [
            f"Ad: {info.name or '?'}",
            f"Model: {info.model or '?'}",
            f"IP: {info.host}",
            f"MAC: {info.mac or '?'}",
            f"Güç: {info.power_state or '?'}",
            f"Çözünürlük: {info.resolution or '?'}",
        ]
        await self.main_window.dialog(toga.InfoDialog("TV bilgisi", "\n".join(lines)))

    def _on_exit(self, app: toga.App, **kwargs: Any) -> bool:
        if self.tv is not None:
            self.tv.close()
        self.executor.shutdown(wait=False, cancel_futures=True)
        self.poll_executor.shutdown(wait=False, cancel_futures=True)
        return True


def main() -> STVRemote:
    return STVRemote(APP_NAME, "io.github.stvremote.stv_remote")


def run() -> None:
    """Entry point for the `stv-remote` script."""
    main().main_loop()
