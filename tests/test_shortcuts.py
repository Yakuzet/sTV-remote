from __future__ import annotations

import json
from pathlib import Path
from unittest import mock

import pytest

from samsung_tv_controller import cli, shortcuts
from samsung_tv_controller.config import TVConfig, load_config, save_config
from samsung_tv_controller.errors import TVConfigError
from samsung_tv_controller.shortcuts import Shortcut


def test_defaults_are_netflix_and_youtube() -> None:
    assert [s.label for s in load_config().get_shortcuts()] == ["Netflix", "YouTube"]


def test_constructors() -> None:
    assert Shortcut.input("Xbox", "hdmi2") == Shortcut("Xbox", "key", "KEY_HDMI2")
    assert Shortcut.app("Film", "netflix").value == "3201907018807"
    assert Shortcut.app("Custom", "3201234").value == "3201234"
    assert Shortcut.key("Rehber", "guide").value == "KEY_GUIDE"


@pytest.mark.parametrize(
    ("label", "kind", "value"),
    [("", "key", "KEY_HOME"), ("x" * 40, "key", "KEY_HOME"), ("A", "bad", "v"), ("A", "app", " ")],
)
def test_invalid_shortcut(label: str, kind: str, value: str) -> None:
    with pytest.raises(TVConfigError):
        Shortcut(label, kind, value)


def test_add_remove_move() -> None:
    items = list(shortcuts.DEFAULT_SHORTCUTS)
    items = shortcuts.add(items, Shortcut.input("Xbox", "hdmi1"))
    items = shortcuts.add(items, Shortcut.input("Nintendo", "hdmi2"))
    with pytest.raises(TVConfigError):
        shortcuts.add(items, Shortcut.input("xbox", "hdmi3"))  # case-insensitive
    items = shortcuts.move(items, "Nintendo", -1)
    assert [s.label for s in items] == ["Netflix", "YouTube", "Nintendo", "Xbox"]
    items = shortcuts.move(items, "Netflix", -1)  # already first: stays
    assert items[0].label == "Netflix"
    items = shortcuts.remove(items, "youtube")
    assert [s.label for s in items] == ["Netflix", "Nintendo", "Xbox"]
    with pytest.raises(TVConfigError):
        shortcuts.remove(items, "missing")


def test_run_dispatches() -> None:
    tv = mock.Mock()
    shortcuts.run(tv, Shortcut.input("Xbox", "hdmi2"))
    tv.send_key.assert_called_once_with("KEY_HDMI2")
    shortcuts.run(tv, Shortcut.app("Netflix", "netflix"))
    tv.launch_app.assert_called_once_with("3201907018807")


def test_config_roundtrip_and_validation(isolated_config: Path) -> None:
    cfg = load_config().with_shortcuts([Shortcut.input("Xbox", "hdmi2")])
    save_config(cfg)
    assert load_config().get_shortcuts() == [Shortcut("Xbox", "key", "KEY_HDMI2")]

    (isolated_config / "config.json").write_text(json.dumps({"shortcuts": [{"label": "x"}]}))
    with pytest.raises(TVConfigError):
        load_config()


def test_old_config_without_shortcuts_gets_defaults(isolated_config: Path) -> None:
    isolated_config.mkdir(parents=True, exist_ok=True)
    (isolated_config / "config.json").write_text(json.dumps({"host": "1.2.3.4"}))
    assert len(load_config().get_shortcuts()) == 2


# --------------------------------------------------------------------- CLI
def run_cli(argv: list[str], tv: mock.MagicMock | None = None) -> int:
    fake = tv or mock.MagicMock()
    fake.__enter__.return_value = fake
    return cli.main(argv, controller_factory=lambda cfg: fake)


def test_cli_add_list_remove(capsys) -> None:
    assert run_cli(["shortcut", "add", "Xbox", "--input", "hdmi2"]) == 0
    assert run_cli(["sc", "add", "Nintendo", "--input", "hdmi3"]) == 0
    assert run_cli(["shortcut", "remove", "YouTube"]) == 0
    assert run_cli(["shortcut", "move", "Nintendo", "up"]) == 0
    assert [s.label for s in load_config().get_shortcuts()] == ["Netflix", "Nintendo", "Xbox"]
    capsys.readouterr()
    run_cli(["shortcut", "list"])
    out = capsys.readouterr().out
    assert "Xbox" in out and "KEY_HDMI2" in out


def test_cli_add_duplicate_fails(capsys) -> None:
    assert run_cli(["shortcut", "add", "netflix", "--app", "netflix"]) == cli.EXIT_ERROR


def test_cli_run(capsys) -> None:
    save_config(TVConfig(host="10.0.0.5").with_shortcuts([Shortcut.input("Xbox", "hdmi2")]))
    tv = mock.MagicMock()
    assert run_cli(["shortcut", "run", "xbox"], tv) == 0
    tv.send_key.assert_called_once_with("KEY_HDMI2")
    assert run_cli(["shortcut", "run", "missing"], tv) == cli.EXIT_ERROR


def test_cli_reset() -> None:
    run_cli(["shortcut", "remove", "Netflix"])
    run_cli(["shortcut", "reset"])
    assert [s.label for s in load_config().get_shortcuts()] == ["Netflix", "YouTube"]
