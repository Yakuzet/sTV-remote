"""Wake-on-LAN magic packets (standard library only)."""

from __future__ import annotations

import re
import socket

_MAC_RE = re.compile(r"^[0-9A-Fa-f]{12}$")


def normalize_mac(mac: str) -> str:
    """Return the MAC as ``aa:bb:cc:dd:ee:ff``; accepts ``:``, ``-``, ``.`` or none."""
    raw = re.sub(r"[:\-.\s]", "", mac)
    if not _MAC_RE.match(raw):
        raise ValueError(f"Invalid MAC address: {mac!r}")
    raw = raw.lower()
    return ":".join(raw[i : i + 2] for i in range(0, 12, 2))


def magic_packet(mac: str) -> bytes:
    """6 x 0xFF followed by the MAC repeated 16 times."""
    mac_bytes = bytes.fromhex(normalize_mac(mac).replace(":", ""))
    return b"\xff" * 6 + mac_bytes * 16


def send_magic_packet(
    mac: str, broadcast: str = "255.255.255.255", port: int = 9, repeat: int = 3
) -> None:
    """Broadcast a magic packet over UDP. Sent a few times because UDP is lossy."""
    packet = magic_packet(mac)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        for _ in range(repeat):
            sock.sendto(packet, (broadcast, port))
