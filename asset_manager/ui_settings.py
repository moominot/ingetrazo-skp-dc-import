# SPDX-License-Identifier: GPL-3.0-or-later
"""«Library settings»: the model sites «Open a model site» offers,
and the catalog folders, each one with what it holds, watched in real time or
read again with Update."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
                               QGroupBox, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMessageBox, QPushButton, QVBoxLayout)

from . import wheel_guard
from . import catalog, ui
from .kind_page import TAB_ICONS, TABS
from .i18n import tr, translate_on_show

WATCH_TIP = ("What is saved or downloaded into it shows in the catalog at once (handy for the browser's Downloads "
             "folder). Otherwise the catalog reads it again when you press Update.")


class KindButtons(ui.ChoiceButtons):
    """What a folder holds: everything, or one or more of the window's tabs."""

    def __init__(self, kinds=()):
        super().__init__([tr("Everything")] + [tr(t) for t in TABS.values()], icons=("folder", *TAB_ICONS.values()))
        self.setStyleSheet(ui.flat_style() + "QToolButton { padding: 2px; }")
        self._group.setExclusive(False)
        self._everything, *rest = self._buttons
        self._by_kind = dict(zip(TABS, rest))
        self._everything.setToolTip(tr("Whatever is found in it, told apart by the kind of file"))
        for b in rest:
            b.setToolTip(tr("Only what is marked is listed. You can mark more than one."))
        self.set_kinds(kinds)
        self._everything.clicked.connect(lambda _on: self.set_kinds(()))
        for b in rest:
            b.clicked.connect(lambda _on: self.set_kinds(self.kinds()))

    def kinds(self) -> tuple:
        """() = everything."""
        return tuple(k for k, b in self._by_kind.items() if b.isChecked())

    def set_kinds(self, kinds) -> None:
        for k, b in self._by_kind.items():
            b.setChecked(k in kinds)
        self._everything.setChecked(not kinds)


class FolderDialog(QDialog):
    """What a catalog folder holds, and whether it is watched."""

    def __init__(self, parent, folder, kinds=(), watched=False):
        super().__init__(parent)
        self.setWindowTitle(tr("Catalog folder"))
        self.setMinimumWidth(420)
        lay = QVBoxLayout(self)
        lay.setSpacing(8)
        path = QLabel(str(folder))
        path.setTextFormat(Qt.PlainText)
        path.setWordWrap(True)
        lay.addWidget(path)
        lay.addWidget(QLabel(tr("What is in it?")))
        self.kinds = KindButtons(kinds)
        lay.addWidget(self.kinds)
        self.watch = QCheckBox(tr("Watch it in real time"))
        self.watch.setToolTip(tr(WATCH_TIP))
        self.watch.setChecked(watched)
        lay.addWidget(self.watch)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)
        translate_on_show(self)

    def save(self, folder) -> None:
        catalog.set_kinds(folder, self.kinds.kinds())
        catalog.set_watched(folder, self.watch.isChecked())


def edit_folder(parent, folder) -> bool:
    """Ask again about a folder of the catalog; False when nothing is to change."""
    d = FolderDialog(parent, folder, catalog.kinds_of(folder), catalog.is_watched(folder))
    if not d.exec():
        return False
    d.save(folder)
    return True


def downloads_folder() -> str:
    from PySide6.QtCore import QStandardPaths
    return QStandardPaths.writableLocation(QStandardPaths.DownloadLocation) or ""


def choose_and_add_folder(parent):
    """Ask for a folder, what it holds and whether to watch it; add it.
    Returns the folder added, or None."""
    path = QFileDialog.getExistingDirectory(parent, tr("Folder to add to the catalog"),
                                            downloads_folder())
    if not path:
        return None
    if any(Path(path) == f for f in catalog.folders()):
        QMessageBox.information(parent, tr("Catalog folder"), tr("That folder is already in the catalog."))
        return None
    d = FolderDialog(parent, path)
    if not d.exec():
        return None
    catalog.add_folder(path)
    d.save(path)
    return Path(path)


class SiteDialog(QDialog):
    def __init__(self, parent=None, name="", url=""):
        super().__init__(parent)
        self.setWindowTitle(tr("Model site"))
        self.setMinimumWidth(420)
        form = QFormLayout(self)
        self.url = QLineEdit(url)
        self.url.setPlaceholderText("https://…")
        self.name = QLineEdit(name)
        self.name.setPlaceholderText(tr("(the site's address if left empty)"))
        form.addRow("Address", self.url)
        form.addRow("Name", self.name)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._ok)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        translate_on_show(self)
        wheel_guard.watch(self)          # (the wheel scrolls; it changes only a picked field)

    def _ok(self):
        url = self.url.text().strip()
        if url and "://" not in url:
            url = "https://" + url
            self.url.setText(url)
        if not catalog.valid_url(url):
            QMessageBox.warning(self, self.windowTitle(), tr("Write a web address (https://…)."))
            return
        self.accept()

    def value(self):
        url = self.url.text().strip()
        return (self.name.text().strip() or catalog.site_name(url), url)


