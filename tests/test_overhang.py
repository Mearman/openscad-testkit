from openscad_testkit import Mesh, Triangle, Vertex, unsupported_overhangs

BOX_FACES = [
    (0, 2, 1),
    (0, 3, 2),
    (4, 5, 6),
    (4, 6, 7),
    (0, 1, 5),
    (0, 5, 4),
    (1, 2, 6),
    (1, 6, 5),
    (2, 3, 7),
    (2, 7, 6),
    (3, 0, 4),
    (3, 4, 7),
]


def boxes(*corners: tuple[Vertex, Vertex]) -> Mesh:
    vertices: list[Vertex] = []
    triangles: list[Triangle] = []
    for (x0, y0, z0), (x1, y1, z1) in corners:
        base = len(vertices)
        vertices.extend((x, y, z) for z in (z0, z1) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)))
        triangles.extend((a + base, b + base, c + base) for a, b, c in BOX_FACES)
    return Mesh(vertices, triangles, [None] * len(triangles))


def test_a_box_on_the_bed_needs_no_support() -> None:
    assert unsupported_overhangs(boxes(((0, 0, 0), (40, 40, 40))), max_span=0) == []


def test_a_wide_floating_slab_is_reported_with_its_width() -> None:
    mesh = boxes(((0, 0, 0), (1, 1, 1)), ((10, 0, 5), (40, 20, 6)))

    (found,) = unsupported_overhangs(mesh, max_span=15)

    assert found.span > 15
    assert found.low == (10, 0, 5)


def test_a_ledge_no_wider_than_the_span_passes() -> None:
    mesh = boxes(((0, 0, 0), (1, 1, 1)), ((10, 0, 5), (40, 15, 6)))

    assert unsupported_overhangs(mesh, max_span=15) == []


def slope(run: float, rise: float) -> Mesh:
    """A wedge whose underside rises `rise` over `run`, standing on a thin foot."""
    vertices: list[Vertex] = [
        (0, 0, 0),
        (0, 30, 0),
        (run, 0, rise),
        (run, 30, rise),
        (0, 0, rise + 1),
        (0, 30, rise + 1),
        (run, 0, rise + 1),
        (run, 30, rise + 1),
    ]
    faces: list[Triangle] = [(0, 1, 3), (0, 3, 2)]
    return Mesh(vertices, faces, [None] * len(faces))


def test_a_45_degree_slope_prints_and_a_flatter_one_does_not() -> None:
    assert unsupported_overhangs(slope(20, 20), max_span=5) == []
    assert len(unsupported_overhangs(slope(20, 15), max_span=5)) == 1


def test_a_narrow_ring_passes_however_wide_it_is_across() -> None:
    vertices: list[Vertex] = [(0, 0, 0)]
    for size in (40.0, 39.0):
        vertices += [(-size, -size, 5), (size, -size, 5), (size, size, 5), (-size, size, 5)]
    faces: list[Triangle] = []
    for i in range(4):
        a, b, c, d = 1 + i, 1 + (i + 1) % 4, 5 + i, 5 + (i + 1) % 4
        faces += [(a, c, b), (b, c, d)]
    mesh = Mesh(vertices, faces, [None] * len(faces))

    assert unsupported_overhangs(mesh, max_span=2) == []
    assert len(unsupported_overhangs(mesh, max_span=0.5)) == 1
