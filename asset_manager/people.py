# SPDX-License-Identifier: GPL-3.0-or-later
"""People to give scale to a drawing: light, posed 3-D figures made from the Microsoft Rocketbox avatars (MIT), kept in a
repository of their own (github.com/moominot/ingetrazo-persones). Its list and pictures are read when the source is
looked at; a person is fetched when it is used, about 1 MB."""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from . import online, sources
from .i18n import language, tr

KEY = "people"
REPO = "https://github.com/moominot/ingetrazo-persones"
BASE = "https://raw.githubusercontent.com/moominot/ingetrazo-persones/main/"
HOSTS = ("raw.githubusercontent.com",)
LISTING_MAX_AGE = 24 * 3600
MAX_FILE = 20 << 20
_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,63}\Z")
_MD5 = re.compile(r"[0-9a-f]{32}\Z")


def cache_root() -> Path:
    from .catalog import home
    return home() / KEY


def entries(listing: dict, lang: str = "en") -> list[dict]:
    """The people of ``index.json``, by name in ``lang`` (else English); one without a plain id, a size or a checksum is
    left out."""
    out = []
    for p in listing["people"]:
        if not isinstance(p, dict):
            continue
        aid, size, md5 = str(p.get("id") or ""), p.get("size"), str(p.get("md5") or "")
        if not (_ID.match(aid) and _MD5.match(md5) and isinstance(size, int) and 0 < size <= MAX_FILE):
            continue
        names = p.get("names") if isinstance(p.get("names"), dict) else {}
        english = str(p.get("name") or aid)
        e = {"id": aid, "name": str(names.get(lang) or english), "size": size, "md5": md5,
             "categories": [tr(str(c)) for c in p.get("categories") or ()],
             "tags": [english, *(str(t) for t in p.get("tags") or ())]}
        walk = _walk(p.get("walk"))
        if walk:
            e["walk"] = walk
        out.append(e)
    return sorted(out, key=lambda e: e["name"].lower())


def _walk(w) -> dict | None:
    """A person's walking version (``walk/<id>.glb``, with a skeleton and a walking cycle, for Render Studio's videos):
    its size, checksum and cycle; None when it is not there or not plain."""
    if not isinstance(w, dict):
        return None
    size, md5, cyc = w.get("size"), str(w.get("md5") or ""), w.get("cycle")
    if not (isinstance(size, int) and 0 < size <= MAX_FILE and _MD5.match(md5) and isinstance(cyc, dict)):
        return None
    try:
        cycle = {"frames": int(cyc["frames"]), "fps": float(cyc["fps"]), "speed": float(cyc["speed"]),
                 "stride": float(cyc.get("stride") or 0.0), "forward": "-Y"}
    except (KeyError, TypeError, ValueError):
        return None
    if not (0 < cycle["frames"] <= 1000 and 0 < cycle["fps"] <= 240 and 0 < cycle["speed"] <= 10):
        return None
    return {"size": size, "md5": md5, "cycle": cycle}


def walk_file(e) -> Path:
    """Where the walking version of person ``e`` is kept."""
    return cache_root() / "walk" / f"{e['id']}.glb"


def walk_info(e) -> dict | None:
    """What Render Studio needs to make person ``e`` walk (``ext["rs_walk"]``), when its walking version is here."""
    w = e.get("walk") if isinstance(e, dict) else None
    if not w:
        return None
    path = walk_file(e)
    if not online.file_ok(path, w["md5"], w["size"]):
        return None
    return {"glb": str(path), "cycle": dict(w["cycle"]), "id": e["id"]}


class Source(sources.Source):
    key, label, kinds, resolutions = KEY, "People", ("models",), ()
    credit = (f'People from <a href="{REPO}">ingetrazo-persones</a>, made from the Microsoft Rocketbox avatars '
              '(© 2020 Microsoft, MIT licence).')

    def __init__(self, parent=None):
        super().__init__(parent)
        self.client = online.Client(HOSTS, parent)

    def site(self, e) -> str:
        return f"{REPO}/blob/main/people/{e['id']}.glb"

    def listing(self, kind, done, refresh=False):
        path = cache_root() / "index.json"

        def from_disk():
            return entries(json.loads(path.read_text(encoding="utf-8")), language())

        if not refresh and path.is_file() and time.time() - path.stat().st_mtime < LISTING_MAX_AGE:
            try:
                done(from_disk(), "")
                return
            except (OSError, ValueError, KeyError, TypeError):
                pass

        def got(data, err):
            if data is not None:
                try:
                    items = entries(json.loads(data.decode("utf-8")), language())
                except (ValueError, KeyError, TypeError) as exc:
                    data, err = None, f"unreadable listing: {exc}"
            if data is None:
                try:
                    items = from_disk()                    # offline: those there were
                except (OSError, ValueError, KeyError, TypeError):
                    done([], err)
                    return
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            done(items, "")

        self.client.get(BASE + "index.json", got)

    def thumb_path(self, e):
        return cache_root() / "thumbs" / f"{e['id']}.jpg"

    def thumbnail(self, e, done):
        self.client.thumbnail(KEY + e["id"], f"{BASE}thumbs/{e['id']}.jpg", self.thumb_path(e), done)

    def forget_thumbs(self):
        self.client.forget_thumbs()

    def _file(self, e) -> Path:
        # a folder each (saving a model takes its whole folder), and the file with the person's name: the catalog shows it
        name = "".join(c for c in e["name"] if c.isalnum() or c in " ,-_").strip() or e["id"]
        return cache_root() / "models" / e["id"] / f"{name}.glb"

    def cached(self, kind, e, res=None):
        path = self._file(e)
        if not online.file_ok(path, e["md5"], e["size"]):
            return None
        if e.get("walk") and walk_info(e) is None:          # the walking version comes with it
            return None
        return path

    def download(self, kind, e, res, done, progress=None, confirm=None):
        path = self._file(e)
        files = [(path, f"{BASE}people/{e['id']}.glb", e["md5"], e["size"])]
        w = e.get("walk")
        if w:
            files.append((walk_file(e), f"{BASE}walk/{e['id']}.glb", w["md5"], w["size"]))
        self.client.fetch_all(files, lambda failed: done(None if failed else path, failed), progress)
