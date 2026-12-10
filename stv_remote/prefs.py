"""Small app preferences, kept in ``ui_prefs.json`` next to ``config.json``.

The Android widget (Java) reads the same file, so keep it flat and simple.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, fields
from pathlib import Path

PREFS_FILE = "ui_prefs.json"


@dataclass(frozen=True)
class Prefs:
    haptics: bool = True  # very short vibration on every tap (Android)


def load(path: Path) -> Prefs:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return Prefs()
    if not isinstance(data, dict):
        return Prefs()
    known = {f.name for f in fields(Prefs)}
    return Prefs(**{k: bool(v) for k, v in data.items() if k in known})


def save(path: Path, prefs: Prefs) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(asdict(prefs)), encoding="utf-8")
    tmp.replace(path)
