"""The Library's sources, its lights, the files «File…» takes and the index of the catalog. Offscreen, no network.
argv: <ingetrazo-src> <folder holding asset_manager>"""
import json, os, pathlib, struct, sys, tempfile, zipfile
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
home = tempfile.mkdtemp(); os.environ["ASSET_MANAGER_HOME"] = home
SRC, EXT = [os.path.abspath(a) for a in sys.argv[1:3]]
sys.path[:0] = [SRC, EXT]
from PySide6.QtCore import QCoreApplication, QSettings, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication, QWidget
QCoreApplication.setOrganizationName("asset_manager_test")
QCoreApplication.setApplicationName(f"s{os.getpid()}")
QSettings.setDefaultFormat(QSettings.IniFormat)
QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, home)
qa = QApplication.instance() or QApplication([])
from core.scene import Scene
from core.materials import Material
from asset_manager import catalog, light_profiles, lights, place, sources, studio
from asset_manager.panel import AssetPanel

fails = []
def ok(c, w):
    print(("PASS " if c else "FAIL ") + w, flush=True)
    if not c: fails.append(w)

class Win(QWidget):
    def __init__(self): super().__init__(); self.placed = []
    def _activate_tool(self, name): pass
    def _start_place(self, group, anchor=None): self.placed.append(group)
class VP(QWidget):
    def __init__(self, win): super().__init__(win); self.scene = scene; self.history = None
    def set_active_tool(self, t): pass
    def flash_status(self, *a): pass
    def notify_scene_changed(self): pass
    def update(self): pass
scene = Scene(); scene.materials["Vermell"] = Material("Vermell", color=(1.0, 0.0, 0.0))
win = Win(); vp = VP(win); win.viewport = vp
class App:
    api_version = 2
    def __init__(self): self.scene = scene; self.window = win; self.viewport = vp
    def on_document_changed(self, fn): pass

tmp = pathlib.Path(tempfile.mkdtemp())
IES = "IESNA:LM-63-1995\n[TEST] x\nTILT=NONE\n1 1000 1 5 1 1 2 0.1 0.1 0\n1 1 10\n0 22.5 45 67.5 90\n0\n1000 900 600 200 0\n"
(tmp / "foco.ies").write_text(IES)

# --- the profile and the saved light
profile = lights.read_ies(tmp / "foco.ies")
ok(profile is not None and 2400 < profile["flux"] < 2700, f"a profile is read, with its lumens ({profile and profile['flux']:.0f})")
(tmp / "dolent.ies").write_text("TILT=NONE\n1 2 3"); ok(lights.read_ies(tmp / "dolent.ies") is None, "a broken one is refused")
light = {"id": "abc", "pos": [1, 2, 3], "type": "spot", "name": "x", "power": 700.0, "unit": "lm", "kelvin": 3000, "spot_angle": 40.0, "ies": str(tmp / "foco.ies")}
path, fresh = catalog.save_light("Focus menjador", light)
with zipfile.ZipFile(path) as z: raw = z.read("light.json").decode("utf-8"); inside = z.namelist()
doc = json.loads(raw)
ok(fresh and path.suffix == ".iglight" and inside == ["light.json", "profiles/foco.ies"] and doc["light"]["ies"] == inside[1]
   and "pos" not in doc["light"] and "id" not in doc["light"], "a light is kept with its profile inside, without its place")
ok([p.name for p in path.parent.iterdir()] == [path.name] and str(tmp) not in raw, "…one file, and no path of this computer")
ok(pathlib.Path(lights.read(path)["ies"]).read_text() == IES and lights.read(path)["ies"] == lights.read(path)["ies"], "…and its profile is a file when it is read")
old = {"format": "render-studio-light", "version": 1, "name": "Antic", "light": {"type": "spot", "power": 55.0, "ies": "foco.ies"}}
(tmp / "antic.rslight").write_text(json.dumps(old))
ok(lights.read(tmp / "antic.rslight")["ies"] == str(tmp / "foco.ies") and [i.name for i in catalog.items_of(tmp / "antic.rslight")] == ["Antic"]
   and [i.name for i in catalog.scan(tmp) if i.is_light and i.path.parent == tmp] == ["Antic", "dolent"], "an .rslight of before is still read and listed")
