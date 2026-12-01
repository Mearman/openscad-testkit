import math

import pytest
from test_overhang import boxes

from openscad_testkit import Mesh, Segment, loops, narrowest_distance, section


def length(segments: list[Segment]) -> float:
    return sum(math.dist(start, end) for start, end in segments)


def square(left: float, bottom: float, side: float) -> list[Segment]:
    return section(boxes(((left, bottom, 0), (left + side, bottom + side, 1))), 0.5)


@pytest.mark.parametrize("z", [0.5, 1.0, 2.75])
def test_a_section_of_a_box_is_its_outline(z: float) -> None:
    mesh = boxes(((0, 0, 0), (10, 20, 3)))

    (outline,) = loops(section(mesh, z))

    assert length(outline) == pytest.approx(60)


def test_a_plane_through_corners_still_closes_the_outline() -> None:
    # Two boxes stacked on a shared level, so the plane meets vertices of both.
    mesh = boxes(((0, 0, 0), (10, 10, 1)), ((20, 0, 1), (30, 10, 2)))

    outlines = loops(section(mesh, 1.0))

    assert [length(outline) for outline in outlines] == pytest.approx([40])


def test_a_plane_that_misses_the_mesh_gives_nothing() -> None:
    assert section(boxes(((0, 0, 0), (1, 1, 1))), 5) == []
    assert loops([]) == []


def test_separate_outlines_come_widest_first() -> None:
    mesh = boxes(((0, 0, 0), (1, 1, 1)), ((5, 0, 0), (15, 1, 1)))

    outlines = loops(section(mesh, 0.5))

    assert [length(outline) for outline in outlines] == pytest.approx([22, 4])


def test_an_unclosed_surface_is_refused() -> None:
    box = boxes(((0, 0, 0), (1, 1, 1)))
    # Without one side wall the outline has two loose ends.
    holed = Mesh(box.vertices, box.triangles[:-2], box.colours[:-2])

    with pytest.raises(ValueError, match="not closed"):
        loops(section(holed, 0.5))


@pytest.mark.parametrize("gap", [0.001, 0.8, 1.99, 2.5, 40.0])
def test_narrowest_distance_between_neighbouring_outlines(gap: float) -> None:
    left, right = square(0, 0, 10), square(10 + gap, 3, 10)

    assert narrowest_distance(left, right) == pytest.approx(gap)
    assert narrowest_distance(right, left) == pytest.approx(gap)


def test_narrowest_distance_is_measured_to_the_side_of_a_segment() -> None:
    # The small square faces the middle of the long side, away from any corner of the large one.
    large, small = square(0, 0, 100), square(100.5, 40, 1)

    assert narrowest_distance(large, small) == pytest.approx(0.5)


def test_narrowest_distance_needs_two_outlines() -> None:
    with pytest.raises(ValueError, match="empty"):
        narrowest_distance(square(0, 0, 1), [])
