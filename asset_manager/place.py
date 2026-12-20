# SPDX-License-Identifier: GPL-3.0-or-later
"""Putting things in the drawing: a component built from a file (.igz,
.skp, .gltf, .glb, .obj, .dae, .stl, .dxf, .dwg) or a copy of one already there, handed to IngeTrazo's own
placement tool — it follows the cursor and a click drops it, one undo step
— or dragged from the panel and dropped on the view."""
from __future__ import annotations

import logging
import sys
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QPointF, Qt, QTimer
from PySide6.QtGui import QVector3D

from .i18n import tr

_log = logging.getLogger(__name__)

MIME = "application/x-ingetrazo-asset-manager"
SKP_EXT = "ingetrazo_plugin_skp_dc_import"


def can_read_skp() -> bool:
    """A .skp that keeps its components can be read: by the «.skp files»
    extension (skp_dc_import) when it is installed, else by IngeTrazo's own
    importer, which keeps the dynamic components too (``core.dynamic``)."""
    if SKP_EXT in sys.modules:
        return True
    try:
        import core.dynamic  # noqa: F401 - the core that knows dynamic components
        from formats import skp as core_skp
        return callable(getattr(core_skp, "parse_skp", None))
    except Exception:  # noqa: BLE001 - an older core: no .skp without the extension
        return False


# --- building -----------------------------------------------------------------
def clean_layers(groups) -> int:
    """Drop every layer label that is not a name (a reader that gives a
    layer as a number broke IngeTrazo's layers panel while it painted, and
    Qt aborted). Returns how many were dropped."""
    from core.group import iter_placements
    dropped = 0
    for top in groups or ():
        for g, _m in iter_placements(top):
            if not isinstance(getattr(g, "layer", None) or "", str):
                g.layer = None
                dropped += 1
            for f in g.mesh.faces:
                if not isinstance(f.attrs.get("layer", ""), str):
                    del f.attrs["layer"]
                    dropped += 1
            for e in g.mesh.edges:
                if not isinstance(getattr(e, "layer", None) or "", str):
                    e.layer = None
                    dropped += 1
    return dropped


def _from_scene(dst, temp, name):
    """``temp``'s contents ready to place in ``dst``: its one top-level
    group as it is (a dynamic component stays the root that the options
    panel recognises), or everything wrapped in one component."""
    from core.insert import ensure_layers, import_document_as_component, merge_materials
    groups = list(getattr(temp, "groups", ()) or ())
    if clean_layers(groups):
        _log.warning("%s: layer labels that were not names were dropped", name)
    temp.layers[:] = [ly for ly in temp.layers if isinstance(getattr(ly, "name", None), str)]
    if len(groups) == 1 and getattr(groups[0], "xform", None) is not None:
        g = groups[0]
        merge_materials(getattr(temp, "materials", {}) or {}, dst.materials, g)
        ensure_layers(dst, g)
        return g
    comp = import_document_as_component(dst, temp, name)
    return as_component(comp)


def as_component(group):
    """``group`` as a COMPONENT instance. A model file's single group (a glTF
    from Poly Haven, say) comes out as a classic group: its mesh in world
    coordinates and no axes of its own. Placed as it is, it is a group, and
    Replace Component cannot tell where its origin is. An identity matrix
    makes it an instance of itself (same geometry, the file's origin as the
    component's origin)."""
    if group is not None and getattr(group, "xform", None) is None:
        from PySide6.QtGui import QMatrix4x4
        group.xform = QMatrix4x4()
        group.component = True
    return group


def group_from_file(viewport, path):
    """A new component (not yet in the drawing) read from ``path``; its
    anchor is the file's origin. None when the file has no geometry."""
    path = Path(path)
    temp = read_file(viewport, path)
    return _from_scene(viewport.scene, temp, path.stem)


