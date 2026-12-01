"""Find the faces of a mesh that a printer could not lay down without support."""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass

from openscad_testkit.engine import Mesh, Triangle, Vertex

Point = tuple[float, float]


@dataclass(frozen=True)
class Overhang:
    """A connected patch of downward faces.

    `span` is the patch's narrowest width seen from above and `low` and `high` are its bounding box.
    """

    span: float
    low: Vertex
    high: Vertex


def unsupported_overhangs(
    mesh: Mesh, max_span: float, max_angle: float = 45.0, bed_tolerance: float = 0.01
) -> list[Overhang]:
    """List the patches steeper than `max_angle` degrees from vertical that are wider than `max_span`.

    The bed is the mesh's lowest height, and faces lying on it are supported. A patch narrower than
    `max_span` passes as a bridge or a ledge short enough to print in air. The check does not tell a bridge
    held at both ends from a cantilever of the same width, so choose `max_span` for the cantilever.
    """
    bed = min(vertex[2] for vertex in mesh.vertices)
    # A face at exactly the limit is printable, so the comparison allows for rounding in the exported mesh.
    limit = -math.sin(math.radians(max_angle)) - 1e-3
    steep = [
        triangle
        for triangle in mesh.triangles
        if _normal_z(mesh.vertices, triangle) < limit
        and any(mesh.vertices[i][2] > bed + bed_tolerance for i in triangle)
    ]
    found = []
    for patch in _patches(steep):
        points = [mesh.vertices[i] for i in {i for triangle in patch for i in triangle}]
        span = _narrowest_width([(x, y) for x, y, _ in points])
        if span > max_span:
            xs, ys, zs = zip(*points, strict=True)
            found.append(Overhang(span, (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))))
    return found


def _normal_z(vertices: Sequence[Vertex], triangle: Triangle) -> float:
    (ax, ay, az), (bx, by, bz), (cx, cy, cz) = (vertices[i] for i in triangle)
    ux, uy, uz, vx, vy, vz = bx - ax, by - ay, bz - az, cx - ax, cy - ay, cz - az
    normal = (uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx)
    length = math.hypot(*normal)
    return 0.0 if length == 0 else normal[2] / length


def _patches(triangles: Sequence[Triangle]) -> list[list[Triangle]]:
    """Group triangles that share an edge."""
    root = list(range(len(triangles)))

    def find(i: int) -> int:
        while root[i] != i:
            root[i] = root[root[i]]
            i = root[i]
        return i

    owner: dict[frozenset[int], int] = {}
    for index, (a, b, c) in enumerate(triangles):
        for edge in (frozenset((a, b)), frozenset((b, c)), frozenset((c, a))):
            root[find(index)] = find(owner.setdefault(edge, index))
    groups: dict[int, list[Triangle]] = defaultdict(list)
    for index, triangle in enumerate(triangles):
        groups[find(index)].append(triangle)
    return list(groups.values())


def _narrowest_width(points: Sequence[Point]) -> float:
    """The smallest distance between two parallel lines that enclose every point."""
    hull = _hull(points)
    if len(hull) < 3:
        return 0.0
    widths = []
    for (ax, ay), (bx, by) in zip(hull, hull[1:] + hull[:1], strict=True):
        length = math.hypot(bx - ax, by - ay)
        widths.append(max(abs((bx - ax) * (py - ay) - (by - ay) * (px - ax)) / length for px, py in hull))
    return min(widths)


def _hull(points: Sequence[Point]) -> list[Point]:
    ordered = sorted(set(points))
    if len(ordered) < 3:
        return ordered

    def chain(sequence: Sequence[Point]) -> list[Point]:
        out: list[Point] = []
        for px, py in sequence:
            while len(out) >= 2:
                (ox, oy), (ax, ay) = out[-2], out[-1]
                if (ax - ox) * (py - oy) - (ay - oy) * (px - ox) > 1e-9:
                    break
                out.pop()
            out.append((px, py))
        return out[:-1]

    return chain(ordered) + chain(ordered[::-1])
