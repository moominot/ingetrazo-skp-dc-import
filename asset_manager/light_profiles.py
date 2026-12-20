# SPDX-License-Identifier: GPL-3.0-or-later
"""A small set of light profiles (.ies) in the public domain: nineteen, offered on renderman.pixar.com as «Public Domain.
Free of known copyright restrictions», in one .zip of 300 KB. It is fetched once, the first time they are looked at; only
the profiles and their pictures are taken out of it."""
from __future__ import annotations

import io
import json
import logging
import re
import zipfile
from pathlib import Path, PurePosixPath

from . import lights, online, sources

_log = logging.getLogger(__name__)

KEY = "light_profiles"
PAGE = "https://renderman.pixar.com/ies-profiles"
PACK = "https://assets.renderman.pixar.com/resources/ies_profiles/9035_ies_profiles_v21.zip"
HOSTS = ("assets.renderman.pixar.com",)
MAX_PACK, MAX_MEMBERS, MAX_FILE = 20 << 20, 400, 4 << 20


def cache_root() -> Path:
    from .catalog import home
    return home() / KEY


def unpack(data: bytes, root: Path) -> list[dict]:
    """The profiles in the pack written under ``root``, and their list."""
    out = []
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        infos = [i for i in z.infolist() if not i.is_dir() and "__MACOSX" not in i.filename]
        if len(infos) > MAX_MEMBERS:
            raise ValueError("not the expected pack")
        pictures = {str(PurePosixPath(i.filename).parent): i for i in infos if i.filename.endswith("asset_100.png")}
        for info in infos:
            path = PurePosixPath(info.filename)
            if path.suffix.lower() != ".ies" or info.file_size > MAX_FILE:
                continue
            name = path.parent.name.rsplit(".", 1)[0].replace("_", " ").strip() or path.stem
            aid = online.safe_name(path.stem).lower()
            target = online.safe_target(root, aid + ".ies")
            root.mkdir(parents=True, exist_ok=True)
            target.write_bytes(z.read(info))
            profile = lights.read_ies(target)
            if profile is None:
                target.unlink()
                continue
            picture = pictures.get(str(path.parent))
            if picture is not None and picture.file_size <= MAX_FILE:
                online.safe_target(root, aid + ".png").write_bytes(z.read(picture))
            out.append({"id": aid, "name": re.sub(r"\s+", " ", name), "categories": [], "tags": ["ies"],
                        "lumens": round(profile["flux"])})
    if not out:
        raise ValueError("no profile in the pack")
    return sorted(out, key=lambda e: e["name"].lower())


class Source(sources.Source):
    key, label, kinds, resolutions = KEY, "Free light profiles (IES)", ("lights",), ()
    credit = f'Public-domain light profiles from <a href="{PAGE}">renderman.pixar.com</a>.'

    def __init__(self, parent=None):
        super().__init__(parent)
        self.client = online.Client(HOSTS, parent)

    def site(self, e) -> str:
        return PAGE

    def _file(self, e) -> Path:
        return cache_root() / f"{online.safe_name(e['id'])}.ies"

    def listing(self, kind, done, refresh=False):
        index = cache_root() / "index.json"
        if not refresh:
            try:
                items = json.loads(index.read_text(encoding="utf-8"))
                if items and all(self._file(e).is_file() for e in items):
                    done(items, "")
                    return
            except (OSError, ValueError, KeyError, TypeError):
                pass

        def got(data, err):
            if data is None:
                try:
                    done(json.loads(index.read_text(encoding="utf-8")), "")     # offline: those there were
                except (OSError, ValueError):
                    done([], err)
                return
            try:
                if len(data) > MAX_PACK:
                    raise ValueError("not the expected pack")
                items = unpack(data, cache_root())
                index.write_text(json.dumps(items), encoding="utf-8")
            except Exception as exc:  # noqa: BLE001 - said under the list
                _log.exception("light profiles")
                done([], str(exc))
                return
            done(items, "")

        self.client.get(PACK, got)

    def thumb_path(self, e):
        return self._file(e).with_suffix(".png")

    def thumbnail(self, e, done):
        path = self.thumb_path(e)
        if path.is_file():
            done(path)

    def cached(self, kind, e, res=None):
        path = self._file(e)
        return path if path.is_file() else None

    def download(self, kind, e, res, done, progress=None, confirm=None):
        path = self.cached(kind, e)
        done(path, "" if path else "the profile is missing: update the list")
