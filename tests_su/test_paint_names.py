# SPDX-License-Identifier: GPL-3.0-or-later
"""Offscreen: every paint of an imported model gets a name, whatever the format. argv: <ingetrazo-src> <extension repo>"""
import base64, json, os, struct, sys, tempfile
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
SRC, EXT = [os.path.abspath(a) for a in sys.argv[1:3]]
sys.path[:0] = [SRC, EXT]
home = tempfile.mkdtemp()
os.environ["ASSET_MANAGER_HOME"] = os.environ["INGETRAZO_TEXTURE_CACHE"] = home
from pathlib import Path
from PySide6.QtGui import QColor, QImage, QVector3D
from PySide6.QtWidgets import QApplication
qa = QApplication.instance() or QApplication([])
from core.group import iter_placements
from core.scene import Scene
from asset_manager import gltf_names as N, place

fails = []
def ok(c, w):
    print(("PASS " if c else "FAIL ") + w, flush=True)
    if not c: fails.append(w)

for said in ("Fabric", "Oak 12", "Metal.001", "Matte black", "m_frame"):
    ok(not N._NO_NAME.fullmatch(said), "a name: " + said)
for said in ("Material", "Material.002", "mat0", "material_0", "default", "SimplygonCastMaterial", "12",
             "material_763c8921-0e37-48f7-9849-fa8622d00e7a"):
    ok(bool(N._NO_NAME.fullmatch(said)), "not a name: " + said)


def glb(mats, worn=None):
    tri = struct.pack("<9f", 0, 0, 0, 1, 0, 0, 0, 1, 0)
    n = len(mats) if worn is None else len(worn)
    blob = b"".join(struct.pack("<9f", *(c + (k * 3 if i % 3 == 2 else 0) for i, c in enumerate(struct.unpack("<9f", tri))))
                    for k in range(n))
    js = {"asset": {"version": "2.0"}, "materials": mats, "buffers": [{"byteLength": len(blob),
          "uri": "data:application/octet-stream;base64," + base64.b64encode(blob).decode()}],
          "bufferViews": [{"buffer": 0, "byteOffset": 36 * k, "byteLength": 36} for k in range(n)],
          "accessors": [{"bufferView": k, "componentType": 5126, "count": 3, "type": "VEC3"} for k in range(n)],
          "meshes": [{"primitives": [{"attributes": {"POSITION": k}, **({} if (worn or range(n))[k] is None
                      else {"material": (worn or range(n))[k]})} for k in range(n)]}],
          "nodes": [{"mesh": 0}], "scenes": [{"nodes": [0]}], "scene": 0}
    return json.dumps(js)


def write(name, text):
    p = Path(home) / name
    p.write_text(text, encoding="utf-8")
    return p


def faces(scene):
    out = list(scene.mesh.faces)
    for top in scene.groups:
        for g, _m in iter_placements(top):
            out += g.mesh.faces
    return out


def col(*c):
    return {"pbrMetallicRoughness": {"baseColorFactor": [*c, 1.0]}}


red, white, grey = col(.8, 0, 0), {"pbrMetallicRoughness": {}}, {"name": "Frame", **col(.5, .5, .5)}
t = place.read_file(None, write("Chair.gltf", glb([red, white, grey])))
ok(sorted(t.materials) == ["Chair · 1", "Chair · 2", "Chair · Frame"],
   "glTF: the model and a number, or the file's name: %s" % sorted(t.materials))
ok(len(faces(t)) == 3 and all((f.attrs or {}).get("mat") in t.materials for f in faces(t)), "the white one too")
t = place.read_file(None, write("One.gltf", glb([red])))
ok(list(t.materials) == ["One"], "one material: the model's name alone")
t = place.read_file(None, write("Part.gltf", glb([red, white], [0, 1, None])))
ok(len([f for f in faces(t) if (f.attrs or {}).get("mat")]) == 1, "what the file leaves without material stays so")

img = QImage(4, 4, QImage.Format_RGB32); img.fill(QColor("teal")); img.save(str(Path(home) / "Wood.png"))
write("t.mtl", "newmtl mat0\nKd .1 .2 .3\nnewmtl Roure\nKd 1 1 1\nmap_Kd Wood.png\n")
p = write("Table.obj", "mtllib t.mtl\nv 0 0 0\nv 1 0 0\nv 0 1 0\nv 0 0 1\nvt 0 0\nvt 1 0\nvt 0 1\nusemtl mat0\nf 1 2 3\n"
                       "usemtl Roure\nf 1/1 2/2 4/3\n")
t = place.read_file(None, p)
ok(sorted(t.materials) == ["Table · 1", "Table · Roure"], "OBJ: %s" % sorted(t.materials))
ok(all(f.attrs.get("mat") in t.materials for f in faces(t)), "every painted face says which")
wood = t.materials.get("Table · Roure")
ok(wood is not None and wood.texture and wood.texture["path"].endswith("Wood.png"), "with its picture")

dst = Scene()
g = place._from_scene(dst, t, "Table")
ok(sorted(dst.materials) == ["Table · 1", "Table · Roure"], "they reach the drawing")
g2 = place._from_scene(dst, place.read_file(None, p), "Table")
ok(len(dst.materials) == 2, "the same model again brings no more")

from core.group import Group
from core.mesh import Mesh
from formats import igz
s, m = Scene(), Mesh()
a = m.add_face([QVector3D(0, 0, 0), QVector3D(1, 0, 0), QVector3D(0, 1, 0)])
b = m.add_face([QVector3D(0, 0, 2), QVector3D(1, 0, 2), QVector3D(0, 1, 2)])
from core.materials import Material
s.materials["Mine"] = Material("Mine", (0, 0, 1))
a.attrs.update(color=[0, 0, 1], mat="Mine"); b.attrs.update(color=[0, 1, 0], back={"color": [1, 0, 0]})
grp = Group(m, name="G"); grp.material = {"color": (.3, .3, .3)}; s.groups.append(grp)
igz.save_scene(s, Path(home) / "Shed.igz")
t = place.read_file(None, Path(home) / "Shed.igz")
marks = {f.attrs.get("mat") for f in faces(t)}
ok("Mine" in marks and "Mine" in t.materials, "a paint with a name keeps it")
ok(len(t.materials) == 4 and all(n == "Mine" or n.startswith("Shed · ") for n in t.materials),
   "a face's back and a group painted whole are named too: %s" % sorted(t.materials))
ok((t.groups[0].material or {}).get("mat") in t.materials, "the group says which")
t = place.read_file(None, write("bare.stl", "solid a\nfacet normal 0 0 1\nouter loop\nvertex 0 0 0\nvertex 1 0 0\nvertex 0 1 0\n"
                                            "endloop\nendfacet\nendsolid a\n"))
ok(not t.materials, "a file without materials brings none")
print("FAILS:", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