with zipfile.ZipFile(tmp / "mal.iglight", "w") as z: z.writestr("light.json", '{"format": 1, "light": {"type": "spot", "ies": "../x.ies"}}'); z.writestr("../x.ies", IES)
with zipfile.ZipFile(tmp / "nou.iglight", "w") as z: z.writestr("light.json", '{"format": 9, "light": {"type": "spot"}}')
(tmp / "buit.iglight").write_text("{}")
ok(lights.read(tmp / "mal.iglight")["ies"] == "" and lights.read(tmp / "nou.iglight") is None and lights.read(tmp / "buit.iglight") is None,
   "a file that is not a light is refused, and a profile out of its place left out")
doc = old; doc["light"]["ies"] = "../../secret.ies"; (tmp / "mal.rslight").write_text(json.dumps(doc))
ok(lights.read(tmp / "mal.rslight")["ies"] == "", "a profile outside its folder is not followed")
ok(catalog.save_light("Focus menjador", light)[1] is False, "the same name twice is not saved twice")
found = [i for i in catalog.scan() if i.is_light]
ok([i.name for i in found] == ["Focus menjador"] and found[0].type_key == "light", f"the catalog lists it once, not its profile too ({[i.name for i in found]})")
for kind in lights.TYPES:
    pm = lights.picture({"type": kind, "kelvin": 3000, "power": 1.0}, 80)
    im = pm.toImage(); ok(any(im.pixelColor(x, y).value() > 150 for x in range(0, 80, 2) for y in range(0, 80, 2)), f"a picture for a {kind}")
ok(not lights.picture(light, 80).isNull(), "…and one from a profile")

# --- the window's lights tab, with Render Studio and without it
panel = AssetPanel(App())
def settle(): qa.processEvents(); assert panel.reader.wait()
panel.resize(300, 700); panel.show(); settle()
page = panel.pages["lights"]
def names(p=page): return [p.list.item(i).text() for i in range(p.list.count())]
panel.show_kind("lights"); settle()
ok(panel.current_page() is page and panel.tab_row.currentIndex() == 3 and names() == ["Focus menjador"], f"the Lights tab ({names()})")
page.list.setCurrentRow(0); page.insert()
ok("Render Studio" in panel.status.text(), "without Render Studio it says what is missing")
class Link:
    def __init__(self): self.put = []
    def drawing_lights(self): return [{"id": "q", "name": "Penjant", "light": {"type": "point", "power": 800.0, "unit": "lm", "kelvin": 2700}}]
    def ready_lights(self): return [{"id": "bulb", "name": "Bulb", "light": {"type": "point", "power": 800.0, "unit": "lm", "kelvin": 2700}},
                                    {"id": "sun", "name": "Extra sun", "light": {"type": "sun", "power": 3.0, "kelvin": 5500}}]
    def place_light(self, light): self.put.append(light); return True
    def material_to_file(self, name, p): return False
    def has_settings(self, name): return False
link = Link(); studio.link = lambda: link
page.insert(); ok(link.put[-1]["spot_angle"] == 40.0 and link.put[-1]["ies"].endswith("foco.ies"), "Insert gives Render Studio the light, whole")
page.set_source("drawing"); ok(names() == ["Penjant"], "the drawing's lights")
page.list.setCurrentRow(0); page.save(); settle()
ok(list((catalog.default_folder() / "Lights").rglob("Penjant.iglight")) and any(i.name == "Penjant" for i in panel._cat_items), "Save keeps one in the catalog")
page.set_source("ready"); ok(names() == ["Bulb", "Extra sun"] and page.category.count() == 3, f"the ready-made ones, by kind ({names()})")
page.open_file(str(tmp / "foco.ies"))
ok(link.put[-1]["type"] == "point" and link.put[-1]["power"] == round(profile["flux"]), "«File…» with a profile: a light of its lumens")
page.open_file(str(tmp / "foco.ies"), keep=True); settle()
ok(any(i.name == "foco" and i.light for i in panel._cat_items), "…and kept in the catalog as a light")

# --- the pack of profiles
pack = tmp / "pack.zip"
with zipfile.ZipFile(pack, "w") as z:
    z.writestr("Lib/IES/Cinema_Spot.rma/a.ies", IES); z.writestr("Lib/IES/Cinema_Spot.rma/asset_100.png", b"png")
    z.writestr("__MACOSX/Lib/IES/Cinema_Spot.rma/._a.ies", b"junk"); z.writestr("Lib/IES/Bad.rma/b.ies", "nothing")