def proxy_from_file(viewport, path, confirm=None):
    """``(group, kind, dynamic)`` for the model in ``path`` inserted as a
    proxy: a new component holding a light envelope, the full model written to an
    .igz of its own (see :mod:`.proxy`). ``dynamic`` = the model holds
    dynamic components, which cannot be changed while it is a proxy.

    ``kind``: ``"proxy"``; ``"copy"`` when that model is already in the
    drawing as a proxy (placed again as a copy of it: one definition,
    nothing read); ``"normal"`` when ``confirm`` chose the full model.
    ``confirm(name)`` is asked only for a model with dynamic components and
    answers ``"proxy"``, ``"normal"`` or None (cancel: group None); without
    it such a model goes in as a proxy. group None also = no geometry."""
    from . import proxy
    path = Path(path)
    same = proxy.find_in(viewport.scene, proxy.proxy_id(path))
    if same is not None:
        return copy_of(same), "copy", bool(proxy.info_of(same).get("dynamic"))
    temp = read_file(viewport, path)
    groups = list(getattr(temp, "groups", ()) or ())
    if clean_layers(groups):
        _log.warning("%s: layer labels that were not names were dropped", path.name)
    g = component_of(temp, path)
    if g is None:
        return None, "proxy", False
    dynamic = proxy.has_dynamic(g)
    if dynamic and confirm is not None:
        answer = confirm(g.name or path.stem)
        if answer is None:
            return None, "proxy", True
        if answer == "normal":
            from core.insert import ensure_layers, merge_materials
            merge_materials(getattr(temp, "materials", {}) or {}, viewport.scene.materials, g)
            ensure_layers(viewport.scene, g)
            return g, "normal", True
    # The file's materials stay with the original: the drawing gets none
    # until the original is shown.
    return proxy.make(viewport, g, getattr(temp, "materials", {}) or {}, path), "proxy", dynamic


def component_of(temp, path):
    """The one component a model read into ``temp`` is made of (its only
    group, or all of them gathered), or None when it has no geometry."""
    groups = list(getattr(temp, "groups", ()) or ())
    if len(groups) == 1 and getattr(groups[0], "xform", None) is not None:
        return groups[0]
    from core.insert import component_from_scene
    return component_from_scene(temp, Path(path).stem)


def read_file(viewport, path):
    """The model in ``path`` as a scene of its own (not the drawing's)."""
    from core.scene import Scene
    path = Path(path)
    suffix = path.suffix.lower()
    from .progress import current, in_thread, scaled
    cb = current()                     # the progress window that is up, if any
    temp = Scene()
    if suffix == ".igz":
        from formats import igz
        igz.load_into(temp, path, progress=scaled(cb, 0.0, 1.0, tr("Reading {name}…", name=path.name)))
    elif suffix == ".skp":
        if SKP_EXT in sys.modules:
            import importlib
            reader = importlib.import_module(SKP_EXT + ".reader")
            builder = importlib.import_module(SKP_EXT + ".builder")
            model = in_thread(lambda: reader.parse(path), scaled(cb, 0.0, 0.5),
                              tr("Reading {name}…", name=path.name))
            import inspect
            if "progress" in inspect.signature(builder.build).parameters:
                builder.build(temp, model, path,
                              progress=scaled(cb, 0.5, 1.0, tr("Building the parts…")))
            else:                      # an older .skp importer, without progress
                builder.build(temp, model, path)
        elif can_read_skp():
            # IngeTrazo's own importer: it keeps the dynamic components.
            from formats import skp as core_skp
            payload = in_thread(lambda: core_skp.parse_skp(path), scaled(cb, 0.0, 0.5),
                                tr("Reading {name}…", name=path.name))
            core_skp.apply_payload(temp, payload,
                                   progress=scaled(cb, 0.5, 1.0, tr("Building the parts…")))
        else:
            raise RuntimeError(tr("Inserting a .skp keeping its components needs "
                                  "IngeTrazo 0.6.4 or later, or the «.skp files» "
                                  "extension (skp_dc_import)."))
    elif suffix in (".gltf", ".glb"):
        from formats import glb
        told = scaled(cb, 0.0, 1.0, tr("Reading {name}…", name=path.name))
        glb.load_glb(temp, plain_glb_of(path) if suffix == ".glb" else path, progress=told)
    elif suffix in (".obj", ".stl", ".dae", ".dxf", ".dwg"):
        _read_foreign(temp, path, suffix, cb)
    else:
        raise ValueError(tr("{name}: not a model this panel can insert", name=path.name))
    try:
        from . import gltf_names
        gltf_names.name_materials(temp, path)           # paints without a name, named after the model
    except Exception:  # noqa: BLE001 - names are a nicety: the model still comes in
        _log.exception("could not name the materials of %s", path.name)
    end = getattr(viewport, "end_group_edit", None)
    if callable(end):
        end()
    return temp


_note = ""


def take_note() -> str:
    """What there was to say about the file read last (once)."""
    global _note
    said, _note = _note, ""
    return said


