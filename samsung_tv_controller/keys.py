"""Remote key names, friendly aliases and well-known app IDs."""

from __future__ import annotations

import re

# Friendly alias -> Samsung key code. Any other KEY_* code is passed through.
KEY_ALIASES: dict[str, str] = {
    "POWER": "KEY_POWER",
    "POWEROFF": "KEY_POWEROFF",
    "VOLUP": "KEY_VOLUP",
    "VOLDOWN": "KEY_VOLDOWN",
    "MUTE": "KEY_MUTE",
    "CHUP": "KEY_CHUP",
    "CHDOWN": "KEY_CHDOWN",
    "CHLIST": "KEY_CH_LIST",
    "PRECH": "KEY_PRECH",
    "UP": "KEY_UP",
    "DOWN": "KEY_DOWN",
    "LEFT": "KEY_LEFT",
    "RIGHT": "KEY_RIGHT",
    "ENTER": "KEY_ENTER",
    "OK": "KEY_ENTER",
    "BACK": "KEY_RETURN",
    "RETURN": "KEY_RETURN",
    "EXIT": "KEY_EXIT",
    "HOME": "KEY_HOME",
    "MENU": "KEY_MENU",
    "SOURCE": "KEY_SOURCE",
    "GUIDE": "KEY_GUIDE",
    "INFO": "KEY_INFO",
    "TOOLS": "KEY_TOOLS",
    "PLAY": "KEY_PLAY",
    "PAUSE": "KEY_PAUSE",
    "STOP": "KEY_STOP",
    "FF": "KEY_FF",
    "REWIND": "KEY_REWIND",
    "RED": "KEY_RED",
    "GREEN": "KEY_GREEN",
    "YELLOW": "KEY_YELLOW",
    "BLUE": "KEY_BLUE",
    "TV": "KEY_TV",
    "HDMI": "KEY_HDMI",
    "HDMI1": "KEY_HDMI1",
    "HDMI2": "KEY_HDMI2",
    "HDMI3": "KEY_HDMI3",
    "HDMI4": "KEY_HDMI4",
}

# Input source name -> key code.
SOURCES: dict[str, str] = {
    "tv": "KEY_TV",
    "hdmi": "KEY_HDMI",  # cycles through HDMI inputs
    "hdmi1": "KEY_HDMI1",
    "hdmi2": "KEY_HDMI2",
    "hdmi3": "KEY_HDMI3",
    "hdmi4": "KEY_HDMI4",
    "menu": "KEY_SOURCE",  # opens the source selection menu
}

# Friendly name -> Tizen app ID. IDs can differ by region/model year;
# run `tv apps` to see the IDs installed on your TV.
APPS: dict[str, str] = {
    "netflix": "3201907018807",
    "youtube": "111299001912",
    "prime": "3201910019365",
    "primevideo": "3201910019365",
    "disney": "3201901017640",
    "disneyplus": "3201901017640",
    "spotify": "3201606009684",
    "appletv": "3201807016597",
    "plex": "3201512006963",
    "browser": "org.tizen.browser",
}

_KEY_RE = re.compile(r"^KEY_[A-Z0-9_]+$")
_DIGIT_RE = re.compile(r"^[0-9]$")


def normalize_key(key: str) -> str:
    """Turn ``volup``, ``VOLUP``, ``KEY_VOLUP`` or ``5`` into a Samsung key code."""
    name = key.strip().upper().replace("-", "_")
    if not name:
        raise ValueError("Empty key name")
    if _DIGIT_RE.match(name):
        return f"KEY_{name}"
    if name in KEY_ALIASES:
        return KEY_ALIASES[name]
    if _KEY_RE.match(name):
        return name
    if _KEY_RE.match(f"KEY_{name}"):
        return f"KEY_{name}"
    raise ValueError(f"Invalid key name: {key!r}")


def resolve_app(name_or_id: str) -> str:
    """Return the app ID for a friendly name; anything else is treated as an ID."""
    alias = re.sub(r"[\s_+\-]", "", name_or_id.strip().lower())
    return APPS.get(alias, name_or_id.strip())


def resolve_source(name: str) -> str:
    key = name.strip().lower().replace(" ", "")
    if key not in SOURCES:
        raise ValueError(
            f"Unknown source {name!r}. Choose one of: {', '.join(SOURCES)}"
        )
    return SOURCES[key]
