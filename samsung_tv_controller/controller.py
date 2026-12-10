"""High-level, importable TV controller built on ``samsungtvws``.

Example::

    from samsung_tv_controller import TVController

    with TVController.from_config() as tv:
        tv.volume_up(3)
        tv.launch_app("netflix")

All errors are subclasses of :class:`samsung_tv_controller.errors.TVError`.
"""

from __future__ import annotations

import logging
import socket
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any, TypeVar

import requests
import websocket
from samsungtvws import SamsungTVWS, exceptions as tvws_exc
from samsungtvws.rest import SamsungTVRest

from . import keys, wol
from .config import DEFAULT_NAME, DEFAULT_PORT, DEFAULT_TIMEOUT, TokenStore, TVConfig, load_config
from .errors import (
    TVCommandError,
    TVConfigError,
    TVConnectionLostError,
    TVError,
    TVPairingError,
    TVTimeoutError,
    TVUnreachableError,
)
from .models import AppInfo, TVInfo

_LOG = logging.getLogger(__name__)
T = TypeVar("T")

REST_PORT = 8001  # device info endpoint; plain HTTP and no token needed
PAIR_TIMEOUT = 30.0  # time the user has to accept the prompt on the TV


@contextmanager
def translate_errors(host: str, action: str = "talk to the TV") -> Iterator[None]:
    """Map library/socket exceptions to this package's TVError hierarchy."""
    try:
        yield
    except TVError:
        raise
    except tvws_exc.UnauthorizedError as exc:
        raise TVPairingError(
            f"The TV at {host} refused the connection. Accept the prompt on the TV, "
            "or allow this device under Settings > General > External Device Manager "
            "> Device Connection Manager > Device List, then run `tv pair` again."
        ) from exc
    except tvws_exc.ConnectionFailure as exc:
        detail = str(exc)
        if "timeout" in detail.lower():
            raise TVPairingError(
                f"The permission prompt on the TV at {host} was not answered in time."
            ) from exc
        raise TVCommandError(f"Unexpected reply from the TV at {host}: {detail}") from exc
    except tvws_exc.HttpApiError as exc:
        raise TVUnreachableError(
            f"TV at {host} is unreachable over HTTP (off, wrong IP or not supported)."
        ) from exc
    except (websocket.WebSocketTimeoutException, requests.Timeout, TimeoutError) as exc:
        # socket.timeout is an alias of TimeoutError on 3.10+
        raise TVTimeoutError(
            f"Timed out trying to {action} at {host}. Is the TV on and on the same network?"
        ) from exc
    except (
        websocket.WebSocketConnectionClosedException,
        ConnectionResetError,
        ConnectionAbortedError,
        BrokenPipeError,
    ) as exc:
        raise TVConnectionLostError(f"Connection to the TV at {host} was lost.") from exc
    except requests.ConnectionError as exc:
        raise TVUnreachableError(f"Cannot connect to the TV at {host}.") from exc
    except (ConnectionRefusedError, socket.gaierror) as exc:
        raise TVUnreachableError(
            f"Cannot connect to the TV at {host}: {exc}. The TV may be off or the "
            "IP address may be wrong."
        ) from exc
    except OSError as exc:  # no route to host, network unreachable, ...
        raise TVUnreachableError(f"Cannot reach the TV at {host}: {exc}") from exc
    except (
        websocket.WebSocketException,
        tvws_exc.ResponseError,
        tvws_exc.MessageError,
    ) as exc:
        raise TVCommandError(f"The TV at {host} returned an error: {exc}") from exc


