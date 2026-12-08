"""Shared fixtures. No test touches the network or the real config directory."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from samsung_tv_controller.config import TokenStore
from samsung_tv_controller.controller import TVController

DEVICE_INFO: dict[str, Any] = {
    "device": {
        "OS": "Tizen",
        "PowerState": "on",
        "TokenAuthSupport": "true",
        "ip": "192.168.1.50",
        "model": "20_NIKEM_UHD",
        "modelName": "UE55TU8000",
        "name": "[TV] Living Room",
        "networkType": "wireless",
        "resolution": "3840x2160",
        "wifiMac": "AA:BB:CC:DD:EE:FF",
    },
    "name": "[TV] Living Room",
    "type": "Samsung SmartTV",
}


@pytest.fixture(autouse=True)
def isolated_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    cfg_dir = tmp_path / "cfg"
    monkeypatch.setenv("SAMSUNG_TV_CONFIG_DIR", str(cfg_dir))
    return cfg_dir


class FakeRemote:
    """Stands in for samsungtvws.SamsungTVWS."""

    instances: list[FakeRemote] = []
    open_error: BaseException | None = None
    issued_token: str | None = "tok-123"

    def __init__(self, **kwargs: Any) -> None:
        self.kwargs = kwargs
        self.token: str | None = kwargs.get("token")
        self.connection: object | None = None
        self.calls: list[tuple[Any, ...]] = []
        self.fail_next: list[BaseException] = []
        FakeRemote.instances.append(self)

    def open(self) -> object:
        if FakeRemote.open_error is not None:
            raise FakeRemote.open_error
        if FakeRemote.issued_token and self.token != FakeRemote.issued_token:
            self.token = FakeRemote.issued_token
        self.connection = object()
        return self.connection

    def close(self) -> None:
        self.connection = None
        self.calls.append(("close",))

    def _maybe_fail(self) -> None:
        if self.fail_next:
            raise self.fail_next.pop(0)

    def send_key(self, key: str, times: int = 1) -> None:
        self._maybe_fail()
        self.calls.append(("send_key", key, times))

    def hold_key(self, key: str, seconds: float) -> None:
        self.calls.append(("hold_key", key, seconds))

    def run_app(self, app_id: str, app_type: str = "DEEP_LINK", meta_tag: str = "") -> None:
        self.calls.append(("run_app", app_id, app_type))

    def open_browser(self, url: str) -> None:
        self.calls.append(("open_browser", url))

    def app_list(self) -> list[dict[str, Any]]:
        return [{"appId": "111299001912", "name": "YouTube"}]


class FakeRest:
    info: dict[str, Any] | BaseException = DEVICE_INFO

    def __init__(self, host: str, port: int = 8001, timeout: float | None = None) -> None:
        self.host, self.port, self.timeout = host, port, timeout
        self.ran: list[str] = []

    def rest_device_info(self) -> dict[str, Any]:
        if isinstance(FakeRest.info, BaseException):
            raise FakeRest.info
        return FakeRest.info

    def rest_app_run(self, app_id: str) -> dict[str, Any]:
        self.ran.append(app_id)
        return {}


@pytest.fixture(autouse=True)
def reset_fakes() -> None:
    FakeRemote.instances = []
    FakeRemote.open_error = None
    FakeRemote.issued_token = "tok-123"
    FakeRest.info = DEVICE_INFO


@pytest.fixture
def token_store(isolated_config: Path) -> TokenStore:
    return TokenStore(isolated_config / "token.json")


@pytest.fixture
def make_tv(token_store: TokenStore):
    def factory(**kwargs: Any) -> TVController:
        kwargs.setdefault("token_store", token_store)
        return TVController(
            kwargs.pop("host", "192.168.1.50"),
            remote_factory=FakeRemote,
            rest_factory=FakeRest,
            **kwargs,
        )

    return factory
