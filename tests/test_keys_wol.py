from __future__ import annotations

from unittest import mock

import pytest

from samsung_tv_controller import keys, wol


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("VOLUP", "KEY_VOLUP"),
        ("volup", "KEY_VOLUP"),
        ("KEY_VOLUP", "KEY_VOLUP"),
        ("back", "KEY_RETURN"),
        ("ok", "KEY_ENTER"),
        ("7", "KEY_7"),
        ("ch-list", "KEY_CH_LIST"),
        ("ambient", "KEY_AMBIENT"),  # unknown names pass through as KEY_*
    ],
)
def test_normalize_key(given: str, expected: str) -> None:
    assert keys.normalize_key(given) == expected


@pytest.mark.parametrize("bad", ["", "  ", "vol up", "KEY_?"])
def test_normalize_key_rejects(bad: str) -> None:
    with pytest.raises(ValueError):
        keys.normalize_key(bad)


def test_resolve_app() -> None:
    assert keys.resolve_app("Netflix") == keys.APPS["netflix"]
    assert keys.resolve_app("Disney+") == keys.APPS["disney"]
    assert keys.resolve_app("3201234") == "3201234"


def test_resolve_source() -> None:
    assert keys.resolve_source("HDMI 1") == "KEY_HDMI1"
    with pytest.raises(ValueError):
        keys.resolve_source("hdmi9")


@pytest.mark.parametrize(
    "mac", ["AA:BB:CC:DD:EE:FF", "aa-bb-cc-dd-ee-ff", "aabb.ccdd.eeff", "AABBCCDDEEFF"]
)
def test_normalize_mac(mac: str) -> None:
    assert wol.normalize_mac(mac) == "aa:bb:cc:dd:ee:ff"


def test_normalize_mac_rejects() -> None:
    with pytest.raises(ValueError):
        wol.normalize_mac("aa:bb:cc")


def test_magic_packet_layout() -> None:
    packet = wol.magic_packet("aa:bb:cc:dd:ee:ff")
    assert len(packet) == 102
    assert packet[:6] == b"\xff" * 6
    assert packet[6:] == bytes.fromhex("aabbccddeeff") * 16


def test_send_magic_packet_broadcasts() -> None:
    with mock.patch("socket.socket") as sock_cls:
        sock = sock_cls.return_value.__enter__.return_value
        targets = wol.send_magic_packet("aa:bb:cc:dd:ee:ff", "192.168.1.255", repeat=2)
    sock.setsockopt.assert_called_once()
    sock.bind.assert_not_called()
    assert targets == [("192.168.1.255", 9), ("192.168.1.255", 7)]
    assert sock.sendto.call_count == 4
    sock.sendto.assert_called_with(wol.magic_packet("aa:bb:cc:dd:ee:ff"), ("192.168.1.255", 7))


def test_send_magic_packet_uses_interface_towards_tv() -> None:
    with mock.patch.object(wol, "local_ip_for", return_value="192.168.0.102"),          mock.patch("socket.socket") as sock_cls:
        sock = sock_cls.return_value.__enter__.return_value
        targets = wol.send_magic_packet("aa:bb:cc:dd:ee:ff", host="192.168.0.169", repeat=1)
    sock.bind.assert_called_once_with(("192.168.0.102", 0))
    assert targets == [
        ("255.255.255.255", 9), ("255.255.255.255", 7),
        ("192.168.0.255", 9), ("192.168.0.255", 7),
    ]


def test_directed_broadcast() -> None:
    assert wol.directed_broadcast("192.168.0.102") == "192.168.0.255"
