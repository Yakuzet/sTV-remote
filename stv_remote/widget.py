"""Python side of the Android home-screen widget.

The widget itself is Java (android/java/.../widget). It calls these functions
through Chaquopy, so they take and return plain strings, never raise, and
do not import Toga.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any

from . import layout as lay

DEFAULT_BG = "#262a31"
PRESSABLE = (lay.KIND_KEY, lay.KIND_APP, lay.KIND_POWER)


def _use_config_dir(config_dir: str) -> None:
    # Same folder the app uses (Toga's paths.config); see STVRemote.startup.
    if config_dir:
        os.environ.setdefault("SAMSUNG_TV_CONFIG_DIR", config_dir)
    logging.getLogger("samsungtvws").setLevel(logging.WARNING)  # it logs tokens


def widget_entry(b: lay.RemoteButton) -> dict[str, Any]:
    """Everything the Java side needs to draw and run one button."""
    data: dict[str, Any] = b.to_dict()
    data["title"] = b.title
    data["bg"] = lay.COLORS.get(b.color) or DEFAULT_BG
    data["dark"] = b.color in ("light", "yellow")
    return data


def buttons_json(config_dir: str) -> str:
    """The remote's buttons that can go on a widget, as a JSON list."""
    try:
        _use_config_dir(config_dir)
        from samsung_tv_controller import config as tvconfig

        try:
            old = tvconfig.load_config().shortcuts
        except Exception:
            old = []
        buttons = lay.load_layout(tvconfig.config_dir() / lay.LAYOUT_FILE, old)
        return json.dumps([widget_entry(b) for b in buttons if b.kind in PRESSABLE])
    except Exception as exc:  # never crash the widget host
        logging.getLogger(__name__).warning("buttons_json failed: %s", exc)
        return json.dumps([widget_entry(b) for b in lay.default_layout() if b.kind in PRESSABLE])


def run_button(tv: Any, b: lay.RemoteButton) -> None:
    if b.kind == lay.KIND_KEY:
        tv.send_key(b.value)
    elif b.kind == lay.KIND_APP:
        tv.launch_app(b.value)
    elif b.kind == lay.KIND_POWER:
        if tv.is_on():
            tv.power_off()
        else:
            tv.power_on()
    else:
        raise ValueError(f"Bu tuş widget'ta kullanılamaz: {b.kind}")


def press(config_dir: str, button: str, controller_factory: Any = None) -> str:
    """Run one widget button. Returns "" on success, else a short Turkish message."""
    try:
        _use_config_dir(config_dir)
        from samsung_tv_controller import (
            TVConfigError,
            TVController,
            TVError,
            TVPairingError,
            TVUnreachableError,
        )
        from samsung_tv_controller import config as tvconfig

        data = json.loads(button)
        b = lay.RemoteButton.from_dict({k: v for k, v in data.items() if k != "title"})
        cfg = tvconfig.load_config()
        if not cfg.host:
            return "Önce sTV-remote uygulamasından TV'ye bağlanın."
        tv = (controller_factory or TVController.from_config)(cfg)
        try:
            run_button(tv, b)
        finally:
            tv.close()
        return ""
    except TVPairingError:
        return "Eşleşme gerekli: sTV-remote uygulamasını açıp Bağlan'a dokunun."
    except TVUnreachableError:
        return "TV'ye ulaşılamadı. TV açık ve aynı Wi-Fi'da mı?"
    except TVConfigError as exc:
        return str(exc)
    except TVError as exc:
        return f"Hata: {exc}"
    except Exception as exc:
        logging.getLogger(__name__).warning("Widget press failed: %r", exc)
        return f"Hata: {exc}"
