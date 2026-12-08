"""sTV-remote: a touch-friendly remote for Samsung TVs (Windows / Android).

The UI is a thin layer over :class:`samsung_tv_controller.TVController`.
Every network call runs on one background thread, so the UI never freezes
and commands reach the TV in the order they were pressed.
"""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from typing import Any, TypeVar

import toga
from toga.style import Pack

T = TypeVar("T")

APP_NAME = "sTV-remote"
ACCENT = "#1428a0"  # Samsung-ish blue
DANGER = "#c62828"
OK_COLOR = "#2e7d32"

KIND_LABEL_APP = "Uygulama"
KIND_LABEL_INPUT = "Giriş (HDMI/TV)"
KIND_LABEL_KEY = "Kumanda tuşu"
KIND_LABELS = (KIND_LABEL_APP, KIND_LABEL_INPUT, KIND_LABEL_KEY)

# Choice label -> value. Apps resolve through samsung_tv_controller.keys.APPS.
KNOWN_APPS: dict[str, str] = {
    "Netflix": "netflix",
    "YouTube": "youtube",
    "Prime Video": "prime",
    "Disney+": "disney",
    "Spotify": "spotify",
    "Apple TV": "appletv",
    "Plex": "plex",
    "İnternet (tarayıcı)": "browser",
}
INPUT_OPTIONS: dict[str, str] = {
    "HDMI 1": "KEY_HDMI1",
    "HDMI 2": "KEY_HDMI2",
    "HDMI 3": "KEY_HDMI3",
    "HDMI 4": "KEY_HDMI4",
    "HDMI (sırayla)": "KEY_HDMI",
    "TV (anten/kablo)": "KEY_TV",
    "Kaynak menüsü": "KEY_SOURCE",
}
SOURCE_KEYS = frozenset(INPUT_OPTIONS.values())
KEY_OPTIONS: dict[str, str] = {
    "Rehber (KEY_GUIDE)": "KEY_GUIDE",
    "Kanal listesi (KEY_CH_LIST)": "KEY_CH_LIST",
    "Önceki kanal (KEY_PRECH)": "KEY_PRECH",
    "Oynat (KEY_PLAY)": "KEY_PLAY",
    "Duraklat (KEY_PAUSE)": "KEY_PAUSE",
    "Durdur (KEY_STOP)": "KEY_STOP",
    "Çıkış (KEY_EXIT)": "KEY_EXIT",
    "Araçlar (KEY_TOOLS)": "KEY_TOOLS",
    "Bilgi (KEY_INFO)": "KEY_INFO",
    "Kırmızı (KEY_RED)": "KEY_RED",
    "Yeşil (KEY_GREEN)": "KEY_GREEN",
    "Sarı (KEY_YELLOW)": "KEY_YELLOW",
    "Mavi (KEY_BLUE)": "KEY_BLUE",
}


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
        self.tv: Any | None = None
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="tv")

        self.host_input = toga.TextInput(
            value=self.cfg.host or "",
            placeholder="TV IP (ör. 192.168.1.50)",
            on_confirm=self.on_host_confirm,
            style=Pack(flex=1, margin_right=4),
        )
        self.status = toga.Label(
            "Hazır" if self.cfg.host else "TV'yi bulmak için 'Bul'a dokunun",
            style=Pack(margin=(4, 2), font_size=10),
        )

        self._build_shortcut_widgets()

        content = toga.Box(
            children=[
                self._row(
                    self.host_input,
                    self._button("Bul", self.on_discover, flex=0, width=70),
                    self._button("Eşleştir", self.on_pair, flex=0, width=90),
                ),
                self.status,
                self._row(
                    self._button("⏻ Güç", self.key_action("KEY_POWER"), color=DANGER),
                    self._button("Aç (WoL)", self.on_power_on),
                    self._button("🔇 Sessiz", self.key_action("KEY_MUTE")),
                ),
                self._row(
                    self._button("Ses −", self.key_action("KEY_VOLDOWN")),
                    self._button("Ses +", self.key_action("KEY_VOLUP")),
                    self._button("Kanal −", self.key_action("KEY_CHDOWN")),
                    self._button("Kanal +", self.key_action("KEY_CHUP")),
                ),
                self._dpad(),
                self._row(
                    self._button("↩ Geri", self.key_action("KEY_RETURN")),
                    self._button("⌂ Ana", self.key_action("KEY_HOME")),
                    self._button("☰ Menü", self.key_action("KEY_MENU")),
                    self._button("Kaynak", self.key_action("KEY_SOURCE")),
                ),
                self._row(
                    toga.Label(
                        "Kısayollar",
                        style=Pack(flex=1, font_size=12, font_weight="bold", margin=(14, 4)),
                    ),
                    self._button("Bilgi", self.on_info, flex=0, width=80),
                    self.edit_button,
                ),
                self.shortcut_box,
                self.editor_box,
            ],
            style=Pack(direction="column", margin=8),
        )
        self._render_shortcuts()

        self.main_window = toga.MainWindow(title=APP_NAME, size=(420, 760))
        self.main_window.content = toga.ScrollContainer(content=content, horizontal=False)
        self.main_window.show()
        self.on_exit = self._on_exit

    # -------------------------------------------------------------- widgets
    @staticmethod
    def _row(*children: toga.Widget) -> toga.Box:
        return toga.Box(children=list(children), style=Pack(direction="row", margin_bottom=4))

    @staticmethod
    def _button(
        text: str,
        handler: Callable[..., Any],
        *,
        flex: int = 1,
        width: int | None = None,
        color: str | None = None,
    ) -> toga.Button:
        style = Pack(flex=flex, height=52, margin=2, font_size=12)
        if width:
            style.width = width
        if color:
            style.color = color
        return toga.Button(text, on_press=handler, style=style)

    def _dpad(self) -> toga.Box:
        def spacer() -> toga.Box:
            return toga.Box(style=Pack(flex=1, margin=2))

        return toga.Box(
            children=[
                self._row(spacer(), self._button("▲", self.key_action("KEY_UP")), spacer()),
                self._row(
                    self._button("◀", self.key_action("KEY_LEFT")),
                    self._button("OK", self.key_action("KEY_ENTER"), color=ACCENT),
                    self._button("▶", self.key_action("KEY_RIGHT")),
                ),
                self._row(spacer(), self._button("▼", self.key_action("KEY_DOWN")), spacer()),
            ],
            style=Pack(direction="column", margin=(6, 24)),
        )

    def _set_status(self, text: str, color: str | None = None) -> None:
        self.status.text = text
        self.status.style.color = color or "#444444"

    async def _alert(self, title: str, message: str) -> None:
        await self.main_window.dialog(toga.InfoDialog(title, message))

    # ------------------------------------------------------------ plumbing
    async def _run(self, fn: Callable[[], T]) -> T:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(self.executor, fn)

    def _host(self) -> str:
        return (self.host_input.value or "").strip()

    def _controller(self) -> Any:
        """Return a controller for the host in the text box (rebuilt if it changed)."""
        from samsung_tv_controller import TVConfigError, TVController

        host = self._host()
        if not host:
            raise TVConfigError("Önce TV'nin IP adresini girin ya da 'Bul'a dokunun.")
        if self.tv is None or self.tv.host != host:
            if self.tv is not None:
                self.tv.close()
            if host != self.cfg.host:
                self.cfg = replace(self.cfg, host=host)
                self.tvconfig.save_config(self.cfg)
            self.tv = TVController.from_config(self.cfg)
        return self.tv

    async def _command(self, label: str, fn: Callable[[Any], Any]) -> None:
        from samsung_tv_controller import (
            TVConfigError,
            TVError,
            TVPairingError,
            TVUnreachableError,
        )

        try:
            await self._run(lambda: fn(self._controller()))
            self._set_status(f"✓ {label}", OK_COLOR)
        except TVPairingError as exc:
            self._set_status("Eşleşme gerekli", DANGER)
            await self._alert("Eşleşme gerekli", f"{exc}\n\n'Eşleştir' düğmesine dokunun.")
        except TVConfigError as exc:
            self._set_status(str(exc), DANGER)
        except TVUnreachableError:
            self._set_status("TV'ye ulaşılamadı: kapalı mı, aynı Wi-Fi'da mı?", DANGER)
        except TVError as exc:
            self._set_status(f"Hata: {exc}", DANGER)
        except ValueError as exc:
            self._set_status(f"Hata: {exc}", DANGER)

    def key_action(self, key: str) -> Callable[..., Any]:
        async def handler(widget: toga.Widget) -> None:
            await self._command(widget.text, lambda tv: tv.send_key(key))

        return handler

    # ------------------------------------------------------------ shortcuts
    def _build_shortcut_widgets(self) -> None:
        """Shortcut grid plus the (initially hidden) add/remove/reorder editor."""
        self.tv_apps: dict[str, str] = {}  # name -> app ID, filled by "TV'den getir"
        self._auto_name = ""
        self.edit_button = self._button("Düzenle", self.on_toggle_editor, flex=0, width=100)
        self.shortcut_box = toga.Box(style=Pack(direction="column"))
        self.edit_list = toga.Box(style=Pack(direction="column"))

        self.new_name = toga.TextInput(placeholder="Ad (ör. Xbox)", style=Pack(flex=1, margin=2))
        self.new_kind = toga.Selection(
            items=list(KIND_LABELS), on_change=self.on_kind_change, style=Pack(flex=1, margin=2)
        )
        self.new_value = toga.Selection(
            items=[], on_change=self.on_value_change, style=Pack(flex=1, margin=2)
        )
        self.new_app_id = toga.TextInput(
            placeholder="veya uygulama ID'si (isteğe bağlı)", style=Pack(flex=1, margin=2)
        )
        self.fetch_button = self._button("TV'den uygulamaları getir", self.on_fetch_apps)

        self.editor_box = toga.Box(
            children=[
                toga.Label(
                    "Mevcut kısayollar (↑ öne al, ✕ sil)",
                    style=Pack(font_size=10, margin=(6, 2)),
                ),
                self.edit_list,
                toga.Label(
                    "Yeni kısayol", style=Pack(font_size=11, font_weight="bold", margin=(10, 2, 0, 2))
                ),
                toga.Label(
                    "Xbox, Nintendo vb.: Giriş → bağlı olduğu HDMI",
                    style=Pack(font_size=10, margin=(2, 2)),
                ),
                self._row(self.new_name),
                self._row(self.new_kind, self.new_value),
                self._row(self.new_app_id),
                self._row(
                    self.fetch_button,
                    self._button("+ Ekle", self.on_add_shortcut, color=OK_COLOR),
                ),
                self._row(self._button("Varsayılanlara dön", self.on_reset_shortcuts)),
            ],
            style=Pack(direction="column", margin=(6, 0), display="none"),
        )
        self.on_kind_change(self.new_kind)

    def _shortcuts(self) -> list[Any]:
        return self.cfg.get_shortcuts()

    def _save_shortcuts(self, items: list[Any]) -> None:
        self.cfg = self.cfg.with_shortcuts(items)
        self.tvconfig.save_config(self.cfg)
        self._render_shortcuts()

    @staticmethod
    def _clear(box: toga.Box) -> None:
        for child in list(box.children):
            box.remove(child)

    def _render_shortcuts(self) -> None:
        from samsung_tv_controller import shortcuts

        items = self._shortcuts()
        self._clear(self.shortcut_box)
        if not items:
            self.shortcut_box.add(
                toga.Label("Kısayol yok. 'Düzenle' ile ekleyin.", style=Pack(margin=6))
            )
        for start in range(0, len(items), 3):
            row = [self._button(sc.label, self.shortcut_action(sc)) for sc in items[start : start + 3]]
            while len(row) < 3:  # keep button widths equal on the last row
                row.append(toga.Box(style=Pack(flex=1, margin=2)))
            self.shortcut_box.add(self._row(*row))

        self._clear(self.edit_list)
        for sc in items:
            kind = "uygulama" if sc.kind == shortcuts.KIND_APP else (
                "giriş" if sc.value in SOURCE_KEYS else "tuş"
            )
            self.edit_list.add(
                self._row(
                    toga.Label(f"{sc.label}  ·  {kind}", style=Pack(flex=1, margin=(14, 4))),
                    self._button("↑", self.move_action(sc.label), flex=0, width=52),
                    self._button("✕", self.remove_action(sc.label), flex=0, width=52, color=DANGER),
                )
            )

    def shortcut_action(self, sc: Any) -> Callable[..., Any]:
        from samsung_tv_controller import shortcuts

        async def handler(widget: toga.Widget) -> None:
            await self._command(sc.label, lambda tv: shortcuts.run(tv, sc))

        return handler

    def move_action(self, label: str) -> Callable[..., Any]:
        from samsung_tv_controller import shortcuts

        def handler(widget: toga.Widget) -> None:
            self._save_shortcuts(shortcuts.move(self._shortcuts(), label, -1))

        return handler

    def remove_action(self, label: str) -> Callable[..., Any]:
        from samsung_tv_controller import shortcuts

        async def handler(widget: toga.Widget) -> None:
            ok = await self.main_window.dialog(
                toga.ConfirmDialog("Kısayolu sil", f"'{label}' kısayolu silinsin mi?")
            )
            if ok:
                self._save_shortcuts(shortcuts.remove(self._shortcuts(), label))
                self._set_status(f"'{label}' silindi")

        return handler

    def _value_options(self) -> dict[str, str]:
        kind = self.new_kind.value
        if kind == KIND_LABEL_APP:
            options = dict(KNOWN_APPS)
            options.update(self.tv_apps)
            return options
        if kind == KIND_LABEL_INPUT:
            return dict(INPUT_OPTIONS)
        return dict(KEY_OPTIONS)

    def on_kind_change(self, widget: toga.Widget) -> None:
        self.new_value.items = list(self._value_options())
        is_app = self.new_kind.value == KIND_LABEL_APP
        self.new_app_id.style.display = "pack" if is_app else "none"
        self.fetch_button.style.display = "pack" if is_app else "none"
        self.on_value_change(self.new_value)

    def on_value_change(self, widget: toga.Widget) -> None:
        # Pre-fill the name from the choice unless the user typed their own.
        current = (self.new_name.value or "").strip()
        if self.new_value.value and (not current or current == self._auto_name):
            self._auto_name = str(self.new_value.value).split(" (")[0]
            self.new_name.value = self._auto_name

    def on_toggle_editor(self, widget: toga.Widget) -> None:
        hidden = self.editor_box.style.display == "none"
        self.editor_box.style.display = "pack" if hidden else "none"
        self.edit_button.text = "Bitti" if hidden else "Düzenle"

    async def on_fetch_apps(self, widget: toga.Widget) -> None:
        from samsung_tv_controller import TVError

        self._set_status("TV'deki uygulamalar alınıyor…")
        try:
            apps = await self._run(lambda: self._controller().app_list())
        except TVError as exc:
            self._set_status(f"Uygulama listesi alınamadı: {exc}", DANGER)
            return
        if not apps:
            self._set_status("Bu TV uygulama listesini vermedi. ID'yi elle girebilirsiniz.", DANGER)
            return
        self.tv_apps = {a.name: a.app_id for a in sorted(apps, key=lambda a: a.name.lower()) if a.name}
        self.on_kind_change(self.new_kind)
        self._set_status(f"{len(self.tv_apps)} uygulama bulundu", OK_COLOR)

    async def on_add_shortcut(self, widget: toga.Widget) -> None:
        from samsung_tv_controller import TVConfigError, shortcuts

        name = (self.new_name.value or "").strip()
        manual_id = (self.new_app_id.value or "").strip()
        kind = self.new_kind.value
        value = self._value_options().get(str(self.new_value.value or ""), "")
        try:
            if kind == KIND_LABEL_APP:
                new = shortcuts.Shortcut.app(name, manual_id or value)
            else:
                new = shortcuts.Shortcut.key(name, value)
            self._save_shortcuts(shortcuts.add(self._shortcuts(), new))
        except (TVConfigError, ValueError) as exc:
            self._set_status(str(exc), DANGER)
            return
        self.new_name.value = ""
        self.new_app_id.value = ""
        self._auto_name = ""
        self.on_value_change(self.new_value)
        self._set_status(f"'{new.label}' eklendi", OK_COLOR)

    async def on_reset_shortcuts(self, widget: toga.Widget) -> None:
        from samsung_tv_controller import shortcuts

        ok = await self.main_window.dialog(
            toga.ConfirmDialog("Varsayılanlar", "Kısayollar Netflix ve YouTube'a sıfırlansın mı?")
        )
        if ok:
            self._save_shortcuts(list(shortcuts.DEFAULT_SHORTCUTS))

    # ------------------------------------------------------------- handlers
    async def on_host_confirm(self, widget: toga.Widget) -> None:
        host = self._host()
        if host and host != self.cfg.host:
            self.cfg = replace(self.cfg, host=host)
            self.tvconfig.save_config(self.cfg)
            self._set_status(f"{host} kaydedildi")

    async def on_discover(self, widget: toga.Widget) -> None:
        from samsung_tv_controller import discovery

        self._set_status("Ağda TV aranıyor…")

        def search() -> list[Any]:
            lock = _android_multicast_lock()
            try:
                return discovery.discover(timeout=3.0)
            finally:
                if lock is not None:
                    lock.release()

        try:
            tvs = await self._run(search)
        except OSError as exc:
            self._set_status(f"Arama başarısız: {exc}", DANGER)
            return
        if not tvs:
            self._set_status("TV bulunamadı. IP adresini elle yazın.", DANGER)
            return
        first = tvs[0]
        self.host_input.value = first.host
        mac = None
        if first.mac:
            from samsung_tv_controller import wol

            try:
                mac = wol.normalize_mac(first.mac)
            except ValueError:
                pass
        self.cfg = replace(self.cfg, host=first.host, mac=mac or self.cfg.mac)
        if first.token_auth is False:
            self.cfg = replace(self.cfg, port=8001)
        self.tvconfig.save_config(self.cfg)
        self.tv = None
        self._set_status(f"Bulundu: {first.name or first.host} ({first.model or '?'})", OK_COLOR)
        if len(tvs) > 1:
            others = "\n".join(f"• {t.host}  {t.model or ''}  {t.name or ''}" for t in tvs)
            await self._alert(
                "Birden fazla TV bulundu",
                f"İlki seçildi. Başka birini kullanmak için IP'sini yazın:\n\n{others}",
            )

    async def on_pair(self, widget: toga.Widget) -> None:
        from samsung_tv_controller import TVController, TVError, discovery, wol

        host = self._host()
        if not host:
            self._set_status("Önce IP girin ya da 'Bul'a dokunun.", DANGER)
            return
        self._set_status("TV'ye bağlanılıyor…")
        info = await self._run(lambda: discovery.probe(host, timeout=self.cfg.timeout))
        if info is None:
            self._set_status(f"{host} adresinde TV yanıt vermedi.", DANGER)
            return
        cfg = replace(self.cfg, host=host)
        if info.token_auth is False:
            cfg = replace(cfg, port=8001)
        if info.mac and not cfg.mac:
            try:
                cfg = replace(cfg, mac=wol.normalize_mac(info.mac))
            except ValueError:
                pass

        self._set_status("TV ekranındaki izin isteğini 30 sn içinde onaylayın…", ACCENT)
        if self.tv is not None:
            self.tv.close()
            self.tv = None
        tv = TVController.from_config(cfg)
        try:
            await self._run(lambda: tv.pair(timeout=30))
        except TVError as exc:
            tv.close()
            self._set_status("Eşleşme başarısız", DANGER)
            await self._alert("Eşleşme başarısız", str(exc))
            return
        self.cfg = cfg
        self.tvconfig.save_config(cfg)
        self.tv = tv
        self._set_status(f"Eşleşildi: {info.name or host}", OK_COLOR)

    async def on_power_on(self, widget: toga.Widget) -> None:
        await self._command("Açma komutu gönderildi", lambda tv: tv.power_on())

    async def on_info(self, widget: toga.Widget) -> None:
        from samsung_tv_controller import TVError

        try:
            info = await self._run(lambda: self._controller().info())
        except TVError as exc:
            self._set_status(f"Hata: {exc}", DANGER)
            return
        lines = [
            f"Ad: {info.name or '?'}",
            f"Model: {info.model or '?'}",
            f"IP: {info.host}",
            f"MAC: {info.mac or '?'}",
            f"Güç: {info.power_state or '?'}",
            f"Çözünürlük: {info.resolution or '?'}",
        ]
        await self._alert("TV bilgisi", "\n".join(lines))

    def _on_exit(self, app: toga.App, **kwargs: Any) -> bool:
        if self.tv is not None:
            self.tv.close()
        self.executor.shutdown(wait=False, cancel_futures=True)
        return True


def main() -> STVRemote:
    return STVRemote(APP_NAME, "io.github.stvremote.stv_remote")


def run() -> None:
    """Entry point for the `stv-remote` script."""
    main().main_loop()
