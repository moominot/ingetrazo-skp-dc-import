# SPDX-License-Identifier: GPL-3.0-or-later
"""Offscreen: the model in hand shows its box, whole. argv: <ingetrazo-src> <extension repo>"""
import os, sys
from types import SimpleNamespace
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path[:0] = [os.path.abspath(a) for a in sys.argv[1:3]]
from PySide6.QtGui import QMatrix4x4, QVector3D
from PySide6.QtWidgets import QApplication
qa = QApplication.instance() or QApplication([])
from core.group import Group
from core.mesh import Mesh
from tools.place_group import PlaceGroupTool
from asset_manager import place

fails = []
def ok(c, w):
    print(("PASS " if c else "FAIL ") + w, flush=True)
    if not c: fails.append(w)

mesh = Mesh()
for i in range(900):                     # 2,700 edges: more than the tool draws
    mesh.add_face([QVector3D(i, 0, 0), QVector3D(i + .5, 0, 0), QVector3D(i, 2, 3)])
g = Group(mesh, name="Big"); g.xform = QMatrix4x4(); g.component = True

def reach(tool):
    return max(p.x() for s in tool.rubber_band_lines() for p in s)

vp = SimpleNamespace(active_tool=None, update=lambda: None)
vp.set_active_tool = lambda t: setattr(vp, "active_tool", t)
origin = QVector3D(0, 0, 0)
ok(reach(PlaceGroupTool(g, anchor=origin)) < 899, "by itself the tool draws a part")
for how, window in (("IngeTrazo's own way", SimpleNamespace(viewport=vp, _start_place=lambda grp, anchor=None:
                    vp.set_active_tool(PlaceGroupTool(grp, anchor=anchor)))), ("an older one", SimpleNamespace(viewport=vp))):
    vp.active_tool = None
    place.start_place(window, g, origin)
    lines = vp.active_tool.rubber_band_lines()
    ok(len(lines) == 12 and abs(reach(vp.active_tool) - 899.5) < 1e-3, how + ": the twelve edges of the whole box")
other = PlaceGroupTool(Group(mesh, name="x"), anchor=origin)
n = len(other.rubber_band_lines())
place.show_box(other, g); place.show_box(None, g); place.show_box(object(), g)
ok(len(other.rubber_band_lines()) == n, "another tool is left alone")
print("FAILS:", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