entries = light_profiles.unpack(pack.read_bytes(), light_profiles.cache_root())
ok([e["name"] for e in entries] == ["Cinema Spot"] and entries[0]["lumens"] == round(profile["flux"]), f"the pack's readable profiles only ({entries})")
src = light_profiles.Source(); asked = []
src.client.get = lambda url, done, **k: (asked.append(url), done(pack.read_bytes(), ""))
got = []; src.listing("lights", lambda i, e: got.append((i, e))); src.listing("lights", lambda i, e: got.append((i, e)))
ok(len(asked) == 1 and got[0] == got[1], "fetched once, then from the disk")
panel._sources["light_profiles"] = src
page.set_source("online:light_profiles"); qa.processEvents()
ok(names() == ["Cinema Spot"] and not page.res.isVisibleTo(panel), "…listed, with no size to choose")
page.list.setCurrentRow(0); page.insert(); ok(link.put[-1]["name"] == "Cinema Spot", "…and put in the drawing")
page.save(); settle(); ok(any(i.name == "Cinema Spot" and i.light for i in panel._cat_items), "…and kept")

# --- another extension's source
class Shop(sources.Source):
    key, label, kinds, resolutions = "shop", "Shop", ("models",), ()
    can_save = can_export = False
    notice = "Personal use only."
    def listing(self, kind, done, refresh=False): done([{"id": "1", "name": "Taula", "categories": [], "tags": []}], "")
models = panel.pages["models"]
sources.register(Shop); ok(models.source.findData("online:shop") >= 0 and panel.pages["materials"].source.findData("online:shop") < 0, "another extension's source shows where it has something")
panel.show_kind("models"); models.set_source("online:shop"); qa.processEvents(); models.list.setCurrentRow(0)
ok(names(models) == ["Taula"] and not models.save_btn.isEnabled() and not models.export_btn.isEnabled() and models.insert_btn.isEnabled()
   and "Personal use only." in models.info.text(), "…with only what its terms allow, and its notice")
sources.unregister("shop"); qa.processEvents()
ok(models.source.findData("online:shop") < 0 and models.where == "cat:", "…and goes with it")
try: sources.register(type("Bad", (sources.Source,), {"key": "polyhaven", "kinds": ("models",)})); ok(False, "a built-in source cannot be taken over")
except ValueError: ok(True, "a built-in source cannot be taken over")

# --- a source with a panel of its own
from PySide6.QtWidgets import QLabel, QVBoxLayout
from asset_manager import i18n
guest = QWidget(); QVBoxLayout(guest).addWidget(QLabel("Insert"))
class Room(sources.Source):
    key, label, kinds, resolutions, own_panel = "room", "Room", ("models",), (), True
    def panel(self): return guest
panel._say("abans"); sources.register(Room); models.set_source("online:room"); qa.processEvents()
ok(guest.isVisible() and not models.body.isVisible() and not models.category.isVisible() and not models.res.isVisible()
   and models.source.isVisible() and not panel.status.isVisible(), "a source's own panel takes the place of the list, the buttons and the messages")
panel._say("hola"); ok(panel.status.isVisible(), "…but a message is still seen"); panel._say("")
old = i18n._lookup, i18n.catalog; i18n._lookup = lambda t: "Insereix" if t == "Insert" else t; i18n.catalog = lambda: {"x": "y"}
i18n.translate_tree(panel); i18n._lookup, i18n.catalog = old
ok(guest.findChild(QLabel).text() == "Insert", "…its words are its own")
panel.show_kind("lights"); qa.processEvents(); ok(panel.status.isVisible() and not guest.isVisible(), "…another tab is as always")
panel.show_source("models", "room"); qa.processEvents(); ok(guest.isVisible() and panel.current_page() is models, "…and it can be asked for")
panel.refresh_catalog(); settle(); ok(models.where == "online:room" and guest.isVisible(), "…reading the catalog leaves it there")
models.set_source("cat:"); settle(); ok(models.body.isVisible() and not guest.isVisible() and models.list.count() >= 0 and panel.status.isVisible(), "…the catalog again")
models.set_source("online:room"); sources.unregister("room"); qa.processEvents()
ok(models.where == "cat:" and models.body.isVisible() and not guest.isVisible(), "…and it goes with its extension")
QSettings().setValue(__import__("asset_manager.kind_page", fromlist=["x"])._SETTINGS + "models", "online:room")
later = AssetPanel(App()); ok(later.pages["models"].where == "cat:", "the source of the last time is not there yet: the catalog")
sources.register(Room); ok(later.pages["models"].where == "online:room", "…and it is looked at when its extension brings it")
sources.unregister("room"); later.pages["models"].set_source("drawing"); sources.register(Room)
ok(later.pages["models"].where == "drawing", "…unless another was chosen meanwhile"); sources.unregister("room"); later.deleteLater()

