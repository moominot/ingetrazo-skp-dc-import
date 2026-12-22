# SPDX-License-Identifier: GPL-3.0-or-later
"""The Library tray tab: four tabs (models, materials, backgrounds, lights), each
looking in the drawing, the user's catalog folders or the online sources
(``kind_page``, ``places``); what is done with an item is here."""
from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import QFileSystemWatcher, QMimeData, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QDrag, QIcon, QImageReader, QPixmap, QVector3D
from PySide6.QtWidgets import (QApplication, QLabel, QListWidget, QMessageBox, QSizePolicy, QStyledItemDelegate,
                               QTabWidget, QVBoxLayout, QWidget)

from . import wheel_guard
from . import (catalog, export, inventory, kind_page, lights, online, place, places, previews, reading, sources,
               stand_in, studio, tags, thumbs, ui)
from .i18n import tr, translate_on_show

_log = logging.getLogger(__name__)
ICON = places.ICON
PH_ICON = 96
DONE_ROLE = Qt.UserRole + 1
ORIGIN = QVector3D(0.0, 0.0, 0.0)
PROXY_TIP = ("Insert a light envelope (its outer shape, without detail) in the model's place; the full model is kept in an .igz file "
             "next to the drawing (folder «<drawing>_proxies») and the render uses it. "
             "Good for heavy models such as trees and furniture. Dynamic components inside "
             "cannot be changed while the model is a proxy.")


class _Cell(QStyledItemDelegate):
    """Every cell of the grid as high as the grid: a picture and two lines of name. (The list measures only its first
    item, and with a short name there the names of all the others were cut to one line.)"""

    def sizeHint(self, option, index):  # noqa: N802
        grid = self.parent().gridSize()
        return grid if grid.isValid() else super().sizeHint(option, index)

    def initStyleOption(self, option, index):  # noqa: N802
        super().initStyleOption(option, index)
        option.displayAlignment = Qt.AlignHCenter | Qt.AlignTop
        fm, room = option.fontMetrics, self.parent().gridSize().width() - 8
        text, wrap = option.text, int(Qt.AlignHCenter | Qt.TextWordWrap)
        while len(option.text) > 1 and fm.boundingRect(0, 0, room, 9999, wrap, option.text).height() > 2 * fm.lineSpacing():
            text = text[:-1].rstrip()                          # (the whole name is in the tip)
            option.text = text + "…"


