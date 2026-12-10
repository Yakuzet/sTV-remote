"""The settings screens: TV connection, the layout editor and the button editor.

Pages:
    home    TV connection + a picture of the remote
    layout  the remote as it looks; tap to select, drag to move
    button  everything about one button, with a live preview
    picker  searchable list of remote keys / apps for a button
"""

from __future__ import annotations

import re
from dataclasses import replace
from typing import TYPE_CHECKING, Any

import toga
from toga.style import Pack

from . import catalog
from . import layout as lay
from .ui import (
    ACCENT,
    BG,
    CARD,
    FIELD,
    MUTED,
    OK_COLOR,
    RED,
    TEXT,
    Action,
    Actions,
    ButtonPreview,
    Choice,
    Chips,
    Header,
    LayoutEditor,
    RemotePreview,
)

if TYPE_CHECKING:
    from .app import STVRemote

DANGER = "#7a2323"
ON_TOGGLE = "#244a9e"
KEY_CODE = re.compile(r"^KEY_[A-Z0-9_]+$")

KIND_CHOICES = [
    Choice(lay.KIND_KEY, "Tuş"),
    Choice(lay.KIND_APP, "Uygulama"),
    Choice(lay.KIND_POWER, "Güç"),
    Choice(lay.KIND_DPAD, "Yön + OK"),
]
STYLE_CHOICES = [
    Choice(lay.STYLE_ICON, "Simge"),
    Choice(lay.STYLE_WIDE, "Simge + ad"),
    Choice(lay.STYLE_TEXT, "Sadece ad"),
]
SHAPE_CHOICES = [
    Choice(lay.SHAPE_CIRCLE, "Yuvarlak"),
    Choice(lay.SHAPE_ROUNDED, "Yumuşak kare"),
    Choice(lay.SHAPE_SQUARE, "Kare"),
]


# ------------------------------------------------------------ native bits
def _label(text: str, *, color: str = TEXT, size: float = 10, bold: bool = False,
           bg: str = CARD, margin: tuple[int, int, int, int] = (0, 14, 6, 14)) -> toga.Label:
    # A fixed line height: some platforms cut off descenders (g, ş) of small labels.
    return toga.Label(text, style=Pack(color=color, font_size=size, background_color=bg,
                                       font_weight="bold" if bold else "normal", margin=margin,
                                       height=int(size * 2.2 + 4)))


def _lines(text: str, *, color: str = MUTED, size: float = 9, bg: str = CARD,
           margin: tuple[int, int, int, int] = (0, 14, 6, 14)) -> toga.Box:
    """Several labels, one per line (labels do not wrap everywhere)."""
    rows = text.split("\n")
    top, right, bottom, left = margin
    return toga.Box(
        children=[_label(line, color=color, size=size, bg=bg,
                         margin=(0, 0, bottom if i == len(rows) - 1 else 0, 0))
                  for i, line in enumerate(rows)],
        style=Pack(direction="column", background_color=bg, margin=(top, right, 0, left)),
    )


def _caption(text: str) -> toga.Widget:
    return _lines(text) if "\n" in text else _label(text, color=MUTED, size=9)


def _section(text: str) -> toga.Label:
    return _label(text, color=MUTED, size=9, bold=True, bg=BG, margin=(18, 22, 8, 22))


def _entry(value: str, placeholder: str, on_change: Any = None) -> toga.TextInput:
    return toga.TextInput(
        value=value, placeholder=placeholder, on_change=on_change,
        style=Pack(color=TEXT, background_color=FIELD, font_size=12, margin=(0, 14, 12, 14)),
    )


def _spacer(height: int, bg: str = CARD) -> toga.Box:
    return toga.Box(style=Pack(height=height, background_color=bg))


def _card(*children: toga.Widget) -> toga.Box:
    return toga.Box(
        children=[_spacer(14), *children, _spacer(2)],
        style=Pack(direction="column", background_color=CARD, margin=(0, 12, 0, 12)),
    )


