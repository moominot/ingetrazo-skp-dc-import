# SPDX-License-Identifier: GPL-3.0-or-later
"""The Library's own drawings, added to those every extension shares (``icons.py``, the same file in all of them).
They are Render Studio's, so that the same thing has the same icon in both."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainterPath, QPolygonF

from . import icons
from .icons import _cube, _dot, _fill


def _poly(*points):
    return QPolygonF([QPointF(x, y) for x, y in points])


def _disc(p, cx, cy, r, alpha=0):
    path = QPainterPath()
    path.addEllipse(QPointF(cx, cy), r, r)
    if alpha:
        _fill(p, path, alpha)
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(QPointF(cx, cy), r, r)


def _sun_at(p, cx, cy, r, rays, long=5.0):
    disc = QPainterPath()
    disc.addEllipse(QPointF(cx, cy), r, r)
    _fill(p, disc, 190)
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(QPointF(cx, cy), r, r)
    for deg in rays:
        a = math.radians(deg)
        p.drawLine(QPointF(cx + (r + 3) * math.cos(a), cy - (r + 3) * math.sin(a)),
                   QPointF(cx + (r + 3 + long) * math.cos(a), cy - (r + 3 + long) * math.sin(a)))


def _lights(p, ink):
    # A bulb, lit.
    glass = QPainterPath()
    glass.addEllipse(QPointF(24, 19), 11, 11)
    _fill(p, glass, 90)
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(QPointF(24, 19), 11, 11)
    p.drawLine(QPointF(19, 33), QPointF(29, 33))
    p.drawLine(QPointF(20, 38), QPointF(28, 38))
    p.drawLine(QPointF(22, 42), QPointF(26, 42))
    p.drawPolyline(QPolygonF([QPointF(21, 29), QPointF(21, 22), QPointF(24, 25), QPointF(27, 22), QPointF(27, 29)]))


def _materials(p, ink):
    # A sample ball, half of it in the accent, its shine.
    half = QPainterPath()
    half.moveTo(24, 8)
    half.arcTo(QRectF(8, 8, 32, 32), 90, -180)
    half.closeSubpath()
    _fill(p, half, 130)
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(QPointF(24, 24), 16, 16)
    p.drawLine(QPointF(24, 8), QPointF(24, 40))
    shine = QPainterPath()
    shine.arcMoveTo(QRectF(13, 13, 22, 22), 110)
    shine.arcTo(QRectF(13, 13, 22, 22), 110, 55)
    p.drawPath(shine)


def _grp_background(p, ink):
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(QRectF(7, 10, 34, 28), 3, 3)
    _fill(p, QPolygonF([QPointF(9, 36), QPointF(19, 23), QPointF(26, 31), QPointF(31, 26), QPointF(39, 36)]), 210)
    _dot(p, 31, 18, 3.5)


def _folder(p, ink):
    p.setBrush(Qt.NoBrush)
    p.drawPolygon(QPolygonF([QPointF(6, 12), QPointF(19, 12), QPointF(23, 17), QPointF(42, 17), QPointF(42, 38), QPointF(6, 38)]))
    _fill(p, QPolygonF([QPointF(6, 22), QPointF(42, 22), QPointF(42, 38), QPointF(6, 38)]), 110)


def _save(p, ink):
    p.setBrush(Qt.NoBrush)
    p.drawPolygon(QPolygonF([QPointF(9, 9), QPointF(33, 9), QPointF(39, 15), QPointF(39, 39), QPointF(9, 39)]))
    _fill(p, QPolygonF([QPointF(15, 27), QPointF(33, 27), QPointF(33, 39), QPointF(15, 39)]), 200)
    p.drawPolyline(_poly((16, 10), (16, 18), (30, 18), (30, 10)))


def _light_point(p, ink):
    _sun_at(p, 24, 24, 7, range(0, 360, 60), long=6.0)


def _light_spot(p, ink):
    head = _poly((18, 8), (30, 8), (33, 18), (15, 18))
    _fill(p, head, 200)
    p.setBrush(Qt.NoBrush)
    p.drawPolygon(head)
    cone = _poly((16, 20), (32, 20), (42, 40), (6, 40))
    _fill(p, cone, 70)
    p.drawLine(QPointF(16, 20), QPointF(6, 40))
    p.drawLine(QPointF(32, 20), QPointF(42, 40))


def _light_area(p, ink):
    panel = _poly((8, 12), (40, 12), (40, 19), (8, 19))
    _fill(p, panel, 200)
    p.setBrush(Qt.NoBrush)
    p.drawPolygon(panel)
    for x, to in ((13, 9), (24, 24), (35, 39)):
        p.drawLine(QPointF(x, 25), QPointF(to, 39))


def _light_sun(p, ink):
    _disc(p, 15, 15, 7, 190)
    for dx in (0, 10, 20):
        p.drawLine(QPointF(14 + dx, 41 - dx * 0.5), QPointF(26 + dx * 0.8, 29 - dx * 0.5))


def _models(p, ink):
    _cube(p, ink, 24, 24, 16)


def _insert(p, ink):
    # Put it there: an arrow down onto a spot of the ground.
    p.setBrush(Qt.NoBrush)
    p.drawPolygon(_poly((24, 28), (42, 35), (24, 42), (6, 35)))
    p.drawLine(QPointF(24, 6), QPointF(24, 26))
    icons._arrow_head(p, QPointF(24, 35), 0, 1, 10.0)


icons._DRAW.update({
    "lights": _lights, "materials": _materials, "backgrounds": _grp_background, "models": _models,
    "folder": _folder, "save": _save, "insert": _insert,
    "light_point": _light_point, "light_spot": _light_spot, "light_area": _light_area, "light_sun": _light_sun,
})