class DragList(QListWidget):
    """A list whose items can be dragged onto the 3-D view. ``provider(item)``
    returns a callable building ``(group, anchor)``, or None when the item
    cannot be dragged now (``refused(item)`` is then called)."""

    def __init__(self, drop, icon=ICON, grid=False):
        super().__init__()
        self.drop = drop
        self.provider = None
        self.refused = None
        self.icon_loader = None
        self.setIconSize(QSize(icon, icon))
        if grid:
            self.setViewMode(QListWidget.IconMode)
            self.setResizeMode(QListWidget.Adjust)
            self.setMovement(QListWidget.Static)
            self.setGridSize(QSize(icon + 14, icon + max(40, 8 + 2 * self.fontMetrics().lineSpacing())))
            self.setWordWrap(True)
            self.setItemDelegate(_Cell(self))
        self.setUniformItemSizes(True)
        self.setDragEnabled(True)
        self.setDragDropMode(QListWidget.DragOnly)
        self._lazy = QTimer(self)
        self._lazy.setSingleShot(True)
        self._lazy.setInterval(60)
        self._lazy.timeout.connect(self._fill_visible)
        self.verticalScrollBar().valueChanged.connect(lambda _v: self._lazy.start())

    def resizeEvent(self, ev):  # noqa: N802
        super().resizeEvent(ev)
        if self.viewMode() == QListWidget.IconMode:                  # as many columns as fit, sharing the width
            room = self.width() - self.verticalScrollBar().sizeHint().width() - 2 * self.frameWidth() - 2
            least = self.iconSize().width() + 12
            cell = QSize(max(least, room // max(1, room // least)), self.gridSize().height())
            if cell != self.gridSize():
                self.setGridSize(cell)
        self._lazy.start()

    def showEvent(self, ev):  # noqa: N802
        super().showEvent(ev)
        self._lazy.start()

    def schedule_icons(self):
        self._lazy.start()

    def _fill_visible(self):
        if self.icon_loader is None or not self.isVisible():
            return
        area = self.viewport().rect()
        for i in range(self.count()):
            it = self.item(i)
            if it.isHidden() or it.data(DONE_ROLE):
                continue
            if self.visualItemRect(it).intersects(area):
                it.setData(DONE_ROLE, True)
                try:
                    self.icon_loader(it)
                except Exception:  # noqa: BLE001 - an icon must never break the list
                    _log.exception("icon failed")

    def startDrag(self, actions):  # noqa: N802 - Qt override
        it = self.currentItem()
        if it is None or self.provider is None:
            return
        build = self.provider(it)
        if build is None:
            if self.refused:
                self.refused(it)
            return
        mime = QMimeData()
        mime.setData(place.MIME, b"1")
        drag = QDrag(self)
        drag.setMimeData(mime)
        pm = it.icon().pixmap(self.iconSize())
        if not pm.isNull():
            drag.setPixmap(pm)
        self.drop.begin(build)
        try:
            drag.exec(Qt.CopyAction)
        finally:
            self.drop.end()


class _Size:
    """The real size in metres a material is painted at (a catalog material
    keeps the one it was saved with, 1 × 1 m when it says none; the
    materials tray can change it)."""

    def __init__(self, w=1.0, h=1.0):
        self.w, self.h = w, h

    def tile_size_m(self, _e):
        return self.w, self.h


def _swatch(rgb, size=PH_ICON) -> QIcon:
    pm = QPixmap(size, size)
    pm.fill(QColor.fromRgbF(*[max(0.0, min(1.0, float(c))) for c in tuple(rgb)[:3]]))
    return QIcon(pm)


STAND_IN_TIP = ("A place-holder: it shows in the drawing, translucent, and the render leaves it out. "
                "Swap it for a component of your own or draw into it; clear this when the real thing is there. "
                "A face with a paint of its own keeps it.")


class AssetPanel(QWidget):
    def __init__(self, app):
        super().__init__()
        self._app = app
        self._entries: list = []
        self._thumb_cache: dict = {}
        self._dirty = True
        self._cat_items = None
        self._sources: dict = {}
        self._known: set = set()
        self._new_paths: set = set()
        self._watcher = None
        self._proxy_wanted = False          # «Insert as proxy» is under way
        self._note = ""
        self._watch_timer = QTimer(self)
        self._watch_timer.setSingleShot(True)
        self._watch_timer.setInterval(1200)     # a download lands in several steps
        self._watch_timer.timeout.connect(self._watched_changed)
        self.drop = place.DropOnView(app.window, self)
        self.drop.on_error = self._say
        self.drop.watch_all()

        self.reader = reading.Reader(self)
        self.reader.done.connect(self._read)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 4)
        lay.setSpacing(0)
        # The four tabs as a row of choices, icon above the word: a tab bar would not fit a narrow tray.
        self.tab_row = ui.ChoiceButtons([tr(t) for t in kind_page.TABS.values()], icons=kind_page.TAB_ICONS.values())
        self.tab_row.setStyleSheet(ui.flat_style() + "QToolButton { padding: 2px; }")
        lay.addWidget(self.tab_row)
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.tabBar().hide()
        lay.addWidget(self.tabs, 1)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setContentsMargins(0, 6, 0, 0)
        self.status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)      # a long message must not widen the tray
        self.status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(self.status)

        self.pages = {}
        for kind, title in kind_page.TABS.items():
            page = self.pages[kind] = kind_page.KindPage(self, kind, DragList)
            self.tabs.addTab(page, title)
        self.tab_row.currentIndexChanged.connect(self.tabs.setCurrentIndex)
        self.tabs.currentChanged.connect(self.tab_row.setCurrentIndex)
        self.tabs.currentChanged.connect(self._tab_shown)
        sources.on_change(self._sources_changed)

        on_changed = getattr(app, "on_document_changed", None)
        if on_changed is not None:
            on_changed(self._document_changed)
        translate_on_show(self)
        QTimer.singleShot(2000, self._init_watch)
        wheel_guard.watch(self)          # (the wheel scrolls; it changes only a picked field)

    # --- helpers -----------------------------------------------------------------
    def _say(self, text):
        self.status.setText(text)
        self.sync_status()

    def sync_status(self):
        """The line of messages, or no line where a source shows its own panel, with its own messages."""
        page = self.current_page()
        self.status.setVisible(bool(self.status.text()) or page is None or page.place is None or not page.place.hosted)

    @property
    def _vp(self):
        return self._app.viewport

    def _place(self, group, anchor):
        note, self._note = self._note, ""
        note = note or place.take_note()
        if group is None:
            if not note:
                self._say(tr("The model has no geometry."))
            return
        place.start_place(self._app.window, group, anchor)
        self._say((note + " " if note else "") + tr("Click in the view to place it (Esc cancels). "
                                                    "You can also drag it from the list onto the view."))

    # --- as a proxy ------------------------------------------------------------------
    def _confirm_dynamic(self, name):
        """Asked before a model with dynamic components goes in as a proxy."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle(tr("Insert as proxy"))
        box.setText(tr("«{name}» holds dynamic components.", name=name))
        box.setInformativeText(
            tr("As a proxy, its options and formulas cannot be changed: the drawing holds only "
               "its envelope until the original is shown again. Insert it as a proxy anyway?"))
        as_proxy = box.addButton(tr("Insert as proxy"), QMessageBox.AcceptRole)
        normal = box.addButton(tr("Insert the full model"), QMessageBox.ActionRole)
        box.addButton(QMessageBox.Cancel)
        box.setDefaultButton(normal)
        QApplication.setOverrideCursor(Qt.ArrowCursor)
        try:
            box.exec()
        finally:
            QApplication.restoreOverrideCursor()
        clicked = box.clickedButton()
        return "proxy" if clicked is as_proxy else "normal" if clicked is normal else None

    def confirm_dynamic_many(self, names):
        """Asked before objects holding dynamic components become proxies."""
        shown = ", ".join(f"«{n}»" for n in names[:4]) + ("…" if len(names) > 4 else "")
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle(tr("Make proxy"))
        box.setText(tr("{names} holds dynamic components.", names=shown) if len(names) == 1
                    else tr("{names} hold dynamic components.", names=shown))
        box.setInformativeText(
            tr("As a proxy, their options and formulas cannot be changed: the drawing holds only "
               "the envelope until the original is shown again (right-click ▸ Show original). "
               "Make proxies anyway?"))
        yes = box.addButton(tr("Make proxy"), QMessageBox.AcceptRole)
        box.addButton(QMessageBox.Cancel)
        box.setDefaultButton(QMessageBox.Cancel)
        QApplication.setOverrideCursor(Qt.ArrowCursor)
        try:
            box.exec()
        finally:
            QApplication.restoreOverrideCursor()
        return box.clickedButton() is yes

    def _model_group(self, path, interactive=True):
        """The component to place for the model file ``path``: the model
        itself, or its proxy under «Insert as proxy». ``interactive``: a model
        with dynamic components asks first."""
        if not self._proxy_wanted:
            return place.group_from_file(self._vp, path)
        g, kind, dynamic = place.proxy_from_file(
            self._vp, path, self._confirm_dynamic if interactive else None)
        if g is None:
            self._note = tr("Cancelled.") if dynamic else ""
        elif kind == "normal":
            self._note = tr("«{name}» goes in as the full model.", name=g.name)
        else:
            from . import proxy
            info = proxy.info_of(g) or {}
            where = Path(info.get("file") or "").parent
            self._note = tr("«{name}» goes in as a proxy (its envelope; the full model, "
                            "{faces} faces, is kept in {where}).",
                            name=g.name, faces=f"{info.get('faces', 0):,}", where=where)
            if dynamic:
                self._note += " " + tr("Its dynamic components cannot be changed while it is a proxy.")
        if not interactive and self._note:
            self._say(self._note)
            self._note = ""
        return g

    def _document_changed(self, *_a):
        self.drop.watch_all()               # a new project tab has a new view
        self._dirty = True
        if self.isVisible() and self.current_page().is_drawing:
            QTimer.singleShot(0, self.refresh)

    def showEvent(self, ev):  # noqa: N802
        super().showEvent(ev)
        self._tab_shown(self.tabs.currentIndex())

    def current_page(self):
        return self.tabs.currentWidget()

    def _tab_shown(self, _index):
        self.sync_status()
        if self.isVisible():
            self.current_page().shown()

    def show_kind(self, kind):
        """The tab of ``kind`` in view («lights», «materials»…)."""
        if kind in self.pages:
            self.tabs.setCurrentWidget(self.pages[kind])

    def _sources_changed(self):
        """An extension brought an online source, or took it away."""
        self._sources = {k: s for k, s in self._sources.items() if sources.find(k) is type(s)}
        for page in self.pages.values():
            was = page.where
            page.fill_sources()
            if page.where != was and page.isVisible():
                page.shown()

    def show_source(self, kind, key):
        """The tab of ``kind``, looking at the online source ``key``."""
        self.show_kind(kind)
        self.pages[kind].set_source("online:" + key)

    def show_online(self):
        """The tab in view looks at its first free online site."""
        page = self.current_page()
        for i in range(page.source.count()):
            if str(page.source.itemData(i) or "").startswith("online:"):
                page.source.setCurrentIndex(i)
                return

    # =========================================================================
    # In the drawing
    # =========================================================================
    def _icon_for(self, e):
        s = e.sample
        key = (e.key, id(getattr(s, "mesh", None)), len(getattr(s, "children", None) or ()))
        icon = self._thumb_cache.get(key)
        if icon is None:
            icon = self._thumb_cache[key] = QIcon(thumbs.render(s, ICON))
        return icon

    def refresh(self):
        """The drawing changed: the tabs that show it read it again."""
        self._dirty = False
        for page in self.pages.values():
            if page.is_drawing:
                page.fill()

    def set_stand_in(self, groups, on):
        """Mark ``groups`` as stand-ins (or not): one undo step."""
        n = stand_in.set_stand_in(self._vp, groups, on)
        self._say(tr("{n} marked as stand-in (not rendered, translucent).", n=n) if on and n
                  else tr("{n} back to normal: they render.", n=n) if n else "")

    def select_like(self, group):
        """Select every placement of ``group``'s component that can be
        selected where the user is editing; say how many there are in all."""
        scene = self._app.scene
        here, total = inventory.instances_of(scene, inventory.definition_key(group))
        scene.selection.clear()
        scene.selection.update(here)
        notify = getattr(self._vp, "notify_selection_changed", None)
        if callable(notify):
            notify()
        self._vp.update()
        name = inventory.display_name(group)
        if len(here) < total:
            self._say(tr("Selected {n} of the {total} «{name}»: the others are "
                         "inside other groups (open one to select its own).",
                         n=len(here), total=total, name=name))
        else:
            self._say(tr("Selected the {total} «{name}».", total=total, name=name))
        return here, total

    def replace_all(self, e):
        """Replace Component for every placement of the chosen component: the
        window's own command, after the user picks the new one. Stand-ins are
        cleared first (so the swapped-in component does not keep their
        translucent paint) and put back when nothing was replaced."""
        from PySide6.QtWidgets import QInputDialog
        window = self._app.window
        needed = ("_replacement_choices", "replace_selection_with")
        if not all(hasattr(window, n) for n in needed):
            self._say(tr("This IngeTrazo has no Replace Component."))
            return
        here, _total = self.select_like(e.sample)
        targets = [g for g in here if getattr(g, "is_component", None) and g.is_component()]
        if not targets:
            self._say(tr("Nothing to replace here: select the component's placements first."))
            return
        choices = window._replacement_choices(list(self._app.scene.selection))
        if not choices:
            self._say(tr("There is no other component in the model to replace it with."))
            return
        labels = [lb for lb, _g in choices]
        label, ok = QInputDialog.getItem(
            window, tr("Replace Component"),
            tr("Replace {n} selected instances with:", n=len(targets)), labels, 0, False)
        if not ok or label not in labels:
            return
        cleared = stand_in.set_stand_in(self._vp, targets, False)
        done = 0
        try:
            done = window.replace_selection_with(choices[labels.index(label)][1])
        finally:
            if cleared and not done:
                self._vp.history.undo()          # the stand-ins come back
                self._vp.update()
        self.refresh()

    def edit_component(self, e):
        """Edit the chosen component (the double-click's road): what is drawn
        inside reaches every placement."""
        begin = getattr(self._vp, "begin_group_edit", None)
        if not callable(begin):
            self._say(tr("This IngeTrazo cannot edit a group from here."))
            return
        try:
            begin(e.sample)
        except Exception as exc:  # noqa: BLE001 - say it, never crash the app
            _log.exception("could not edit the component")
            self._say(tr("Could not edit it: {error}", error=exc))

    # =========================================================================
    # My catalog
    # =========================================================================
    def _fill_pages(self):
        for page in self.pages.values():
            if not page.is_online and not page.is_drawing:
                page.fill()

    def need_catalog(self):
        """The catalog is about to be looked at. The first time, what was read the last time shows at once, and the
        folders are read again behind it."""
        if self._cat_items is None:
            self._cat_items = catalog.load_index(catalog.folders()) or []
            self.refresh_catalog()

    def refresh_catalog(self):
        """Read every folder again, in the background."""
        self._cat_items = catalog.as_told(self._cat_items or [])
        for page in self.pages.values():
            page.fill_sources()
        self.reader.read(catalog.folders(), "all")
        self._fill_pages()

    def _read(self, reason, found, folders):
        """The reader is back: ``found`` = {root: its items}."""
        fresh = [i for items in found.values() for i in items]
        keys = {i.key for i in fresh}
        if self._watcher is None or reason != "start" or folders:
            self.start_watching(folders)
        if reason == "start":                    # at the start: what there is already is not new
            self._known |= keys
            return
        if reason == "watched":
            added = [i for i in fresh if i.key not in self._known]
            self._new_paths = {p for p in self._new_paths if p in keys or p not in self._known} | {i.key for i in added}
            self._known |= keys
            if added:
                names = ", ".join(i.name for i in added[:4]) + (" …" if len(added) > 4 else "")
                self._say(tr("New in the catalog: {names}", names=names))
            if self._cat_items is None:          # the catalog was not looked at yet
                return
        roots = {str(f) for f in catalog.folders()}
        others = [i for i in self._cat_items or [] if str(i.folder) not in found and str(i.folder) in roots]
        self._cat_items = catalog.in_order(others + [i for i in fresh if str(i.folder) in roots])
        if reason == "all":
            self._known = {i.key for i in self._cat_items}
            self._new_paths &= self._known       # what arrived before the first look stays marked
        reading.save_index_later(list(self._cat_items), sorted(roots))
        self._fill_pages()

    def _init_watch(self):
        """At start: know what the watched folders hold, and watch them
        (without reading every catalog folder, which may be on a network)."""
        if self._watcher is None:
            self.reader.read(catalog.watched(), "start")

    @staticmethod
    def _item_tip(item) -> str:
        tip = AssetPanel._tip_base(item)
        if item.size:
            tip += "\n" + tr("Size: {size}", size=catalog.size_text(item.size))
        if item.heavy:
            tip += "\n" + tr("Heavy: it may take long to open and slow the drawing down. "
                             "As a proxy only a light envelope stays in the drawing.")
        return tip

    @staticmethod
    def _tip_base(item) -> str:
        where = str(item.path) + (f"\n› {item.member}" if item.member else "")
        if item.scene_mat is not None:
            m = item.scene_mat
            parts = [f"{item.name} (in this drawing, not in the catalog yet)"]
            tex = getattr(m, "texture", None) or {}
            parts.append(f"{tex.get('sw', 1):g} × {tex.get('sh', 1):g} m" if tex else "Plain colour")
            if getattr(m, "opacity", None) is not None:
                parts.append(f"Opacity {m.opacity:g}")
            if getattr(m, "finish", None):
                parts.append(f"Finish: {m.finish}")
            return "\n".join(parts + ["Double-click or Insert: paint with it"])
        if item.is_material:
            what = ", ".join(sorted(item.maps)) if item.maps else "plain colour"
            return (f"{where}\nMaterial: {what}\n"
                    "Double-click or Insert: paint with it")
        if item.is_light:
            if item.light is None:
                return f"{where}\n" + tr("Light profile (IES)")
            parts = [item.name] if item.uid else [where]
            parts.append(" · ".join([tr({"point": "Point light", "spot": "Spot", "area": "Area light",
                                         "sun": "Sun"}.get(item.light.get("type"), "Light")),
                                     lights.power_text(item.light)]
                                    + ([f"{item.light['kelvin']} K"] if item.light.get("kelvin") else [])))
            return "\n".join(parts)
        if item.is_hdri:
            return f"{where}\nDouble-click or Insert: use as the 360° background"
        return where

    def _catalog_icon(self, it):
        item = it.data(Qt.UserRole)
        pm = QPixmap()
        if item.is_light:
            light = item.light if item.light is not None else catalog.light_of(item)
            if light is not None:
                it.setIcon(QIcon(lights.picture(light, ICON)))
            return
        plain = (item.spec is not None and not item.maps) or (
            item.scene_mat is not None and not getattr(item.scene_mat, "texture", None))
        if item.scene_mat is not None and not plain:
            pm.load(str(item.path))                           # the drawing's picture
        elif plain and (item.preview is None or not item.preview.is_file()):
            src = item.scene_mat if item.scene_mat is not None else None
            spec = item.spec or {}
            pm = previews.render(getattr(src, "color", None) or spec.get("rgb"),
                                 getattr(src, "opacity", None) if src is not None else spec.get("opacity"),
                                 getattr(src, "finish", None) if src is not None else spec.get("finish"),
                                 ICON)
        elif item.preview is not None and not item.maps:
            if item.preview == item.path:                     # a 360° photo: big, so read small from the start
                reader = QImageReader(str(item.path))
                reader.setScaledSize(QSize(2 * ICON, ICON))
                pm = QPixmap.fromImage(reader.read())
            else:
                pm.load(str(item.preview))
        if pm.isNull():
            data = catalog.preview_bytes(item)
            if data:
                pm.loadFromData(data)
        if not pm.isNull():
            it.setIcon(QIcon(pm.scaled(ICON, ICON, Qt.KeepAspectRatio, Qt.SmoothTransformation)))

    def add_folder(self):
        from . import ui_settings
        path = ui_settings.choose_and_add_folder(self)
        if path is None:
            return
        self.refresh_catalog()
        self._show_folder(path)
        live = catalog.is_watched(path)
        self._say(tr("Added {path}", path=path) + (" " + tr("(watched in real time).") if live else
                                                   " " + tr("(press Update to read it again).")))

    def _show_folder(self, path):
        """The folder in view, on the open tab or, when it holds nothing for it, on the first one it is for."""
        page = self.current_page()
        if not catalog.holds(path, page.kind):
            self.show_kind(catalog.kinds_of(path)[0])
            page = self.current_page()
        page.set_source("cat:" + str(path))

    def edit_folder(self, folder):
        """Say again what a folder holds, and whether it is watched."""
        from . import ui_settings
        if folder and ui_settings.edit_folder(self, folder):
            self.refresh_catalog()
            self._show_folder(folder)

    def remove_folder(self, folder):
        if not folder:
            self._say(tr("Show one folder first (not «All folders»)."))
            return
        if catalog.remove_folder(folder):
            self.refresh_catalog()
            self._say(tr("Taken off the catalog: {folder}", folder=folder))
        else:
            self._say(tr("The extension's own folder stays in the catalog."))

    def open_settings(self):
        from . import ui_settings
        d = ui_settings.SettingsDialog(self.window())
        d.exec()
        if d.changed or self._cat_items is not None:
            self.refresh_catalog()

    # --- model sites ---------------------------------------------------------------
    def open_site(self, url):
        QDesktopServices.openUrl(QUrl(url))
        live = [str(w) for w in catalog.watched()]
        if live:
            self._say(tr("Opened in your browser. Models downloaded into a watched folder show "
                         "here at once: ") + "; ".join(live))
        else:
            self._say(tr("Opened in your browser. Tip: add your Downloads folder to the catalog "
                         "with «+» and watch it, so downloaded models show here at once."))

    # --- watching folders ----------------------------------------------------------
    def start_watching(self, folders=None):
        """Watch the folders marked «real time» (and the folders inside
        them, as ``folders`` = {root: [folder, …]} has them); a change reads them again a moment later."""
        if self._watcher is None:
            self._watcher = QFileSystemWatcher(self)
            self._watcher.directoryChanged.connect(lambda _p: self._watch_timer.start())
        old = self._watcher.directories()
        if old:
            self._watcher.removePaths(old)
        self._dirs = {**getattr(self, "_dirs", {}), **(folders or {})}
        dirs = []
        for root in catalog.watched():
            dirs += self._dirs.get(str(root)) or ([str(root)] if root.is_dir() else [])
        if dirs:
            self._watcher.addPaths(dirs)
        return dirs

    def _watched_changed(self):
        """A watched folder changed: read the watched folders again and
        mark what is new."""
        roots = catalog.watched()
        if roots:
            self.reader.read(roots, "watched")

    # --- using an item ------------------------------------------------------------------
    def use_item(self, kind, item, proxy=False):
        """What «Insert» does with an item of the catalog, or with a file just chosen."""
        if kind == "materials":
            self.paint_with_item(item)
        elif kind == "hdris":
            self._use_hdri(item.path, {"name": item.name})
        elif kind == "lights":
            self.put_light(item)
        else:
            self._place(self._build_from(export.model_files(item), proxy=proxy), ORIGIN)

    def keep_item(self, kind, item):
        """A file into the catalog. A model whose pictures are other files, or of a format that does not say its units,
        is kept as an .igz: one file, with a picture of it."""
        if kind == "lights" and not item.uid:
            light = catalog.light_of(item)
            if light is None:
                raise ValueError(tr("the profile cannot be read"))
            self.keep_light(item.name, light)
            return
        if kind == "materials" and item.maps and item.path.suffix.lower() not in catalog.ZIP_LIKE:
            color, maps = catalog.material_files(item)
            path, fresh = catalog.save_material(item.name, color, maps, catalog.material_size(item), source="file",
                                                opacity=(item.spec or {}).get("opacity"),
                                                finish=(item.spec or {}).get("finish"))
        elif kind == "models" and item.path.suffix.lower() not in (".igz", ".skp", ".zip"):
            path = catalog.default_folder() / catalog.SAVE_DIRS["models"] / online.safe_name(item.name)
            path = path / (path.name + ".igz")
            fresh = not path.is_file()
            if fresh:
                from . import progress
                with progress.window(self.window(), tr("Importing {name}…", name=item.path.name)):
                    temp = place.read_file(self._vp, item.path)
                    group = place.component_of(temp, item.path)
                if group is None:
                    raise ValueError(tr("The model has no geometry."))
                export.write_component(path, group, getattr(temp, "materials", {}) or {})
                thumbs.render(group, 192).save(str(path.with_suffix(".png")))
        else:
            path, fresh = catalog.keep_file(item.path, kind)
        if fresh:
            self._after_catalog_save()
            self._say(tr("«{name}» saved to the catalog.", name=item.name))
        else:
            self._say(tr("«{name}» is already in the catalog.", name=item.name))

    # --- lights ---------------------------------------------------------------------------
    def put_light(self, item):
        """The light goes where the next click in the view says (Render Studio puts it)."""
        link = studio.link()
        if link is None:
            self._say(tr(places.NEEDS_STUDIO))
            return
        light = catalog.light_of(item)
        if light is None:
            self._say(tr("Could not use «{name}»: {error}", name=item.name, error=tr("the profile cannot be read")))
            return
        link.place_light(light)
        self._say(tr("«{name}» is in the drawing.", name=item.name) if light.get("type") == "sun" else
                  tr("«{name}»: click in the view where the light goes (Esc cancels).", name=item.name))

    def keep_light(self, name, light, own_tags=()):
        """A light into the catalog (Render Studio's lights window calls this too). What was said is returned."""
        try:
            path, fresh = catalog.save_light(name, light)
        except Exception as exc:  # noqa: BLE001 - say it, never crash the app
            _log.exception("could not save %s", name)
            self._say(tr("Could not save «{name}»: {error}", name=name, error=exc))
            return self.status.text()
        if fresh:
            self._keep_tags(path, own_tags)
            self._after_catalog_save()
        self._say(tr("«{name}» saved to the catalog.", name=name) if fresh else
                  tr("«{name}» is already in the catalog.", name=name))
        return self.status.text()

    def keep_material(self, name):
        """A material of the drawing into the catalog (Render Studio's materials window calls this). Returns what was said."""
        mat = (getattr(self._app.scene, "materials", None) or {}).get(name)
        if mat is None:
            return ""
        self._save_scene_materials([mat])
        return self.status.text()

    def _build_from(self, path, proxy=False):
        from . import progress
        with progress.window(self.window(), tr("Importing {name}…", name=Path(path).name)):
            self._proxy_wanted = proxy
            try:
                return self._model_group(path)
            finally:
                self._proxy_wanted = False

    def paint_scene_material(self, obj):
        """A material of the drawing: the paint bucket takes it."""
        try:
            tex = obj.texture or {}
            if tex.get("path"):
                self._paint_with(tex["path"], {"name": obj.name},
                                 _Size(float(tex.get("sw") or 1.0), float(tex.get("sh") or 1.0)))
                self._stamp_recipe(obj.name, texture=True)
            else:
                self._paint_color(obj.color or (0.8, 0.8, 0.8), obj.name, obj.opacity, obj.finish)
        except Exception as exc:  # noqa: BLE001 - say it, never crash the app
            _log.exception("could not use %s", obj.name)
            self._say(tr("Could not use {name}: {error}", name=obj.name, error=exc))

    def paint_with_item(self, item):
        """A material from the catalog: its maps copied to the extension's
        folder with a manifest, and the paint bucket loaded with it."""
        try:
            spec = item.spec or {}
            if item.scene_mat is not None:
                self.paint_scene_material(item.scene_mat)
            elif spec.get("studio") and self._from_studio(item):
                pass
            elif item.maps:
                color, _maps = catalog.material_files(item)
                self._paint_with(color, {"name": item.name}, _Size(*catalog.material_size(item)))
                self._stamp_recipe(item.name, texture=True, opacity=spec.get("opacity"),
                                   finish=spec.get("finish"))
            else:
                self._paint_color(spec.get("rgb") or (0.8, 0.8, 0.8), item.name,
                                  spec.get("opacity"), spec.get("finish"))
        except Exception as exc:  # noqa: BLE001 - say it, never crash the app
            _log.exception("could not use %s", item.key)
            self._say(tr("Could not use {name}: {error}", name=item.name, error=exc))

    def _from_studio(self, item) -> bool:
        """A material saved with Render Studio's settings: Render Studio brings it, whole, and the bucket takes it. One of
        that name already in the drawing is the one used."""
        link = studio.link()
        have = self._app.scene.materials
        if link is None:
            return False
        if item.name not in have:
            names = link.material_from_file(str(item.path), item.name)
            if not names or names[0] not in have:
                return False
            self.paint_scene_material(have[names[0]])
        else:
            self.paint_scene_material(have[item.name])
        return True

    # =========================================================================
    # Materials of the drawing, listed in the catalog beside the saved ones
    # =========================================================================
    def _drawing_items(self):
        """The drawing's materials as catalog items (not saved anywhere yet)."""
        out = []
        for m in getattr(self._app.scene, "materials", {}).values():
            tex = getattr(m, "texture", None) or {}
            path = Path(tex["path"]) if tex.get("path") else Path("drawing")
            out.append(catalog.Item(m.name, path, None, None, scene_mat=m))
        return out

    def _after_catalog_save(self):
        """The catalog holds something new: read it again where it is shown."""
        if self._cat_items is not None:
            self.reader.read([catalog.default_folder()], "saved")

    def save_all_materials(self):
        self._save_scene_materials(list(getattr(self._app.scene, "materials", {}).values()))

    def save_component(self, entry, own_tags=()):
        """A component of the drawing into the catalog, as an .igz with its picture."""
        name = online.safe_name(entry.name)
        path = catalog.default_folder() / catalog.SAVE_DIRS["models"] / name / (name + ".igz")
        if path.is_file():
            self._say(tr("«{name}» is already in the catalog.", name=entry.name))
            return
        try:
            export.write_component(path, entry.sample, self._app.scene.materials)
            thumbs.render(entry.sample, 192).save(str(path.with_suffix(".png")))
        except Exception as exc:  # noqa: BLE001 - say it, never crash the app
            _log.exception("could not save %s", entry.name)
            self._say(tr("Could not save «{name}»: {error}", name=entry.name, error=exc))
            return
        self._keep_tags(path, own_tags)
        self._after_catalog_save()
        self._say(tr("«{name}» saved to the catalog.", name=entry.name))

    def _keep_tags(self, path, values):
        """The categories of what was just saved at ``path`` go with it."""
        if not values:
            return
        tags.update({i.key: values for i in catalog.scan(Path(path).parent) if i.path == Path(path)})

    def _save_scene_materials(self, mats):
        new = have = 0
        errors, bare = [], []
        link = studio.link()
        writer = link.material_to_file if link is not None else None
        for m in mats:
            try:
                path, fresh = catalog.save_scene_material(m, previews.png_bytes, writer=writer)
                if fresh:
                    self._keep_tags(path, tags.get(f"drawing:material:{m.name}"))
                    if link is not None and Path(path).suffix.lower() != catalog.IGMAT and link.has_settings(m.name):
                        bare.append(m.name)
            except Exception as exc:  # noqa: BLE001 - say it, never crash the app
                _log.exception("could not save %s", m.name)
                errors.append(f"{m.name}: {exc}")
                continue
            new += fresh
            have += not fresh
        if new:
            self._after_catalog_save()
        msg = tr("{n} saved to the catalog ({folder}).", n=new, folder=catalog.default_folder() / "Materials")
        if have:
            msg += " " + tr("{n} already there.", n=have)
        if bare:
            msg += " " + tr("Without its Render Studio settings, which a material with maps cannot carry: {names}.",
                            names=", ".join(bare[:3]))
        if errors:
            msg += " " + tr("Could not save: {names}.", names="; ".join(errors[:3]))
        self._say(msg)

    def save_online(self, kind, e, path, src):
        """What an online library gave (already downloaded to ``path``) into
        the catalog."""
        try:
            _saved, fresh = catalog.save_online(kind, e["name"], path, src.tile_size_m(e), src.key,
                                                e["id"], preview=src.thumb_path(e))
        except Exception as exc:  # noqa: BLE001 - say it, never crash the app
            _log.exception("could not save %s", e.get("id"))
            self._say(tr("Could not save «{name}»: {error}", name=e["name"], error=exc))
            return
        if fresh:
            self._keep_tags(_saved, e.get("categories") or [])
            self._after_catalog_save()
            self._say(tr("«{name}» saved to the catalog.", name=e["name"]))
        else:
            self._say(tr("«{name}» is already in the catalog.", name=e["name"]))

    # --- painting -------------------------------------------------------------------
    def _materials_tray(self):
        try:
            from views.tray import MaterialsPanel
            return next((w for w in QApplication.allWidgets() if isinstance(w, MaterialsPanel)), None)
        except Exception:  # noqa: BLE001
            return None

    def _stamp_recipe(self, name, texture=False, opacity=None, finish=None):
        """The paint bucket's material keeps what the material was saved with
        (translucency, finish) — the drawing's own entry when it has one."""
        try:
            from core.materials import Material
            from tools.paint import PaintTool
        except Exception:  # noqa: BLE001
            return
        have = self._app.scene.materials.get(name)
        if have is not None:
            PaintTool.current_material = have
            PaintTool.current_opacity = have.opacity
            return
        mat = PaintTool.current_material
        if mat is None:
            return
        mat.opacity = opacity
        mat.finish = finish or mat.finish
        PaintTool.current_opacity = opacity

    def _paint_color(self, rgb, name, opacity=None, finish=None):
        mats = self._materials_tray()
        from core.materials import Material
        from tools.paint import PaintTool
        rgb = tuple(float(c) for c in rgb[:3])
        if mats is not None and hasattr(mats, "_apply_color"):
            mats._apply_color(rgb, name=name)
        else:
            PaintTool.current_is_default = False
            PaintTool.current_color = rgb
            PaintTool.current_texture = None
            PaintTool.current_material = Material(name, color=rgb)
            act = getattr(self._app.window, "_activate_tool", None)
            if callable(act):
                act("paint")
        have = self._app.scene.materials.get(name)
        PaintTool.current_material = have or Material(name, color=rgb, opacity=opacity, finish=finish)
        PaintTool.current_opacity = PaintTool.current_material.opacity
        self._say(tr("Paint bucket loaded with «{name}»: click the faces to paint.", name=name))

    # =========================================================================
    # Online: Poly Haven, ambientCG
    # =========================================================================
    def source_for(self, key):
        src = self._sources.get(key)
        if src is None:
            src = self._sources[key] = sources.find(key)(self)
        return src

    def all_sources(self):
        return list(self._sources.values())

    def _use_hdri(self, path, e, src=None):
        panel = studio.panel()
        if panel is None:
            QApplication.clipboard().setText(str(path))
            self._say(tr("Downloaded «{name}» to {path} (path copied). The Render Studio "
                         "extension can use it as the 360° background.", name=e["name"], path=path))
            return
        panel.set_hdri_path(str(path))
        dock = panel
        while dock is not None and not hasattr(dock, "setFloating"):
            dock = dock.parentWidget()
        if dock is not None:
            dock.show()
            dock.raise_()
        self._say(tr("«{name}» is now Render Studio's 360° background.", name=e["name"]))

    def _paint_with(self, path, e, src=None):
        sw, sh = (src or self._source()).tile_size_m(e)
        name = e["name"]
        win = self._app.window
        mats = self._materials_tray()
        if mats is not None and hasattr(mats, "_apply_texture"):
            mats._apply_texture(str(path), sw=sw, sh=sh, name=name)
        else:
            from core.materials import Material
            from tools.paint import PaintTool
            PaintTool.current_is_default = False
            PaintTool.current_texture = {"path": str(path), "sw": sw, "sh": sh, "rot": 0.0}
            PaintTool.current_opacity = None
            PaintTool.current_material = Material(name, texture=dict(PaintTool.current_texture))
            act = getattr(win, "_activate_tool", None)
            if callable(act):
                act("paint")
        maps = len([k for k in (online.read_manifest(Path(path)) or {}) if k in online.MAP_KEYS]) - 1
        extra = tr(", with {n} more maps for the render", n=maps) if maps > 0 else ""
        self._say(tr("Paint bucket loaded with «{name}» ({w:g} × {h:g} m{extra}): click the "
                     "faces to paint.", name=name, w=sw, h=sh, extra=extra))

    def _place_model(self, path, e, src=None, proxy=False):
        g = self._build_from(path, proxy=proxy)
        if g is not None and isinstance(e, dict) and e.get("walk"):
            self._mark_walking(g, e)
        self._place(g, ORIGIN)

    @staticmethod
    def _mark_walking(g, e):
        """A walking person: Render Studio makes it walk in a video (``ext["rs_walk"]``: its walking version and cycle)."""
        from . import people
        info = people.walk_info(e)
        if info is None or getattr(g, "xform", None) is None:
            return
        try:
            ext = g.ext if isinstance(getattr(g, "ext", None), dict) else None
            if ext is None:
                g.ext = ext = {}
            ext["rs_walk"] = info
        except Exception:  # noqa: BLE001 - it stays a standing person
            _log.exception("walking person not marked")
