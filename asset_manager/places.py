# SPDX-License-Identifier: GPL-3.0-or-later
"""Where a tab looks: the drawing, the user's catalog, the lights Render Studio has ready, or an online source. All answer
the same questions, so the page (``kind_page``) does not ask which one it is:

* ``rows()``: what there is, as ``(name, payload, tags, key)``;
* ``describe``, ``icon``, ``told``: how it is shown;
* ``can(what, payload)``: what may be done with it («insert», «proxy», «save», «export», «tags»);
* ``insert``, ``save``, ``export``, ``drag``, ``menu``: doing it.

Online sources come from ``sources``; a new kind of library is one more of those, not a change here."""
from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QPixmap, QVector3D

from . import catalog, export, inventory, place, sources, stand_in, studio, tags
from .i18n import tr

_log = logging.getLogger(__name__)

ICON = 80
DYN_MARK = "⚙ "
ORIGIN = QVector3D(0.0, 0.0, 0.0)
#: the catalog's ``Item.type_key`` each tab shows
TYPE_KEYS = {"models": "model", "materials": "material", "hdris": "background", "lights": "light"}
NEEDS_STUDIO = "Lights need the Render Studio extension (this version of the Library goes with its latest one)."


def place_for(page, where: str):
    """The place the source box's ``where`` names."""
    if where == "drawing":
        return Drawing(page)
    if where == "ready":
        return Ready(page)
    cls = sources.find(where[7:]) if where.startswith("online:") else None
    if cls is not None:
        return Hosted(page, where[7:]) if cls.own_panel else Online(page, where[7:])
    return Catalog(page, where[4:] if where.startswith("cat:") else "")


class Place:
    source = None                                # the online source, when it is one
    online = False
    hosted = False                               # shown by the panel of its source, not by the page's list
    drawing = False

    def __init__(self, page):
        self.page, self.panel, self.kind = page, page.panel, page.kind

    def rows(self) -> list:
        return []

    def categories(self, rows) -> list[str]:
        return tags.clean([t for _n, _p, ts, _k in rows for t in ts])

    def matches(self, name: str, payload, text: str) -> bool:
        low = name.lower()
        return all(w in low for w in text.split())

    def describe(self, name, payload) -> tuple[str, str, bool]:
        """(label, tooltip, new in a watched folder)"""
        return name, name, False

    def icon(self, it) -> None:
        pass

    def told(self, shown: int, total: int) -> str:
        """The line under the list."""
        return tr("{shown} of {total}", shown=shown, total=total)

    def can(self, what: str, payload) -> bool:
        return False

    def insert(self, payload, proxy: bool = False) -> None:
        raise NotImplementedError

    def save(self, payload, own_tags) -> None:
        raise NotImplementedError

    def export(self, payload) -> None:
        raise NotImplementedError

    def drag(self, payload):
        """What a drag onto the view places, or None when it cannot be dragged (now)."""
        return None

    def menu(self, menu, it) -> None:
        """More entries for the right-click menu."""

    def identity(self, payload):
        return getattr(payload, "key", None)


