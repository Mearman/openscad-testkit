"""Cut a mesh at a height and measure the outlines the cut leaves."""

from __future__ import annotations

from openscad_testkit.engine import Mesh, Vertex

Point = tuple[float, float]
Segment = tuple[Point, Point]

# Side of the squares segments are filed under while measuring, in mesh units. It changes speed, not results.
_CELL = 2.0


def _crossing(first: Vertex, second: Vertex, z: float) -> Point:
    """Where an edge meets the plane. Its ends are ordered, so both triangles on the edge agree exactly."""
    (x1, y1, z1), (x2, y2, z2) = sorted((first, second), key=lambda vertex: (vertex[2], vertex[0], vertex[1]))
    if z2 == z:
        return x2, y2
    along = (z - z1) / (z2 - z1)
    return x1 + along * (x2 - x1), y1 + along * (y2 - y1)


def section(mesh: Mesh, z: float) -> list[Segment]:
    """The segments where the mesh's surface crosses the plane at height `z`.

    A vertex on the plane counts as above it, so a face in the plane adds nothing: the cut is that just below.
    """
    segments: list[Segment] = []
    for triangle in mesh.triangles:
        corners = [mesh.vertices[i] for i in triangle]
        ends = [
            _crossing(a, b, z)
            for a, b in zip(corners, corners[1:] + corners[:1], strict=True)
            if (a[2] < z) != (b[2] < z)
        ]
        if ends and ends[0] != ends[1]:
            segments.append((ends[0], ends[1]))
    return segments


def loops(segments: list[Segment]) -> list[list[Segment]]:
    """Group segments that share end points into closed outlines, widest in x first.

    Raises `ValueError` if an end point joins an odd number of segments, as where a surface has a gap.
    """
    root: dict[Point, Point] = {}
    degree: dict[Point, int] = {}

    def find(point: Point) -> Point:
        while root.setdefault(point, point) != point:
            root[point] = root[root[point]]
            point = root[point]
        return point

    for start, end in segments:
        root[find(end)] = find(start)
        for point in (start, end):
            degree[point] = degree.get(point, 0) + 1
    if any(count % 2 for count in degree.values()):
        raise ValueError("the section is not closed: an outline has a loose end")
    grouped: dict[Point, list[Segment]] = {}
    for segment in segments:
        grouped.setdefault(find(segment[0]), []).append(segment)

    def width(outline: list[Segment]) -> float:
        xs = [x for segment in outline for x, _ in segment]
        return max(xs) - min(xs)

    return sorted(grouped.values(), key=width, reverse=True)


def _to_segment(point: Point, segment: Segment) -> float:
    (px, py), ((ax, ay), (bx, by)) = point, segment
    dx, dy = bx - ax, by - ay
    squared = dx * dx + dy * dy
    along = 0.0 if squared == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / squared))
    return float(((px - ax - along * dx) ** 2 + (py - ay - along * dy) ** 2) ** 0.5)


def narrowest_distance(first: list[Segment], second: list[Segment]) -> float:
    """The shortest distance between two sets of segments that do not cross each other.

    As they do not cross, the shortest distance starts at an end point, so only end points are measured from.
    Raises `ValueError` if either set is empty.
    """
    if not first or not second:
        raise ValueError("cannot measure to an empty set of segments")
    pairs = ((first, second), (second, first))
    best = float("inf")
    for ends, others in pairs:
        cells: dict[tuple[int, int], list[Segment]] = {}
        for other in others:
            (ax, ay), (bx, by) = other
            for column in range(int(min(ax, bx) // _CELL), int(max(ax, bx) // _CELL) + 1):
                for row in range(int(min(ay, by) // _CELL), int(max(ay, by) // _CELL) + 1):
                    cells.setdefault((column, row), []).append(other)
        for segment in ends:
            for end in segment:
                column, row = int(end[0] // _CELL), int(end[1] // _CELL)
                for i in (-1, 0, 1):
                    for j in (-1, 0, 1):
                        for other in cells.get((column + i, row + j), []):
                            best = min(best, _to_segment(end, other))
    # Anything within one cell's side lies in a neighbouring cell. Otherwise every pair is compared.
    if best <= _CELL:
        return best
    return min(
        _to_segment(end, other)
        for ends, others in pairs
        for segment in ends
        for end in segment
        for other in others
    )
