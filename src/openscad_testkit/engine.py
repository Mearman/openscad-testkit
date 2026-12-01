"""Run the pinned OpenSCAD engine in Docker and read the meshes it exports."""

from __future__ import annotations

import os
import shutil
import subprocess
import zipfile
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree

# First published image built after the engine commit MakerWorld reported for Parametric Model Maker v1.1.0.
IMAGE = (
    "openscad/openscad:dev.2025-09-22@sha256:99b04cec29cf9af3d757ed07dd6fec00d5d1c1f5a8e52353d917507ec92be9cb"
)
VERSION = "2025.09.22"

Value = str | int | float | bool
Vertex = tuple[float, float, float]
Triangle = tuple[int, int, int]


@dataclass(frozen=True)
class Render:
    """The outcome of one engine run. `log` holds the engine's combined output."""

    output: Path
    log: str

    @property
    def warnings(self) -> list[str]:
        return [line for line in self.log.splitlines() if line.startswith(("WARNING:", "ERROR:"))]


@dataclass(frozen=True)
class Mesh:
    """One object of a 3MF file; `colours` is parallel to `triangles` and holds `None` where unset."""

    vertices: list[Vertex]
    triangles: list[Triangle]
    colours: list[str | None]

    def volume(self) -> float:
        total = 0.0
        for a, b, c in self.triangles:
            (x1, y1, z1), (x2, y2, z2), (x3, y3, z3) = (self.vertices[i] for i in (a, b, c))
            total += x1 * (y2 * z3 - y3 * z2) - y1 * (x2 * z3 - x3 * z2) + z1 * (x2 * y3 - x3 * y2)
        return total / 6

    def bounds(self) -> tuple[Vertex, Vertex]:
        xs, ys, zs = zip(*self.vertices, strict=True)
        return (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))

    def shells(self) -> list[Mesh]:
        """Split into connected pieces, each keeping the colours of its own triangles."""
        root = list(range(len(self.vertices)))

        def find(i: int) -> int:
            while root[i] != i:
                root[i] = root[root[i]]
                i = root[i]
            return i

        for a, b, c in self.triangles:
            root[find(b)] = find(a)
            root[find(c)] = find(a)
        pieces: dict[int, Mesh] = {}
        renumbered: dict[int, int] = {}
        for triangle, colour in zip(self.triangles, self.colours, strict=True):
            piece = pieces.setdefault(find(triangle[0]), Mesh([], [], []))
            for i in triangle:
                if i not in renumbered:
                    renumbered[i] = len(piece.vertices)
                    piece.vertices.append(self.vertices[i])
            a, b, c = (renumbered[i] for i in triangle)
            piece.triangles.append((a, b, c))
            piece.colours.append(colour)
        return list(pieces.values())

    def is_watertight(self) -> bool:
        """True when every directed edge is matched by exactly one edge running the other way."""
        edges: Counter[tuple[int, int]] = Counter()
        for a, b, c in self.triangles:
            edges.update(((a, b), (b, c), (c, a)))
        return all(count == 1 and edges[(end, start)] == 1 for (start, end), count in edges.items())


def literal(value: Value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return repr(value)


def render(
    scad: Path,
    output: Path,
    defines: Mapping[str, Value] | None = None,
    extra: tuple[str, ...] = (),
) -> Render:
    """Render `scad` to `output`, which must share its directory. Raises if the engine fails."""
    if output.parent.resolve() != scad.parent.resolve():
        raise ValueError("output must be written beside the model, the only directory the engine sees")
    if shutil.which("docker") is None:
        raise RuntimeError("docker is required to run the pinned OpenSCAD engine")
    command = [
        "docker",
        "run",
        "--rm",
        "--network",
        "none",
        "--user",
        f"{os.getuid()}:{os.getgid()}",
        "--volume",
        f"{scad.parent.resolve()}:/work",
        "--workdir",
        "/work",
        IMAGE,
        "openscad",
        "--backend",
        "Manifold",
        "-o",
        output.name,
    ]
    for name, value in (defines or {}).items():
        command += ["-D", f"{name}={literal(value)}"]
    command += [*extra, scad.name]
    done = subprocess.run(command, capture_output=True, text=True, check=False)
    log = done.stdout + done.stderr
    if done.returncode != 0:
        raise RuntimeError(f"OpenSCAD exited {done.returncode}:\n{log}")
    return Render(output, log)


def read_3mf(path: Path) -> list[Mesh]:
    """Read every mesh object of a 3MF file, resolving per-triangle colours to hex strings."""
    ns = {
        "c": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02",
        "m": "http://schemas.microsoft.com/3dmanufacturing/material/2015/02",
    }
    with zipfile.ZipFile(path) as archive:
        root = ElementTree.fromstring(archive.read("3D/3dmodel.model"))
    palettes: dict[str, list[str]] = {}
    for group in root.iterfind(".//c:basematerials", ns):
        palettes[group.attrib["id"]] = [base.attrib["displaycolor"] for base in group.iterfind("c:base", ns)]
    for group in root.iterfind(".//m:colorgroup", ns):
        palettes[group.attrib["id"]] = [item.attrib["color"] for item in group.iterfind("m:color", ns)]

    meshes: list[Mesh] = []
    for obj in root.iterfind(".//c:object", ns):
        mesh = obj.find("c:mesh", ns)
        if mesh is None:
            continue
        vertices = [
            (float(v.attrib["x"]), float(v.attrib["y"]), float(v.attrib["z"]))
            for v in mesh.iterfind("c:vertices/c:vertex", ns)
        ]
        triangles: list[Triangle] = []
        colours: list[str | None] = []
        for t in mesh.iterfind("c:triangles/c:triangle", ns):
            triangles.append((int(t.attrib["v1"]), int(t.attrib["v2"]), int(t.attrib["v3"])))
            group_id = t.attrib.get("pid", obj.attrib.get("pid"))
            index = t.attrib.get("p1", obj.attrib.get("pindex"))
            colours.append(None if group_id is None or index is None else palettes[group_id][int(index)])
        meshes.append(Mesh(vertices, triangles, colours))
    return meshes
