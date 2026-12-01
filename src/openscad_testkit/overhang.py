"""Find the faces of a mesh that a printer could not lay down without support."""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass

from openscad_testkit.engine import Mesh, Triangle, Vertex

Point = tuple[float, float]

# Spacing of the points at which a patch's width is sampled, and the most taken along one triangle edge.
RESOLUTION = 0.5
MAX_STEPS = 80


@dataclass(frozen=True)
class Overhang:
    """A connected patch of downward faces.

    `span` is the diameter of the widest circle that fits inside the patch seen from above, and `low` and
    `high` are its bounding box.
    """

    span: float
    low: Vertex
    high: Vertex


def unsupported_overhangs(
    mesh: Mesh, max_span: float, max_angle: float = 45.0, bed_tolerance: float = 0.01
) -> list[Overhang]:
    """List the patches steeper than `max_angle` degrees from vertical that are wider than `max_span`.

    The bed is the mesh's lowest height, and faces lying on it are supported. A patch no circle wider than
    `max_span` fits inside passes as a bridge or a ledge short enough to print in air, so a narrow ring
    passes however far round it runs. The check does not tell a bridge held at both ends from a cantilever of
    the same width, so choose `max_span` for the cantilever. The width is measured at sample points, so it can
    read low by up to `RESOLUTION`.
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
        span = _widest_circle(mesh.vertices, patch, max_span)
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


def _widest_circle(vertices: Sequence[Vertex], patch: Sequence[Triangle], enough: float) -> float:
    """The diameter of the widest circle inside the patch's plan view, stopping early once past `enough`."""
    uses = Counter(frozenset(edge) for a, b, c in patch for edge in ((a, b), (b, c), (c, a)))
    boundary: list[tuple[Point, Point]] = []
    for edge, count in uses.items():
        if count == 1:
            a, b = (vertices[i] for i in edge)
            boundary.append(((a[0], a[1]), (b[0], b[1])))
    widest = 0.0
    for triangle in patch:
        (ax, ay), (bx, by), (cx, cy) = ((vertices[i][0], vertices[i][1]) for i in triangle)
        longest = max(
            math.dist((ax, ay), (bx, by)), math.dist((bx, by), (cx, cy)), math.dist((cx, cy), (ax, ay))
        )
        steps = min(max(math.ceil(longest / RESOLUTION), 3), MAX_STEPS)
        for i in range(1, steps):
            for j in range(1, steps - i):
                u, v = i / steps, j / steps
                point = (ax + u * (bx - ax) + v * (cx - ax), ay + u * (by - ay) + v * (cy - ay))
                clear = _clearance(point, boundary, widest / 2)
                if clear is not None:
                    widest = 2 * clear
                    if widest > enough:
                        return widest
    return widest


def _clearance(point: Point, boundary: Sequence[tuple[Point, Point]], beat: float) -> float | None:
    """The distance from `point` to the nearest boundary segment, or `None` unless it exceeds `beat`."""
    nearest = math.inf
    for start, end in boundary:
        nearest = min(nearest, _distance(point, start, end))
        if nearest <= beat:
            return None
    return nearest


def _distance(point: Point, start: Point, end: Point) -> float:
    """The distance from `point` to the segment between `start` and `end`."""
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = dx * dx + dy * dy
    along = 0.0 if length == 0 else ((point[0] - start[0]) * dx + (point[1] - start[1]) * dy) / length
    along = min(max(along, 0.0), 1.0)
    return math.dist(point, (start[0] + along * dx, start[1] + along * dy))
