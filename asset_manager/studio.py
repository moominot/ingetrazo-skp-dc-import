# SPDX-License-Identifier: GPL-3.0-or-later
"""Render Studio, when it is there. It offers the Library its ``library_link`` (``render_studio/library_link.py``): the
lights of the drawing, the ready-made ones, putting a light in the model, and its own settings of a material to and from a
file. Without Render Studio, or with one that has no such link yet, the Library does without them and says so."""
from __future__ import annotations

import logging

from PySide6.QtWidgets import QApplication

_log = logging.getLogger(__name__)


def panel():
    """Render Studio's panel, or None. It is built the first time it is needed: this may be it."""
    host = None
    for w in QApplication.allWidgets():
        if type(w).__name__ == "StudioPanel" and hasattr(w, "set_hdri_path"):
            return w
        if w.objectName() == "render_studio_host" and hasattr(w, "studio_panel"):
            host = w
    if host is None:
        return None
    try:
        return host.studio_panel()
    except Exception:  # noqa: BLE001 - it could not be built: its own log says why
        _log.exception("Render Studio's panel")
        return None


def link():
    """Its ``library_link``, or None."""
    return getattr(panel(), "library_link", None)
