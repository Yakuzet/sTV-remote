"""Find Samsung TVs on the LAN with SSDP (UPnP), then ask each for its details.

Only the standard library is used. mDNS is not implemented because it would
need an extra dependency; every Tizen TV answers SSDP anyway.
"""

from __future__ import annotations

import json
import logging
import socket
import time
import urllib.error
import urllib.request
from collections.abc import Iterable
from typing import Any

from .models import TVInfo

_LOG = logging.getLogger(__name__)

SSDP_ADDR = ("239.255.255.250", 1900)
SEARCH_TARGETS = (
    "urn:samsung.com:device:RemoteControlReceiver:1",
    "urn:dial-multiscreen-org:service:dial:1",
)
REST_PORT = 8001


def build_msearch(st: str, mx: int = 2) -> bytes:
    return (
        "M-SEARCH * HTTP/1.1\r\n"
        f"HOST: {SSDP_ADDR[0]}:{SSDP_ADDR[1]}\r\n"
        'MAN: "ssdp:discover"\r\n'
        f"MX: {mx}\r\n"
        f"ST: {st}\r\n"
        "\r\n"
    ).encode("ascii")


def parse_ssdp_response(data: bytes) -> dict[str, str]:
    """Parse an SSDP response into a dict with lower-case header names."""
    headers: dict[str, str] = {}
    lines = data.decode("utf-8", errors="replace").split("\r\n")
    for line in lines[1:]:
        name, sep, value = line.partition(":")
        if sep:
            headers[name.strip().lower()] = value.strip()
    return headers


def looks_like_samsung_tv(headers: dict[str, str]) -> bool:
    blob = " ".join(headers.get(h, "") for h in ("st", "usn", "server")).lower()
    return "samsung" in blob or headers.get("st", "") in SEARCH_TARGETS


def ssdp_search(timeout: float = 3.0, targets: Iterable[str] = SEARCH_TARGETS) -> set[str]:
    """Return the IPs that answered an SSDP search for Samsung TV services."""
    found: set[str] = set()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP) as sock:
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
        sock.settimeout(0.5)
        for st in targets:
            sock.sendto(build_msearch(st, mx=max(1, int(timeout))), SSDP_ADDR)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                data, (ip, _port) = sock.recvfrom(65507)
            except socket.timeout:
                continue
            except OSError as exc:  # e.g. network down
                _LOG.debug("SSDP receive failed: %s", exc)
                break
            if looks_like_samsung_tv(parse_ssdp_response(data)):
                found.add(ip)
    return found


def fetch_device_info(host: str, timeout: float = 3.0) -> dict[str, Any]:
    """GET http://<host>:8001/api/v2/ - works without pairing."""
    url = f"http://{host}:{REST_PORT}/api/v2/"
    with urllib.request.urlopen(url, timeout=timeout) as resp:  # noqa: S310 (LAN only)
        payload = json.loads(resp.read().decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("Unexpected device info payload")
    return payload


def probe(host: str, timeout: float = 3.0) -> TVInfo | None:
    """Return TV info for ``host``, or None if it does not look like a Samsung TV."""
    try:
        return TVInfo.from_rest(host, fetch_device_info(host, timeout))
    except (OSError, urllib.error.URLError, ValueError) as exc:
        _LOG.debug("Probe of %s failed: %s", host, exc)
        return None


def discover(timeout: float = 3.0) -> list[TVInfo]:
    """Search the LAN and return info for every TV that answered.

    A TV that answered SSDP but not the REST probe is still listed, with only
    its IP filled in.
    """
    results: list[TVInfo] = []
    for ip in sorted(ssdp_search(timeout)):
        results.append(probe(ip, timeout) or TVInfo(host=ip))
    return results
