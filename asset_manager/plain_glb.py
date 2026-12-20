# SPDX-License-Identifier: GPL-3.0-or-later
"""A GLB as IngeTrazo reads it: Draco meshes decoded, WebP pictures as PNG. The rest is left as it is."""
from __future__ import annotations

import json
import struct

from . import draco

_JSON, _BIN = 0x4E4F534A, 0x004E4942
DRACO, WEBP = "KHR_draco_mesh_compression", "EXT_texture_webp"


def read(data: bytes) -> tuple[dict, bytes]:
    if data[:4] != b"glTF":
        raise ValueError("not a GLB")
    at, js, binary = 12, None, b""
    while at + 8 <= len(data):
        size, kind = struct.unpack_from("<II", data, at)
        chunk = data[at + 8:at + 8 + size]
        if kind == _JSON:
            js = json.loads(chunk)
        elif kind == _BIN:
            binary = chunk
        at += 8 + size
    if js is None:
        raise ValueError("GLB without JSON")
    return js, binary


def write(js: dict, binary: bytes) -> bytes:
    text = json.dumps(js, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    binary += b"\0" * (-len(binary) % 4)
    return (struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(binary)) + struct.pack("<II", len(text), _JSON) + text
            + struct.pack("<II", len(binary), _BIN) + binary)


def _png(data: bytes) -> bytes:
    from PySide6.QtCore import QBuffer, QIODevice
    from PySide6.QtGui import QImage
    image = QImage.fromData(data)
    if image.isNull():
        raise ValueError("picture could not be read")
    buffer = QBuffer()
    buffer.open(QIODevice.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(buffer.data())


def convert(data: bytes) -> bytes:
    js, old = read(data)
    views, out, moved = js.get("bufferViews", []), bytearray(), {}
    new_views: list[dict] = []

    def view(number: int) -> bytes:
        v = views[number]
        start = v.get("byteOffset", 0)
        return old[start:start + v["byteLength"]]

    def add(block: bytes, **more) -> int:
        out.extend(b"\0" * (-len(out) % 4))
        new_views.append({"buffer": 0, "byteOffset": len(out), "byteLength": len(block), **more})
        out.extend(block)
        return len(new_views) - 1

    def keep(number: int) -> int:
        if number not in moved:
            more = {k: v for k, v in views[number].items() if k in ("byteStride", "target")}
            moved[number] = add(view(number), **more)
        return moved[number]

    accessors = js.get("accessors", [])
    decoded = set()
    for mesh in js.get("meshes", []):
        for prim in mesh.get("primitives", []):
            packed = prim.get("extensions", {}).pop(DRACO, None)
            if packed is None:
                continue
            if not prim["extensions"]:
                del prim["extensions"]
            wanted = {name: (number, accessors[prim["attributes"][name]]["componentType"],
                             accessors[prim["attributes"][name]]["type"])
                      for name, number in packed["attributes"].items() if name in prim["attributes"]}
            index = accessors[prim["indices"]]
            count, indices, vertices, blocks = draco.decode(view(packed["bufferView"]), index["componentType"], wanted)
            index.update(bufferView=add(indices), byteOffset=0, count=count)
            decoded.add(prim["indices"])
            for name, block in blocks.items():
                accessors[prim["attributes"][name]].update(bufferView=add(block), byteOffset=0, count=vertices)
                decoded.add(prim["attributes"][name])
    for number, accessor in enumerate(accessors):
        if number not in decoded and "bufferView" in accessor:
            accessor["bufferView"] = keep(accessor["bufferView"])
    for image in js.get("images", []):
        if "bufferView" in image:
            block = view(image["bufferView"])
            if block[:4] == b"RIFF" and block[8:12] == b"WEBP":
                image["bufferView"], image["mimeType"] = add(_png(block)), "image/png"
            else:
                image["bufferView"] = keep(image["bufferView"])
    for texture in js.get("textures", []):
        webp = texture.get("extensions", {}).pop(WEBP, None)
        if webp is not None:
            texture["source"] = webp["source"]
            if not texture["extensions"]:
                del texture["extensions"]
    for key in ("extensionsUsed", "extensionsRequired"):
        left = [e for e in js.get(key, []) if e not in (DRACO, WEBP)]
        js.pop(key, None)
        if left:
            js[key] = left
    js["bufferViews"], js["buffers"] = new_views, [{"byteLength": len(out)}]
    return write(js, bytes(out))
