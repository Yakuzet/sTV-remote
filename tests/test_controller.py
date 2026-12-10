from __future__ import annotations

import socket

import pytest
import requests
import websocket
from samsungtvws import exceptions as tvws_exc

from samsung_tv_controller.controller import TVController
from samsung_tv_controller.errors import (
    TVCommandError,
    TVConfigError,
    TVConnectionLostError,
    TVPairingError,
    TVTimeoutError,
    TVUnreachableError,
)

from .conftest import FakeRemote, FakeRest


def test_requires_host() -> None:
    with pytest.raises(TVConfigError):
        TVController("")


def test_send_key_normalizes_and_connects_lazily(make_tv) -> None:
    tv = make_tv()
    assert FakeRemote.instances == []
    tv.send_key("volup", times=3)
    remote = FakeRemote.instances[0]
    assert ("send_key", "KEY_VOLUP", 3) in remote.calls
    assert remote.kwargs["port"] == 8002
    assert remote.kwargs["host"] == "192.168.1.50"


def test_connection_is_reused(make_tv) -> None:
    tv = make_tv()
    tv.volume_up()
    tv.mute()
    assert len(FakeRemote.instances) == 1


def test_stored_token_is_used(make_tv, token_store) -> None:
    token_store.set("192.168.1.50", "saved-token")
    FakeRemote.issued_token = None
    make_tv().home()
    assert FakeRemote.instances[0].kwargs["token"] == "saved-token"


def test_rotated_token_is_saved(make_tv, token_store) -> None:
    token_store.set("192.168.1.50", "old")
    FakeRemote.issued_token = "new"
    make_tv().home()
    assert token_store.get("192.168.1.50") == "new"


def test_pair_saves_token(make_tv, token_store) -> None:
    tv = make_tv()
    assert tv.pair(timeout=30) == "tok-123"
    assert FakeRemote.instances[0].kwargs["token"] is None
    assert FakeRemote.instances[0].kwargs["timeout"] == 30
    assert token_store.get("192.168.1.50") == "tok-123"


def test_pair_denied(make_tv) -> None:
    FakeRemote.open_error = tvws_exc.UnauthorizedError({"event": "ms.channel.unauthorized"})
    with pytest.raises(TVPairingError):
        make_tv().pair()


def test_pair_prompt_not_answered(make_tv) -> None:
    FakeRemote.open_error = tvws_exc.ConnectionFailure({"event": "ms.channel.timeOut"})
    with pytest.raises(TVPairingError, match="not answered"):
        make_tv().pair()


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (ConnectionRefusedError(), TVUnreachableError),
        (socket.timeout(), TVTimeoutError),
        (TimeoutError(), TVTimeoutError),
        (websocket.WebSocketTimeoutException(), TVTimeoutError),
        (OSError(113, "No route to host"), TVUnreachableError),
        (socket.gaierror(), TVUnreachableError),
        (websocket.WebSocketBadStatusException("bad", 403), TVCommandError),
    ],
)
def test_connect_errors_are_translated(make_tv, error, expected) -> None:
    FakeRemote.open_error = error
    with pytest.raises(expected):
        make_tv().send_key("HOME")


def test_reconnects_once_after_connection_lost(make_tv) -> None:
    tv = make_tv()
    tv.connect()
    FakeRemote.instances[0].fail_next = [websocket.WebSocketConnectionClosedException()]
    tv.send_key("ENTER")
    assert len(FakeRemote.instances) == 2
    assert ("send_key", "KEY_ENTER", 1) in FakeRemote.instances[1].calls


def test_gives_up_after_second_connection_loss(make_tv, monkeypatch) -> None:
    original_init = FakeRemote.__init__

    def always_broken(self, **kwargs):
        original_init(self, **kwargs)
        self.fail_next = [BrokenPipeError()]

    monkeypatch.setattr(FakeRemote, "__init__", always_broken)
    with pytest.raises(TVConnectionLostError):
        make_tv().send_key("ENTER")
    assert len(FakeRemote.instances) == 2


def test_channel_number(make_tv) -> None:
    tv = make_tv()
    tv.channel("105")
    keys = [c[1] for c in FakeRemote.instances[0].calls if c[0] == "send_key"]
    assert keys == ["KEY_1", "KEY_0", "KEY_5", "KEY_ENTER"]
    with pytest.raises(ValueError):
        tv.channel("abc")


def test_source(make_tv) -> None:
    make_tv().source("HDMI2")
    assert ("send_key", "KEY_HDMI2", 1) in FakeRemote.instances[0].calls


def test_launch_app_alias_and_native(make_tv) -> None:
    tv = make_tv()
    assert tv.launch_app("Netflix") == "3201907018807"
    tv.launch_app("browser")
    calls = FakeRemote.instances[0].calls
    assert ("run_app", "3201907018807", "DEEP_LINK") in calls
    assert ("run_app", "org.tizen.browser", "NATIVE_LAUNCH") in calls


def test_launch_app_via_rest(make_tv) -> None:
    assert make_tv().launch_app("youtube", via_rest=True) == "111299001912"
    assert FakeRemote.instances == []  # no WebSocket needed


def test_app_list(make_tv) -> None:
    apps = make_tv().app_list()
    assert apps[0].app_id == "111299001912" and apps[0].name == "YouTube"


def test_info(make_tv) -> None:
    info = make_tv().info()
    assert info.model == "UE55TU8000"
    assert info.mac == "AA:BB:CC:DD:EE:FF"
    assert info.token_auth is True
    assert info.is_on


def test_info_unreachable(make_tv) -> None:
    FakeRest.info = tvws_exc.HttpApiError("unreachable")
    with pytest.raises(TVUnreachableError):
        make_tv().info()


def test_info_read_timeout(make_tv) -> None:
    FakeRest.info = requests.ReadTimeout()
    with pytest.raises(TVTimeoutError):
        make_tv().info()


def test_power_on_when_already_on(make_tv) -> None:
    assert make_tv().power_on() is False


def test_power_on_uses_wol_when_unreachable(make_tv, monkeypatch) -> None:
    FakeRest.info = tvws_exc.HttpApiError("unreachable")
    sent: list[tuple[str, str]] = []
    monkeypatch.setattr(
        "samsung_tv_controller.wol.send_magic_packet",
        lambda mac, broadcast, host: sent.append((mac, broadcast, host)),
    )
    assert make_tv(mac="AA-BB-CC-DD-EE-FF").power_on() is True
    assert sent == [("aa:bb:cc:dd:ee:ff", "255.255.255.255", "192.168.1.50")]


def test_power_on_without_mac_fails(make_tv) -> None:
    FakeRest.info = tvws_exc.HttpApiError("unreachable")
    with pytest.raises(TVConfigError, match="MAC"):
        make_tv().power_on()


def test_power_on_from_network_standby_sends_key(make_tv) -> None:
    FakeRest.info = {"device": {"PowerState": "standby"}}
    assert make_tv().power_on() is True
    assert ("send_key", "KEY_POWER", 1) in FakeRemote.instances[0].calls


def test_power_off(make_tv) -> None:
    tv = make_tv()
    assert tv.power_off() is True
    assert ("send_key", "KEY_POWER", 1) in FakeRemote.instances[0].calls
    FakeRest.info = tvws_exc.HttpApiError("off")
    assert tv.power_off() is False


def test_context_manager_closes(make_tv) -> None:
    with make_tv() as tv:
        tv.home()
    assert FakeRemote.instances[0].connection is None
