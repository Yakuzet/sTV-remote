"""Python side of the Android widget (called from Java through Chaquopy)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from samsung_tv_controller import TVUnreachableError
from samsung_tv_controller import config as tvconfig
from stv_remote import layout as lay
from stv_remote import widget


class FakeTV:
    def __init__(self, on: bool = True, fail: Exception | None = None) -> None:
        self.on, self.fail = on, fail
        self.calls: list[tuple[str, Any]] = []
        self.closed = False

    def send_key(self, key: str) -> None:
        if self.fail:
            raise self.fail
        self.calls.append(("key", key))

    def launch_app(self, app_id: str) -> None:
        self.calls.append(("app", app_id))

    def is_on(self) -> bool:
        return self.on

    def power_off(self) -> None:
        self.calls.append(("off", None))

    def power_on(self) -> None:
        self.calls.append(("on", None))

    def close(self) -> None:
        self.closed = True


@pytest.fixture
def config_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("SAMSUNG_TV_CONFIG_DIR", str(tmp_path))
    tvconfig.save_config(tvconfig.TVConfig(host="192.168.1.50"), tmp_path)
    return tmp_path


def _entry(b: lay.RemoteButton) -> str:
    return json.dumps(widget.widget_entry(b))


def test_buttons_json_lists_pressable_buttons(config_dir: Path) -> None:
    items = json.loads(widget.buttons_json(str(config_dir)))
    kinds = {i["kind"] for i in items}
    assert kinds <= set(widget.PRESSABLE)
    netflix = next(i for i in items if i["label"] == "Netflix")
    assert netflix["icon"] == "netflix" and netflix["bg"] == lay.COLORS["dark"]
    youtube = next(i for i in items if i["label"] == "YouTube")
    assert youtube["dark"] is True  # light background -> dark icons/text


def test_press_key_app_and_power(config_dir: Path) -> None:
    tv = FakeTV(on=True)
    factory = lambda cfg: tv  # noqa: E731
    assert widget.press(str(config_dir), _entry(lay.key("KEY_HDMI", "HDMI")), factory) == ""
    assert widget.press(str(config_dir), _entry(lay.app("111299001912", "YouTube")), factory) == ""
    power = lay.RemoteButton(lay.KIND_POWER, "", "Güç", "power")
    assert widget.press(str(config_dir), _entry(power), factory) == ""
    tv.on = False
    assert widget.press(str(config_dir), _entry(power), factory) == ""
    assert tv.calls == [("key", "KEY_HDMI"), ("app", "111299001912"), ("off", None), ("on", None)]
    assert tv.closed


def test_press_reports_errors_as_text(config_dir: Path) -> None:
    tv = FakeTV(fail=TVUnreachableError("x"))
    msg = widget.press(str(config_dir), _entry(lay.key("KEY_MUTE", "m")), lambda cfg: tv)
    assert "ulaşılamadı" in msg and tv.closed
    assert widget.press(str(config_dir), "{broken", lambda cfg: tv).startswith("Hata")


def test_press_without_tv_configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SAMSUNG_TV_CONFIG_DIR", str(tmp_path))
    msg = widget.press(str(tmp_path), _entry(lay.key("KEY_MUTE", "m")), lambda cfg: FakeTV())
    assert "bağlanın" in msg
