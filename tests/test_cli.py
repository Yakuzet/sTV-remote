from __future__ import annotations

from unittest import mock

import pytest

from samsung_tv_controller import cli
from samsung_tv_controller.config import TVConfig, load_config, save_config
from samsung_tv_controller.errors import TVPairingError, TVUnreachableError
from samsung_tv_controller.models import TVInfo

from .conftest import DEVICE_INFO


@pytest.fixture
def tv() -> mock.MagicMock:
    fake = mock.MagicMock()
    fake.__enter__.return_value = fake
    return fake


def run(argv: list[str], tv: mock.MagicMock) -> tuple[int, list[TVConfig]]:
    seen: list[TVConfig] = []

    def factory(cfg: TVConfig) -> mock.MagicMock:
        seen.append(cfg)
        return tv

    return cli.main(argv, controller_factory=factory), seen


def test_no_host_configured(tv, capsys) -> None:
    code, _ = run(["key", "VOLUP"], tv)
    assert code == cli.EXIT_ERROR
    assert "tv discover" in capsys.readouterr().err


def test_key_with_host_flag(tv) -> None:
    code, seen = run(["--host", "10.0.0.5", "key", "volup", "-n", "3"], tv)
    assert code == 0
    assert seen[0].host == "10.0.0.5"
    tv.send_key.assert_called_once_with("KEY_VOLUP", times=3)


def test_multiple_keys_and_hold(tv) -> None:
    save_config(TVConfig(host="10.0.0.5"))
    run(["key", "up", "enter"], tv)
    assert [c.args[0] for c in tv.send_key.call_args_list] == ["KEY_UP", "KEY_ENTER"]
    run(["key", "power", "--hold", "3"], tv)
    tv.hold_key.assert_called_once_with("KEY_POWER", 3.0)


def test_invalid_key_fails_before_connecting(tv, capsys) -> None:
    save_config(TVConfig(host="10.0.0.5"))
    code, seen = run(["key", "vol up"], tv)
    assert code == cli.EXIT_USAGE and seen == []


@pytest.mark.parametrize(
    ("argv", "method", "args"),
    [
        (["vol", "up", "2"], "volume_up", (2,)),
        (["vol", "down"], "volume_down", (1,)),
        (["vol", "mute"], "mute", ()),
        (["ch", "up"], "channel_up", ()),
        (["ch", "42"], "channel", ("42",)),
        (["browser", "https://example.com"], "open_browser", ("https://example.com",)),
    ],
)
def test_simple_commands(tv, argv, method, args) -> None:
    save_config(TVConfig(host="10.0.0.5"))
    assert run(argv, tv)[0] == 0
    getattr(tv, method).assert_called_once_with(*args)


def test_app(tv, capsys) -> None:
    save_config(TVConfig(host="10.0.0.5"))
    tv.launch_app.return_value = "3201907018807"
    assert run(["app", "netflix"], tv)[0] == 0
    tv.launch_app.assert_called_once_with("netflix", via_rest=False)
    assert "3201907018807" in capsys.readouterr().out


def test_source(tv) -> None:
    save_config(TVConfig(host="10.0.0.5"))
    run(["source", "hdmi1"], tv)
    tv.send_key.assert_called_once_with("KEY_HDMI1")


def test_info_json(tv, capsys) -> None:
    save_config(TVConfig(host="10.0.0.5"))
    tv.info.return_value = TVInfo.from_rest("10.0.0.5", DEVICE_INFO)
    assert run(["info", "--json"], tv)[0] == 0
    assert '"model": "UE55TU8000"' in capsys.readouterr().out


def test_status_exit_codes(tv, capsys) -> None:
    save_config(TVConfig(host="10.0.0.5"))
    tv.is_on.return_value = True
    assert run(["status"], tv)[0] == 0
    tv.is_on.return_value = False
    assert run(["status"], tv)[0] == cli.EXIT_UNREACHABLE


def test_error_exit_codes(tv, capsys) -> None:
    save_config(TVConfig(host="10.0.0.5"))
    tv.send_key.side_effect = TVUnreachableError("TV is off")
    assert run(["key", "home"], tv)[0] == cli.EXIT_UNREACHABLE
    assert "TV is off" in capsys.readouterr().err
    tv.send_key.side_effect = TVPairingError("denied")
    assert run(["key", "home"], tv)[0] == cli.EXIT_PAIRING


def test_power(tv) -> None:
    save_config(TVConfig(host="10.0.0.5"))
    run(["power", "on", "--wait", "20"], tv)
    tv.power_on.assert_called_once_with(wait=20.0)
    run(["power", "off"], tv)
    tv.power_off.assert_called_once_with()
    run(["power"], tv)
    tv.power_toggle.assert_called_once_with()


def test_pair_saves_config(tv, capsys) -> None:
    tv.pair.return_value = "secret-token"
    info = TVInfo.from_rest("192.168.1.50", DEVICE_INFO)
    with mock.patch.object(cli.discovery, "probe", return_value=info):
        code, seen = run(["--host", "192.168.1.50", "pair"], tv)
    assert code == 0
    cfg = load_config()
    assert cfg.host == "192.168.1.50" and cfg.mac == "aa:bb:cc:dd:ee:ff"
    out = capsys.readouterr().out
    assert "secret-token" not in out  # the token is never printed


def test_pair_old_tv_uses_port_8001(tv) -> None:
    tv.pair.return_value = None
    info = TVInfo(host="192.168.1.60", token_auth=False)
    with mock.patch.object(cli.discovery, "probe", return_value=info):
        _, seen = run(["--host", "192.168.1.60", "pair"], tv)
    assert seen[0].port == 8001
    assert load_config().port == 8001


def test_pair_unreachable(tv) -> None:
    with mock.patch.object(cli.discovery, "probe", return_value=None):
        code, seen = run(["--host", "192.168.1.70", "pair"], tv)
    assert code == cli.EXIT_UNREACHABLE and seen == []


def test_discover_save(tv, capsys) -> None:
    info = TVInfo(host="192.168.1.50", model="UE55TU8000", mac="aa:bb:cc:dd:ee:ff")
    with mock.patch.object(cli.discovery, "discover", return_value=[info]):
        assert run(["discover", "--save", "--no-input"], tv)[0] == 0
    assert load_config().host == "192.168.1.50"
    assert "UE55TU8000" in capsys.readouterr().out


def test_discover_manual_ip(tv, monkeypatch, capsys) -> None:
    monkeypatch.setattr(cli, "_is_interactive", lambda: True)
    answers = iter(["192.168.1.99", "1"])
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(answers))
    info = TVInfo(host="192.168.1.99", model="QE65Q80")
    with mock.patch.object(cli.discovery, "discover", return_value=[]), \
         mock.patch.object(cli.discovery, "probe", return_value=info):
        assert run(["discover"], tv)[0] == 0
    assert load_config().host == "192.168.1.99"


def test_discover_nothing_non_interactive(tv) -> None:
    with mock.patch.object(cli.discovery, "discover", return_value=[]):
        assert run(["discover", "--no-input"], tv)[0] == cli.EXIT_UNREACHABLE


def test_config_set_and_show(tv, capsys) -> None:
    assert run(["config", "set", "mac", "AA-BB-CC-DD-EE-FF"], tv)[0] == 0
    assert run(["config", "set", "port", "8001"], tv)[0] == 0
    cfg = load_config()
    assert cfg.mac == "aa:bb:cc:dd:ee:ff" and cfg.port == 8001
    run(["config", "unset", "port"], tv)
    assert load_config().port == 8002
