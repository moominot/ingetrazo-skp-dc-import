# SPDX-License-Identifier: GPL-3.0-or-later
"""One picture for the whole model: which of its faces are of the same material.

Many downloaded models come «baked»: a single picture holds the wood, the cloth and the screws, and each face shows its own
patch of it, so the model arrives with one material. The picture is laid out in patches (faces that touch each other both in
the model and in the picture), and a patch is nearly always of one material. Here each patch gets the colour it shows most,
and the patches of alike colour make a part. Nothing changes to the eye: the faces keep the picture and their place in it.

Two materials of the same colour stay together, and a picture that is repeated (a brick, a floor) is left alone.

(The optional modules carry a copy of this file: change it here, then there.)"""
from __future__ import annotations

MIN_PATCHES = 6           #: fewer: it is no atlas, or not worth it
ALIKE = 8.0               #: how far apart two colours can be and still be the same material (about Lab units)
SMALL = 0.002             #: a part smaller than this share of the model is taken by the one round it…
MOST = 8                  #: …and so are the smallest ones beyond this many
#: In a colour's distance the lightness weighs less: the light side and the dark one of a wood are one wood.
_WEIGHT = (0.6, 1.3, 1.3)
_INSIDE = 0.02            # a repeated picture goes out of 0..1


def _lab(rgb):
    import numpy as np
    lin = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    xyz = lin @ np.array([[.4124, .2126, .0193], [.3576, .7152, .1192], [.1805, .0722, .9505]]) / [.9505, 1.0, 1.089]
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def _pixels(path):
    import numpy as np
    from PySide6.QtGui import QImage
    img = QImage(str(path)).convertToFormat(QImage.Format_RGBA8888)
    if img.isNull():
        return None
    flat = np.frombuffer(bytes(img.constBits()), np.uint8)         # (a copy: the picture does not outlive this)
    return flat.reshape(img.height(), img.bytesPerLine() // 4, 4)[:, :img.width(), :3]


def _joined(count, tris):
    """The number of the patch each corner is in: the same for all the corners reached through faces."""
    import numpy as np
    label = np.arange(count)
    flat = tris.ravel()
    while True:
        low = label[tris].min(axis=1)
        new = label.copy()
        np.minimum.at(new, flat, np.repeat(low, 3))
        new = new[new]
        if (new == label).all():
            return label
        label = new


def _middle(values, weights):
    import numpy as np
    order = np.argsort(values)
    total = np.cumsum(weights[order])
    return values[order][np.searchsorted(total, total[-1] / 2)]


def _patches(corners, uvw, pixels):
    """(patch of each triangle, area of each triangle, colour of each patch) or None when the picture is repeated."""
    import numpy as np
    gu, cu, gv, cv = uvw[:, None, 0:3], uvw[:, None, 3], uvw[:, None, 4:7], uvw[:, None, 7]
    uv = np.stack([(corners * gu).sum(-1) + cu, (corners * gv).sum(-1) + cv], -1)
    if uv.min() < -_INSIDE or uv.max() > 1 + _INSIDE:
        return None
    keys = np.concatenate([np.rint(corners * 1e5), np.rint(uv * 2e4)], -1).reshape(-1, 5).astype(np.int64)
    _, ids = np.unique(keys, axis=0, return_inverse=True)
    tris = ids.reshape(-1, 3)
    _, patch = np.unique(_joined(int(tris.max()) + 1, tris)[tris[:, 0]], return_inverse=True)
    patch = patch.reshape(-1)
    where = np.array([[1, 1, 1], [3, 1, 1], [1, 3, 1], [1, 1, 3], [4, 4, 1], [1, 4, 4], [4, 1, 4]], float)
    where /= where.sum(axis=1, keepdims=True)
    at = np.einsum("bk,tkc->tbc", where, uv)
    high, wide = pixels.shape[:2]
    shown = pixels[np.clip(((1 - at[..., 1]) * high).astype(int), 0, high - 1),
                   np.clip((at[..., 0] * wide).astype(int), 0, wide - 1)]
    lab = _lab(shown / 255.0).reshape(-1, 3)
    area = np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1) / 2 + 1e-12
    weight, owner = np.repeat(area, len(where)), np.repeat(patch, len(where))
    order = np.argsort(owner, kind="stable")
    pieces = np.split(order, np.flatnonzero(np.diff(owner[order])) + 1)
    return patch, area, np.array([[_middle(lab[p, d], weight[p]) for d in range(3)] for p in pieces])


def _parts(colours, area):
    """The part of each patch, from the biggest patch to the smallest -> (parts, colours of the parts, their areas)."""
    import numpy as np
    scale = np.array(_WEIGHT)
    centres, sizes, part = [], [], np.zeros(len(colours), int)
    for c in np.argsort(-area):
        near = [float(np.linalg.norm((colours[c] - m) * scale)) for m in centres]
        if near and min(near) < ALIKE:
            j = int(np.argmin(near))
            centres[j] = (centres[j] * sizes[j] + colours[c] * area[c]) / (sizes[j] + area[c])
            sizes[j] += area[c]
        else:
            j = len(centres)
            centres.append(colours[c].copy())
            sizes.append(float(area[c]))
        part[c] = j
    return part, np.array(centres), np.array(sizes)