# --- in this drawing ---------------------------------------------------------------------
class Drawing(Place):
    drawing = True

    def rows(self):
        mine = tags.load()
        if self.kind == "models":
            try:
                entries = inventory.components_in(self.panel._app.scene)
            except Exception:  # noqa: BLE001 - never break the window for a list
                _log.exception("could not list the components")
                entries = []
            return [(e.name, e, mine.get(f"drawing:model:{e.name}", []), f"drawing:model:{e.name}") for e in entries]
        if self.kind == "lights":
            return [(i.name, i, mine.get(f"drawing:light:{i.name}", []), f"drawing:light:{i.name}")
                    for i in self._lights()]
        return [(i.name, i, mine.get(f"drawing:material:{i.name}", []), f"drawing:material:{i.name}")
                for i in sorted(self.panel._drawing_items(), key=lambda i: i.name.lower())]

    @staticmethod
    def _lights():
        link = studio.link()
        try:
            found = link.drawing_lights() if link is not None else []
        except Exception:  # noqa: BLE001 - never break the window for a list
            _log.exception("could not list the lights")
            found = []
        return [catalog.Item(e["name"], Path("drawing"), None, light=e["light"], uid=f"drawing:light:{e['id']}")
                for e in found]

    def describe(self, name, payload):
        if self.kind == "models":
            tip = tr("Dynamic component") if payload.dynamic else tr("Component")
            return f"{DYN_MARK if payload.dynamic else ''}{name}  ×{payload.count}", tip, False
        return name, self.panel._item_tip(payload), False

    def told(self, shown, total):
        if self.kind == "lights" and studio.link() is None:
            return tr(NEEDS_STUDIO)
        return super().told(shown, total)

    def icon(self, it):
        if self.kind == "models":
            it.setIcon(self.panel._icon_for(it.data(Qt.UserRole)))
        else:
            self.panel._catalog_icon(it)

    def can(self, what, payload):
        return what != "proxy"

    def insert(self, payload, proxy=False):
        if self.kind == "models":
            g = place.copy_of(payload.sample)
            self.panel._place(g, place.origin_of(g))
        elif self.kind == "lights":
            self.panel.put_light(payload)
        else:
            self.panel.paint_scene_material(payload.scene_mat)

    def save(self, payload, own_tags):
        if self.kind == "models":
            self.panel.save_component(payload, own_tags)
        elif self.kind == "lights":
            self.panel.keep_light(payload.name, payload.light, own_tags)
        else:
            self.panel._save_scene_materials([payload.scene_mat])

    def export(self, payload):
        page = self.page
        if self.kind == "models":
            path = page._ask_file(payload.name, ".igz")
            if path is not None:
                export.write_component(path, payload.sample, self.panel._app.scene.materials)
                page._exported(path)
        elif self.kind == "lights":
            page._export_light(payload)
        else:
            page._export_material(payload)

    def drag(self, payload):
        if self.kind != "models":
            return None

        def build():
            g = place.copy_of(payload.sample)
            return g, place.origin_of(g)
        return build

    def menu(self, menu, it):
        if self.kind != "models":
            return
        panel, payload = self.panel, it.data(Qt.UserRole)
        menu.addSeparator()
        menu.addAction(tr("Select all"), lambda: panel.select_like(payload.sample))
        menu.addAction(tr("Replace all…"), lambda: panel.replace_all(payload))
        menu.addAction(tr("Edit"), lambda: panel.edit_component(payload))
        act = menu.addAction(tr("Stand-in: not rendered, shown translucent"))
        act.setCheckable(True)
        act.setChecked(bool(stand_in.state_of(payload.instances)))
        act.triggered.connect(lambda on: panel.set_stand_in(list(payload.instances), bool(on)))


# --- the user's catalog --------------------------------------------------------------------
class Catalog(Place):
    def __init__(self, page, folder: str):
        super().__init__(page)
        self.folder = folder

    def rows(self):
        mine = tags.load()
        return [(i.name, i, mine.get(i.key, []), i.key) for i in self.panel._cat_items or []
                if i.type_key == TYPE_KEYS[self.kind] and (not self.folder or str(i.folder) == self.folder)]

    def describe(self, name, payload):
        mark = catalog.HEAVY_MARK if payload.heavy else ""
        return mark + name, self.panel._item_tip(payload), payload.key in self.panel._new_paths

    def told(self, shown, total):
        if self.kind == "lights" and studio.link() is None:
            return tr(NEEDS_STUDIO)
        if not total and self.panel.reader.busy:
            return tr("Reading your folders…")
        if not total:
            return tr("Nothing here yet. Add a folder with the menu button, or save things "
                      "to the catalog ({folder}).", folder=catalog.default_folder())
        return super().told(shown, total)

    def icon(self, it):
        self.panel._catalog_icon(it)

    def can(self, what, payload):
        return what != "save"                    # what is in the catalog already has nothing to save

    def insert(self, payload, proxy=False):
        self.panel.use_item(self.kind, payload, proxy=proxy)

    def save(self, payload, own_tags):
        self.panel._say(tr("It is in the catalog already."))

    def export(self, payload):
        if self.kind == "materials":
            self.page._export_material(payload)
        elif self.kind == "lights":
            self.page._export_light(payload)
        else:
            self.page._export_file(export.model_files(payload), payload.name)

    def drag(self, payload):
        if self.kind != "models":
            return None
        return place.from_file(
            lambda: (self.panel._model_group(export.model_files(payload), interactive=False), ORIGIN))