class Settings:
    def __init__(self, app: STVRemote) -> None:
        self.app = app
        self.msg: toga.Label | None = None
        self.tv_apps: dict[str, str] = {}
        self.selected: int | None = None
        self.edit_index: int | None = None
        self.draft = lay.RemoteButton(lay.KIND_KEY, "KEY_SOURCE", "Kaynak", "source")
        self.auto = ("", "")
        self.button_page: toga.Widget | None = None

    # ============================================================ plumbing
    def _show(self, page: toga.Widget) -> None:
        self.app.main_window.content = page

    def _page(self, header: Header, *body: toga.Widget, scroll: bool = True) -> toga.Box:
        self.msg = _label("", bg=BG, margin=(0, 22, 8, 22))
        self.msg.style.display = "none"
        if scroll:
            content = toga.Box(children=[*body, _spacer(28, BG)],
                               style=Pack(direction="column", background_color=BG))
            main: toga.Widget = toga.ScrollContainer(
                content=content, horizontal=False, style=Pack(flex=1, background_color=BG))
        else:
            main = toga.Box(children=list(body),
                            style=Pack(direction="column", flex=1, background_color=BG))
        return toga.Box(children=[header.widget, self.msg, main],
                        style=Pack(direction="column", flex=1, background_color=BG))

    def say(self, text: str, color: str = MUTED) -> None:
        if self.msg is None:
            return
        self.msg.text = text
        self.msg.style.color = color
        self.msg.style.display = "pack" if text else "none"

    def _save_layout(self, buttons: list[lay.RemoteButton]) -> None:
        lay.save_layout(self.app.layout_path, buttons)
        self.app.buttons = list(buttons)

    async def _confirm(self, title: str, message: str) -> bool:
        return bool(await self.app.main_window.dialog(toga.ConfirmDialog(title, message)))

    # ============================================================ home
    def show_home(self) -> None:
        app = self.app
        text, color = app.status()
        self.status_label = _label(f"●  {text}", color=color, size=11, bold=True,
                                   margin=(0, 14, 12, 14))
        self.host_input = _entry(app.cfg.host or "", "ör. 192.168.1.50")
        self.mac_input = _entry(app.cfg.mac or "", "ör. AA:BB:CC:DD:EE:FF")
        tv_card = _card(
            self.status_label,
            Actions([
                Action("Ağda bul", self.on_discover, icon="search"),
                Action("Eşleştir", self.on_pair, icon="tv"),
                Action("Bilgi", self.on_info, icon="info"),
            ]).widget,
            _caption("IP adresi"),
            self.host_input,
            _caption("MAC adresi (TV kapalıyken açmak için)"),
            self.mac_input,
            Actions([Action("Kaydet", self.on_save_tv, ACCENT)]).widget,
            _caption("Kapalıyken açabilmek için TV'de şunu açın:\n"
                     "Ayarlar → Genel → Ağ → Uzman Ayarları →\nMobil ile Aç"),
            _spacer(6),
        )
        remote_card = _card(
            RemotePreview(app.buttons, self.show_layout).widget,
            Actions([
                Action("Düzenle", self.show_layout, ACCENT),
                Action("Varsayılana dön", self.on_reset_layout),
            ]).widget,
        )
        parts: list[toga.Widget] = [_section("TELEVİZYON"), tv_card,
                                    _section("KUMANDA"), remote_card]
        if toga.platform.current_platform == "android":
            parts += [
                _section("DOKUNUŞ"),
                _card(
                    _caption("Tuşlara dokununca çok kısa titreşim"),
                    Chips([Choice(True, "Titreşim açık"), Choice(False, "Kapalı")],
                          app.prefs.haptics, self.on_haptics, columns=2).widget,
                ),

                _section("ANA EKRAN WIDGET'I"),
                _card(
                    _lines("Ana ekranda boş bir yere uzun basın →\n"
                           "Widget'lar → sTV-remote.", color=TEXT, size=10),
                    _caption("1x1 tek tuş, 2x2 dört tuş gösterir. Tuşları ve\n"
                             "güç tuşuyla uygulamayı açma ayarını eklerken\n"
                             "seçersiniz; değiştirmek için widget'a uzun basıp\n"
                             "'Yeniden yapılandır'ı seçin."),
                    _spacer(6),
                ),
            ]
        parts.append(_label(f"sTV-remote {app.version or ''}", color=MUTED, size=9, bg=BG,
                            margin=(20, 22, 0, 22)))
        self._show(self._page(Header("Ayarlar", app.show_remote), *parts))

    def on_haptics(self, enabled: bool) -> None:
        from . import prefs as ui_prefs

        app = self.app
        app.prefs = replace(app.prefs, haptics=enabled)
        ui_prefs.save(app.prefs_path, app.prefs)
        app.haptics.enabled = enabled
        if enabled:
            app.haptics.tick()

    def _apply_tv_inputs(self) -> bool:
        from samsung_tv_controller import wol

        host = (self.host_input.value or "").strip() or None
        mac_text = (self.mac_input.value or "").strip()
        try:
            mac = wol.normalize_mac(mac_text) if mac_text else None
        except ValueError:
            self.say("MAC adresi geçersiz (ör. AA:BB:CC:DD:EE:FF)", RED)
            return False
        if host != self.app.cfg.host:
            self.app.tv_name = ""
        self.app._save_cfg(replace(self.app.cfg, host=host, mac=mac))
        return True

    def on_save_tv(self) -> None:
        if self._apply_tv_inputs():
            self.say("Kaydedildi", OK_COLOR)
            self.app.poll_now.set()

    async def on_discover(self) -> None:
        app = self.app
        self.say("Ağda TV aranıyor…")
        try:
            tvs = await app._run(app._discover)
        except OSError as exc:
            self.say(f"Arama başarısız: {exc}", RED)
            return
        if not tvs:
            self.say("TV bulunamadı. IP adresini elle yazın.", RED)
            return
        app._use_found_tv(tvs[0])
        self.host_input.value = app.cfg.host or ""
        self.mac_input.value = app.cfg.mac or ""
        first = tvs[0]
        self.say(f"Bulundu: {first.name or first.host} ({first.model or '?'})", OK_COLOR)
        if len(tvs) > 1:
            others = "\n".join(f"• {t.host}  {t.model or ''}  {t.name or ''}" for t in tvs)
            await app.main_window.dialog(toga.InfoDialog(
                "Birden fazla TV bulundu",
                f"İlki seçildi. Başka birini kullanmak için IP'sini yazın:\n\n{others}"))

    async def on_pair(self) -> None:
        app = self.app
        if not self._apply_tv_inputs():
            return
        if not app.cfg.host:
            self.say("Önce IP yazın ya da 'Ağda bul'a dokunun.", RED)
            return
        try:  # forget the old token so the TV asks once and issues a fresh one
            app.tvconfig.TokenStore().delete(app.cfg.host)
        except Exception:
            pass
        app.show_remote()
        await app.on_connect()

    async def on_info(self) -> None:
        from samsung_tv_controller import TVError

        app = self.app
        try:
            tv = app._controller()
            info = await app._run(tv.info)
        except TVError as exc:
            self.say(f"Hata: {exc}", RED)
            return
        lines = [
            f"Ad: {info.name or '?'}",
            f"Model: {info.model or '?'}",
            f"IP: {info.host}",
            f"MAC: {info.mac or '?'}",
            f"Güç: {info.power_state or '?'}",
            f"Çözünürlük: {info.resolution or '?'}",
        ]
        await app.main_window.dialog(toga.InfoDialog("TV bilgisi", "\n".join(lines)))

    async def on_reset_layout(self) -> None:
        if await self._confirm("Varsayılan düzen", "Tüm tuşlar varsayılan düzene dönsün mü?"):
            self._save_layout(lay.default_layout())
            self.show_home()
            self.say("Varsayılan düzen yüklendi", OK_COLOR)

    # ============================================================ layout
    def show_layout(self, select: int | None = None) -> None:
        self.selected = select
        self.layout_view = LayoutEditor(self.app.buttons, self._layout_changed)
        self.layout_view.selected = select
        self.tools1 = Actions([], bg=BG, margin=(6, 14, 8, 14))
        self.tools2 = Actions([], bg=BG, margin=(0, 14, 16, 14))
        hint = _label("Seçmek için bir tuşa dokunun, taşımak için sürükleyin.",
                      color=MUTED, size=9, bg=BG, margin=(0, 22, 4, 22))
        header = Header("Kumanda düzeni", self.show_home, ("+ Ekle", self.add_button))
        self._show(self._page(header, hint, self.layout_view.widget, self.tools1.widget,
                              self.tools2.widget, scroll=False))
        self._update_tools()

    def _current(self) -> lay.RemoteButton | None:
        i = self.selected
        if i is None or not 0 <= i < len(self.app.buttons):
            return None
        b = self.app.buttons[i]
        return None if b.kind == lay.KIND_BREAK else b

    def _update_tools(self) -> None:
        b = self._current()
        has = b is not None
        new_row = has and lay.break_after(self.app.buttons, self.selected or 0)
        self.tools1.set_actions([
            Action("Önce", lambda: self._move(-1), icon="left", enabled=has),
            Action("Sonra", lambda: self._move(1), icon="right", enabled=has),
            Action("Alt satır", self._toggle_row, ON_TOGGLE if new_row else "#22262d",
                   icon="down", enabled=has and b.kind != lay.KIND_DPAD),
        ])
        self.tools2.set_actions([
            Action("Düzenle", lambda: self.edit_button(self.selected), ACCENT, enabled=has),
            Action("Kopyala", self._duplicate, enabled=has),
            Action("Sil", self._delete_selected, DANGER, enabled=has),
        ])

    def _layout_changed(self, buttons: list[lay.RemoteButton], selected: int | None) -> None:
        if buttons != self.app.buttons:
            self._save_layout(buttons)
        self.selected = selected
        self._update_tools()
        b = self._current()
        self.say(f"Seçili: {b.title}" if b else "")

    def _set_layout(self, buttons: list[lay.RemoteButton], selected: int | None) -> None:
        self._save_layout(buttons)
        self.selected = selected
        self.layout_view.set_buttons(buttons, selected)
        self._update_tools()

    def _move(self, offset: int) -> None:
        if self.selected is None:
            return
        new = max(0, min(len(self.app.buttons) - 1, self.selected + offset))
        self._set_layout(lay.move(self.app.buttons, self.selected, offset), new)

    def _toggle_row(self) -> None:
        if self.selected is not None:
            self._set_layout(lay.toggle_break_after(self.app.buttons, self.selected), self.selected)

    def _duplicate(self) -> None:
        b = self._current()
        if b is None or self.selected is None:
            return
        items = list(self.app.buttons)
        items.insert(self.selected + 1, b)
        self._set_layout(items, self.selected + 1)
        self.say(f"'{b.title}' kopyalandı", OK_COLOR)

    async def _delete_selected(self) -> None:
        b = self._current()
        if b is None or self.selected is None:
            return
        if await self._confirm("Tuşu sil", f"'{b.title}' silinsin mi?"):
            items = list(self.app.buttons)
            del items[self.selected]
            self._set_layout(items, None)
            self.say(f"'{b.title}' silindi")

    def add_button(self) -> None:
        self.edit_button(None)

    # ============================================================ button editor
    def edit_button(self, index: int | None) -> None:
        if index is not None and not 0 <= index < len(self.app.buttons):
            return
        self.edit_index = index
        b = (self.app.buttons[index] if index is not None
             else lay.RemoteButton(lay.KIND_KEY, "KEY_SOURCE", "Kaynak", "source"))
        self.draft = b
        self.auto = (b.label, b.icon)

        self.preview = ButtonPreview(b)
        self.kind_chips = Chips(KIND_CHOICES, b.kind, self.on_kind, columns=4)
        self.func_caption = _label("İşlev", color=MUTED, size=9)
        self.func_action = Actions([])
        self.name_input = _entry(b.label, "Tuşta görünecek ad", self.on_name)
        self.style_chips = Chips(STYLE_CHOICES, b.style, self.on_style, columns=3)
        self.icon_chips = Chips(
            [Choice("", "Yok")] + [Choice(n, icon=n) for n in catalog.ICONS if n],
            b.icon, self.on_icon, show="icon", min_width=46, item_height=46, gap=6)
        self.shape_chips = Chips(SHAPE_CHOICES, b.shape, self.on_shape, columns=3)
        self.size_label = _label("", color=MUTED, size=9)
        self.size_slider = toga.Slider(
            min=lay.SIZE_MIN, max=lay.SIZE_MAX, value=lay.size_units(b.size),
            on_change=self.on_size,
            style=Pack(margin=(0, 14, 14, 14), background_color=CARD))
        swatches = ([Choice("", swatch=None)]
                    + [Choice(k, swatch=v) for k, v in lay.COLORS.items() if k]
                    + [Choice(h, swatch=h) for h in catalog.PALETTE])
        self.color_chips = Chips(swatches, b.color, self.on_color, show="swatch",
                                 min_width=42, item_height=42, gap=4)
        self.hex_input = _entry(b.color if b.color.startswith("#") else "", "#RRGGBB",
                                self.on_hex)

        self.func_box = toga.Box(children=[self.func_caption, self.func_action.widget],
                                 style=Pack(direction="column", background_color=CARD))
        self.look_part = toga.Box(
            children=[
                _section("GÖRÜNÜM"),
                _card(_caption("Ad"), self.name_input,
                      _caption("Tuşta ne görünsün?"), self.style_chips.widget,
                      _caption("Simge"), self.icon_chips.widget,
                      _caption("Şekil"), self.shape_chips.widget),
            ],
            style=Pack(direction="column", background_color=BG))
        self.color_part = toga.Box(
            children=[
                _section("RENK"),
                _card(self.color_chips.widget, _caption("Özel renk (ör. #FF8800)"),
                      self.hex_input),
            ],
            style=Pack(direction="column", background_color=BG))
        body: list[toga.Widget] = [
            self.preview.widget,
            _section("NE YAPSIN?"),
            _card(self.kind_chips.widget, self.func_box),
            self.look_part,
            _section("BOYUT"),
            _card(self.size_label, self.size_slider),
            self.color_part,
        ]
        if index is not None:
            body += [_spacer(18, BG),
                     Actions([Action("Bu tuşu sil", self._delete_editing, DANGER)],
                             bg=BG, margin=(0, 12, 0, 12)).widget]
        header = Header("Tuşu düzenle" if index is not None else "Yeni tuş",
                        self._leave_editor, ("Kaydet", self.save_draft))
        self.button_page = self._page(header, *body)
        self._sync_editor()
        self._show(self.button_page)

    def _leave_editor(self) -> None:
        self.show_layout(self.edit_index)

    def _set(self, **changes: Any) -> None:
        self.draft = replace(self.draft, **changes)
        self._sync_editor()

    def _function_label(self) -> tuple[str, str]:
        b = self.draft
        if b.kind == lay.KIND_KEY:
            label, icon = catalog.KEYS.get(b.value, (b.value or "Seçin", ""))
            return label, icon
        if b.kind == lay.KIND_APP:
            if b.value in catalog.APPS:
                return catalog.APPS[b.value]
            name = next((k for k, v in self.tv_apps.items() if v == b.value), "")
            return (name or b.value or "Seçin"), "apps"
        return "", ""

    def _sync_editor(self) -> None:
        b = self.draft
        self.preview.show(b)
        has_function = b.kind in (lay.KIND_KEY, lay.KIND_APP)
        self.func_box.style.display = "pack" if has_function else "none"
        if has_function:
            label, icon = self._function_label()
            self.func_caption.text = ("Hangi tuş? (dokunup değiştirin)" if b.kind == lay.KIND_KEY
                                      else "Hangi uygulama? (dokunup değiştirin)")
            self.func_action.set_actions([Action(f"{label}  ›", self.show_picker, icon=icon)])
        is_dpad = b.kind == lay.KIND_DPAD
        self.look_part.style.display = "none" if is_dpad else "pack"
        self.color_part.style.display = "none" if is_dpad else "pack"
        self.size_label.text = f"Boyut: {int(lay.size_units(b.size))}"

    def _autofill(self, label: str, icon: str) -> None:
        """Suggest a name and icon unless the user already changed them."""
        auto_label, auto_icon = self.auto
        changes: dict[str, str] = {}
        if self.draft.label in ("", auto_label):
            changes["label"] = label.split(" (")[0][: lay.MAX_LABEL]
            self.name_input.value = changes["label"]
        if self.draft.icon in ("", auto_icon):
            changes["icon"] = icon
            self.icon_chips.select(icon)
        self.auto = (changes.get("label", self.draft.label), icon)
        self._set(**changes)

    # field handlers
    def on_kind(self, kind: str) -> None:
        if kind == self.draft.kind:
            return
        if kind == lay.KIND_POWER:
            self._set(kind=kind, value="")
            self._autofill("Güç", "power")
        elif kind == lay.KIND_DPAD:
            self._set(kind=kind, value="")
        elif kind == lay.KIND_APP:
            self._set(kind=kind, value="3201907018807")
            self._autofill(*catalog.APPS["3201907018807"])
        else:
            self._set(kind=kind, value="KEY_SOURCE")
            self._autofill(*catalog.KEYS["KEY_SOURCE"])

    def on_name(self, widget: Any) -> None:
        self._set(label=(self.name_input.value or "")[: lay.MAX_LABEL])

    def on_style(self, style: str) -> None:
        self._set(style=style)

    def on_icon(self, icon: str) -> None:
        self._set(icon=icon)

    def on_shape(self, shape: str) -> None:
        self._set(shape=shape)

    def on_size(self, widget: Any) -> None:
        value = int(round(float(self.size_slider.value)))
        if str(value) != self.draft.size:
            self._set(size=str(value))

    def on_color(self, color: str) -> None:
        self.hex_input.value = color if color.startswith("#") else ""
        self._set(color=color)

    def on_hex(self, widget: Any) -> None:
        text = (self.hex_input.value or "").strip()
        if text and not text.startswith("#"):
            text = "#" + text
        if lay.HEX_COLOR.match(text):
            self.color_chips.select(text.lower())
            self._set(color=text.lower())

    def save_draft(self) -> None:
        b = replace(self.draft, label=self.draft.label.strip())
        try:
            b.validate()
        except ValueError as exc:
            self.say(str(exc), RED)
            return
        items = list(self.app.buttons)
        if self.edit_index is None:
            at = (self.selected + 1) if self.selected is not None else len(items)
            at = min(at, len(items))
            items.insert(at, b)
            index = at
        else:
            items[self.edit_index] = b
            index = self.edit_index
        self._save_layout(items)
        self.show_layout(index)
        self.say(f"'{b.title}' kaydedildi", OK_COLOR)

    async def _delete_editing(self) -> None:
        if self.edit_index is None:
            return
        b = self.app.buttons[self.edit_index]
        if await self._confirm("Tuşu sil", f"'{b.title}' silinsin mi?"):
            items = list(self.app.buttons)
            del items[self.edit_index]
            self._save_layout(items)
            self.show_layout(None)
            self.say(f"'{b.title}' silindi")

    # ============================================================ picker
    def _pick_choices(self, query: str) -> list[Choice]:
        q = query.strip().lower()
        if self.draft.kind == lay.KIND_KEY:
            items = [Choice(code, label, icon, sub=code)
                     for code, (label, icon) in catalog.KEYS.items()]
        else:
            seen = set()
            items = []
            for app_id, (label, icon) in catalog.APPS.items():
                items.append(Choice(app_id, label, icon, sub=app_id))
                seen.add(app_id)
            for name, app_id in self.tv_apps.items():
                if app_id not in seen:
                    items.append(Choice(app_id, name, "apps", sub=f"TV · {app_id}"))
        if q:
            items = [c for c in items if q in c.label.lower() or q in str(c.value).lower()]
        return items

    def show_picker(self) -> None:
        is_key = self.draft.kind == lay.KIND_KEY
        self.search_input = _entry("", "Ara…", self._on_search)
        self.search_input.style.margin = (0, 12, 10, 12)
        self.pick_list = Chips(self._pick_choices(""), self.draft.value, self._on_pick,
                               show="row", columns=1, item_height=54, gap=6, bg=BG,
                               margin=(0, 12, 0, 12))
        known = catalog.KEYS if is_key else catalog.APPS
        self.custom_input = _entry(
            "" if self.draft.value in known else self.draft.value,
            "ör. KEY_SLEEP" if is_key else "Uygulama ID'si")
        body: list[toga.Widget] = [self.search_input]
        if not is_key:
            body.append(Actions([Action("TV'deki uygulamaları getir", self._fetch_apps,
                                        icon="apps")], bg=BG, margin=(0, 12, 10, 12)).widget)
        body += [
            self.pick_list.widget,
            _section("LİSTEDE YOK MU?"),
            _card(_caption("Samsung tuş kodunu yazın (KEY_ ile başlar)" if is_key
                           else "Uygulamanın Tizen ID'sini yazın"),
                  self.custom_input,
                  Actions([Action("Bunu kullan", self._use_custom, ACCENT)]).widget),
        ]
        title = "Tuş seç" if is_key else "Uygulama seç"
        self._show(self._page(Header(title, self._back_to_editor), *body))

    def _back_to_editor(self) -> None:
        if self.button_page is not None:
            self._show(self.button_page)

    def _on_search(self, widget: Any) -> None:
        self.pick_list.set_choices(self._pick_choices(self.search_input.value or ""),
                                   self.draft.value)

    def _on_pick(self, value: str) -> None:
        self._set(value=value)
        if value in catalog.KEYS:
            self._autofill(*catalog.KEYS[value])
        elif value in catalog.APPS:
            self._autofill(*catalog.APPS[value])
        else:
            name = next((k for k, v in self.tv_apps.items() if v == value), "")
            self._autofill(name or value, "apps")
        self._back_to_editor()

    def _use_custom(self) -> None:
        text = (self.custom_input.value or "").strip()
        if self.draft.kind == lay.KIND_KEY:
            text = text.upper().replace(" ", "_")
            if text and not text.startswith("KEY_"):
                text = "KEY_" + text
            if not KEY_CODE.match(text):
                self.say("Tuş kodu KEY_ ile başlamalı (ör. KEY_SLEEP)", RED)
                return
            self._set(value=text)
            self._autofill(text.removeprefix("KEY_").replace("_", " ").title(), "")
        else:
            if not text:
                self.say("Uygulama ID'si yazın", RED)
                return
            self._set(value=text)
            self._autofill(text, "apps")
        self._back_to_editor()

    async def _fetch_apps(self) -> None:
        from samsung_tv_controller import TVError

        app = self.app
        self.say("TV'deki uygulamalar alınıyor…")
        try:
            tv = app._controller()
            apps = await app._run(tv.app_list)
        except TVError as exc:
            self.say(f"Uygulama listesi alınamadı: {exc}", RED)
            return
        if not apps:
            self.say("TV uygulama listesini vermedi; ID'yi elle yazabilirsiniz.", RED)
            return
        self.tv_apps = {a.name: a.app_id
                        for a in sorted(apps, key=lambda a: a.name.lower()) if a.name}
        self._on_search(None)
        self.say(f"{len(self.tv_apps)} uygulama bulundu", OK_COLOR)
