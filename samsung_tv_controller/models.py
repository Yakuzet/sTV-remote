"""Plain data objects returned by the controller and discovery."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class TVInfo:
    """Device info as reported by the TV's REST endpoint (``/api/v2/``)."""

    host: str
    name: str | None = None
    model: str | None = None  # e.g. "UE55TU8000"
    model_code: str | None = None  # internal platform code, e.g. "20_NIKEM_UHD"
    mac: str | None = None
    os: str | None = None
    resolution: str | None = None
    power_state: str | None = None  # "on" / "standby"; absent on older TVs
    token_auth: bool | None = None  # True -> pair over port 8002
    network_type: str | None = None
    raw: dict[str, Any] = field(default_factory=dict, repr=False, compare=False)

    @property
    def is_on(self) -> bool:
        """Answering REST means awake; newer TVs also report standby explicitly."""
        return (self.power_state or "on").lower() == "on"

    @classmethod
    def from_rest(cls, host: str, data: dict[str, Any]) -> TVInfo:
        device = data.get("device") or {}

        def text(key: str) -> str | None:
            value = device.get(key)
            return str(value) if value not in (None, "") else None

        token_auth = text("TokenAuthSupport")
        return cls(
            host=text("ip") or host,
            name=text("name") or (str(data["name"]) if data.get("name") else None),
            model=text("modelName"),
            model_code=text("model"),
            mac=text("wifiMac"),
            os=text("OS"),
            resolution=text("resolution"),
            power_state=text("PowerState"),
            token_auth=None if token_auth is None else token_auth.lower() == "true",
            network_type=text("networkType"),
            raw=data,
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "host": self.host,
            "name": self.name,
            "model": self.model,
            "model_code": self.model_code,
            "mac": self.mac,
            "os": self.os,
            "resolution": self.resolution,
            "power_state": self.power_state,
            "token_auth": self.token_auth,
            "network_type": self.network_type,
        }


@dataclass(frozen=True)
class AppInfo:
    app_id: str
    name: str
