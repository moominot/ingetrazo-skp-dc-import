# SPDX-License-Identifier: GPL-3.0-or-later
"""Lights in the Library: a light saved from Render Studio (``.iglight``: its settings, with its .ies profile inside) or
a photometric profile on its own (``.ies``). What a light is, its units and its cleaning belong to Render Studio
(``render_studio/lights.py``); here only what is needed to keep, list and picture one.

An ``.iglight`` is to a light what IngeTrazo's ``.igmat`` is to a material, one file with all it needs, and the same one
Render Studio saves (``render_studio/light_file.py``). A ZIP::

    light.json      {"format": 1, "name": "…", "light": {…, "ies": "profiles/<file>"}}
    profiles/       the light's profile, as it is

with no place in the light (``id``, ``pos``): it gets them where it is put. The ``.rslight`` files of before (JSON, with the
profile beside them) are still read, never written."""
from __future__ import annotations

import hashlib
import json
import math
import os
import zipfile
from pathlib import Path

SUFFIX = ".iglight"
OLD_SUFFIX = ".rslight"
SAVED = (SUFFIX, OLD_SUFFIX)                     # a light with its settings
IES = ".ies"
SUFFIXES = SAVED + (IES,)
FORMAT = 1                                       # the newest .iglight this version reads
_OLD_FORMAT = "render-studio-light"
_DOC = "light.json"
_PROFILES = "profiles/"
_MAX_IES = 4 << 20
TYPES = ("point", "spot", "area", "sun")
_MAX_DOC = 32 << 20                              # (a light edited in Blender carries its .blend)
_PLACE = ("id", "pos", "on")                     # what a light in a drawing has and one on the shelf has not


def portable(light: dict) -> dict:
    return {k: v for k, v in light.items() if k not in _PLACE}


def write(folder: Path, name: str, light: dict, stem: str = "") -> Path:
    """``light`` as ``folder/<name>.iglight`` (or ``stem``), its profile inside."""
    from .online import safe_name
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    data = portable(light)
    data["name"] = name
    ies, profile = data.pop("ies", "") or "", None
    if ies and Path(ies).is_file():
        profile = Path(ies).read_bytes()
        data["ies"] = _PROFILES + Path(ies).name
    path = folder / ((stem or safe_name(name)) + SUFFIX)
    # beside it first, then over it: a failure half way leaves the file that was there
    part = path.with_name(path.name + ".part")
    try:
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(_DOC, json.dumps({"format": FORMAT, "name": name, "light": data}, indent=1, ensure_ascii=False))
            if profile is not None:
                zf.writestr(data["ies"], profile)
        os.replace(part, path)
    except OSError:
        part.unlink(missing_ok=True)
        raise
    return path


def read(path: Path) -> dict | None:
    """The light in an ``.iglight`` or an old ``.rslight`` (its profile, a file with its whole path), or None when it is
    not one."""
    path = Path(path)
    try:
        if zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as zf:
                return _read_zip(zf, path)
        return _read_old(path)
    except (OSError, ValueError, KeyError, RuntimeError, NotImplementedError, zipfile.BadZipFile):
        return None


