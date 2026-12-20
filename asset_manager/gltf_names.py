# SPDX-License-Identifier: GPL-3.0-or-later
"""Names for the materials of an imported model.

IngeTrazo's readers of glTF, OBJ, COLLADA… paint each face with its colour or
texture but give the paint no NAME: it is then in no list of materials and
cannot be chosen to edit it. Here every distinct paint without a name is
registered in the scene's material registry under one that points back at the
model:

    «ArmChair_01»                  one material, named like the model
    «ArmChair_01 · Fabric»         several: the model, then the file's own name
    «ArmChair_01 · 2»              a paint the file does not name, or names
                                   with nothing but a number («Material.002»)

and what wears it gets its ``"mat"``. A paint that has a name keeps it. The
face's own texture mapping is left as it is (it is what draws it); the
registry entry only says what the paint is called.

(The optional modules carry a copy of this file: change it here, then there.)

No Qt here; the glTF's JSON and the OBJ's .mtl are read for names only.
"""
from __future__ import annotations

import json
import logging
import re
import struct
from pathlib import Path, PurePosixPath

_log = logging.getLogger(__name__)

#: «ArmChair_01_1k» -> «ArmChair_01» (Poly Haven adds the size to the file).
_SIZE_SUFFIX = re.compile(r"[_-]\d+k$", re.I)
SEP = " · "
#: A name that says nothing: «Material.002», «mat0», «default», a bare number or a hash.
_NO_NAME = re.compile(r"(?:material|mat|default|default_?mat(?:erial)?|simplygoncastmaterial|lambert|phong|blinn|none"
                      r"|unnamed|untitled|colou?r|m)?[\W_]*(?:\d*|[0-9a-f-]{16,})", re.I)
WHITE = (1.0, 1.0, 1.0)


def model_title(path) -> str:
    """The model's name, from its file."""
    return _SIZE_SUFFIX.sub("", Path(path).stem) or Path(path).stem


def read_json(path) -> dict | None:
    """The JSON part of a .gltf or .glb; None when it cannot be read."""
    path = Path(path)
    try:
        if path.suffix.lower() == ".gltf":
            return json.loads(path.read_text(encoding="utf-8"))
        data = path.read_bytes()
        if data[:4] != b"glTF":
            return None
        length, kind = struct.unpack_from("<II", data, 12)
        if kind != 0x4E4F534A:                  # "JSON"
            return None
        return json.loads(data[20:20 + length].decode("utf-8"))
    except (OSError, ValueError, struct.error):
        _log.debug("could not read the glTF's JSON", exc_info=True)
        return None


def _image_name(js, tex_info) -> str:
    """How the reader's copy of the image a texture points at is called:
    ``img_<index>`` (the reader extracts every image under that name), or, for
    a file it left where it was, the file's own lower-case name."""
    if not isinstance(tex_info, dict):
        return ""
    textures = js.get("textures") or []
    i = tex_info.get("index")
    if not isinstance(i, int) or not (0 <= i < len(textures)):
        return ""
    src = textures[i].get("source")
    images = js.get("images") or []
    if not isinstance(src, int) or not (0 <= src < len(images)):
        return ""
    return f"img_{src}"


def materials_of(js) -> list:
    """``[{"name", "image", "color"}]`` for each glTF material: its own name,
    its colour map's file name and its base colour (0..1)."""
    out = []
    for m in (js or {}).get("materials") or []:
        pbr = m.get("pbrMetallicRoughness") or {}
        sg = (m.get("extensions") or {}).get("KHR_materials_pbrSpecularGlossiness") or {}
        image = _image_name(js, pbr.get("baseColorTexture") or sg.get("diffuseTexture"))
        factor = pbr.get("baseColorFactor") or sg.get("diffuseFactor") or (1.0, 1.0, 1.0, 1.0)
        out.append({"name": str(m.get("name") or "").strip(), "image": image,
                    "color": tuple(float(c) for c in factor[:3])})
    return out


def mtl_materials(path) -> list:
    """The same for an .obj: its .mtl's, beside it."""
    out = []
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            lib = next((ln.split(None, 1)[1].strip() for ln in fh if ln.startswith("mtllib ")), "")
        lines = Path(path).with_name(lib).read_text(encoding="utf-8", errors="replace").splitlines() if lib else []
    except (OSError, ValueError, IndexError):
        return out
    for line in lines:
        tag, _, rest = line.strip().partition(" ")
        rest = rest.strip()
        if tag == "newmtl":
            out.append({"name": rest, "image": "", "color": WHITE})
        elif out and tag == "map_Kd" and rest:
            out[-1]["image"] = PurePosixPath(rest.replace("\\", "/")).stem.lower()
        elif out and tag == "Kd":
            try:
                out[-1]["color"] = tuple(float(c) for c in rest.split()[:3])
            except ValueError:
                pass
    return out