#: metres per unit -> its name
UNITS = {1.0: "metres", 0.01: "centimetres", 0.001: "millimetres", 0.0254: "inches", 0.3048: "feet"}


def plain_glb_of(path: Path) -> Path:
    """``path``, or a copy of it IngeTrazo can read when its meshes are Draco-compressed (or its pictures WebP)."""
    import hashlib
    import json
    import struct

    from . import catalog
    with open(path, "rb") as fh:
        head = fh.read(20)
        if len(head) < 20 or head[:4] != b"glTF":
            return path
        size = struct.unpack_from("<I", head, 12)[0]
        try:
            needed = json.loads(fh.read(size)).get("extensionsRequired") or []
        except (ValueError, AttributeError):
            return path
    if not {"KHR_draco_mesh_compression", "EXT_texture_webp"} & set(needed):
        return path
    from . import plain_glb
    stat = path.stat()
    tag = hashlib.sha1(f"{path}|{stat.st_mtime}|{stat.st_size}".encode()).hexdigest()[:12]
    out = catalog.home() / "extracted" / f"plain_{tag}" / path.name
    if not out.is_file():
        data = plain_glb.convert(path.read_bytes())
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(data)
    return out


def _span(scene) -> float:
    """The longest side of the box round everything in ``scene``."""
    import numpy as np
    from core.group import placement_points
    parts = [np.array([(v.position.x(), v.position.y(), v.position.z()) for v in scene.mesh.vertices]).reshape(-1, 3)]
    parts += [np.asarray(placement_points(g)).reshape(-1, 3) for g in scene.groups]
    points = np.concatenate(parts)
    return float((points.max(axis=0) - points.min(axis=0)).max()) if len(points) else 0.0


def _read_foreign(temp, path: Path, suffix: str, cb) -> None:
    """A model of another program into ``temp``. Where the file does not say its units they are worked out from its size
    (and said, with the size it comes in at)."""
    global _note
    from core.scene import Scene

    from .progress import in_thread, scaled
    told = scaled(cb, 0.0, 1.0, tr("Reading {name}…", name=path.name))
    scale = None
    if suffix == ".dae":
        from formats import dae
        dae.load_dae(temp, path, progress=told)
    elif suffix == ".obj":
        from formats import obj
        scale = obj.OBJ_UNITS[obj.suggest_unit(path)]
        obj.load_obj(temp, path, progress=told, scale=scale)
    elif suffix == ".stl":
        from formats import stl
        probe = Scene()                          # as if in metres, to see how big it is
        stl.load_stl(probe, path)
        span = _span(probe)
        scale = 0.001 if span > 20 else 1.0      # (an .stl is nearly always in millimetres)
        stl.load_stl(temp, path, progress=told, scale=scale)
    else:
        from formats import dwg_bridge, dxf_in
        drawing = path

        def open_it():
            nonlocal drawing
            if suffix == ".dwg":
                drawing = dwg_bridge.dwg_to_dxf(path)
            return dxf_in.open_document(drawing)
        try:
            doc = in_thread(open_it, scaled(cb, 0.0, 0.5), tr("Reading {name}…", name=path.name))
        finally:
            if drawing != path:
                dwg_bridge.discard_temp_dxf(drawing)
        scale = dxf_in.suggest_unit_scale(doc)[0] or 1.0
        dxf_in.load_dxf(temp, path, progress=scaled(cb, 0.5, 1.0, tr("Building the parts…")), scale=scale, doc=doc,
                        name=path.stem)
    if scale is not None:
        unit = next((n for m, n in UNITS.items() if abs(m - scale) < 1e-9), "")
        if unit:
            _note = tr("Read in {unit}: {size:.2f} m across.", unit=tr(unit), size=_span(temp))


def materialize(info: dict) -> bool:
    """Write the original file of a proxy that went in without one (a heavy
    model, ``info["lazy"]``): its source file is read again and saved where
    ``info["file"]`` says. True when the file is there afterwards. The render
    calls this the first time it needs the full model."""
    from . import proxy
    src, dest = Path(info.get("source") or ""), Path(info.get("file") or "")
    if not info.get("lazy") or not info.get("id") or not src.is_file() or not info.get("file"):
        return dest.is_file()
    if dest.is_file():
        return True
    temp = read_file(None, src)
    clean_layers(list(getattr(temp, "groups", ()) or ()))
    g = component_of(temp, src)
    if g is None:
        return False
    proxy.write_original(dest, g, getattr(temp, "materials", {}) or {}, info["id"])
    return dest.is_file()