def _read_zip(zf, path: Path) -> dict | None:
    if zf.getinfo(_DOC).file_size > _MAX_DOC:
        return None
    data = json.loads(zf.read(_DOC).decode("utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("format"), int) or data["format"] > FORMAT:
        return None
    light = _light(data, path)
    if light is None:
        return None
    member, light["ies"] = str(light.get("ies") or ""), ""
    if member.startswith(_PROFILES) and member in zf.namelist() and zf.getinfo(member).file_size <= _MAX_IES:
        light["ies"] = _keep_profile(zf.read(member), member)
    return light


def _read_old(path: Path) -> dict | None:
    if path.stat().st_size > _MAX_DOC:
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    light = _light(data, path) if isinstance(data, dict) and data.get("format") == _OLD_FORMAT else None
    if light is None:
        return None
    ies = str(light.get("ies") or "")
    light["ies"] = str(path.parent / ies) if ies and ies == Path(ies).name and ":" not in ies else ""
    return light


def _light(data: dict, path: Path) -> dict | None:
    light = data.get("light")
    if not isinstance(light, dict) or light.get("type") not in TYPES:
        return None
    light = portable(light)
    light["name"] = str(data.get("name") or light.get("name") or path.stem)
    return light


def _keep_profile(data: bytes, member: str) -> str:
    """The profile as a file (the same one for the same content), or "" when it cannot be written. A drawing keeps the
    path of its lights' profiles, so not in a temporary folder."""
    from . import catalog
    name = "".join(c for c in member.replace("\\", "/").rsplit("/", 1)[-1] if c.isalnum() or c in " ._-").strip(" .")
    if not name.lower().endswith(IES):
        name += IES
    try:
        folder = catalog.home() / "kept_profiles"
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / f"{hashlib.sha1(data).hexdigest()[:12]}-{name[-80:]}"
        if not target.is_file() or target.read_bytes() != data:
            target.write_bytes(data)
        return str(target)
    except OSError:
        return ""


def from_profile(path: Path, name: str = "") -> dict | None:
    """The light a profile makes by itself: a bulb with that shape and the lumens the profile adds up to."""
    profile = read_ies(path)
    if profile is None:
        return None
    return {"type": "point", "name": name or Path(path).stem, "unit": "lm", "power": float(round(profile["flux"])) or 800.0,
            "kelvin": 3000, "radius": 0.05, "dir": [0.0, 0.0, -1.0], "ies": str(path)}


def power_text(light: dict) -> str:
    power = float(light.get("power") or 0.0)
    if light.get("type") == "sun":
        return f"{power:g} W/m²"
    return f"{power:,.0f} lm".replace(",", " ") if light.get("unit") == "lm" else f"{power:g} W"


# --- the profile (IES LM-63) --------------------------------------------------------
def read_ies(path) -> dict | None:
    """``{"vertical": [deg], "horizontal": [deg], "candela": [[cd per vertical] per horizontal], "flux": lumens}``; None
    when it cannot be read. (Render Studio reads them the same way for the render.)"""
    try:
        if Path(path).stat().st_size > (4 << 20):
            return None
        lines = Path(path).read_text(encoding="latin-1").splitlines()
        i = next(k for k, ln in enumerate(lines) if ln.strip().upper().startswith("TILT"))
        nums = [float(t) for t in " ".join(lines[i + 1:]).replace(",", " ").split()]
        if lines[i].strip().upper().startswith("TILT=INCLUDE"):
            nums = nums[2 + 2 * int(nums[1]):]
        mult, n_v, n_h = nums[2], int(nums[3]), int(nums[4])
        nums = nums[13:]
        vert, horiz, nums = nums[:n_v], nums[n_v:n_v + n_h], nums[n_v + n_h:]
        if n_v < 2 or n_h < 1:
            return None
        cd = [[v * mult for v in nums[k * n_v:(k + 1) * n_v]] for k in range(n_h)]
        if len(vert) != n_v or len(horiz) != n_h or len(cd[-1]) != n_v or not all(map(math.isfinite, vert + cd[-1])):
            return None
    except (OSError, StopIteration, IndexError, ValueError, OverflowError):
        return None
    rings = []
    for row in cd:
        total = 0.0
        for a, b, ia, ib in zip(vert, vert[1:], row, row[1:]):
            ta, tb = math.radians(a), math.radians(b)
            if tb > ta:
                total += 0.5 * (ia + ib) * (math.cos(ta) - math.cos(tb))
        rings.append(total)
    span = math.radians(horiz[-1] - horiz[0])
    if n_h == 1 or span <= 1e-9:
        flux = 2 * math.pi * rings[0]
    else:
        flux = sum(0.5 * (ra + rb) * math.radians(hb - ha)
                   for ha, hb, ra, rb in zip(horiz, horiz[1:], rings, rings[1:])) * 2 * math.pi / span
    return {"vertical": vert, "horizontal": horiz, "candela": cd, "flux": flux}


# --- the picture --------------------------------------------------------------------
def colour(light: dict) -> tuple:
    """The light's colour, 0..1 (from its temperature when it has one)."""
    kelvin = light.get("kelvin")
    if kelvin is None:
        try:
            r, g, b = (max(0.0, min(1.0, float(c))) for c in light.get("color") or (1, 1, 1))
            return r, g, b
        except (TypeError, ValueError):
            return 1.0, 1.0, 1.0
    t = max(1000.0, min(12000.0, float(kelvin))) / 100.0
    r = 255.0 if t <= 66 else 329.698727446 * (t - 60) ** -0.1332047592
    g = (99.4708025861 * math.log(t) - 161.1195681661 if t <= 66 else 288.1221695283 * (t - 60) ** -0.0755148492)
    b = 255.0 if t >= 66 else 0.0 if t <= 19 else 138.5177312231 * math.log(t - 10) - 305.0447927307
    return tuple(max(0.0, min(255.0, c)) / 255.0 for c in (r, g, b))


def picture(light: dict, size: int = 96):
    """A dark square with what the light does: the real shape of its profile, or a glow, a cone, a panel, a sun."""
    from PySide6.QtCore import QPointF, QRectF, Qt
    from PySide6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPixmap, QRadialGradient
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    box = QPainterPath()
    box.addRoundedRect(QRectF(1, 1, size - 2, size - 2), size * 0.06, size * 0.06)
    p.fillPath(box, QColor(30, 32, 38))
    p.setClipPath(box)
    p.scale(size / 96.0, size / 96.0)
    c = QColor.fromRgbF(*colour(light))

    def faint(alpha):
        out = QColor(c)
        out.setAlpha(alpha)
        return out

    def glow(x, y, radius, strong=230):
        g = QRadialGradient(QPointF(x, y), radius)
        g.setColorAt(0.0, faint(strong))
        g.setColorAt(0.35, faint(strong // 3))
        g.setColorAt(1.0, faint(0))
        return QBrush(g)

    p.setPen(Qt.NoPen)
    kind = light.get("type", "point")
    profile = read_ies(light["ies"]) if light.get("ies") else None
    if profile is not None:
        _profile(p, profile, glow, faint)
    elif kind == "spot":
        half = math.radians(min(150.0, float(light.get("spot_angle") or 60.0)) / 2)
        reach = 78.0
        cone = QPainterPath(QPointF(48, 14))
        cone.arcTo(QRectF(48 - reach, 14 - reach, 2 * reach, 2 * reach), 270 - math.degrees(half), 2 * math.degrees(half))
        cone.closeSubpath()
        p.fillPath(cone, glow(48, 14, reach, 250))
        p.setBrush(c)
        p.drawEllipse(QPointF(48, 14), 4, 4)
    elif kind == "area":
        a, b = float(light.get("size") or 0.6), float(light.get("size_y") or 0.6)
        wide = 30.0 * max(0.35, min(1.0, max(a, b) / 1.2))
        p.fillPath(_ellipse(48, 20, 46, 70), glow(48, 20, 70, 200))
        p.setBrush(c)
        if light.get("shape") in ("disk", "ellipse"):
            p.drawEllipse(QPointF(48, 20), wide, 5)
        else:
            p.drawRect(QRectF(48 - wide, 16, 2 * wide, 7))
    elif kind == "sun":
        p.fillPath(_ellipse(30, 28, 60, 60), glow(30, 28, 60, 220))
        p.setBrush(c)
        p.drawEllipse(QPointF(30, 28), 11, 11)
        pen = p.pen()
        pen.setStyle(Qt.SolidLine)
        pen.setColor(faint(150))
        pen.setWidthF(2.0)
        p.setPen(pen)
        for x, y in ((50, 40), (40, 54), (58, 58)):
            p.drawLine(QPointF(x, y), QPointF(x + 18, y + 20))
    else:
        p.fillPath(_ellipse(48, 48, 46, 46), glow(48, 48, 46, 250))
        p.setBrush(c)
        p.drawEllipse(QPointF(48, 48), 8, 8)
    p.end()
    return pm


def _ellipse(x, y, rx, ry):
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QPainterPath
    out = QPainterPath()
    out.addEllipse(QPointF(x, y), rx, ry)
    return out


def _profile(p, profile, glow, faint):
    """The profile's curve in its first plane and the one opposite: the further from the lamp, the stronger that way."""
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QPen, QPolygonF
    vert, horiz, cd = profile["vertical"], profile["horizontal"], profile["candela"]
    other = min(range(len(horiz)), key=lambda k: abs(horiz[k] - horiz[0] - 180.0)) if horiz[-1] - horiz[0] > 90.5 else 0
    top = max(max(cd[0]), max(cd[other])) or 1.0
    middle = 48.0 if vert[-1] > 100 and any(v > 0.05 * top for a, v in zip(vert, cd[0]) if a > 95) else \
        80.0 if vert[0] >= 89.0 else 16.0
    reach = 42.0 if middle == 48.0 else 72.0
    side = max(v * math.sin(math.radians(a)) for row in (cd[0], cd[other]) for a, v in zip(vert, row)) / top
    reach = min(reach, 43.0 / max(side, 0.01))       # a wide one is drawn smaller, whole

    def at(angle, value, side):
        r = reach * value / top
        a = math.radians(angle)
        return QPointF(48 + side * r * math.sin(a), middle + r * math.cos(a))

    right = [at(a, v, 1) for a, v in zip(vert, cd[0])]
    left = [at(a, v, -1) for a, v in zip(vert, cd[other])]
    shape = QPolygonF([QPointF(48, middle), *right, *reversed(left)])
    p.setBrush(glow(48, middle, reach * 1.05, 250))
    p.drawPolygon(shape)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(faint(235), 1.6))
    p.drawPolyline(QPolygonF(right))
    p.drawPolyline(QPolygonF(left))
    p.setPen(Qt.NoPen)
    p.setBrush(faint(255))
    p.drawEllipse(QPointF(48, middle), 3, 3)