# --- files of other programs
cube = [(0,0,0),(1,0,0),(1,1,0),(0,1,0),(0,0,1),(1,0,1),(1,1,1),(0,1,1)]
quads = [(1,4,3,2),(5,6,7,8),(1,2,6,5),(2,3,7,6),(3,4,8,7),(4,1,5,8)]
(tmp / "cub.obj").write_text("".join(f"v {x*500} {y*500} {z*500}\n" for x, y, z in cube) + "".join("f " + " ".join(map(str, q)) + "\n" for q in quads))
def stl(p, k):
    out = [b"\0" * 80, struct.pack("<I", 12)]
    for q in quads:
        for t in ((q[0], q[1], q[2]), (q[0], q[2], q[3])):
            out.append(struct.pack("<12fH", 0, 0, 0, *(c * k for i in t for c in cube[i - 1]), 0))
    p.write_bytes(b"".join(out))
stl(tmp / "peça.stl", 500.0); stl(tmp / "metres.stl", 2.0)
import ezdxf
d = ezdxf.new(); d.header["$INSUNITS"] = 5; d.modelspace().add_line((0, 0), (100, 0)); d.modelspace().add_line((100, 0), (100, 50)); d.saveas(tmp / "planta.dxf")
def span(name):
    win.placed.clear(); models.open_file(str(tmp / name)); g = win.placed[-1] if win.placed else None
    if g is None: return None
    from core.group import placement_points
    import numpy as np
    pts = np.asarray(placement_points(g)).reshape(-1, 3); return round(float((pts.max(axis=0) - pts.min(axis=0)).max()), 3)
for name, want in (("cub.obj", 5.0), ("peça.stl", 0.5), ("metres.stl", 2.0), ("planta.dxf", 1.0)):
    size = span(name); ok(size == want, f"{name}: {want} m across ({size}; {panel.status.text()})")
models.open_file(str(tmp / "cub.obj"), keep=True); settle()
kept = [i for i in panel._cat_items if i.name == "cub"]
ok(len(kept) == 1 and kept[0].path.suffix == ".igz" and kept[0].path.with_suffix(".png").is_file(), "kept in the catalog as an .igz with its picture")
with zipfile.ZipFile(tmp / "amb.zip", "w") as z:
    z.write(tmp / "cub.obj", "m/cub.obj"); z.writestr("m/cub.mtl", "newmtl a\n"); z.writestr("altre/x.txt", "x")
item = next(i for i in catalog.items_of(tmp / "amb.zip") if i.type_key == "model")
out = catalog.extract(item); ok(out.name == "cub.obj" and (out.parent / "cub.mtl").is_file() and not (out.parent / "x.txt").exists(), "a model in a .zip comes out with what is beside it")
img = QImage(16, 16, QImage.Format_RGB32); img.fill(QColor(90, 60, 30)); img.save(str(tmp / "fusta.png"))
mats = panel.pages["materials"]; mats.open_file(str(tmp / "fusta.png"), keep=True); settle()
ok(any(i.name == "fusta" and i.is_material for i in panel._cat_items), "a picture is kept as a material")

# --- the people
from asset_manager import people, i18n
import hashlib
glb = b"glTF" + bytes(60); md5 = hashlib.md5(glb).hexdigest()
def person(i, **k): return {"id": i, "name": "Man " + i, "names": {"ca": "Home " + i}, "categories": ["Men", "Walking"], "size": len(glb), "md5": md5, **k}
index = {"people": [person("b-two"), person("a-one"), person("../evil"), person("no-sum", md5=""), person("huge", size=1 << 30), "x"]}
es = people.entries(index)
ok([e["id"] for e in es] == ["a-one", "b-two"], "people: only those with a plain id, a size and a checksum, by name")
ok(people.entries(index, "ca")[0]["name"] == "Home a-one" and sources.matches(people.entries(index, "ca")[0], "man a-one"), "…named in the language of the program, found in English too")
class Net:
    online = True; body = glb; asked = []
    def get(self, url, done, _hops=0):
        self.asked.append(url)
        if not self.online: done(None, "offline")
        elif url.endswith("index.json"): done(json.dumps(index).encode(), "")
        else: done(self.body, "")
