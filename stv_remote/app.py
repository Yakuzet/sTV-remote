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
from typing import Any, TypeVar

import toga
from toga.style import Pack

from . import layout as lay
from . import prefs as ui_prefs
from . import ui
from .haptics import Haptics
from .settings_ui import Settings
from .ui import ACCENT, BG, BUTTON, MUTED, OK_COLOR, PRESS, RED, TEXT, Painter, rgba

T = TypeVar("T")

APP_NAME = "sTV-remote"
DIM = rgba(16, 18, 22, 0.78)
DIM_STRONG = rgba(16, 18, 22, 0.9)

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
        self.prefs_path = tvconfig.config_dir() / ui_prefs.PREFS_FILE
        self.prefs = ui_prefs.load(self.prefs_path)
        self.haptics = Haptics(self.prefs.haptics)
        ui.set_feedback(self.haptics.tick)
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
        self.paint = Painter(self.canvas)
        self.settings = Settings(self)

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
    def _fill_shape(self, x: float, y: float, w: float, h: float, r: float, color: str) -> None:
        self.paint.shape(x, y, w, h, r, color)

    def _circle(self, cx: float, cy: float, r: float, color: str) -> None:
        self.paint.circle(cx, cy, r, color)

    def _text(
        self, text: str, x: float, y: float, size: float, color: str,
        bold: bool = False, align: str = "center",
    ) -> float:
        return self.paint.text(text, x, y, size, color, bold=bold, align=align)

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

    def status(self) -> tuple[str, str]:
        """Connection line shown under the title, and its colour."""
        sub, color = {
            SETUP: ("Bağlı değil", MUTED),
            CONNECTING: ("Bağlanıyor…", ACCENT),
            UNREACHABLE: ("TV'ye ulaşılamıyor", RED),
            OFF: ("TV kapalı", RED),
            ON: ("Bağlı", OK_COLOR),
        }[self.state]
        name = self.tv_name or self.cfg.host or ""
        return (f"{sub}  ·  {name}" if name and self.state != SETUP else sub), color

    def draw(self) -> None:
        c = self.canvas
        width, height = self.size
        self.paint.clear(width, height, BG)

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
        text, color = self.status()
        self._circle(24, 53, 4, color)
        self._text(text, 34, 53, 9, MUTED, align="left")
        gx, gy = width - 20 - GEAR_R, 38
        self._circle(gx, gy, GEAR_R, BUTTON)
        if self.pressed == "gear":
            self._circle(gx, gy, GEAR_R, PRESS)
        self.paint.icon("settings", gx, gy, GEAR_R * 1.1)

    def _draw_message(self) -> None:
        if not self.message:
            return
        width, height = self.size
        self._text(self.message, width / 2, height - BOTTOM_BAR / 2, 10, self.message_color)

    def _draw_button(self, p: lay.Placed, *, color: str | None = None) -> None:
        self.paint.button(p, pressed=self.pressed == (p.index, None), color=color)

    def _draw_power_blink(self, p: lay.Placed) -> None:
        t = (math.sin(self.phase * 4.5) + 1) / 2  # 0..1, ~0.7 s period
        glow = p.h * (0.55 + 0.2 * t)
        self._circle(p.cx, p.cy, glow, rgba(229, 57, 53, 0.12 + 0.25 * t))
        red = int(110 + 119 * t)
        self._draw_button(p, color=rgba(red, 20 + 37 * t, 20 + 33 * t))

    def _draw_dpad(self, p: lay.Placed) -> None:
        part = self.pressed[1] if isinstance(self.pressed, tuple) and self.pressed[0] == p.index else None
        self.paint.dpad(p, part)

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
        if target is not None:
            self.haptics.tick()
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
        self.settings.show_home()

    def show_remote(self, widget: Any = None) -> None:
        self.main_window.content = self.remote_view
        self.poll_now.set()
        self.draw()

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
