# SPDX-License-Identifier: GPL-3.0-or-later
"""Offscreen: the materials of a baked picture are told apart. argv: <ingetrazo-src> <extension repo>"""
import os, sys, tempfile
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path[:0] = [os.path.abspath(a) for a in sys.argv[1:3]]
from pathlib import Path
from PySide6.QtCore import QRect
from PySide6.QtGui import QColor, QImage, QPainter, QVector3D
from PySide6.QtWidgets import QApplication
qa = QApplication.instance() or QApplication([])
from core.group import Group
from core.mesh import Mesh
from core.scene import Scene
from core.texture import fit_uv_affine
from asset_manager import atlas, gltf_names as N

home, fails = Path(tempfile.mkdtemp()), []
def ok(c, w):
    print(("PASS " if c else "FAIL ") + w, flush=True)
    if not c: fails.append(w)

# 4 x 4 patches: wood above, cloth with dots below, one black
img = QImage(400, 400, QImage.Format_RGB32); p = QPainter(img)
for n in range(16):
    x, y = n % 4 * 100, n // 4 * 100
    p.fillRect(QRect(x, y, 100, 100), QColor("#8a5a2b") if n < 8 else QColor("#111111") if n == 15 else QColor("#f2f2f0"))
    if 8 <= n < 15:
        p.fillRect(QRect(x + 10, y + 10, 12, 12), QColor("#f0b400"))
p.end(); img.save(str(home / "baked.png"))

def model(repeat=1.0, size=lambda n: 1.0):
    mesh = Mesh()
    for n in range(16):
        s = size(n); u, v = n % 4 / 4 + .01, 1 - (n // 4 + 1) / 4 + .01
        pts = [QVector3D(n * 2, 0, 0), QVector3D(n * 2 + s, 0, 0), QVector3D(n * 2 + s, s, 0), QVector3D(n * 2, s, 0)]
        uv = [((u + a * .23) * repeat, (v + b * .23) * repeat) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))]
        for k in ((0, 1, 2), (0, 2, 3)):
            f = mesh.add_face([pts[i] for i in k])
            f.attrs["texture"] = {"path": str(home / "baked.png"), "uvw": fit_uv_affine(pts, uv), "sw": 1.0, "sh": 1.0}
    s = Scene(); s.groups.append(Group(mesh, name="x")); return s

s = model(); before = [dict(f.attrs["texture"]) for f in s.groups[0].mesh.faces]
names = N.name_materials(s, "Chair.glb")
ok(names == ["Chair · 1 brown", "Chair · 2 white", "Chair · 3 black"], "three materials, the biggest first: %s" % names)
by = [f.attrs["mat"] for f in sorted(s.groups[0].mesh.faces, key=lambda f: f.vertices[0].x())]
ok(by[:16] == [names[0]] * 16 and by[16:30] == [names[1]] * 14 and by[30:] == [names[2]] * 2, "each face in its own")
ok([f.attrs["texture"] for f in s.groups[0].mesh.faces] == before, "and nothing changes to the eye")
ok(N.name_materials(s, "Chair.glb") == [], "once named, left alone")
ok(N.name_materials(model(size=lambda n: .02 if n == 15 else 1.0), "Chair.glb") == ["Chair · 1 brown", "Chair · 2 white"],
   "what is too small is no material")
ok(N.name_materials(model(repeat=5.0), "Wall.glb") == ["Wall"], "a repeated picture is one material")
ok(atlas._SAID.keys() >= {w[0] for w in atlas._WORDS}, "every word is translated")
t = model()
for f in t.groups[0].mesh.faces: f.attrs["texture"]["path"] = str(home / "gone.png")
ok(N.name_materials(t, "Lost.glb") == ["Lost"], "without the picture, one material")
print("FAILS:", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