src = people.Source(); net = Net(); src.client.get = net.get; got = []
src.listing("models", lambda e, err: got.append((len(e), err))); src.listing("models", lambda e, err: got.append((len(e), err)))
ok(got == [(2, ""), (2, "")] and len(net.asked) == 1, f"the list is asked for once a day ({got})")
net.online = False; got.clear(); src.listing("models", lambda e, err: got.append((len(e), err)), refresh=True)
ok(got == [(2, "")], "offline, the list there was"); net.online = True
ok(src.cached("models", es[0]) is None, "nothing on the disk yet")
net.body = b"half"; got.clear(); src.download("models", es[0], "1k", lambda p, err: got.append((p, err)))
ok(got[0][0] is None and "checksum" in got[0][1] and src.cached("models", es[0]) is None, "a file that is not the one expected is refused")
net.body = glb; got.clear(); src.download("models", es[0], "1k", lambda p, err: got.append((p, err)))
ok(got[0][0] == src.cached("models", es[0]) and got[0][1] == "", "a person is fetched and kept")
n = len(net.asked); src.download("models", es[0], "1k", lambda p, err: None); ok(len(net.asked) == n, "…and not fetched again")
src.download("models", es[1], "1k", lambda p, err: None); saved, _new = catalog.save_online("models", es[0]["name"], src.cached("models", es[0]), source="people")
ok(saved.name == "Man a-one.glb" and [f.name for f in saved.parent.glob("*.glb")] == ["Man a-one.glb"], f"kept in the catalog alone and with its name ({saved})")
ok("people" in [c.key for c in sources.classes("models")] and "people" not in [c.key for c in sources.classes("materials")], "a source of the Models page only")
cyc = {"frames": 36, "fps": 30, "speed": 1.0, "stride": 1.2}
walker = dict(person("c-walks"), walk={"size": len(glb), "md5": md5, "cycle": cyc})
odd = dict(person("d-odd"), walk={"size": len(glb), "md5": md5, "cycle": {"frames": "x"}})
ws = {e["id"]: e for e in people.entries({"people": [walker, odd]})}
ok(ws["c-walks"].get("walk", {}).get("cycle", {}).get("frames") == 36 and "walk" not in ws["d-odd"], "a walking version is kept only when plain")
asked = len(net.asked); got.clear(); src.download("models", ws["c-walks"], "1k", lambda p, err: got.append((p, err)))
ok(got[0][1] == "" and len(net.asked) == asked + 2 and any(u.endswith("walk/c-walks.glb") for u in net.asked), "a walking person comes with its walking version")
info = people.walk_info(ws["c-walks"])
ok(info and info["glb"].endswith("c-walks.glb") and info["cycle"]["speed"] == 1.0, f"…which Render Studio is told of ({info})")
ok(people.walk_info(es[0]) is None, "…and a standing one has none")
words = [people.Source.label, people.Source.credit, "Walks in a video (Render Studio).", "Women", "Men", "Children", "Groups", "Animals", "Standing", "Sitting", "Walking", "Crouching", "Lying"]
missing = [(f.stem, w) for f in (pathlib.Path(EXT) / "asset_manager" / "locales").glob("*.json") for w in words if w not in json.loads(f.read_text(encoding="utf-8"))]
ok(not missing, f"its texts are in every language ({missing[:3]})")

# --- the index
import time
for _ in range(100):
    again = catalog.load_index(catalog.folders())
    if again and len(again) == len(panel._cat_items): break
    time.sleep(0.05)
ok([i.key for i in again] == [i.key for i in panel._cat_items], "what was read is there the next time before the folders are")
other = AssetPanel(App()); other.need_catalog()
ok(other.reader.busy and len(other._cat_items) == len(again), "…and shows at once, while they are read")
other.reader.wait()
print("FAILED" if fails else "ALL OK"); sys.stdout.flush(); os._exit(1 if fails else 0)