def copy_of(group):
    """A new placement of the same component as ``group`` (sharing its
    definition, as Copy and Paste do)."""
    from core.group import copy_group
    return copy_group(group)


def origin_of(group):
    """The point the cursor holds: the component's own axes."""
    from PySide6.QtGui import QVector3D
    m = getattr(group, "xform", None)
    return m.map(QVector3D(0, 0, 0)) if m is not None else None


# --- placing ---------------------------------------------------------------------
def show_box(tool, group) -> None:
    """The placement tool in hand shows the box ``group`` takes up. By itself it draws the first 2,000 edges of the model: one
    with more looked as if part of it were missing."""
    if group is None or getattr(tool, "_group", None) is not group or not hasattr(tool, "_bbox_segments"):
        return                                           # (another tool, or an IngeTrazo that does it another way)
    try:
        tool._segments = tool._bbox_segments(group) or tool._segments
    except Exception:  # noqa: BLE001 - only how it looks on the way
        _log.exception("no box for the model in hand")


def start_place(window, group, anchor=None):
    """Hand ``group`` to the placement tool: it follows the cursor and a
    click drops it (Esc cancels)."""
    fn = getattr(window, "_start_place", None)
    if callable(fn):
        fn(group, anchor=anchor)
        show_box(getattr(window.viewport, "active_tool", None), group)
        return
    from tools.place_group import PlaceGroupTool
    vp = window.viewport
    tool = PlaceGroupTool(group, anchor=anchor)
    show_box(tool, group)
    vp.set_active_tool(tool)
    vp.update()


def skp_from_urls(mime):
    """The one local .skp a drag from the file explorer carries, when the
    importer can keep its components (see ``can_read_skp``); else None."""
    if not mime.hasUrls() or not can_read_skp():
        return None
    urls = mime.urls()
    if len(urls) != 1 or not urls[0].isLocalFile():
        return None
    path = Path(urls[0].toLocalFile())
    return path if path.suffix.lower() == ".skp" and path.is_file() else None


def from_file(build):
    """Mark a drag provider as one that reads a file: it is built after the
    drop, with a progress window, instead of while the drag is under way."""
    build.slow = True
    return build


