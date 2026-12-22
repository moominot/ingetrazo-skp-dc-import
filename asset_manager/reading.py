# SPDX-License-Identifier: GPL-3.0-or-later
"""Reading the catalog's folders in the background: they can be big, or on a network, and the window must not wait. One
thread at a time; the answers come back on the main thread."""
from __future__ import annotations

import logging
import threading
import time
from pathlib import Path

from PySide6.QtCore import QObject, Qt, Signal

from . import catalog

_log = logging.getLogger(__name__)


class Reader(QObject):
    """``read(roots, reason)``; then ``done(reason, {root: items}, {watched root: its folders})``. What is asked for while
    it reads is read after."""

    done = Signal(str, object, object)
    _finished = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._waiting: dict[str, list] = {}      # reason -> roots
        self._busy = False
        self._finished.connect(self._back, Qt.QueuedConnection)

    @property
    def busy(self) -> bool:
        return self._busy

    def read(self, roots, reason: str) -> None:
        have = self._waiting.setdefault(reason, [])
        have += [Path(r) for r in roots if Path(r) not in have]
        self._next()

    def _next(self) -> None:
        if self._busy or not self._waiting:
            return
        reason = next(iter(self._waiting))
        roots = self._waiting.pop(reason)
        watched = set(catalog.watched())         # (the settings are read here, not in the thread)
        kinds = {root: catalog.kinds_of(root) for root in roots}
        self._busy = True
        threading.Thread(target=self._work, args=(reason, roots, watched, kinds), daemon=True, name="library-catalog").start()

    def _work(self, reason, roots, watched, kinds) -> None:
        items, folders = {}, {}
        for root in roots:
            try:
                items[str(root)] = catalog.scan(root, kinds[root])
                if root in watched:
                    folders[str(root)] = [str(d) for d in catalog.subfolders(root)]
            except Exception:  # noqa: BLE001 - a folder that cannot be read does not hide the others
                _log.exception("could not read %s", root)
                items.setdefault(str(root), [])
        try:
            self._finished.emit((reason, items, folders))
        except RuntimeError:                     # the window is gone
            pass

    def _back(self, answer) -> None:
        self._busy = False
        self.done.emit(*answer)
        self._next()

    def wait(self, seconds: float = 30.0) -> bool:
        """Let it finish (tests)."""
        from PySide6.QtCore import QCoreApplication
        end = time.monotonic() + seconds
        while (self._busy or self._waiting) and time.monotonic() < end:
            QCoreApplication.processEvents()
            time.sleep(0.005)
        QCoreApplication.processEvents()
        return not self._busy


def save_index_later(items, roots) -> None:
    def work():
        try:
            catalog.save_index(items, roots)
        except OSError:
            _log.exception("could not keep the catalog's index")
    threading.Thread(target=work, daemon=True, name="library-index").start()
