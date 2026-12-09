"""Export writes a .skp with nothing downloaded, and reads it back. argv: <ingetrazo-src> <extension repo>"""
import os, sys, tempfile
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["SKP_DC_IMPORT_HOME"] = tempfile.mkdtemp()
SRC, EXT = [os.path.abspath(a) for a in sys.argv[1:3]]
sys.path[:0] = [SRC, EXT]
from PySide6.QtWidgets import QApplication
qa = QApplication.instance() or QApplication([])
from PySide6.QtGui import QMatrix4x4, QVector3D
from core.group import Group, copy_group
from core.mesh import Mesh
from core.scene import Scene
from skp_dc_import import builder, reader, skp_export

fails = []
def ok(c, w):
    print(("PASS " if c else "FAIL ") + w)
    if not c: fails.append(w)

m = Mesh()
m.add_face([QVector3D(0, 0, 0), QVector3D(1, 0, 0), QVector3D(1, 1, 0), QVector3D(0, 1, 0)])
g = Group(m, name="Shelf"); g.xform = QMatrix4x4(); g.component = True
g.ext = {builder.KEY: {"definition": "Shelf", "is_group": False,
                       "definition_attributes": {"lenx": 12.0, "_lenx_formula": "5+7"},
                       "instance_attributes": {"leny": 7.0}}}
scene = Scene(); scene.groups += [g, copy_group(g, QVector3D(0, 3, 0))]
out = os.path.join(os.environ["SKP_DC_IMPORT_HOME"], "out.skp")
skp_export.save_skp(scene, out)
ok(os.path.getsize(out) > 5000, "a scene exports with nothing downloaded")
writer = skp_export.openskp_writer()
ok(hasattr(writer, "SkpWriteError"), f"written with {writer.__name__}")
model = reader.parse(out)
defs = [d for d in model.definitions.values() if d.name == "Shelf"]
ok(len(defs) == 1 and len(defs[0].faces) == 1, "the component is stored once")
ok(reader.dynamic_attributes(defs[0]).get("_lenx_formula") == "5+7", "its formula comes back")
ins = model.root.instances
ok(len(ins) == 2 and all(reader.dynamic_attributes(i).get("leny") == 7.0 for i in ins), "both placements keep their values")
print("FAILED" if fails else "ALL OK"); sys.exit(1 if fails else 0)
