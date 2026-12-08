from __future__ import annotations

import io
import json
import socket
from unittest import mock

from samsung_tv_controller import discovery
from samsung_tv_controller.models import TVInfo

from .conftest import DEVICE_INFO

SAMSUNG_REPLY = (
    b"HTTP/1.1 200 OK\r\n"
    b"CACHE-CONTROL: max-age=1800\r\n"
    b"LOCATION: http://192.168.1.50:7676/smp_15_\r\n"
    b"SERVER: SHP, UPnP/1.0, Samsung UPnP SDK/1.0\r\n"
    b"ST: urn:samsung.com:device:RemoteControlReceiver:1\r\n"
    b"USN: uuid:abc::urn:samsung.com:device:RemoteControlReceiver:1\r\n\r\n"
)
OTHER_REPLY = (
    b"HTTP/1.1 200 OK\r\nSERVER: Linux UPnP/1.0 SomeRouter\r\nST: upnp:rootdevice\r\n\r\n"
)


def test_msearch_format() -> None:
    msg = discovery.build_msearch("urn:x", mx=2).decode()
    assert msg.startswith("M-SEARCH * HTTP/1.1\r\n")
    assert "ST: urn:x\r\n" in msg and msg.endswith("\r\n\r\n")


def test_parse_and_filter() -> None:
    headers = discovery.parse_ssdp_response(SAMSUNG_REPLY)
    assert headers["location"] == "http://192.168.1.50:7676/smp_15_"
    assert discovery.looks_like_samsung_tv(headers)
    assert not discovery.looks_like_samsung_tv(discovery.parse_ssdp_response(OTHER_REPLY))


def test_ssdp_search_collects_samsung_ips() -> None:
    replies = [
        (SAMSUNG_REPLY, ("192.168.1.50", 1900)),
        (OTHER_REPLY, ("192.168.1.1", 1900)),
        (SAMSUNG_REPLY, ("192.168.1.50", 1900)),
    ]

    def recvfrom(_size: int):
        if replies:
            return replies.pop(0)
        raise socket.timeout

    with mock.patch("socket.socket") as sock_cls:
        sock = sock_cls.return_value.__enter__.return_value
        sock.recvfrom.side_effect = recvfrom
        found = discovery.ssdp_search(timeout=0.2)
    assert found == {"192.168.1.50"}
    assert sock.sendto.call_count == len(discovery.SEARCH_TARGETS)


def test_probe_parses_rest_info() -> None:
    body = io.BytesIO(json.dumps(DEVICE_INFO).encode())
    with mock.patch("urllib.request.urlopen") as urlopen:
        urlopen.return_value.__enter__.return_value = body
        info = discovery.probe("192.168.1.50")
    assert info == TVInfo.from_rest("192.168.1.50", DEVICE_INFO)
    assert info is not None and info.model == "UE55TU8000"
    assert urlopen.call_args.args[0] == "http://192.168.1.50:8001/api/v2/"


def test_probe_returns_none_when_unreachable() -> None:
    with mock.patch("urllib.request.urlopen", side_effect=OSError("refused")):
        assert discovery.probe("10.0.0.9") is None


def test_discover_keeps_tvs_without_rest() -> None:
    with mock.patch.object(discovery, "ssdp_search", return_value={"10.0.0.2", "10.0.0.3"}), \
         mock.patch.object(discovery, "probe", side_effect=[None, TVInfo(host="10.0.0.3", model="M")]):
        tvs = discovery.discover(timeout=0.1)
    assert [t.host for t in tvs] == ["10.0.0.2", "10.0.0.3"]
    assert tvs[1].model == "M"
