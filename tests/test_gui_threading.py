"""The GUI must read widgets only on the UI thread; the worker gets the controller.

Regression test: `_command` used to call `self._controller()` (which reads the
IP text box at the time) on the worker thread, which deadlocked WinForms when a shortcut
was pressed.
"""

from __future__ import annotations

import asyncio
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest

toga = pytest.importorskip("toga")
from stv_remote.app import STVRemote  # noqa: E402


class FakeApp:
    def __init__(self) -> None:
        self.ui_thread = threading.get_ident()
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.said: list[str] = []
        self.controller_threads: list[int] = []
        self.worker_threads: list[int] = []
        self.tv = object()

    def _controller(self) -> Any:
        self.controller_threads.append(threading.get_ident())
        return self.tv

    def _say(self, text: str, *args: Any) -> None:
        self.said.append(text)

    _run = STVRemote._run
    _command = STVRemote._command


def test_command_resolves_controller_on_ui_thread() -> None:
    app = FakeApp()
    seen: list[Any] = []

    def work(tv: Any) -> None:
        app.worker_threads.append(threading.get_ident())
        seen.append(tv)

    asyncio.run(app._command("Xbox", work))
    app.executor.shutdown()

    assert seen == [app.tv]
    assert app.controller_threads == [app.ui_thread]
    assert app.worker_threads and app.worker_threads[0] != app.ui_thread
    assert app.said == ["✓ Xbox"]