# --- the lights Render Studio has ready ------------------------------------------------------
class Ready(Place):
    def rows(self):
        link = studio.link()
        found = link.ready_lights() if link is not None else []
        kinds = {"point": tr("Bulbs"), "spot": tr("Spotlights"), "area": tr("Panels and tubes"), "sun": tr("Suns")}
        return [(e["name"], catalog.Item(e["name"], Path("ready"), None, light=e["light"], uid=f"ready:{e['id']}"),
                 [kinds.get(e["light"]["type"], "")], None) for e in found]

    def describe(self, name, payload):
        return name, self.panel._item_tip(payload), False

    def told(self, shown, total):
        return tr(NEEDS_STUDIO) if studio.link() is None else super().told(shown, total)

    def icon(self, it):
        self.panel._catalog_icon(it)

    def can(self, what, payload):
        return what in ("insert", "save", "export")

    def insert(self, payload, proxy=False):
        self.panel.put_light(payload)

    def save(self, payload, own_tags):
        self.panel.keep_light(payload.name, payload.light, own_tags)

    def export(self, payload):
        self.page._export_light(payload)


# --- an online source --------------------------------------------------------------------------
class Hosted(Place):
    """A source with a panel of its own: there is nothing for the page to list."""
    hosted = True

    def __init__(self, page, key: str):
        super().__init__(page)
        self.key = key

    @property
    def source(self):
        return self.panel.source_for(self.key)


class Online(Place):
    online = True

    def __init__(self, page, key: str):
        super().__init__(page)
        self.key = key

    @property
    def source(self):
        return self.panel.source_for(self.key)

    def rows(self):
        return [(e["name"], e, list(e.get("categories") or []), None) for e in self.page.online_items]

    def categories(self, rows):
        return self.source.categories([p for _n, p, _t, _k in rows])

    def matches(self, name, payload, text):
        return self.source.matches(payload, text)

    def describe(self, name, payload):
        lumens = payload.get("lumens")
        tip = name + (f"\n{lumens:,} lm".replace(",", " ") if lumens else "")
        if payload.get("walk"):
            tip += "\n" + tr("Walks in a video (Render Studio).")
        return name, tip, False

    def told(self, shown, total):
        src = self.source
        parts = [super().told(shown, total), tr(src.credit) if src.credit else "", tr(src.notice) if src.notice else ""]
        return " · ".join(p for p in parts if p)

    def icon(self, it):
        payload = it.data(Qt.UserRole)

        def done(path, it=it):
            try:
                pm = QPixmap(str(path))
                if not pm.isNull():
                    pm = pm.scaled(ICON, ICON, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                    if isinstance(payload, dict) and payload.get("walk"):     # a person who walks in a video
                        from .icons import badge
                        pm = badge(pm, "walking")
                    it.setIcon(QIcon(pm))
            except RuntimeError:                 # the item was cleared meanwhile
                pass
        self.source.thumbnail(payload, done)

    def can(self, what, payload):
        src = self.source
        return {"insert": True, "save": src.can_save, "export": src.can_export, "proxy": src.can_proxy}.get(what, False)

    def insert(self, payload, proxy=False):
        panel, kind = self.panel, self.kind

        def use(path, src):
            if kind == "hdris":
                panel._use_hdri(path, payload, src)
            elif kind == "materials":
                panel._paint_with(path, payload, src)
            elif kind == "lights":
                panel.put_light(catalog.Item(payload["name"], Path(path), None))
            else:
                panel._place_model(path, payload, src, proxy=proxy)
        self.page.download(payload, use)

    def save(self, payload, own_tags):
        self.page.download(payload, lambda path, src: self.panel.save_online(self.kind, payload, path, src))

    def export(self, payload):
        page = self.page

        def give(path, _src):
            if self.kind in ("hdris", "lights"):
                page._export_file(Path(path), payload["name"])
                return
            dest = page._ask_folder()
            if dest is not None:
                page._exported(export.copy_tree(Path(path), dest, payload["name"]))
        page.download(payload, give)

    def drag(self, payload):
        if self.kind != "models":
            return None
        main = self.source.cached("models", payload, self.page.resolution())
        if main is None:
            return None
        return place.from_file(lambda: (self.panel._model_group(main, interactive=False), ORIGIN))

    def menu(self, menu, it):
        address = self.source.site(it.data(Qt.UserRole))
        if address:
            menu.addAction(tr("Web page"), lambda: QDesktopServices.openUrl(QUrl(address)))

    def identity(self, payload):
        return payload.get("id") if isinstance(payload, dict) else None