def _signature(attrs):
    """What a paint is, for grouping: its texture file or its colour."""
    if not attrs:
        return None
    opacity = round(float(1.0 if attrs.get("opacity") is None else attrs["opacity"]), 3)
    tex = attrs.get("texture")
    if isinstance(tex, dict) and (tex.get("path") or tex.get("embed")):
        return ("tex", str(tex.get("path") or tex["embed"]).replace("\\", "/").lower(), opacity)
    color = attrs.get("color")
    if color is not None:
        return ("col", tuple(round(float(c), 3) for c in color[:3]), opacity)
    return None


def _label(title, own, index, only) -> str:
    if own and not _NO_NAME.fullmatch(own):
        return title if own.lower() == title.lower() else f"{title}{SEP}{own}"
    return title if only else f"{title}{SEP}{index}"


def _paint_white(js, meshes) -> None:
    """The reader leaves a plain white material of the glTF out, as if the face were not painted: it is put back, or it
    could not be named. Not when some part of the model really has no material: the two cannot be told apart."""
    plain = any(not m["image"] and all(c > 0.999 for c in m["color"]) for m in materials_of(js))
    if not plain or any(p.get("material") is None for m in js.get("meshes") or () for p in m.get("primitives") or ()):
        return
    for mesh in meshes:
        for f in mesh.faces:
            attrs = f.attrs or {}
            if attrs.get("color") is None and not attrs.get("texture"):
                f.attrs = {**attrs, "color": list(WHITE), "back": True}


def name_materials(scene, path, title=None) -> list:
    """Register the paints of the model in ``scene`` that have no name under names that refer to the model, and stamp them
    where they are worn: faces, their backs, groups painted whole. ``path``: the file it was read from. A picture with several materials in it (see ``atlas``) gives
    one name for each, «Chair · 2 beige». Returns the names."""
    from core.group import iter_placements
    from core.materials import Material, register

    title = title or model_title(path)
    suffix = Path(path).suffix.lower()
    js = (read_json(path) or {}) if suffix in (".gltf", ".glb") else {}
    own_mats = materials_of(js) if js else mtl_materials(path) if suffix == ".obj" else []

    groups, meshes, seen = [], [], set()
    for top in list(getattr(scene, "groups", ()) or ()):
        for g, _m in iter_placements(top):
            if id(g) not in seen:
                seen.add(id(g))
                groups.append(g)
            if id(g.mesh) not in seen:
                seen.add(id(g.mesh))
                meshes.append(g.mesh)
    if getattr(scene, "mesh", None) is not None and id(scene.mesh) not in seen:
        meshes.append(scene.mesh)
    if js:
        _paint_white(js, meshes)

    from . import atlas
    parts: dict = {}
    try:
        parts = atlas.split(meshes, lambda attrs: not attrs.get("mat"))
    except Exception:  # noqa: BLE001 - then the picture is one material, as it came
        _log.exception("could not tell the materials of the picture apart")

    def signature(attrs):
        sig, part = _signature(attrs), parts.get(id(attrs))
        return sig if sig is None or part is None else (*sig, part)

    def paints():
        for mesh in meshes:
            for f in mesh.faces:
                if f.attrs:
                    yield f.attrs
                    if isinstance(f.attrs.get("back"), dict):
                        yield f.attrs["back"]
        for g in groups:
            if isinstance(getattr(g, "material", None), dict):
                yield g.material

    # The distinct paints, in the order the model shows them.
    sigs: dict = {}
    for attrs in paints():
        if not attrs.get("mat"):
            sig = signature(attrs)
            if sig is not None:
                sigs.setdefault(sig, attrs)
    if not sigs:
        return []

    if parts:                                    # the biggest part first
        sigs = dict(sorted(sigs.items(), key=lambda kv: kv[0][3][0] if len(kv[0]) > 3 else -1))

    def own_name(sig):
        if len(sig) > 3:                         # (the file's name is of all of them)
            return ""
        for m in own_mats:
            if sig[0] == "tex" and m["image"] and m["image"] == PurePosixPath(sig[1]).stem:
                return m["name"]
            if sig[0] == "col" and not m["image"] and len(m["color"]) == 3 \
                    and all(abs(a - b) < 0.002 for a, b in zip(m["color"], sig[1])):
                return m["name"]
        return ""

    if getattr(scene, "materials", None) is None:
        scene.materials = {}
    only = len(sigs) == 1 and not scene.materials
    names: dict = {}
    i = 0                                        # (only the ones without a name of their own are counted)
    for sig, attrs in sigs.items():
        own, tex = own_name(sig), attrs.get("texture")
        i += not own or bool(_NO_NAME.fullmatch(own))
        names[sig] = register(scene.materials, Material(
            _label(title, own, i, only) + (" " + atlas.said(sig[3][1]) if len(sig) > 3 else ""),
            color=tuple(attrs["color"]) if attrs.get("color") is not None else None,
            texture=({k: v for k, v in tex.items() if k in ("path", "sw", "sh")} if isinstance(tex, dict) else None),
            opacity=attrs.get("opacity")))
    for attrs in paints():
        if not attrs.get("mat"):
            sig = signature(attrs)
            if sig is not None:
                attrs["mat"] = names[sig]
    return list(dict.fromkeys(names.values()))
