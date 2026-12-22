# SPDX-License-Identifier: GPL-3.0-or-later
"""One of the Library's tabs: models, materials, backgrounds or lights.

Each has the same layout: a card that says where to look (the drawing, the catalog and its folders, the online sources) and
which category, a search box with a refresh button and a menu, the list, and at the foot «File…», Export, Save to the
catalog and Insert (with «Insert as proxy» under its arrow, for models). What each place can do is in ``places``.

Categories are tags: the user's own for what is in the catalog or the drawing
(any number each, right-click ▸ Categories…), the site's for online assets.
"""
from __future__ import annotations

import logging
import shutil
from pathlib import Path

from PySide6.QtCore import QSettings, QSize, Qt, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QFont, QIcon, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu, QSizePolicy,
                               QStyle, QToolButton, QVBoxLayout, QWidget)

from . import catalog, export, icons_more, lights, online, places, previews, sources, tags, ui, wheel_guard  # noqa: F401
from .i18n import OWN_WORDS, tr
from .icons import icon

_log = logging.getLogger(__name__)

TABS = {"models": "Models", "materials": "Materials", "hdris": "Backgrounds", "lights": "Lights"}
TAB_ICONS = {"models": "models", "materials": "materials", "hdris": "backgrounds", "lights": "lights"}
NEW_MARK = "● "
ICON = places.ICON
MAIN_BUTTON = 42                                 # the foot's main row, as Render Studio's
_SETTINGS = "asset_manager/source_"
_RES_SETTING = "asset_manager/resolution"
#: a web page with light profiles of many makers, to download from by hand (its terms keep a program from doing it)
PROFILES_SITE = ("IES Library", "https://ieslibrary.com")
#: what «File…» opens in each tab
FILES = {"models": ("Models", catalog.FILE_SUFFIXES + (".zip",)),
         "materials": ("Materials", (catalog.IGMAT, catalog.SKM, catalog.RSMAT, ".json", ".zip", ".png", ".jpg", ".jpeg",
                                     ".webp", ".tif", ".tiff", ".bmp", ".tga")),
         "hdris": ("Backgrounds", catalog.HDRI_SUFFIXES + catalog.PANORAMA_SUFFIXES),
         "lights": ("Lights", lights.SUFFIXES + (".zip",))}
INSERT_TIPS = {
    "models": "The chosen model follows the cursor, a click places it. The arrow: insert as a proxy.",
    "materials": "Loads the paint bucket with the chosen material",
    "hdris": "Sets the chosen picture as Render Studio's 360° background",
    "lights": "Puts the chosen light where you click in the view"}


class TagsDialog(QDialog):
    """The categories of one or several items: tick the ones they have, write new ones."""

    def __init__(self, parent, current: list[list[str]], known: list[str]):
        super().__init__(parent)
        self.setWindowTitle(tr("Categories"))
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(tr("Tick the categories ({n} selected):", n=len(current))))
        self.list = QListWidget()
        for t in tags.clean(known + [t for c in current for t in c]):
            have = sum(t.lower() in (x.lower() for x in c) for c in current)
            it = QListWidgetItem(t)
            it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if have == len(current) else
                             Qt.PartiallyChecked if have else Qt.Unchecked)
            self.list.addItem(it)
        lay.addWidget(self.list, 1)
        self.new = QLineEdit()
        self.new.setPlaceholderText(tr("New categories, separated by commas"))
        lay.addWidget(self.new)
        box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        lay.addWidget(box)
        self.resize(300, 340)
        wheel_guard.watch(self)          # (the wheel scrolls; it changes only a picked field)

    def result_for(self, old: list[str]) -> list[str]:
        """What an item that had ``old`` has now (a half-ticked category stays as it was)."""
        out = {t.lower(): t for t in old}
        for i in range(self.list.count()):
            it = self.list.item(i)
            key = it.text().lower()
            if it.checkState() == Qt.Checked:
                out.setdefault(key, it.text())
            elif it.checkState() == Qt.Unchecked:
                out.pop(key, None)
        return tags.clean(list(out.values()) + tags.parse(self.new.text()))


