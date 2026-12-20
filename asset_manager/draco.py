# SPDX-License-Identifier: GPL-3.0-or-later
"""Draco meshes (KHR_draco_mesh_compression), decoded here: IngeTrazo has no decoder and nothing has to be installed.

A port to Python and numpy of the mesh decoder of Google's Draco, https://github.com/google/draco, Copyright 2016 The
Draco Authors, Apache License 2.0 (http://www.apache.org/licenses/LICENSE-2.0). It reads bitstream 2.2, the one every
glTF has; the deprecated encodings no current encoder writes are refused with ValueError, like a damaged mesh.

A corner is a vertex of a triangle: corner c belongs to triangle c // 3. Every table of corners has one place more, -1,
so that "no corner" (-1) leads to itself without asking."""
from __future__ import annotations

import math
import struct

import numpy as np

_C, _S, _L, _R, _E = 0, 1, 3, 5, 7
_POSITION = 0
_TYPES = {1: np.int8, 2: np.uint8, 3: np.int16, 4: np.uint16, 5: np.int32, 6: np.uint32, 9: np.float32}
_COMPONENT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
_WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
_MOST_FACES = 5_000_000


def decode(data: bytes, index_type: int, attributes: dict) -> tuple[int, bytes, int, dict]:
    """``attributes``: {name: (draco id, glTF component type, glTF type)}.
    -> (index count, indices, vertex count, {name: bytes})"""
    try:
        mesh = _Mesh(data)
        points = mesh.points
        if len(points) and mesh.count - 1 > np.iinfo(_COMPONENT[index_type]).max:
            raise ValueError("too many vertices for the index type")
        out = {}
        for name, (number, component, kind) in attributes.items():
            values = mesh.values[number]
            if values.shape[1] != _WIDTH[kind]:
                raise ValueError(f"unexpected size of {name}")
            out[name] = values.astype(_COMPONENT[component]).tobytes()
        return len(points), points.astype(_COMPONENT[index_type]).tobytes(), mesh.count, out
    except (IndexError, KeyError, TypeError, struct.error, OverflowError, ZeroDivisionError, StopIteration) as exc:
        raise ValueError(f"Draco mesh could not be read ({type(exc).__name__}: {exc})") from exc


# -- bytes, bits and entropy coding ------------------------------------------------------------------------------------

class _Reader:
    def __init__(self, data: bytes):
        self.data, self.at = bytes(data), 0

    def take(self, size: int) -> bytes:
        block = self.data[self.at:self.at + size]
        if len(block) != size:
            raise ValueError("Draco mesh cut short")
        self.at += size
        return block

    def get(self, form: str):
        return struct.unpack("<" + form, self.take(struct.calcsize("<" + form)))[0]

    def varint(self) -> int:
        value = shift = 0
        while True:
            byte = self.get("B")
            value |= (byte & 127) << shift
            if byte < 128:
                return value
            shift += 7
            if shift > 63:
                raise ValueError("bad number")


def _ans_start(block: bytes, base: int, widest: int) -> tuple[int, int]:
    """-> (state, bytes left to read, from the end)"""
    size = (block[-1] >> 6) + 1
    if size > widest or size > len(block):
        raise ValueError("bad entropy coding")
    state = int.from_bytes(block[-size:], "little") & ((1 << (8 * size - 2)) - 1)
    return state + base, len(block) - size


def _bits(reader: _Reader):
    """The yes/no values of a binary rANS block, one by one."""
    zero = reader.get("B")
    block = reader.take(reader.varint())
    start = _ans_start(block, 4096, 3)

    def read():
        state, at = start
        one = (256 - zero) & 255
        while True:
            if state < 4096 and at > 0:
                at -= 1
                state = state * 256 + block[at]
            rest = state & 255
            part = (state >> 8) * one
            if rest < one:
                state = part + rest
                yield True
            else:
                state -= part + one
                yield False
    return read()