class TVController:
    """Control one Samsung TV over the LAN.

    The WebSocket connection opens lazily on the first command and stays open
    until :meth:`close` (or the end of a ``with`` block). If the connection
    drops, the next command reconnects once before giving up.
    """

    def __init__(
        self,
        host: str,
        *,
        port: int = DEFAULT_PORT,
        token: str | None = None,
        token_store: TokenStore | None = None,
        mac: str | None = None,
        name: str = DEFAULT_NAME,
        timeout: float = DEFAULT_TIMEOUT,
        wol_broadcast: str = "255.255.255.255",
        key_press_delay: float = 0.25,
        remote_factory: Callable[..., Any] = SamsungTVWS,
        rest_factory: Callable[..., Any] = SamsungTVRest,
    ) -> None:
        if not host:
            raise TVConfigError("No TV host given. Run `tv discover` or pass --host.")
        self.host = host
        self.port = port
        self.token_store = token_store
        self.token = token if token is not None else (
            token_store.get(host) if token_store else None
        )
        self.mac = wol.normalize_mac(mac) if mac else None
        self.name = name
        self.timeout = timeout
        self.wol_broadcast = wol_broadcast
        self.key_press_delay = key_press_delay
        self._remote_factory = remote_factory
        self._rest_factory = rest_factory
        self._remote: Any | None = None

    # ------------------------------------------------------------------ setup
    @classmethod
    def from_config(
        cls,
        config: TVConfig | None = None,
        *,
        host: str | None = None,
        token_store: TokenStore | None = None,
        **kwargs: Any,
    ) -> TVController:
        """Build a controller from ``config.json``; ``host`` overrides the stored one."""
        cfg = config or load_config()
        return cls(
            host or cfg.host or "",
            port=cfg.port,
            token_store=token_store or TokenStore(),
            mac=cfg.mac,
            name=cfg.name,
            timeout=cfg.timeout,
            wol_broadcast=cfg.wol_broadcast,
            **kwargs,
        )

    def __enter__(self) -> TVController:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # ------------------------------------------------------------- connection
    @property
    def connected(self) -> bool:
        return self._remote is not None and getattr(self._remote, "connection", None) is not None

    def _new_remote(self, token: str | None, timeout: float) -> Any:
        return self._remote_factory(
            host=self.host,
            token=token,
            port=self.port,
            timeout=timeout,
            key_press_delay=self.key_press_delay,
            name=self.name,
        )

    def connect(self) -> None:
        """Open the WebSocket connection (no-op if already open)."""
        if self.connected:
            return
        remote = self._new_remote(self.token, self.timeout)
        with translate_errors(self.host, "connect"):
            remote.open()
        self._remote = remote
        self._store_token(getattr(remote, "token", None))

    def close(self) -> None:
        remote, self._remote = self._remote, None
        if remote is not None:
            try:
                remote.close()
            except Exception as exc:  # closing a dead socket must not raise
                _LOG.debug("Ignoring error while closing: %s", exc)

    def _store_token(self, token: str | None) -> None:
        """Remember a new/rotated token. Never logged."""
        if not token or token == self.token:
            return
        self.token = token
        if self.token_store is not None:
            self.token_store.set(self.host, token)
            _LOG.debug("Saved a new token for %s", self.host)

    def _call(self, action: str, fn: Callable[[Any], T]) -> T:
        """Run ``fn(remote)``; reconnect and retry once if the link dropped."""
        for attempt in (1, 2):
            self.connect()
            assert self._remote is not None
            try:
                with translate_errors(self.host, action):
                    return fn(self._remote)
            except TVConnectionLostError:
                self.close()
                if attempt == 2:
                    raise
                _LOG.debug("Connection lost during %s; reconnecting", action)
        raise AssertionError("unreachable")

    # ---------------------------------------------------------------- pairing
    def pair(self, timeout: float = PAIR_TIMEOUT) -> str | None:
        """Connect without a token so the TV shows its permission prompt.

        Returns the token the TV issued (also saved to the token store), or
        None if the TV does not use tokens (port 8001 / older models).
        """
        self.close()
        remote = self._new_remote(None, timeout)
        with translate_errors(self.host, "pair"):
            remote.open()
        token = getattr(remote, "token", None)
        self.token = None  # force _store_token to save it
        self._store_token(token)
        self._remote = remote
        return token

    # ------------------------------------------------------------------- keys
    def send_key(self, key: str, times: int = 1) -> None:
        code = keys.normalize_key(key)
        if times < 1:
            raise ValueError("times must be >= 1")
        self._call(f"send {code}", lambda r: r.send_key(code, times=times))

    def hold_key(self, key: str, seconds: float) -> None:
        code = keys.normalize_key(key)
        self._call(f"hold {code}", lambda r: r.hold_key(code, seconds))

    def volume_up(self, steps: int = 1) -> None:
        self.send_key("KEY_VOLUP", steps)

    def volume_down(self, steps: int = 1) -> None:
        self.send_key("KEY_VOLDOWN", steps)

    def mute(self) -> None:
        self.send_key("KEY_MUTE")

    def channel_up(self, steps: int = 1) -> None:
        self.send_key("KEY_CHUP", steps)

    def channel_down(self, steps: int = 1) -> None:
        self.send_key("KEY_CHDOWN", steps)

    def channel(self, number: int | str) -> None:
        """Tune to a channel number by typing its digits and pressing Enter."""
        digits = str(number).strip()
        if not digits.isdigit():
            raise ValueError(f"Channel must be a number, got {number!r}")
        for d in digits:
            self.send_key(f"KEY_{d}")
        self.send_key("KEY_ENTER")

    def up(self) -> None:
        self.send_key("KEY_UP")

    def down(self) -> None:
        self.send_key("KEY_DOWN")

    def left(self) -> None:
        self.send_key("KEY_LEFT")

    def right(self) -> None:
        self.send_key("KEY_RIGHT")

    def enter(self) -> None:
        self.send_key("KEY_ENTER")

    def back(self) -> None:
        self.send_key("KEY_RETURN")

    def home(self) -> None:
        self.send_key("KEY_HOME")

    def menu(self) -> None:
        self.send_key("KEY_MENU")

    def source(self, name: str = "menu") -> None:
        """Switch input: ``hdmi1``..``hdmi4``, ``hdmi`` (cycle), ``tv`` or ``menu``."""
        self.send_key(keys.resolve_source(name))

    # ------------------------------------------------------------------- apps
    def launch_app(self, name_or_id: str, *, via_rest: bool = False) -> str:
        """Start an app by friendly name (``netflix``) or Tizen app ID. Returns the ID."""
        app_id = keys.resolve_app(name_or_id)
        if via_rest:
            rest = self._rest_factory(self.host, port=REST_PORT, timeout=self.timeout)
            with translate_errors(self.host, f"launch {app_id}"):
                rest.rest_app_run(app_id)
            return app_id
        app_type = "NATIVE_LAUNCH" if app_id.startswith("org.tizen.") else "DEEP_LINK"
        self._call(f"launch {app_id}", lambda r: r.run_app(app_id, app_type))
        return app_id

    def open_browser(self, url: str) -> None:
        self._call("open the browser", lambda r: r.open_browser(url))

    def app_list(self) -> list[AppInfo]:
        """Installed apps. Not every model answers this request."""
        try:
            apps = self._call("list apps", lambda r: r.app_list())
        except TVTimeoutError as exc:
            raise TVCommandError("This TV did not answer the app list request.") from exc
        return [
            AppInfo(app_id=str(a.get("appId", "")), name=str(a.get("name", "")))
            for a in apps or []
        ]

    # ------------------------------------------------------------- info/power
    def info(self) -> TVInfo:
        """Device info over REST. Does not need pairing."""
        rest = self._rest_factory(self.host, port=REST_PORT, timeout=self.timeout)
        with translate_errors(self.host, "read device info"):
            data = rest.rest_device_info()
        if not isinstance(data, dict) or not data:
            raise TVCommandError(f"The TV at {self.host} returned empty device info.")
        return TVInfo.from_rest(self.host, data)

    def is_on(self) -> bool:
        """True if the TV answers and is not in standby."""
        try:
            return self.info().is_on
        except (TVUnreachableError, TVCommandError):
            return False

    def wake(self) -> None:
        """Send a Wake-on-LAN magic packet (needs the TV's MAC address)."""
        if not self.mac:
            raise TVConfigError(
                "No MAC address configured. Run `tv config set mac AA:BB:CC:DD:EE:FF` "
                "(or `tv pair`, which stores it automatically)."
            )
        try:
            wol.send_magic_packet(self.mac, self.wol_broadcast, host=self.host)
        except OSError as exc:
            raise TVError(f"Could not send the Wake-on-LAN packet: {exc}") from exc

    def power_on(self, wait: float = 0.0) -> bool:
        """Turn the TV on. Returns False if it was already on.

        If the TV still answers on the network (standby with network kept
        alive) it gets KEY_POWER; otherwise a Wake-on-LAN packet is sent.
        ``wait`` > 0 polls until the TV reports it is on, or raises TVTimeoutError.
        """
        try:
            state = self.info()
        except (TVUnreachableError, TVCommandError):
            state = None
        if state is not None and state.is_on:
            return False
        if state is not None:
            self.send_key("KEY_POWER")
        else:
            self.wake()
        if wait > 0:
            deadline = time.monotonic() + wait
            while time.monotonic() < deadline:
                if self.is_on():
                    return True
                time.sleep(1.0)
            raise TVTimeoutError(f"The TV at {self.host} did not turn on within {wait:g}s.")
        return True

    def power_off(self) -> bool:
        """Turn the TV off. Returns False if it was already off/unreachable."""
        if not self.is_on():
            return False
        self.send_key("KEY_POWER")
        self.close()  # the TV drops the socket when it powers down
        return True

    def power_toggle(self) -> None:
        self.send_key("KEY_POWER")
