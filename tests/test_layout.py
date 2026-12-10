"""Button layout: defaults, persistence, flow placement and hit testing."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from stv_remote import catalog
from stv_remote import layout as lay

ICON_DIR = Path(lay.__file__).parent / "resources" / "icons"


def test_default_layout_is_valid_and_uses_hdmi_instead_of_source() -> None:
    buttons = lay.default_layout()
    for b in buttons:
        b.validate()
    values = [b.value for b in buttons]
    assert "KEY_HDMI" in values and "KEY_SOURCE" not in values
    assert buttons[0].kind == lay.KIND_POWER
    assert sum(b.kind == lay.KIND_DPAD for b in buttons) == 1


def test_every_icon_has_a_file() -> None:
    for name in catalog.ICONS:
        if name:
            assert (ICON_DIR / f"{name}.png").exists(), name
    for _, icon in list(catalog.KEYS.values()) + list(catalog.APPS.values()):
        assert icon in catalog.ICONS
    for b in lay.DEFAULT_LAYOUT:
        assert b.icon in catalog.ICONS


def test_validation_errors() -> None:
    with pytest.raises(ValueError):
        lay.RemoteButton(lay.KIND_KEY, "").validate()
    with pytest.raises(ValueError):
        lay.RemoteButton(lay.KIND_KEY, "KEY_MUTE", size="xl").validate()
    with pytest.raises(ValueError):
        lay.RemoteButton(lay.KIND_KEY, "KEY_MUTE", style=lay.STYLE_TEXT).validate()
    with pytest.raises(ValueError):
        lay.RemoteButton("nope").validate()


def test_save_and_load_round_trip(tmp_path: Path) -> None:
    path = tmp_path / lay.LAYOUT_FILE
    buttons = lay.default_layout()[:3] + [lay.app("123", "Kodi", "apps", shape="square", size="l")]
    lay.save_layout(path, buttons)
    assert lay.load_layout(path) == buttons


def test_first_run_migrates_old_shortcuts(tmp_path: Path) -> None:
    old = [
        {"label": "Netflix", "kind": "app", "value": "3201907018807"},
        {"label": "Xbox", "kind": "key", "value": "KEY_HDMI2"},
    ]
    buttons = lay.load_layout(tmp_path / "missing.json", old)
    extra = buttons[len(lay.DEFAULT_LAYOUT):]
    assert extra[0] == lay.BREAK
    assert [(b.label, b.value, b.icon) for b in extra[1:]] == [("Xbox", "KEY_HDMI2", "hdmi")]


def test_broken_file_falls_back_to_defaults(tmp_path: Path) -> None:
    path = tmp_path / lay.LAYOUT_FILE
    path.write_text("{not json", encoding="utf-8")
    assert lay.load_layout(path) == lay.default_layout()


def test_move() -> None:
    items = [lay.key("KEY_A", "a"), lay.key("KEY_B", "b"), lay.key("KEY_C", "c")]
    assert [b.label for b in lay.move(items, 2, -1)] == ["a", "c", "b"]
    assert lay.move(items, 0, -1) == items  # already first


def test_flow_wraps_breaks_and_centres() -> None:
    m = lay.SIZES["m"]
    buttons = [lay.key(f"KEY_{i}", str(i)) for i in range(7)]
    placed, width, _ = lay.flow(buttons, width=m * 5 + lay.GAP * 4)
    rows = sorted({p.y for p in placed})
    assert len(rows) == 2  # 5 + 2
    second = [p for p in placed if p.y == rows[1]]
    assert second[0].x > 0  # centred, not left aligned
    assert abs((second[0].x - 0) - (width - (second[-1].x + second[-1].w))) < 1e-6

    placed, _, _ = lay.flow([lay.key("KEY_A", "a"), lay.BREAK, lay.key("KEY_B", "b")])
    assert placed[0].y != placed[1].y


def test_dpad_sits_on_its_own_row_and_wide_buttons_are_wider() -> None:
    buttons = [lay.key("KEY_A", "a"), lay.RemoteButton(lay.KIND_DPAD),
               lay.key("KEY_B", "b", style=lay.STYLE_WIDE)]
    placed, _, _ = lay.flow(buttons)
    assert len({p.y for p in placed}) == 3
    assert placed[2].w == pytest.approx(placed[2].h * lay.WIDE_RATIO)


def test_hit_testing_with_dpad() -> None:
    buttons = [lay.RemoteButton(lay.KIND_DPAD), lay.key("KEY_MUTE", "m")]
    placed, _, _ = lay.flow(buttons)
    pad, mute = placed
    assert lay.hit(placed, pad.cx, pad.cy) == (pad, "KEY_ENTER")
    assert lay.hit(placed, pad.cx, pad.y + 5) == (pad, "KEY_UP")
    assert lay.hit(placed, pad.x + pad.w - 5, pad.cy) == (pad, "KEY_RIGHT")
    assert lay.hit(placed, pad.x + 2, pad.y + 2) is None  # corner outside the ring
    assert lay.hit(placed, mute.cx, mute.cy) == (mute, None)
    scaled = [p.scaled(2, 10, 20) for p in placed]
    assert lay.hit(scaled, mute.cx * 2 + 10, mute.cy * 2 + 20)[0].index == 1


def test_next_state() -> None:
    pytest.importorskip("toga")
    from stv_remote.app import OFF, ON, SETUP, UNREACHABLE, next_state

    on = SimpleNamespace(is_on=True)
    standby = SimpleNamespace(is_on=False)
    assert next_state(host=None, paired=False, info=None, mac=None) == SETUP
    assert next_state(host="tv", paired=False, info=on, mac=None) == SETUP
    assert next_state(host="tv", paired=True, info=on, mac=None) == ON
    assert next_state(host="tv", paired=True, info=standby, mac=None) == OFF
    assert next_state(host="tv", paired=True, info=None, mac="aa") == OFF
    assert next_state(host="tv", paired=True, info=None, mac=None) == UNREACHABLE