def _rans(reader: _Reader, bit_length: int, count: int) -> list[int]:
    precision_bits = min(max(3 * bit_length // 2, 12), 20)
    precision = 1 << precision_bits
    number = reader.varint()
    chances: list[int] = []
    while len(chances) < number:
        byte = reader.get("B")
        if byte & 3 == 3:
            chances += [0] * ((byte >> 2) + 1)
        else:
            chance = byte >> 2
            for n in range(byte & 3):
                chance |= reader.get("B") << (8 * (n + 1) - 2)
            chances.append(chance)
    if len(chances) != number or sum(chances) != precision:
        raise ValueError("bad probability table")
    symbol_at = np.repeat(np.arange(number), chances).tolist()
    before = [0, *np.cumsum(chances).tolist()]
    block = reader.take(reader.varint())
    base, mask, out = precision * 4, precision - 1, []
    state, at = _ans_start(block, base, 4)
    for _ in range(count):
        while state < base and at > 0:
            at -= 1
            state = state << 8 | block[at]
        rest = state & mask
        symbol = symbol_at[rest]
        state = (state >> precision_bits) * chances[symbol] + rest - before[symbol]
        out.append(symbol)
    return out


def _symbols(reader: _Reader, count: int, width: int) -> list[int]:
    if not count:
        return []
    if reader.get("B"):
        bit_length = reader.get("B")
        if not 1 <= bit_length <= 18:
            raise ValueError("bad symbol length")
        return _rans(reader, bit_length, count)
    lengths = _rans(reader, 5, count // width)                      # each group of values says how many bits it takes
    out, data, start = [], reader.data, reader.at
    at, held, have = start, 0, 0
    for length in lengths:
        mask = (1 << length) - 1
        for _ in range(width):
            while have < length:
                held |= data[at] << have
                at += 1
                have += 8
            out.append(held & mask)
            held >>= length
            have -= length
    reader.at = start + (sum(lengths) * width + 7) // 8
    return out


def _plain_symbols(block: bytes):
    """The symbols of the triangles: one bit, or three."""
    held = have = 0
    for byte in block:
        held |= byte << have
        have += 8
        while have >= 3:
            size = 3 if held & 1 else 1
            yield held & 7 if held & 1 else _C
            held >>= size
            have -= size
    while have > 0:
        size = 3 if held & 1 else 1
        yield held & 7 if held & 1 else _C
        held >>= size
        have -= size


def _cut(a: int, b: int) -> int:
    """Division as C does it, towards zero (b > 0)."""
    return a // b if a >= 0 else -(-a // b)


def _cut_all(a: np.ndarray, b) -> np.ndarray:
    return np.sign(a) * (np.abs(a) // b)


def _wrap(guess, told, low: int, high: int) -> list[int]:
    out, span = [], high - low + 1
    for g, t in zip(guess, told):
        value = (high if g > high else low if g < low else g) + t
        out.append(value - span if value > high else value + span if value < low else value)
    return out


# -- the mesh ----------------------------------------------------------------------------------------------------------

class _Table:
    """Triangles by corners, as one attribute sees them: the edges where it changes have no triangle beyond."""

    def __init__(self, vertex: list[int], opposite: list[int], leftmost: list[int]):
        self.vertex, self.opposite, self.leftmost = vertex, opposite, leftmost


class _Order:
    """The order the values of an attribute come in: the corner of each value and the value of each vertex."""

    def __init__(self, table: _Table):
        self.table, self.corners = table, []
        self.value_of = [0] * len(table.leftmost)


class _Mesh:
    """points: the index buffer; count: how many vertices; values: {draco id: array, one row a vertex}."""

    def __init__(self, data: bytes):
        r = self.r = _Reader(data)
        if r.take(5) != b"DRACO":
            raise ValueError("not a Draco mesh")
        version, kind, method, flags = r.take(2), r.get("B"), r.get("B"), r.get("H")
        if version != b"\x02\x02" or kind != 1 or method > 1:
            raise ValueError("unsupported Draco version or encoding")
        if flags & 0x8000:
            self._skip_metadata()
        self.values: dict[int, np.ndarray] = {}
        self.tables: list[_Table] = []
        self.base: _Table | None = None
        if method:
            self._edgebreaker()
        else:
            self._sequential()
        self._attributes()

    def _skip_metadata(self) -> None:
        r = self.r

        def one():
            left, first = 1, True
            while left:
                left -= 1
                if not first:
                    r.take(r.get("B"))
                first = False
                for _ in range(r.varint()):
                    r.take(r.get("B"))
                    r.take(r.varint())
                left += r.varint()

        for _ in range(r.varint()):
            r.varint()
            one()
        one()

    def _sequential(self) -> None:
        r = self.r
        faces, self.count = r.varint(), r.varint()
        if faces > _MOST_FACES or self.count > 3 * _MOST_FACES:
            raise ValueError("too many triangles")
        total = 3 * faces
        if r.get("B") == 0:
            coded = np.array(_symbols(r, total, 1), np.int64)
            points = np.cumsum(np.where(coded & 1, -(coded >> 1), coded >> 1))
        elif self.count < 256:
            points = np.frombuffer(r.take(total), "u1")
        elif self.count < 1 << 16:
            points = np.frombuffer(r.take(2 * total), "<u2")
        elif self.count < 1 << 21:
            points = np.array([r.varint() for _ in range(total)], np.int64)
        else:
            points = np.frombuffer(r.take(4 * total), "<u4")
        if total and (points.min() < 0 or points.max() >= self.count):
            raise ValueError("bad index")
        self.points = points

    def _edgebreaker(self) -> None:
        r = self.r
        traversal = r.get("B")
        if traversal not in (0, 2):
            raise ValueError("unsupported Draco traversal")
        vertices, faces = r.varint(), r.varint()
        extra, symbols, splits = r.get("B"), r.varint(), r.varint()
        if vertices > 3 * faces or not symbols <= faces <= symbols + symbols // 3 or splits > symbols:
            raise ValueError("bad mesh")
        if faces > _MOST_FACES:
            raise ValueError("too many triangles")
        self.next = [n for c in range(0, 3 * faces, 3) for n in (c + 1, c + 2, c)] + [-1]
        self.previous = [n for c in range(0, 3 * faces, 3) for n in (c + 2, c, c + 1)] + [-1]

        events, last = [], 0                                        # (symbol, the one it splits, at the right edge?)
        for _ in range(r.varint()):
            last += r.varint()
            events.append((last, last - r.varint()))
        edges = r.take((len(events) + 7) // 8)
        events = [(a, b, edges[n >> 3] >> (n & 7) & 1) for n, (a, b) in enumerate(events)]

        symbol_of, contexts = None, None
        if traversal == 0:
            symbol_of = _plain_symbols(r.take(r.varint()))
        starts = _bits(r)
        seams = [_bits(r) for _ in range(extra)]
        if traversal == 2:
            contexts = []
            for _ in range(6):
                number = r.varint()
                if number > faces:
                    raise ValueError("bad mesh")
                contexts.append([(_C, _S, _L, _R, _E)[s] for s in _symbols(r, number, 1)])
        self._connect(faces, vertices + splits, symbols, events, symbol_of, contexts, starts, compact=not extra)
        self._seams(seams)
        self._number_points()

    def _connect(self, faces, most, symbols, events, symbol_of, contexts, starts, compact) -> None:
        """The triangles, one symbol each: how it hangs from the ones before."""
        nxt, prv = self.next, self.previous
        vertex, opposite = [-1] * (3 * faces + 1), [-1] * (3 * faces + 1)
        leftmost: list[int] = []
        hole = [True] * most
        stack: list[int] = []
        waiting: dict[int, int] = {}
        removed: list[int] = []
        valence = [0] * (most + 3)
        context = -1

        def join(a, b):
            if a == b or opposite[a] != -1 or opposite[b] != -1:
                raise ValueError("bad mesh")
            opposite[a], opposite[b] = b, a

        for n in range(symbols):
            c = 3 * n
            if contexts is None:
                symbol = next(symbol_of)
            else:
                symbol = _E if context < 0 else contexts[context].pop()
            if symbol == _C:
                a = stack[-1]
                x = vertex[nxt[a]]
                b = nxt[leftmost[x]]
                if a == b:
                    raise ValueError("bad mesh")
                join(a, c + 1)
                join(b, c + 2)
                p, q = vertex[prv[a]], vertex[nxt[b]]
                if x == p or x == q:
                    raise ValueError("bad mesh")
                vertex[c], vertex[c + 1], vertex[c + 2] = x, q, p
                leftmost[p] = c + 2
                hole[x] = False
                stack[-1] = c
            elif symbol == _R or symbol == _L:
                a = stack[-1]
                tip, left, right = (c + 2, c + 1, c) if symbol == _R else (c + 1, c, c + 2)
                join(tip, a)
                vertex[tip] = len(leftmost)
                leftmost.append(tip)
                v = vertex[right] = vertex[prv[a]]
                leftmost[v] = right
                vertex[left] = vertex[nxt[a]]
                stack[-1] = c
            elif symbol == _S:
                b = stack.pop()
                if n in waiting:
                    stack.append(waiting[n])
                a = stack[-1]
                if a == b:
                    raise ValueError("bad mesh")
                join(a, c + 2)
                join(b, c + 1)
                p = vertex[c] = vertex[prv[a]]
                vertex[c + 1] = vertex[nxt[a]]
                v = vertex[c + 2] = vertex[prv[b]]
                leftmost[v] = c + 2
                first = corner = nxt[b]
                gone = vertex[corner]
                valence[p] += valence[gone]
                leftmost[p] = leftmost[gone]
                while corner != -1:
                    vertex[corner] = p
                    corner = nxt[opposite[nxt[corner]]]
                    if corner == first:
                        raise ValueError("bad mesh")
                leftmost[gone] = -1
                if compact:
                    removed.append(gone)
                stack[-1] = c
            else:
                v = len(leftmost)
                vertex[c], vertex[c + 1], vertex[c + 2] = v, v + 1, v + 2
                leftmost += (c, c + 1, c + 2)
                stack.append(c)
            if len(leftmost) > most:
                raise ValueError("bad mesh")

            if contexts is not None:
                after, before = vertex[c + 1], vertex[c + 2]
                if symbol == _C or symbol == _S:
                    valence[after] += 1
                    valence[before] += 1
                elif symbol == _R:
                    valence[vertex[c]] += 1
                    valence[after] += 1
                    valence[before] += 2
                elif symbol == _L:
                    valence[vertex[c]] += 1
                    valence[after] += 2
                    valence[before] += 1
                else:
                    valence[vertex[c]] += 2
                    valence[after] += 2
                    valence[before] += 2
                context = min(max(valence[after], 2), 7) - 2

            if symbol in (_R, _L, _E):
                mine = symbols - n - 1
                while events and events[-1][0] >= mine:
                    source, split, right_edge = events.pop()
                    if source != mine or split < 0:
                        raise ValueError("bad mesh")
                    waiting[symbols - split - 1] = c + 1 if right_edge else c + 2

        done = symbols
        while stack:
            a = stack.pop()
            if not next(starts):
                continue
            if done >= faces:
                raise ValueError("bad mesh")
            n_vertex = vertex[nxt[a]]
            b = nxt[leftmost[n_vertex]]
            x = vertex[nxt[b]]
            d = nxt[leftmost[x]]
            if a == b or a == d or b == d:
                raise ValueError("bad mesh")
            c = 3 * done
            done += 1
            p = vertex[nxt[d]]
            join(c, a)
            join(c + 1, b)
            join(c + 2, d)
            vertex[c], vertex[c + 1], vertex[c + 2] = x, p, n_vertex
            hole[x] = hole[p] = hole[n_vertex] = False
        if done != faces:
            raise ValueError("bad mesh")

        number = len(leftmost)
        for gone in removed:                                        # the last vertices take the numbers left free
            while leftmost[number - 1] == -1:
                number -= 1
            source = number - 1
            if source < gone:
                continue
            for corner in self._around(opposite, leftmost[source]):
                vertex[corner] = gone
            leftmost[gone], leftmost[source] = leftmost[source], -1
            hole[gone], hole[source] = hole[source], False
            number -= 1
        self.base, self.hole, self.count = _Table(vertex, opposite, leftmost), hole, number

    def _around(self, opposite, start):
        """The corners that share a vertex: leftwards from ``start``, then whatever is at its right."""
        nxt, prv = self.next, self.previous
        out, corner = [], start
        while corner != -1:
            out.append(corner)
            corner = nxt[opposite[nxt[corner]]]
            if corner == start:
                return out
        corner = prv[opposite[prv[start]]]
        while corner != -1:
            out.append(corner)
            corner = prv[opposite[prv[corner]]]
        return out

    def _seams(self, decoders) -> None:
        """The edges where each attribute changes, and the table each one gets from them."""
        base, nxt, prv = self.base, self.next, self.previous
        self.seam_vertices = []
        tables = [(base.opposite[:], [False] * len(base.leftmost), bits) for bits in decoders]
        if tables:
            vertex, opposite = base.vertex, base.opposite
            for corner in range(len(vertex) - 1):
                other = opposite[corner]
                if other != -1 and other // 3 < corner // 3:
                    continue
                for mine, on_seam, bits in tables:
                    if other == -1 or next(bits):
                        mine[corner] = -1
                        on_seam[vertex[nxt[corner]]] = on_seam[vertex[prv[corner]]] = True
                        if other != -1:
                            mine[other] = -1
        for mine, on_seam, _ in tables:
            vertex, leftmost, whole = [-1] * len(base.vertex), [], base.opposite
            for v, corner in enumerate(base.leftmost):
                if corner == -1:
                    continue
                first = corner
                if on_seam[v]:
                    step = nxt[mine[nxt[first]]]
                    while step != -1:
                        first = step
                        step = nxt[mine[nxt[step]]]
                        if step == corner:
                            raise ValueError("bad mesh")
                vertex[first] = len(leftmost)
                leftmost.append(first)
                step = prv[whole[prv[first]]]
                while step != -1 and step != first:
                    if mine[nxt[step]] == -1:
                        leftmost.append(step)
                    vertex[step] = len(leftmost) - 1
                    step = prv[whole[prv[step]]]
            self.tables.append(_Table(vertex, mine, leftmost))
            self.seam_vertices.append(on_seam)

    def _number_points(self) -> None:
        """A vertex becomes as many as the different combinations of values around it."""
        base = self.base
        if not self.tables:
            self.points = np.array(base.vertex[:-1], np.int64)
            return
        prv, opposite = self.previous, base.opposite
        points, count = [0] * (len(base.vertex) - 1), 0
        vertices = [t.vertex for t in self.tables]
        for v, corner in enumerate(base.leftmost):
            if corner == -1:
                continue
            first = corner
            if not self.hole[v]:
                for vertex, on_seam in zip(vertices, self.seam_vertices):
                    if not on_seam[v]:
                        continue
                    step = prv[opposite[prv[corner]]]
                    while step != corner and vertex[step] == vertex[corner]:
                        step = prv[opposite[prv[step]]]
                    if step == -1:
                        raise ValueError("bad mesh")
                    if step != corner:
                        first = step
                        break
            points[first] = count
            count += 1
            last, step = first, prv[opposite[prv[first]]]
            while step != -1 and step != first:
                for vertex in vertices:
                    if vertex[step] != vertex[last]:
                        points[step] = count
                        count += 1
                        break
                else:
                    points[step] = points[last]
                last, step = step, prv[opposite[prv[step]]]
        self.points, self.count = np.array(points, np.int64), count

    # -- attributes ----------------------------------------------------------------------------------------------------

    def _attributes(self) -> None:
        r, groups = self.r, []
        for _ in range(r.get("B")):
            if self.base is None:
                groups.append((None, 0))
                continue
            number, by_corner, method = r.get("b"), r.get("B"), r.get("B")
            if method > 1 or by_corner and (method or number < 0):
                raise ValueError("unsupported Draco traversal")
            groups.append((self.tables[number] if by_corner else self.base, method))
        listed = []
        for _ in groups:
            rows = []
            for _ in range(r.varint()):
                kind, form, width, _normalized = r.take(4)
                rows.append((kind, _TYPES[form], width, r.varint()))
            listed.append([(*row, r.get("B")) for row in rows])
        self.positions = None                                       # whole numbers, one row a value, and their order
        for (table, method), rows in zip(groups, listed):
            if table is None:
                order, size, where = None, self.count, None
            else:
                order = _Order(table)
                (self._by_degree if method else self._depth_first)(order)
                size = len(order.corners)
                where = np.zeros(self.count, np.int64)
                where[self.points] = np.array(order.value_of, np.int64)[np.array(table.vertex[:-1], np.int64)]
            told = []
            for kind, form, width, _number, coding in rows:
                if coding == 0:
                    block = r.take(size * width * np.dtype(form).itemsize)
                    told.append(np.frombuffer(block, np.dtype(form).newbyteorder("<")).reshape(size, width))
                elif coding in (1, 2) or coding == 3 and width == 3:
                    told.append(self._whole(order, size, 2 if coding == 3 else width, coding == 3))
                    if kind == _POSITION and self.positions is None:
                        self.positions = told[-1], order
                else:
                    raise ValueError("unsupported Draco attribute")
            for (_kind, form, width, number, coding), values in zip(rows, told):
                if coding == 1:
                    values = values.astype(form)
                elif coding == 2:
                    low = np.array([r.get("f") for _ in range(width)], np.float32)
                    span, bits = np.float32(r.get("f")), r.get("B")
                    if not 1 <= bits <= 30:
                        raise ValueError("bad quantization")
                    values = values.astype(np.float32) * (span / np.float32((1 << bits) - 1)) + low
                elif coding == 3:
                    values = _Octahedron(r.get("B")).unit(values)
                self.values[number] = values if where is None else values[where]

    def _depth_first(self, order: _Order) -> None:
        table, nxt, prv = order.table, self.next, self.previous
        vertex, opposite, leftmost = table.vertex, table.opposite, table.leftmost
        corners, value_of = order.corners, order.value_of
        seen_face = [False] * (len(self.points) // 3) + [True]      # (no triangle, -1, counts as seen)
        seen = [False] * len(leftmost)

        def visit(v, corner):
            seen[v] = True
            value_of[v] = len(corners)
            corners.append(corner)

        for start in range(0, len(self.points), 3):
            if seen_face[start // 3]:
                continue
            for corner in (start + 1, start + 2):
                if not seen[vertex[corner]]:
                    visit(vertex[corner], corner)
            stack = [start]
            while stack:
                corner = stack[-1]
                if seen_face[corner // 3]:
                    stack.pop()
                    continue
                while True:
                    seen_face[corner // 3] = True
                    v = vertex[corner]
                    if not seen[v]:
                        visit(v, corner)
                        if opposite[nxt[leftmost[v]]] != -1:        # not on the boundary
                            corner = opposite[nxt[corner]]
                            continue
                    right, left = opposite[nxt[corner]], opposite[prv[corner]]
                    if seen_face[right // 3]:
                        if seen_face[left // 3]:
                            stack.pop()
                            break
                        corner = left
                    elif seen_face[left // 3]:
                        corner = right
                    else:
                        stack[-1] = left
                        stack.append(right)
                        break

    def _by_degree(self, order: _Order) -> None:
        table, nxt, prv = order.table, self.next, self.previous
        vertex, opposite = table.vertex, table.opposite
        corners, value_of = order.corners, order.value_of
        seen_face = [False] * (len(self.points) // 3) + [True]
        seen, degree = [False] * len(table.leftmost), [0] * len(table.leftmost)
        stacks: list[list[int]] = [[], [], []]

        def visit(corner):
            v = vertex[corner]
            if not seen[v]:
                seen[v] = True
                value_of[v] = len(corners)
                corners.append(corner)

        def priority(corner):
            v = vertex[corner]
            if seen[v]:
                return 0
            degree[v] += 1
            return 1 if degree[v] > 1 else 2

        for start in range(0, len(self.points), 3):
            stacks[0].append(start)
            best = 0
            for corner in (start + 1, start + 2, start):
                visit(corner)
            while True:
                best = next((n for n in range(best, 3) if stacks[n]), None)
                if best is None:
                    break
                corner = stacks[best].pop()
                if seen_face[corner // 3]:
                    continue
                while True:
                    seen_face[corner // 3] = True
                    visit(corner)
                    right, left = opposite[nxt[corner]], opposite[prv[corner]]
                    no_right = seen_face[right // 3]
                    if not seen_face[left // 3]:
                        rank = priority(left)
                        if no_right and rank <= best:
                            corner = left
                            continue
                        stacks[rank].append(left)
                        best = min(best, rank)
                    if not no_right:
                        rank = priority(right)
                        if rank <= best:
                            corner = right
                            continue
                        stacks[rank].append(right)
                        best = min(best, rank)
                    break

    def _whole(self, order: _Order | None, size: int, width: int, normal: bool) -> np.ndarray:
        """The whole numbers of an attribute: each is told as its difference from a guess made with the ones before."""
        r = self.r
        method = r.get("b")
        change = r.get("b") if method != -2 else None
        if change is not None and change != (3 if normal else 1):
            raise ValueError("unsupported Draco prediction")
        if r.get("B"):
            told = np.array(_symbols(r, size * width, width), np.int64)
        else:
            each = r.get("B")
            if not 1 <= each <= 4:
                raise ValueError("bad number size")
            raw = np.frombuffer(r.take(size * width * each), np.uint8).reshape(-1, each).astype(np.int64)
            told = (raw << (8 * np.arange(each))).sum(axis=1)
        if change != 3:
            told = (told >> 1) ^ -(told & 1)
        if change is None:
            return told.reshape(size, width)
        if order is None and method > 0:
            method = 0
        if normal:
            return self._normals(order, told.reshape(size, 2), method)
        told = told.tolist()
        creases = turns = None
        if method == 4:
            creases = []
            for _ in range(4):
                number = r.varint()
                if number > len(self.next):
                    raise ValueError("bad mesh")
                creases.append(_bits(r) if number else iter(()))
        elif method == 5:
            number, turn, turns = r.get("i"), True, []
            if width != 2 or not 0 <= number <= size * width:
                raise ValueError("bad mesh")
            bits = _bits(r)
            for _ in range(number):
                turn = turn if next(bits) else not turn
                turns.append(turn)
        elif method not in (-1, 0, 1):
            raise ValueError("unsupported Draco prediction")
        low, high = r.get("i"), r.get("i")
        if low > high:
            raise ValueError("bad mesh")
        if method == 5:
            rows = self._texture(order, told, turns, low, high)
        elif method in (1, 4):
            rows = self._parallelograms(order, told, width, creases, low, high)
        else:
            rows, last = [], [0] * width
            for at in range(0, len(told), width):
                last = _wrap(last, told[at:at + width], low, high)
                rows.append(last)
        return np.array(rows, np.int64).reshape(size, width)

    def _parallelograms(self, order, told, width, creases, low, high) -> list:
        """A new vertex, guessed where it completes a parallelogram with the triangle (or triangles) at the other side."""
        nxt, prv = self.next, self.previous
        vertex, opposite, value_of = order.table.vertex, order.table.opposite, order.value_of
        rows: list[list[int]] = []

        def guess(corner):
            other = opposite[corner]
            if other == -1:
                return None
            o, a, b = value_of[vertex[other]], value_of[vertex[nxt[other]]], value_of[vertex[prv[other]]]
            if o >= n or a >= n or b >= n:
                return None
            return [p + q - s for p, q, s in zip(rows[a], rows[b], rows[o])]

        for n, start in enumerate(order.corners):
            best = None
            if not n:
                best = [0] * width
            elif creases is None:
                best = guess(start)
            else:
                found, corner, leftwards = [], start, True
                while corner != -1:
                    one = guess(corner)
                    if one is not None:
                        found.append(one)
                        if len(found) == 4:
                            break
                    corner = nxt[opposite[nxt[corner]]] if leftwards else prv[opposite[prv[corner]]]
                    if corner == start:
                        break
                    if corner == -1 and leftwards:
                        leftwards = False
                        corner = prv[opposite[prv[start]]]
                if found:
                    crease = creases[len(found) - 1]
                    used = [one for one in found if not next(crease)]
                    if used:
                        best = [_cut(sum(c), len(used)) for c in zip(*used)]
            rows.append(_wrap(rows[-1] if best is None else best, told[n * width:(n + 1) * width], low, high))
        return rows

    def _positions_for(self, order: _Order) -> np.ndarray:
        """The whole-number position of each value of ``order``."""
        values, places = self.positions
        at = np.array(places.value_of, np.int64)[np.array(places.table.vertex, np.int64)[order.corners]]
        return values[at]

    def _texture(self, order, told, turns, low, high) -> list:
        """Texture coordinates, guessed so that the triangle keeps its shape."""
        nxt, prv, isqrt = self.next, self.previous, math.isqrt
        vertex, value_of, places = order.table.vertex, order.value_of, self._positions_for(order).tolist()
        rows: list[list[int]] = []
        for n, corner in enumerate(order.corners):
            a, b = value_of[vertex[nxt[corner]]], value_of[vertex[prv[corner]]]
            best = None
            if a < n and b < n:
                (au, av), (bu, bv) = rows[a], rows[b]
                if au == bu and av == bv:
                    best = [bu, bv]
                else:
                    (tx, ty, tz), (ax, ay, az), (bx, by, bz) = places[n], places[a], places[b]
                    ex, ey, ez = bx - ax, by - ay, bz - az
                    tx, ty, tz = tx - ax, ty - ay, tz - az
                    long = ex * ex + ey * ey + ez * ez
                    if long:
                        along = ex * tx + ey * ty + ez * tz
                        du, dv = bu - au, bv - av
                        away = ((tx - _cut(along * ex, long)) ** 2 + (ty - _cut(along * ey, long)) ** 2
                                + (tz - _cut(along * ez, long)) ** 2)
                        side = isqrt(away * long & 0xFFFFFFFFFFFFFFFF)
                        if not turns.pop():
                            side = -side
                        best = [_cut(au * long + du * along + dv * side, long),
                                _cut(av * long + dv * along - du * side, long)]
            if best is None:
                best = rows[a] if a < n else rows[n - 1] if n else (0, 0)
            rows.append(_wrap(best, told[2 * n:2 * n + 2], low, high))
        return rows

    def _normals(self, order, told: np.ndarray, method: int) -> np.ndarray:
        """Normals, guessed as the one of the triangles around. They do not depend on one another."""
        r = self.r
        most = r.get("i")
        r.get("i")
        if most < 3 or most % 2 == 0:
            raise ValueError("bad quantization")
        tool = _Octahedron(most.bit_length())
        if method != 6:
            if method not in (-1, 0):
                raise ValueError("unsupported Draco prediction")
            rows, last = [], np.zeros((1, 2), np.int64)
            for one in told:
                last = tool.correct(last, one[None])
                rows.append(last[0])
            return np.array(rows, np.int64).reshape(len(told), 2)
        bits = _bits(r)
        flip = np.array([next(bits) for _ in range(len(told))], bool)
        vertex = np.array(order.table.vertex[:-1], np.int64)
        place = self._positions_for(order)[np.array(order.value_of, np.int64)[vertex]]
        corner = np.arange(len(vertex))
        after = place[np.where(corner % 3 == 2, corner - 2, corner + 1)] - place
        before = place[np.where(corner % 3 == 0, corner + 2, corner - 1)] - place
        total = np.zeros((len(order.value_of), 3), np.int64)
        np.add.at(total, vertex, np.cross(after, before))
        guess = total[vertex[order.corners]]
        size = np.abs(guess).sum(axis=1, keepdims=True)
        guess = _cut_all(guess, np.maximum(size // (1 << 29), 1))
        return tool.correct(tool.flatten(guess, flip), told)


class _Octahedron:
    """Directions as two whole numbers: the sphere on an octahedron, unfolded in a square."""

    def __init__(self, bits: int):
        if not 2 <= bits <= 30:
            raise ValueError("bad quantization")
        self.most = (1 << bits) - 1
        self.top = self.most - 1
        self.middle = self.top // 2

    def unit(self, values: np.ndarray) -> np.ndarray:
        one = np.float32(1)
        flat = values.astype(np.float32) * (np.float32(2) / np.float32(self.top)) - one
        y, z = flat[:, 0], flat[:, 1]
        x = one - np.abs(y) - np.abs(z)
        back = np.maximum(-x, np.float32(0))
        y = y + np.where(y < 0, back, -back)
        z = z + np.where(z < 0, back, -back)
        size = x * x + y * y + z * z
        none = size < 1e-6
        scale = np.where(none, np.float32(0), one / np.sqrt(np.where(none, one, size)))
        return np.stack([x * scale, y * scale, z * scale], axis=1)

    def flatten(self, v: np.ndarray, flip: np.ndarray) -> np.ndarray:
        middle, top = self.middle, self.top
        size = np.abs(v).sum(axis=1)
        none = size == 0
        size = np.where(none, 1, size)
        x = np.where(none, middle, _cut_all(v[:, 0] * middle, size))
        y = _cut_all(v[:, 1] * middle, size)
        z = middle - np.abs(x) - np.abs(y)
        z = np.where(v[:, 2] >= 0, z, -z)
        turn = np.where(flip, -1, 1)
        x, y, z = x * turn, y * turn, z * turn
        s = np.where(x >= 0, y + middle, np.where(y < 0, np.abs(z), top - np.abs(z)))
        t = np.where(x >= 0, z + middle, np.where(z < 0, np.abs(y), top - np.abs(y)))
        cases = [(s == 0) & (t == 0) | (s == 0) & (t == top) | (s == top) & (t == 0), (s == 0) & (t > middle),
                 (s == top) & (t < middle), (t == top) & (s < middle), (t == 0) & (s > middle)]
        return np.stack([np.select(cases, [top, s, s, 2 * middle - s, 2 * middle - s], s),
                         np.select(cases, [top, 2 * middle - t, 2 * middle - t, t, t], t)], axis=1)

    def _invert(self, s, t, where):
        """The other half of the octahedron, seen in the place of this one."""
        both, neither = (s >= 0) & (t >= 0), (s <= 0) & (t <= 0)
        a = np.where(both, 1, np.where(neither, -1, np.where(s > 0, 1, -1)))
        b = np.where(both, 1, np.where(neither, -1, np.where(t > 0, 1, -1)))
        cs, ct = a * self.middle, b * self.middle
        u, v = 2 * s - cs, 2 * t - ct
        same = a * b >= 0
        u, v = np.where(same, -v, v), np.where(same, -u, u)
        return np.where(where, _cut_all(u + cs, 2), s), np.where(where, _cut_all(v + ct, 2), t)

    @staticmethod
    def _rotate(s, t, turns):
        return (np.select([turns == 1, turns == 2, turns == 3], [t, -s, -t], s),
                np.select([turns == 1, turns == 2, turns == 3], [-s, -t, s], t))

    def correct(self, guess: np.ndarray, told: np.ndarray) -> np.ndarray:
        middle, most = self.middle, self.most
        s, t = guess[:, 0] - middle, guess[:, 1] - middle
        outside = np.abs(s) + np.abs(t) > middle
        s, t = self._invert(s, t, outside)
        turns = np.select([(s == 0) & (t == 0), (s == 0) & (t > 0), s == 0, (s > 0) & (t >= 0), s > 0, t <= 0],
                          [0, 3, 1, 2, 1, 0], 3)
        s, t = self._rotate(s, t, turns)
        s, t = s + told[:, 0], t + told[:, 1]
        s = np.where(s > middle, s - most, np.where(s < -middle, s + most, s))
        t = np.where(t > middle, t - most, np.where(t < -middle, t + most, t))
        s, t = self._rotate(s, t, (4 - turns) % 4)
        s, t = self._invert(s, t, outside)
        return np.stack([s + middle, t + middle], axis=1)