def _tool(key: str, tip: str) -> QToolButton:
    b = QToolButton()
    b.setIcon(icon(key))
    b.setIconSize(QSize(18, 18))
    b.setFixedSize(28, 28)
    b.setToolTip(tip)
    return b


def _button(key: str, text: str, tip: str, slot, height: int = 28) -> QToolButton:
    b = ui.CentredButton()
    _dress(b, key, height)
    b.setText(tr(text))
    b.setToolTip(tr(tip))
    b.clicked.connect(lambda _c=False: slot())
    return b


def _dress(b, key: str, height: int) -> None:
    b.setIcon(icon(key))
    b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
    side = 22 if height >= MAIN_BUTTON else 18
    b.setIconSize(QSize(side, side))
    b.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)      # half the row each, whatever their words
    b.setMinimumHeight(height)


class KindPage(QWidget):
    def __init__(self, panel, kind: str, drag_list):
        super().__init__()
        self.panel, self.kind = panel, kind
        self.online_items: list = []
        self.loaded = None                 # the online source the list was asked for
        self._cats: list = []
        self._place = None
        self._awaited = None               # the source of the last time, while its extension has not brought it yet
        self._guests: dict = {}            # source key -> its own panel
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 8, 0, 0)
        v.setSpacing(6)

        # -- where to look
        self.card = ui.Card(tr("Where to look"), "look_" + kind, icon="folder", kind="column")
        self.card.body_layout.setSpacing(6)
        self.source = QComboBox()
        self.source.setToolTip("Where to look: the drawing, your catalog folders or a free online site")
        self.source.currentIndexChanged.connect(lambda _i: self._source_chosen())
        self.category = QComboBox()
        self.category.setToolTip("Show one category only. Right-click an item to give it categories.")
        self.category.currentIndexChanged.connect(lambda _i: self.fill())
        for combo in (self.source, self.category):
            combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(6)
            combo.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.res = QComboBox()
        self.res.setToolTip("Size of the images to download: 1K is light, 4K is sharp")
        self.res.currentIndexChanged.connect(
            lambda _i: self.res.currentData() and QSettings().setValue(_RES_SETTING, self.res.currentData()))
        row = QHBoxLayout()
        row.setSpacing(4)
        row.addWidget(self.source, 1)
        self.res.setFixedWidth(self.fontMetrics().horizontalAdvance("4K") + 40)     # (the rest is for the source's name)
        row.addWidget(self.res)
        self.card.body_layout.addLayout(row)
        self.card.body_layout.addWidget(self.category)
        v.addWidget(self.card)
        self.body = QWidget()              # all the rest: a source with a panel of its own takes its place
        v.addWidget(self.body, 1)
        v = QVBoxLayout(self.body)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(6)

        # -- search, refresh, menu
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search by name…")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumHeight(28)
        self.search.textChanged.connect(lambda _t: self.fill())
        self.refresh_btn = _tool("refresh", "Update: read the folders, the drawing or the online list again")
        self.refresh_btn.clicked.connect(self.reload)
        self.menu_btn = _tool("comp_settings", "Catalog folders, model sites and settings")
        self.menu_btn.setPopupMode(QToolButton.InstantPopup)
        self.menu_btn.setMenu(QMenu(self.menu_btn))
        self.menu_btn.menu().aboutToShow.connect(self.fill_menu)
        row = QHBoxLayout()
        row.setSpacing(4)
        row.addWidget(self.search, 1)
        row.addWidget(self.refresh_btn)
        row.addWidget(self.menu_btn)
        v.addLayout(row)

        # -- the list
        self.list = drag_list(panel.drop, icon=ICON, grid=True)
        self.list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.list.provider = self._provider
        self.list.refused = lambda it: self.insert(it)
        self.list.icon_loader = self._icon
        self.list.itemDoubleClicked.connect(lambda it: self.insert(it))
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._context_menu)
        self.list.currentItemChanged.connect(lambda *_a: self._sync_buttons())
        v.addWidget(self.list, 1)
        self.info = QLabel()
        self.info.setWordWrap(True)
        self.info.setStyleSheet("color: gray")
        self.info.setOpenExternalLinks(True)
        self.info.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        v.addWidget(self.info)

        # -- the foot: file and export; save and insert
        keep = QAction(tr("Keep a file in the catalog…"), self)
        keep.setToolTip(tr("Copies it into your catalog, to have it in every drawing"))
        keep.triggered.connect(lambda: self.open_file(keep=True))
        self.file_btn = ui.split_button("File…", lambda: self.open_file(), "Insert a file of your computer, without "
                                        "adding it to the catalog. The arrow: keep it in the catalog.", [keep])
        self.file_btn.setText(tr("File…"))
        self.file_btn.setToolTip(tr(self.file_btn.toolTip()))
        _dress(self.file_btn, "folder", 28)
        self.export_btn = _button("comp_export", "Export…", "Save the chosen item as files of its own, wherever you say",
                                  self.export)
        self.save_btn = _button("save", "Save", "Keep a copy in your catalog, with its categories, so it is there in "
                                "every drawing and offline", self.save, MAIN_BUTTON)
        self.proxy_action = None
        if kind == "models":
            from .panel import PROXY_TIP
            self.proxy_action = QAction("Insert as proxy", self)
            self.proxy_action.setToolTip(PROXY_TIP)
            self.proxy_action.triggered.connect(lambda _c=False: self.insert(proxy=True))
            self.insert_btn = ui.split_button("Insert", lambda: self.insert(), "", [self.proxy_action])
            self.insert_btn.menu().setToolTipsVisible(True)
            self.insert_btn.setText(tr("Insert"))
            self.insert_btn.setToolTip(tr(INSERT_TIPS[kind]))
            _dress(self.insert_btn, "insert", MAIN_BUTTON)
        else:
            self.insert_btn = _button("insert", "Insert", INSERT_TIPS[kind], self.insert, MAIN_BUTTON)
        foot = QGridLayout()
        foot.setContentsMargins(0, 0, 0, 0)
        foot.setSpacing(4)
        for i, b in enumerate((self.file_btn, self.export_btn, self.save_btn, self.insert_btn)):
            foot.addWidget(b, i // 2, i % 2)
        foot.setColumnStretch(0, 1)
        foot.setColumnStretch(1, 1)
        v.addLayout(foot)
        flat = ui.flat_style()
        for b in (self.export_btn, self.save_btn) + (() if kind == "models" else (self.insert_btn,)):
            b.setStyleSheet(flat)
        for b in (self.refresh_btn, self.menu_btn):
            b.setStyleSheet(flat + "QToolButton { padding: 2px; }")

        self.fill_sources()

    # --- where to look --------------------------------------------------------------
    def fill_sources(self):
        """The source box: the drawing, the catalog (all, then each folder), the online sources."""
        combo = self.source
        keep = combo.currentData()
        if keep is None:
            keep = self._awaited = str(QSettings().value(_SETTINGS + self.kind, "cat:") or "cat:")
        combo.blockSignals(True)
        combo.clear()
        if self.kind != "hdris":
            combo.addItem(tr("In this drawing"), "drawing")
        if self.kind == "lights":
            combo.addItem(tr("Ready-made lights"), "ready")
        if combo.count():
            combo.insertSeparator(combo.count())
        combo.addItem(tr("Catalog: all folders"), "cat:")
        watched = catalog.watched()
        for i, f in enumerate(catalog.folders()):
            if not catalog.holds(f, self.kind):
                continue
            label = tr("Extension's own folder") if i == 0 else (f.name or str(f))
            live = any(f == w for w in watched)
            combo.addItem("    " + label + ("  " + tr("(live)") if live else ""), "cat:" + str(f))
            combo.setItemData(combo.count() - 1,
                              f"{f}\n" + (tr("Watched in real time") if live else tr("Read again with Update")),
                              Qt.ToolTipRole)
        combo.insertSeparator(combo.count())
        for cls in sources.classes(self.kind):
            combo.addItem(tr("Online: {site}", site=tr(cls.label)), "online:" + cls.key)
        if self._awaited is not None and combo.findData(self._awaited) >= 0:
            keep, self._awaited = self._awaited, None
        index = combo.findData(keep)
        combo.setCurrentIndex(index if index >= 0 else combo.findData("cat:"))
        combo.blockSignals(False)
        self._set_place()

    @property
    def where(self) -> str:
        return self.source.currentData() or "cat:"

    @property
    def place(self):
        return self._place

    @property
    def is_online(self) -> bool:
        return self._place.online

    @property
    def is_drawing(self) -> bool:
        return self._place.drawing

    @property
    def folder(self) -> str:
        return self.where[4:] if self.where.startswith("cat:") else ""

    def set_source(self, data: str) -> None:
        index = self.source.findData(data)
        if index >= 0:
            self.source.setCurrentIndex(index)

    def _set_place(self):
        self._place = places.place_for(self, self.where)
        self._host()
        sizes = tuple(getattr(self._place.source, "resolutions", sources.Source.resolutions)) if self.is_online else ()
        if sizes and [self.res.itemData(i) for i in range(self.res.count())] != list(sizes):
            want = str(QSettings().value(_RES_SETTING, "") or "")
            self.res.blockSignals(True)
            self.res.clear()
            for r in sizes:
                self.res.addItem(r.upper(), r)
            self.res.setCurrentIndex(max(0, self.res.findData(want)))
            self.res.blockSignals(False)
        self.res.setVisible(bool(sizes))

    def _host(self):
        """The panel of the source, if it has its own, or the page's list and buttons."""
        guest = None
        if self._place.hosted:
            key = self._place.key
            guest = self._guests.get(key)
            if guest is None:
                guest = self._guests[key] = self._place.source.panel()
                guest.setProperty(OWN_WORDS, True)
                self.layout().addWidget(guest, 1)
        for other in self._guests.values():
            if other is not guest:
                other.hide()
        self.body.setVisible(guest is None)
        if guest is not None:
            guest.show()
        self.panel.sync_status()

    def resolution(self) -> str:
        return self.res.currentData() or "1k"

    def _source_chosen(self):
        QSettings().setValue(_SETTINGS + self.kind, self.where)
        self._awaited = None
        self._set_place()
        self.category.blockSignals(True)
        self.category.clear()
        self.category.blockSignals(False)
        self.panel._say("")
        self.shown()

    # --- the list --------------------------------------------------------------------
    def shown(self):
        """The tab (or another source) came into view."""
        if self._place.hosted:
            self.fill()                    # (nothing: the categories of the place before go)
            return
        if self.is_online:
            if self.loaded != self.where:
                self.load_online()
            else:
                self.fill()
            return
        if not self.is_drawing and self.where != "ready":
            self.panel.need_catalog()
        self.fill()

    def reload(self):
        if self.is_online:
            self.load_online(refresh=True)
        elif self.is_drawing or self.where == "ready":
            self.fill()
        else:
            self.panel.refresh_catalog()

    def current_source(self):
        return self._place.source

    def load_online(self, refresh=False):
        src, where = self.current_source(), self.where
        self.loaded = where
        self.online_items = []
        self.list.clear()
        self.info.setText("")
        for s in self.panel.all_sources():
            s.forget_thumbs()
        self.panel._say(tr("Getting the list from {source}…", source=tr(src.label)))

        def got(items, err):
            if self.loaded != where or self.where != where:
                return
            if err and not items:
                self.loaded = None
                self.panel._say(tr("Could not get the list from {source}: {error}", source=tr(src.label), error=err))
                return
            self.online_items = items
            self.panel._say("")
            self.fill()

        src.listing(self.kind, got, refresh=refresh)

    def rows(self) -> list:
        """What the place holds for this tab: ``(name, payload, tags, key)``."""
        return self._place.rows()

    def _fill_categories(self, rows):
        cats = self._place.categories(rows)
        keep = self.category.currentData() or ""
        self.category.setVisible(bool(cats))     # nothing to choose: nothing shown
        if cats == self._cats and self.category.count():
            return
        self._cats = cats
        self.category.blockSignals(True)
        self.category.clear()
        self.category.addItem(tr("All categories"), "")
        for c in cats:
            self.category.addItem(c, c)
        self.category.setCurrentIndex(max(0, self.category.findData(keep)))
        self.category.blockSignals(False)

    def fill(self):
        here = self._place
        rows = self.rows()
        self._fill_categories(rows)
        cat = (self.category.currentData() or "").lower()
        text = self.search.text().strip().lower()
        keep = self.list.currentItem()
        keep = here.identity(keep.data(Qt.UserRole)) if keep is not None else None
        if self.is_online:
            self.current_source().forget_thumbs()
        self.list.clear()
        blank = QPixmap(ICON, ICON)
        blank.fill(Qt.transparent)
        blank_icon = QIcon(blank)
        generic = self.style().standardIcon(QStyle.SP_FileIcon) if self.where.startswith("cat:") else blank_icon
        bold = QFont(self.list.font())
        bold.setBold(True)
        shown = 0
        for name, payload, item_tags, key in rows:
            if cat and cat not in (t.lower() for t in item_tags):
                continue
            if text and not here.matches(name, payload, text):
                continue
            label, tip, new = here.describe(name, payload)
            if item_tags:
                tip += "\n" + tr("Categories: {names}", names=", ".join(item_tags[:8]))
            it = QListWidgetItem(generic, (NEW_MARK if new else "") + label)
            it.setData(Qt.UserRole, payload)
            it.setData(Qt.UserRole + 2, key)
            it.setToolTip(tip + ("\n" + tr("New") if new else ""))
            if new:
                it.setFont(bold)
            self.list.addItem(it)
            if keep is not None and here.identity(payload) == keep:
                self.list.setCurrentItem(it)
            shown += 1
        self.list.schedule_icons()
        self.info.setText(here.told(shown, len(rows)))
        self._sync_buttons()

    def _icon(self, it):
        self._place.icon(it)

    def _sync_buttons(self):
        it = self.list.currentItem()
        here, payload = self._place, it.data(Qt.UserRole) if it is not None else None
        self.insert_btn.setEnabled(it is not None and here.can("insert", payload))
        self.export_btn.setEnabled(it is not None and here.can("export", payload))
        self.save_btn.setEnabled(it is not None and here.can("save", payload))
        if self.proxy_action is not None:
            self.proxy_action.setEnabled(here.can("proxy", payload))

    def current(self, it=None):
        it = it if it is not None else self.list.currentItem()
        if it is None:
            self.panel._say(tr("Choose an item in the list first."))
            return None
        return it

    def _provider(self, it):
        """What a drag onto the view places (models only; online ones once downloaded)."""
        return self._place.drag(it.data(Qt.UserRole))

    # --- online downloads ------------------------------------------------------------
    def download(self, e, then):
        """Download the online asset ``e``, then ``then(path, source)``."""
        panel = self.panel
        src, kind, res = self.current_source(), self.kind, self.resolution()
        panel._say(tr("Downloading «{name}» ({res})…", name=e["name"], res=res.upper()))

        def progress(i, n):
            panel._say(tr("Downloading «{name}» ({res})… {i}/{n}", name=e["name"], res=res.upper(), i=i, n=n))

        def heavy(total):
            from PySide6.QtWidgets import QMessageBox
            return QMessageBox.question(
                panel, tr("Heavy download"),
                tr("«{name}» ({res}) is {size}. It can take long to download and open, and slow "
                   "the drawing down. Download it anyway?", name=e["name"], res=res.upper(),
                   size=catalog.size_text(total))) == QMessageBox.Yes

        def done(path, err):
            if err == "cancelled":
                panel._say(tr("Download of «{name}» cancelled.", name=e["name"]))
                return
            if path is None:
                panel._say(tr("Could not download «{name}»: {error}", name=e["name"], error=err))
                return
            try:
                then(path, src)
            except Exception as exc:  # noqa: BLE001 - say it, never crash the app
                _log.exception("could not use %s", path)
                panel._say(tr("Could not use «{name}»: {error}", name=e["name"], error=exc))

        src.download(kind, e, res, done, progress, confirm=heavy)

    # --- insert, save, export ------------------------------------------------------------
    def insert(self, it=None, proxy=False):
        it = self.current(it)
        if it is None:
            return
        payload = it.data(Qt.UserRole)
        try:
            self._place.insert(payload, proxy=proxy)
        except Exception as exc:  # noqa: BLE001 - say it, never crash the app
            _log.exception("could not insert")
            self.panel._say(tr("Could not insert {name}: {error}", name=it.text(), error=exc))

    def save(self, it=None):
        it = self.current(it)
        if it is None:
            return
        key = it.data(Qt.UserRole + 2)
        self._place.save(it.data(Qt.UserRole), list(tags.get(key)) if key else [])

    def export(self, it=None):
        it = self.current(it)
        if it is None:
            return
        try:
            self._place.export(it.data(Qt.UserRole))
        except Exception as exc:  # noqa: BLE001 - say it, never crash the app
            _log.exception("could not export")
            self.panel._say(tr("Could not export: {error}", error=exc))

    # --- a file of the computer ------------------------------------------------------------
    def open_file(self, path=None, keep=False):
        """«File…»: a file used at once, or (``keep``) copied into the catalog."""
        if path is None:
            title, suffixes = FILES[self.kind]
            setting = "asset_manager/file_dir_" + self.kind
            start = str(QSettings().value(setting, "") or "")
            path, _f = QFileDialog.getOpenFileName(
                self, tr("Keep a file in the catalog") if keep else tr("Insert a file"), start,
                f"{tr(title)} ({' '.join('*' + s for s in suffixes)})")
            if not path:
                return
            QSettings().setValue(setting, str(Path(path).parent))
        found = [i for i in catalog.items_of(path, self.kind) if i.type_key == places.TYPE_KEYS[self.kind]]
        if not found:
            self.panel._say(tr("{name}: there is nothing in it for this tab.", name=Path(path).name))
            return
        item = found[0]
        if len(found) > 1:
            from PySide6.QtWidgets import QInputDialog
            names = [i.member or i.name for i in found]
            name, ok = QInputDialog.getItem(self, tr("Insert a file"), tr("{name} holds several. Which one?",
                                                                          name=Path(path).name), names, 0, False)
            if not ok:
                return
            item = found[names.index(name)]
        try:
            if keep:
                self.panel.keep_item(self.kind, item)
            else:
                self.panel.use_item(self.kind, item)
        except Exception as exc:  # noqa: BLE001 - say it, never crash the app
            _log.exception("could not use %s", path)
            self.panel._say(tr("Could not use «{name}»: {error}", name=item.name, error=exc))

    # --- exporting -------------------------------------------------------------------------
    def _ask_folder(self):
        path = QFileDialog.getExistingDirectory(self, tr("Export into which folder?"))
        return Path(path) if path else None

    def _ask_file(self, name: str, suffix: str):
        path, _f = QFileDialog.getSaveFileName(self, tr("Export"), online.safe_name(name) + suffix,
                                               f"{suffix.lstrip('.').upper()} (*{suffix})")
        if not path:
            return None
        path = Path(path)
        return path if path.suffix.lower() == suffix.lower() else path.with_name(path.name + suffix)

    def _exported(self, where):
        self.panel._say(tr("Exported to {path}.", path=where))

    def _export_file(self, source: Path, name: str):
        """A model or a background that is one file; a .gltf goes with the files it refers to."""
        source = Path(source)
        if source.suffix.lower() == ".gltf":
            dest = self._ask_folder()
            if dest is not None:
                self._exported(export.copy_tree(source, dest, name))
            return
        path = self._ask_file(name, source.suffix)
        if path is not None:
            shutil.copy2(source, path)
            self._exported(path)

    def _export_material(self, item):
        if item.scene_mat is None and export.material_form(item) == "file":
            self._export_file(item.path, item.name)
            return
        dest = self._ask_folder()
        if dest is None:
            return
        if item.scene_mat is not None:
            out = export.folder_for(dest, item.name)
            catalog.save_scene_material(item.scene_mat, previews.png_bytes, dest=out)
            self._exported(out)
        else:
            self._exported(export.material_folder(item, dest))

    def _export_light(self, item):
        if not item.uid and item.light is None:              # a profile on its own
            self._export_file(export.model_files(item), item.name)
            return
        path = self._ask_file(item.name, lights.SUFFIX)
        if path is not None:
            light = catalog.light_of(item) or item.light
            self._exported(lights.write(path.parent, item.name, light, stem=path.stem))

    # --- categories and the right-click menu -----------------------------------------------
    def edit_tags(self, items=None):
        items = items or self.list.selectedItems()
        keys = [i.data(Qt.UserRole + 2) for i in items if i.data(Qt.UserRole + 2)]
        if not keys:
            return
        mine = tags.load()
        current = [mine.get(k, []) for k in keys]
        known = [t for ts in mine.values() for t in ts]
        dlg = TagsDialog(self.window(), current, known)
        if dlg.exec() == QDialog.Accepted:
            tags.update({k: dlg.result_for(old) for k, old in zip(keys, current)})
            self.fill()

    def _context_menu(self, pos):
        it = self.list.itemAt(pos)
        if it is None:
            return
        if not it.isSelected():
            self.list.setCurrentItem(it)
        self.context_menu_for(it).exec(self.list.viewport().mapToGlobal(pos))

    def context_menu_for(self, it) -> QMenu:
        menu = QMenu(self)
        menu.addAction(tr("Insert"), lambda: self.insert(it))
        if it.data(Qt.UserRole + 2):
            menu.addAction(tr("Categories…"), lambda: self.edit_tags())
        self._place.menu(menu, it)
        return menu

    def fill_menu(self):
        panel = self.panel
        menu = self.menu_btn.menu()
        menu.clear()
        menu.addAction(tr("Add a catalog folder…"), panel.add_folder)
        act = menu.addAction(tr("Take the shown folder off the catalog"),
                             lambda: panel.remove_folder(self.folder))
        act.setEnabled(bool(self.folder))
        act = menu.addAction(tr("What is in the shown folder…"), lambda: panel.edit_folder(self.folder))
        act.setEnabled(bool(self.folder) and Path(self.folder) != catalog.default_folder())
        if self.kind == "materials":
            menu.addAction(tr("Save all the drawing's materials"), panel.save_all_materials)
        if self.kind == "models":
            sites = menu.addMenu(tr("Open a model site"))
            for name, url in catalog.sites():
                a = sites.addAction(name)
                a.setToolTip(url)
                a.triggered.connect(lambda _c=False, u=url: panel.open_site(u))
            if sites.actions():
                sites.addSeparator()
            sites.addAction(tr("Add or edit sites…"), panel.open_settings)
        if self.kind == "lights":
            name, url = PROFILES_SITE
            menu.addAction(tr("Light profiles of manufacturers: {site}", site=name), lambda: self._open_profiles(url))
        menu.addSeparator()
        menu.addAction(tr("Settings…"), panel.open_settings)

    def _open_profiles(self, url):
        QDesktopServices.openUrl(QUrl(url))
        self.panel._say(tr("Opened in your browser. Download the .ies file there and bring it in with «File…»."))
