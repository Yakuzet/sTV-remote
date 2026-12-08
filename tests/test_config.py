from __future__ import annotations

import json
import stat
import sys
from pathlib import Path

import pytest

from samsung_tv_controller.config import (
    TokenStore,
    TVConfig,
    config_dir,
    load_config,
    save_config,
)
from samsung_tv_controller.errors import TVConfigError


def test_config_dir_override(isolated_config: Path) -> None:
    assert config_dir() == isolated_config


def test_config_dir_default(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("SAMSUNG_TV_CONFIG_DIR")
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    assert config_dir() == tmp_path / ".config" / "samsung-tv-controller"


def test_load_missing_config_gives_defaults() -> None:
    cfg = load_config()
    assert cfg.host is None and cfg.port == 8002


def test_config_roundtrip() -> None:
    save_config(TVConfig(host="10.0.0.5", port=8001, mac="aa:bb:cc:dd:ee:ff"))
    cfg = load_config()
    assert (cfg.host, cfg.port, cfg.mac) == ("10.0.0.5", 8001, "aa:bb:cc:dd:ee:ff")


def test_unknown_keys_ignored(isolated_config: Path) -> None:
    isolated_config.mkdir(parents=True)
    (isolated_config / "config.json").write_text(json.dumps({"host": "h", "junk": 1}))
    assert load_config().host == "h"


@pytest.mark.parametrize("content", ["not json", "[1, 2]"])
def test_broken_config(isolated_config: Path, content: str) -> None:
    isolated_config.mkdir(parents=True)
    (isolated_config / "config.json").write_text(content)
    with pytest.raises(TVConfigError):
        load_config()


def test_invalid_port() -> None:
    with pytest.raises(TVConfigError):
        TVConfig.from_dict({"port": 70000})


def test_token_store(token_store: TokenStore) -> None:
    assert token_store.get("1.2.3.4") is None
    token_store.set("1.2.3.4", "abc")
    token_store.set("5.6.7.8", "def")
    assert token_store.get("1.2.3.4") == "abc"
    assert token_store.delete("1.2.3.4") is True
    assert token_store.delete("1.2.3.4") is False
    assert token_store.get("5.6.7.8") == "def"
    assert not list(token_store.path.parent.glob("*.tmp"))


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permissions")
def test_token_file_is_private(token_store: TokenStore) -> None:
    token_store.set("1.2.3.4", "abc")
    assert stat.S_IMODE(token_store.path.stat().st_mode) == 0o600
    assert stat.S_IMODE(token_store.path.parent.stat().st_mode) == 0o700
