# SPDX-License-Identifier: GPL-3.0-or-later
"""«SketchUp .skp settings»: what writes the files, and the credits."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QPushButton,
                               QToolButton, QVBoxLayout)

from .i18n import tr

REPO = "https://github.com/iamahsanmehmood/openskp"

ABOUT = (
    "<p>Importing and exporting need nothing else: OpenSKP builds the empty "
    "document it writes into, so there is no file to download.</p>")

CREDITS = (
    "<p><b>Credits.</b> Formula interpreter: d1rty-pixel, "
    "<i>Dynamic Components for IngeTrazo</i> (GPL-3.0). .skp writer: IngeTrazo's "
    "<code>formats/skp_out.py</code> (GPL-3.0, Marco Sumari Tellez and "
    "contributors), adapted. OpenSKP: © Ahsan Mehmood (MIT). "
    "This extension: GPL-3.0-or-later.</p>")


class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr(".skp settings"))
        self.setMinimumWidth(480)
        lay = QVBoxLayout(self)
        for html in (ABOUT, CREDITS):
            lbl = QLabel(tr(html))
            lbl.setWordWrap(True)
            lbl.setTextFormat(Qt.RichText)
            lay.addWidget(lbl)
        link = QLabel(f'<a href="{REPO}">OpenSKP</a>')
        link.setTextFormat(Qt.RichText)
        link.setOpenExternalLinks(True)
        lay.addWidget(link)
        row = QHBoxLayout()
        row.addStretch(1)
        help_btn = QToolButton()
        help_btn.setText("?")
        help_btn.setToolTip(tr("How importing and exporting .skp files works"))
        help_btn.clicked.connect(self._help)
        row.addWidget(help_btn)
        close = QPushButton(tr("Close"))
        close.clicked.connect(self.accept)
        row.addWidget(close)
        lay.addLayout(row)

    def _help(self):
        from . import ui_help
        ui_help.show(self, "files")
