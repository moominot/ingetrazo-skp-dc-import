# SPDX-License-Identifier: GPL-3.0-or-later
"""What an online library must offer to be one of the Library's sources, and the list of those there are.

A source is a class made from :class:`Source`. The Library's own (Poly Haven, ambientCG, the people, the public-domain light profiles)
are always there; another extension adds its own with ``register(cls)`` from its ``setup`` and takes it away with
``unregister(key)``. A source says what may be done with what it gives (``can_save``, ``can_export``, ``can_proxy``): the
window greys the rest. ``notice`` is said under its list, for a library with terms of its own.

A source that only answers searches, or that has more to offer than a list, brings a panel of its own instead: with
``own_panel = True`` the window shows what its ``panel()`` returns where the list would be, and asks nothing else of it.
``show(kind, key)`` brings the window up at a source; it is None until there is a window.

An entry of a listing is a plain dict: ``id``, ``name``, ``categories`` and ``tags`` (lists of words), and whatever else
the source wants to find there again.

No Qt here."""
from __future__ import annotations

#: the kinds of thing, in the order of the window's tabs
KINDS = ("models", "materials", "hdris", "lights")


def categories(items, top: int = 40) -> list[str]:
    """The most used categories, most common first."""
    count: dict[str, int] = {}
    for e in items:
        for c in e.get("categories") or ():
            count[c] = count.get(c, 0) + 1
    return [c for c, _n in sorted(count.items(), key=lambda kv: (-kv[1], kv[0]))[:top]]


def matches(e: dict, text: str = "", category: str = "") -> bool:
    cats = e.get("categories") or ()
    if category and category not in cats:
        return False
    text = text.strip().lower()
    if not text:
        return True
    hay = " ".join([str(e.get("id", "")), str(e.get("name", "")), *cats, *(e.get("tags") or ())]).lower()
    return all(word in hay for word in text.split())


class Source:
    """One online library. ``parent``: the Qt object its requests belong to."""

    key = ""                                     # stable: settings and the catalog's files name it
    label = ""
    credit = ""                                  # under the list: what it is and whose (may hold a link)
    notice = ""                                  # more to say, when its terms are not those of a free library
    kinds: tuple = ()                            # the kinds it has
    resolutions: tuple = ("1k", "2k", "4k")      # () = there is no size to choose
    can_save = True                              # a copy may stay in the user's catalog
    can_export = True                            # …or go to a file of its own
    can_proxy = True                             # a model may go in as a proxy (its full model is written to a file)
    own_panel = False                            # it is shown with its own ``panel()``, not as a list

    def __init__(self, parent=None):
        self.parent = parent

    def panel(self):
        """With ``own_panel``: its widget, always the same one. It goes into the window the first time it is looked at and
        stays there."""
        raise NotImplementedError

    # -- what there is
    def listing(self, kind: str, done, refresh: bool = False) -> None:
        """``done(entries, error)``."""
        raise NotImplementedError

    def categories(self, items) -> list[str]:
        return categories(items)

    def matches(self, e: dict, text: str = "") -> bool:
        return matches(e, text)

    # -- one entry
    def site(self, e: dict) -> str:
        """Its page on the web ("" = none)."""
        return ""

    def tile_size_m(self, e: dict) -> tuple[float, float]:
        return 1.0, 1.0

    def thumb_path(self, e: dict):
        return None

    def thumbnail(self, e: dict, done) -> None:
        """``done(path)`` when its picture is on the disk."""

    def forget_thumbs(self) -> None:
        """The pictures asked for and not yet begun are no longer wanted."""

    def cached(self, kind: str, e: dict, res):
        """Its main file when it is on the disk already, else None."""
        return None

    def download(self, kind: str, e: dict, res, done, progress=None, confirm=None) -> None:
        """``done(main file or None, error)``; error "cancelled" when ``confirm(bytes)`` said no."""
        raise NotImplementedError


_extra: list = []
_listeners: list = []

#: ``show(kind, key)``: the window, looking at the source ``key`` (the window's ``setup`` puts it here)
show = None


def builtin() -> list:
    from . import ambientcg, light_profiles, people, polyhaven
    return [polyhaven.Source, ambientcg.Source, people.Source, light_profiles.Source]


def classes(kind: str | None = None) -> list:
    """The sources there are (those that have ``kind``)."""
    return [c for c in builtin() + _extra if kind is None or kind in c.kinds]


def find(key: str):
    return next((c for c in classes() if c.key == key), None)


def register(cls) -> None:
    """Add a source (the one with the same key, if any, gives way)."""
    if not (isinstance(cls, type) and issubclass(cls, Source) and cls.key and cls.kinds):
        raise TypeError("a source is a class made from asset_manager.sources.Source, with a key and its kinds")
    if any(c.key == cls.key for c in builtin()):
        raise ValueError(f"{cls.key} is one of the Library's own sources")
    _extra[:] = [c for c in _extra if c.key != cls.key] + [cls]
    _tell()


def unregister(key: str) -> None:
    _extra[:] = [c for c in _extra if c.key != key]
    _tell()


def on_change(fn) -> None:
    """``fn()`` whenever a source comes or goes."""
    _listeners.append(fn)


def _tell() -> None:
    for fn in list(_listeners):
        try:
            fn()
        except RuntimeError:                     # the window it belonged to is gone
            _listeners.remove(fn)
