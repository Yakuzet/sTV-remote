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


WOL_PORTS = (9, 7)


def local_ip_for(host: str) -> str | None:
    """IP of the local interface that routes to ``host`` (no packet is sent)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect((host, 9))
            ip = probe.getsockname()[0]
    except OSError:
        return None
    return None if ip.startswith(("0.", "127.")) else ip


def directed_broadcast(ip: str) -> str:
    """Broadcast address of ``ip`` assuming a /24 home network (192.168.0.x -> .255)."""
    return ".".join(ip.split(".")[:3] + ["255"])


def send_magic_packet(
    mac: str,
    broadcast: str = "255.255.255.255",
    port: int | None = None,
    repeat: int = 3,
    host: str | None = None,
) -> list[tuple[str, int]]:
    """Broadcast a magic packet over UDP and return the (address, port) targets.

    With ``host`` (the TV's last known IP) the packet leaves through the
    network card that reaches the TV. Without that, Windows PCs with several
    adapters (Hyper-V, VPN, WSL) often send 255.255.255.255 out of the wrong
    one. The subnet broadcast is added too, and ports 9 and 7 are both used.
    UDP is lossy, so every packet is sent ``repeat`` times.
    """
    packet = magic_packet(mac)
    local_ip = local_ip_for(host) if host else None
    addresses = [broadcast]
    if local_ip and directed_broadcast(local_ip) not in addresses:
        addresses.append(directed_broadcast(local_ip))
    ports = (port,) if port else WOL_PORTS
    targets = [(addr, p) for addr in addresses for p in ports]
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        if local_ip:
            sock.bind((local_ip, 0))
        for _ in range(repeat):
            for target in targets:
                sock.sendto(packet, target)
    return targets