def _tidy(patch, area, corners, part, centres, sizes):
    """The parts too small to be a material (a printed leaf, a shadow) go to the one they touch most, or the most alike."""
    import numpy as np
    total = sizes.sum()
    order = np.argsort(-sizes)
    keep = [int(j) for j in order[:MOST] if sizes[j] >= SMALL * total]
    if not keep:
        return np.zeros_like(part)
    if len(keep) < len(sizes):
        _, spots = np.unique(np.rint(corners.reshape(-1, 3) * 1e5).astype(np.int64), axis=0, return_inverse=True)
        spots = spots.reshape(-1)
        mine = np.repeat(part[patch], 3)
        weight = np.repeat(area, 3)
        round_it = np.zeros((int(spots.max()) + 1, len(keep)))
        for k, j in enumerate(keep):
            sel = mine == j
            np.add.at(round_it[:, k], spots[sel], weight[sel])
        lost = np.flatnonzero(~np.isin(part[patch], keep))
        touch = np.zeros((len(part), len(keep)))
        np.add.at(touch, np.repeat(patch[lost], 3), round_it.reshape(-1, len(keep))[spots.reshape(-1, 3)[lost].ravel()])
        scale = np.array(_WEIGHT)
        for c in np.unique(patch[lost]):
            if touch[c].any():
                part[c] = keep[int(np.argmax(touch[c]))]
            else:
                part[c] = keep[int(np.argmin(np.linalg.norm((centres[keep] - centres[part[c]]) * scale, axis=1)))]
    number = {j: k for k, j in enumerate(keep)}
    return np.array([number[int(j)] for j in part])


#: a word for a colour (Lab) -> the name of the material says more than a number
_WORDS = (("white", 93, 0, 2), ("grey", 60, 0, 0), ("grey", 78, 0, 0), ("dark grey", 35, 0, 0), ("black", 10, 0, 0),
          ("beige", 78, 2, 16), ("light brown", 65, 9, 28), ("light brown", 76, 10, 34), ("brown", 45, 15, 30),
          ("dark brown", 27, 4, 10), ("red", 45, 60, 40), ("orange", 68, 38, 65), ("yellow", 86, 2, 70), ("green", 50, -35, 30),
          ("green", 75, -25, 25), ("blue", 40, 5, -40), ("blue", 70, -8, -25), ("purple", 40, 35, -35), ("pink", 75, 30, 5))


#: English -> (Catalan, Spanish)
_SAID = {"white": ("blanc", "blanco"), "grey": ("gris", "gris"), "dark grey": ("gris fosc", "gris oscuro"),
         "black": ("negre", "negro"), "beige": ("beix", "beis"), "light brown": ("marró clar", "marrón claro"),
         "brown": ("marró", "marrón"), "dark brown": ("marró fosc", "marrón oscuro"), "red": ("vermell", "rojo"),
         "orange": ("taronja", "naranja"), "yellow": ("groc", "amarillo"), "green": ("verd", "verde"),
         "blue": ("blau", "azul"), "purple": ("lila", "morado"), "pink": ("rosa", "rosa")}


def said(english: str) -> str:
    """The word in IngeTrazo's language."""
    try:
        from core.i18n import current_language
        lang = str(current_language() or "en").lower()[:2]
    except Exception:  # noqa: BLE001 - an older IngeTrazo
        lang = "en"
    return _SAID[english][("ca", "es").index(lang)] if lang in ("ca", "es") and english in _SAID else english


def word(lab) -> str:
    return min(_WORDS, key=lambda w: sum((a - b) ** 2 * s for a, b, s in zip(lab, w[1:], (0.4, 1.6, 1.6))))[0]


def split(meshes, wanted=None) -> dict:
    """``{id(attrs of a face): (part, word)}`` for the faces whose picture is an atlas with more than one material in it;
    part 0 is the biggest. ``wanted(attrs)``: which faces to look at (all the textured ones)."""
    import numpy as np
    by_picture: dict = {}
    for mesh in meshes:
        for f in mesh.faces:
            tex = (f.attrs or {}).get("texture")
            if isinstance(tex, dict) and tex.get("path") and tex.get("uvw") and (wanted is None or wanted(f.attrs)):
                by_picture.setdefault(str(tex["path"]), []).append(f)
    out: dict = {}
    for path, faces in by_picture.items():
        corners, uvw, owner = [], [], []
        for n, f in enumerate(faces):
            loop = [(p.x(), p.y(), p.z()) for p in f.vertices]
            for k in range(1, len(loop) - 1):            # (a fan: it is only to look at the picture)
                corners.append((loop[0], loop[k], loop[k + 1]))
                uvw.append(f.attrs["texture"]["uvw"])
                owner.append(n)
        if len(corners) < MIN_PATCHES:
            continue
        pixels = _pixels(path)
        if pixels is None:
            continue
        corners, uvw, owner = np.array(corners, float), np.array(uvw, float), np.array(owner)
        got = _patches(corners, uvw, pixels)
        if got is None or len(got[2]) < MIN_PATCHES:
            continue
        patch, area, colours = got
        part, centres, sizes = _parts(colours, np.bincount(patch, area))
        part = _tidy(patch, area, corners, part, centres, sizes)
        if part.max() < 1:
            continue
        whole = np.bincount(patch, area)
        words = [word([_middle(colours[part == j, d], whole[part == j]) for d in range(3)]) if (part == j).any() else ""
                 for j in range(int(part.max()) + 1)]
        first = np.unique(owner, return_index=True)[1]
        for n, t in zip(owner[first], first):
            j = int(part[patch[t]])
            out[id(faces[n].attrs)] = (j, words[j])
    return out