class DropOnView(QObject):
    """Event filter for the 3-D views: a model dragged from the panel
    follows the cursor as the placement tool's preview while it is over the
    view, and dropping it places it there, snapped like a click. A model
    that has to be read from a file (``from_file``) is read once it is
    dropped, with a progress window, and placed where it was dropped: a
    window cannot open in the middle of a drag."""

    def __init__(self, window, parent=None):
        super().__init__(parent)
        self.window = window
        self.provider = None          # callable -> (group, anchor), set by the panel
        self._group = None
        self._anchor = None
        self._tool = None
        self._vp = None
        self._explorer = False        # this drag came from the file explorer
        self.on_error = None

    def watch(self, viewport):
        if viewport is not None and not viewport.property("asset_manager_drop"):
            viewport.setProperty("asset_manager_drop", True)
            viewport.setAcceptDrops(True)
            viewport.installEventFilter(self)

    def watch_all(self):
        vps = getattr(self.window, "all_viewports", None)
        for vp in (vps() if callable(vps) else [getattr(self.window, "viewport", None)]):
            self.watch(vp)

    def begin(self, provider):
        self.provider = provider
        self._slow = bool(getattr(provider, "slow", False))
        self._group = self._anchor = None

    def end(self):
        self.provider = None
        self._group = self._anchor = None

    # -- the filter ------------------------------------------------------------------
    def eventFilter(self, obj, ev):  # noqa: N802 - Qt override
        t = ev.type()
        if t not in (QEvent.DragEnter, QEvent.DragMove, QEvent.Drop, QEvent.DragLeave):
            return False
        if t == QEvent.DragLeave:
            if self._tool is not None:
                self._cancel()
            if self._explorer:
                self._explorer = False
                self.end()
            return False
        mime = ev.mimeData()
        if mime is None:
            return False
        if t == QEvent.DragEnter and not mime.hasFormat(MIME) and self.provider is None:
            path = skp_from_urls(mime)
            if path is not None:
                # A .skp dragged from the file explorer: our importer, which
                # keeps the components and their dynamic data, instead of
                # the window's, which flattens them.
                self._explorer = True
                self.begin(from_file(lambda vp=obj, p=path: (group_from_file(vp, p),
                                                             QVector3D(0.0, 0.0, 0.0))))
        if not (mime.hasFormat(MIME) or self._explorer) or self.provider is None:
            return False
        try:
            return self._handle(t, obj, ev)
        finally:
            if self._explorer and t == QEvent.Drop:
                self._explorer = False
                self.end()

    def _handle(self, t, obj, ev):
        try:
            if getattr(self, "_slow", False):
                if t == QEvent.Drop:
                    self._drop_later(obj, ev)
            elif t == QEvent.DragEnter:
                self._enter(obj)
            elif t == QEvent.DragMove:
                self._hover(obj, ev)
            else:
                self._drop(obj, ev)
        except Exception as exc:  # noqa: BLE001 - never break the view for a drop
            _log.exception("drop failed")
            self._cancel()
            if self._explorer:               # the enter was refused: no leave follows
                self._explorer = False
                self.end()
            if self.on_error:
                self.on_error(str(exc))
            ev.ignore()
            return True
        ev.setDropAction(Qt.CopyAction)
        ev.accept()
        return True

    def _enter(self, vp):
        from PySide6.QtWidgets import QApplication
        from tools.place_group import PlaceGroupTool
        if self._group is None:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                self._group, self._anchor = self.provider()
            finally:
                QApplication.restoreOverrideCursor()
        if self._group is None:
            raise RuntimeError("the model has no geometry")
        self._vp = vp
        self._tool = PlaceGroupTool(self._group, anchor=self._anchor)
        show_box(self._tool, self._group)
        vp.set_active_tool(self._tool)

    def _ctx(self, vp, ev):
        from tools.base import ToolContext
        pos = ev.position() if hasattr(ev, "position") else QPointF(ev.pos())
        mods = ev.modifiers() if hasattr(ev, "modifiers") else Qt.NoModifier
        snap = vp._snap_at(pos.x(), pos.y(), mods)
        if snap is None:
            return None
        return ToolContext(viewport=vp, world=snap.point, screen=pos, modifiers=mods, snap=snap)

    def _hover(self, vp, ev):
        if self._tool is None:
            self._enter(vp)
        ctx = self._ctx(vp, ev)
        if ctx is not None:
            self._tool.on_hover(ctx)

    def _drop(self, vp, ev):
        if self._tool is None:
            self._enter(vp)
        ctx = self._ctx(vp, ev)
        if ctx is None:
            self._cancel()
            return
        tool, self._tool = self._tool, None
        tool.on_hover(ctx)
        self._group = self._anchor = None  # placed: the next drag builds anew
        world = QVector3D(ctx.world)
        # Placed once the drop event is over, from the event loop: changing
        # the document inside the drag-and-drop dispatch aborted Qt a moment
        # later («Cannot destroy paint device that is being painted»).
        QTimer.singleShot(0, lambda: tool.place_at(vp, world))   # one undo step

    def _drop_later(self, vp, ev):
        """A model read from a file: where it was dropped is kept, and it is
        read and placed there once the drop is over, with a progress window."""
        ctx = self._ctx(vp, ev)
        world = QVector3D(ctx.world) if ctx is not None else None
        build = self.provider
        QTimer.singleShot(0, lambda: self._build_and_place(vp, build, world))

    def _build_and_place(self, vp, build, world):
        from tools.place_group import PlaceGroupTool
        from . import progress
        try:
            with progress.window(self.window, tr("Importing the model…")) as cb:
                with progress.stage(0.0, 0.85):
                    group, anchor = build()
                if group is None:
                    raise RuntimeError("the model has no geometry")
                if world is None:
                    start_place(self.window, group, anchor)
                    return
                PlaceGroupTool(group, anchor=anchor).place_at(vp, world)   # one undo step
                prepare = getattr(vp, "prepare_drawing", None)
                if callable(prepare):
                    try:
                        prepare(progress.scaled(cb, 0.85, 1.0, tr("Preparing the drawing…")))
                    except Exception:  # noqa: BLE001 - a display cache only
                        _log.exception("preparing the drawing failed")
                cb(1.0, tr("Done"))
        except Exception as exc:  # noqa: BLE001 - say it, never crash the app
            _log.exception("drop failed")
            if self.on_error:
                self.on_error(str(exc))

    def _cancel(self):
        tool, vp = self._tool, self._vp
        self._tool = None
        if tool is not None and vp is not None:
            act = getattr(self.window, "_activate_tool", None)
            if callable(act):
                act("select")
            else:
                tool.on_cancel(vp)
            vp.update()