class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Library settings"))
        self.setMinimumWidth(520)
        lay = QVBoxLayout(self)

        box = QGroupBox("Model sites")
        v = QVBoxLayout(box)
        hint = QLabel("«Open a model site» opens these in your browser. Download the models "
                      "into a catalog folder that is watched (your Downloads folder, for "
                      "instance) and they show in the catalog at once.")
        hint.setWordWrap(True)
        v.addWidget(hint)
        self.sites = QListWidget()
        self.sites.itemDoubleClicked.connect(lambda _i: self._edit_site())
        v.addWidget(self.sites)
        row = QHBoxLayout()
        for text, fn in (("Add…", self._add_site), ("Edit…", self._edit_site),
                         ("Remove", self._remove_site), ("Open", self._open_site)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)
        lay.addWidget(box)

        box2 = QGroupBox("Catalog folders")
        v2 = QVBoxLayout(box2)
        hint2 = QLabel("Ticked: watched in real time. Unticked: read again with Update.")
        hint2.setWordWrap(True)
        v2.addWidget(hint2)
        self.folders = QListWidget()
        self.folders.itemChanged.connect(self._folder_ticked)
        self.folders.itemDoubleClicked.connect(lambda _i: self._edit_folder())
        self.folders.currentRowChanged.connect(lambda row: self.edit_btn.setEnabled(row > 0))
        v2.addWidget(self.folders)
        row2 = QHBoxLayout()
        self.edit_btn = QPushButton("Edit…")
        self.edit_btn.setToolTip("What is in the folder, and whether it is watched")
        self.edit_btn.clicked.connect(self._edit_folder)
        self.edit_btn.setEnabled(False)
        for text, fn in (("Add…", self._add_folder), ("Remove", self._remove_folder)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            row2.addWidget(b)
        row2.insertWidget(1, self.edit_btn)
        row2.addStretch(1)
        v2.addLayout(row2)
        lay.addWidget(box2)

        close = QDialogButtonBox(QDialogButtonBox.Close)
        close.rejected.connect(self.accept)
        close.accepted.connect(self.accept)
        lay.addWidget(close)
        self.changed = False
        self._fill()
        translate_on_show(self)
        wheel_guard.watch(self)          # (the wheel scrolls; it changes only a picked field)

    # -- sites --
    def _fill(self):
        self.sites.clear()
        for name, url in catalog.sites():
            it = QListWidgetItem(f"{name} — {url}")
            it.setData(Qt.UserRole, (name, url))
            self.sites.addItem(it)
        self.folders.blockSignals(True)
        self.folders.clear()
        watched = catalog.watched()
        for i, f in enumerate(catalog.folders()):
            kinds = ", ".join(tr(TABS[k]) for k in catalog.kinds_of(f))
            it = QListWidgetItem((tr("Extension's own folder — ") if i == 0 else f"{kinds} — " if kinds else "") + str(f))
            it.setData(Qt.UserRole, str(f))
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if any(f == w for w in watched) else Qt.Unchecked)
            self.folders.addItem(it)
        self.folders.blockSignals(False)

    def _site_values(self):
        return [self.sites.item(i).data(Qt.UserRole) for i in range(self.sites.count())]

    def _add_site(self):
        d = SiteDialog(self)
        if d.exec():
            catalog.set_sites(self._site_values() + [d.value()])
            self._fill()

    def _edit_site(self):
        row = self.sites.currentRow()
        if row < 0:
            return
        values = self._site_values()
        d = SiteDialog(self, *values[row])
        if d.exec():
            values[row] = d.value()
            catalog.set_sites(values)
            self._fill()
            self.sites.setCurrentRow(row)

    def _remove_site(self):
        row = self.sites.currentRow()
        if row >= 0:
            values = self._site_values()
            del values[row]
            catalog.set_sites(values)
            self._fill()

    def _open_site(self):
        it = self.sites.currentItem()
        if it is not None:
            QDesktopServices.openUrl(QUrl(it.data(Qt.UserRole)[1]))

    # -- folders --
    def _folder_ticked(self, it):
        catalog.set_watched(it.data(Qt.UserRole), it.checkState() == Qt.Checked)
        self.changed = True

    def _add_folder(self):
        if choose_and_add_folder(self) is not None:
            self.changed = True
            self._fill()

    def _edit_folder(self):
        row = self.folders.currentRow()
        if row > 0 and edit_folder(self, self.folders.item(row).data(Qt.UserRole)):
            self.changed = True
            self._fill()
            self.folders.setCurrentRow(row)

    def _remove_folder(self):
        it = self.folders.currentItem()
        if it is None:
            return
        if not catalog.remove_folder(it.data(Qt.UserRole)):
            QMessageBox.information(self, self.windowTitle(),
                                    tr("The extension's own folder stays in the catalog."))
            return
        self.changed = True
        self._fill()
