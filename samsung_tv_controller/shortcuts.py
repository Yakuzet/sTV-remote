"""User-defined shortcut buttons (apps, inputs, keys), stored in config.json.

A shortcut is ``{"label": "Xbox", "kind": "key", "value": "KEY_HDMI2"}`` or
``{"label": "Netflix", "kind": "app", "value": "3201907018807"}``.
Inputs (HDMI/TV) are keys, so there are only two kinds.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Protocol

from . import keys
from .errors import TVConfigError

KIND_APP = "app"
KIND_KEY = "key"
KINDS = (KIND_APP, KIND_KEY)
MAX_LABEL = 24


@dataclass(frozen=True)
class Shortcut:
    label: str
    kind: str
    value: str

    def __post_init__(self) -> None:
        if not self.label.strip():
            raise TVConfigError("Shortcut name cannot be empty")
        if len(self.label) > MAX_LABEL:
            raise TVConfigError(f"Shortcut name is too long (max {MAX_LABEL})")
        if self.kind not in KINDS:
            raise TVConfigError(f"Unknown shortcut kind {self.kind!r}")
        if not self.value.strip():
            raise TVConfigError("Shortcut value cannot be empty")

    @classmethod
    def app(cls, label: str, name_or_id: str) -> Shortcut:
        return cls(label.strip(), KIND_APP, keys.resolve_app(name_or_id))

    @classmethod
    def input(cls, label: str, source: str) -> Shortcut:
        return cls(label.strip(), KIND_KEY, keys.resolve_source(source))

    @classmethod
    def key(cls, label: str, key: str) -> Shortcut:
        return cls(label.strip(), KIND_KEY, keys.normalize_key(key))

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


DEFAULT_SHORTCUTS: tuple[Shortcut, ...] = (
    Shortcut("Netflix", KIND_APP, keys.APPS["netflix"]),
    Shortcut("YouTube", KIND_APP, keys.APPS["youtube"]),
)


def default_shortcut_dicts() -> list[dict[str, str]]:
    return [s.to_dict() for s in DEFAULT_SHORTCUTS]


def parse_shortcuts(data: Any) -> list[Shortcut]:
    if not isinstance(data, list):
        raise TVConfigError("'shortcuts' must be a list")
    result: list[Shortcut] = []
    for item in data:
        if not isinstance(item, dict):
            raise TVConfigError("Each shortcut must be an object")
        try:
            result.append(
                Shortcut(str(item["label"]), str(item["kind"]), str(item["value"]))
            )
        except KeyError as exc:
            raise TVConfigError(f"Shortcut is missing {exc.args[0]!r}") from exc
    return result


def add(items: list[Shortcut], shortcut: Shortcut) -> list[Shortcut]:
    """Return a new list with ``shortcut`` appended (names are unique, case-insensitive)."""
    if find(items, shortcut.label) is not None:
        raise TVConfigError(f"A shortcut named {shortcut.label!r} already exists")
    return [*items, shortcut]


def remove(items: list[Shortcut], label: str) -> list[Shortcut]:
    if find(items, label) is None:
        raise TVConfigError(f"No shortcut named {label!r}")
    return [s for s in items if s.label.lower() != label.strip().lower()]


def move(items: list[Shortcut], label: str, offset: int) -> list[Shortcut]:
    """Move a shortcut ``offset`` places (-1 = up/left); clamps at the ends."""
    index = next(
        (i for i, s in enumerate(items) if s.label.lower() == label.strip().lower()), None
    )
    if index is None:
        raise TVConfigError(f"No shortcut named {label!r}")
    new_index = max(0, min(len(items) - 1, index + offset))
    result = list(items)
    result.insert(new_index, result.pop(index))
    return result


def find(items: list[Shortcut], label: str) -> Shortcut | None:
    wanted = label.strip().lower()
    return next((s for s in items if s.label.lower() == wanted), None)


class _Controller(Protocol):
    def send_key(self, key: str, times: int = 1) -> None: ...
    def launch_app(self, name_or_id: str, *, via_rest: bool = False) -> str: ...


def run(tv: _Controller, shortcut: Shortcut) -> None:
    if shortcut.kind == KIND_APP:
        tv.launch_app(shortcut.value)
    else:
        tv.send_key(shortcut.value)
