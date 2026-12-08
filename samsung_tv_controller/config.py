"""Settings and token storage under ``~/.config/samsung-tv-controller/``.

* ``config.json`` holds non-secret settings (host, port, MAC, ...).
* ``token.json`` holds pairing tokens, keyed by TV host. It is written with
  mode 0600 (owner read/write only) on POSIX systems.

Set ``SAMSUNG_TV_CONFIG_DIR`` to use another directory.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field, fields, replace
from pathlib import Path
from typing import Any

from .errors import TVConfigError
from .shortcuts import Shortcut, default_shortcut_dicts, parse_shortcuts

APP_DIR_NAME = "samsung-tv-controller"
CONFIG_FILE = "config.json"
TOKEN_FILE = "token.json"

DEFAULT_PORT = 8002  # SSL WebSocket; required for token auth on 2017+ TVs
DEFAULT_TIMEOUT = 5.0
DEFAULT_NAME = "SamsungTVController"


def config_dir() -> Path:
    """Return the configuration directory (not created)."""
    override = os.environ.get("SAMSUNG_TV_CONFIG_DIR")
    if override:
        return Path(override).expanduser()
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg).expanduser() if xdg else Path.home() / ".config"
    return base / APP_DIR_NAME


@dataclass
class TVConfig:
    """Connection settings for one TV."""

    host: str | None = None
    port: int = DEFAULT_PORT
    mac: str | None = None
    name: str = DEFAULT_NAME  # client name shown on the TV's permission prompt
    timeout: float = DEFAULT_TIMEOUT
    # Broadcast address for Wake-on-LAN; the subnet broadcast (e.g. 192.168.1.255)
    # works better than the global one on some networks.
    wol_broadcast: str = "255.255.255.255"
    # Shortcut buttons shown in the app / `tv shortcut`; see shortcuts.py.
    shortcuts: list[dict[str, str]] = field(default_factory=default_shortcut_dicts)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TVConfig:
        known = {f.name for f in fields(cls)}
        cfg = cls(**{k: v for k, v in data.items() if k in known})
        cfg.validate()
        return cfg

    def validate(self) -> None:
        if not isinstance(self.port, int) or not 0 < self.port < 65536:
            raise TVConfigError(f"Invalid port: {self.port!r}")
        if not isinstance(self.timeout, (int, float)) or self.timeout <= 0:
            raise TVConfigError(f"Invalid timeout: {self.timeout!r}")
        parse_shortcuts(self.shortcuts)

    def get_shortcuts(self) -> list[Shortcut]:
        return parse_shortcuts(self.shortcuts)

    def with_shortcuts(self, items: list[Shortcut]) -> TVConfig:
        return replace(self, shortcuts=[s.to_dict() for s in items])

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _read_json(path: Path) -> dict[str, Any]:
    try:
        with path.open(encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        return {}
    except (OSError, json.JSONDecodeError) as exc:
        raise TVConfigError(f"Cannot read {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise TVConfigError(f"{path} must contain a JSON object")
    return data


def _write_json_private(path: Path, data: dict[str, Any]) -> None:
    """Write JSON atomically, readable only by the owner (0600 on POSIX)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if sys.platform != "win32":
        os.chmod(path.parent, 0o700)
    tmp = path.with_suffix(path.suffix + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
            fh.write("\n")
        if sys.platform != "win32":
            os.chmod(tmp, 0o600)  # in case umask or an old file interfered
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def load_config(directory: Path | None = None) -> TVConfig:
    return TVConfig.from_dict(_read_json((directory or config_dir()) / CONFIG_FILE))


def save_config(cfg: TVConfig, directory: Path | None = None) -> Path:
    cfg.validate()
    path = (directory or config_dir()) / CONFIG_FILE
    _write_json_private(path, cfg.to_dict())
    return path


class TokenStore:
    """Pairing tokens on disk, one per TV host."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or config_dir() / TOKEN_FILE

    def _tokens(self) -> dict[str, str]:
        tokens = _read_json(self.path).get("tokens", {})
        if not isinstance(tokens, dict):
            raise TVConfigError(f"{self.path}: 'tokens' must be an object")
        return {str(k): str(v) for k, v in tokens.items()}

    def get(self, host: str) -> str | None:
        return self._tokens().get(host)

    def set(self, host: str, token: str) -> None:
        tokens = self._tokens()
        tokens[host] = token
        _write_json_private(self.path, {"tokens": tokens})

    def delete(self, host: str) -> bool:
        tokens = self._tokens()
        if tokens.pop(host, None) is None:
            return False
        _write_json_private(self.path, {"tokens": tokens})
        return True
