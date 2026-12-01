from pathlib import Path

from openscad_testkit import VERSION, read_3mf, render, unsupported_overhangs


def test_pinned_engine_renders_a_watertight_cube(tmp_path: Path) -> None:
    model = tmp_path / "cube.scad"
    model.write_text("echo(version=version()); cube(10);\n")

    result = render(model, tmp_path / "cube.3mf")

    year, month, day = (int(part) for part in VERSION.split("."))
    assert f"ECHO: version = [{year}, {month}, {day}]" in result.log
    (mesh,) = read_3mf(result.output)
    assert mesh.is_watertight()
    assert abs(mesh.volume() - 1000) < 1e-6


def test_a_rendered_table_reports_its_top_as_an_overhang(tmp_path: Path) -> None:
    model = tmp_path / "table.scad"
    model.write_text("cube([5, 5, 20]); translate([0, 0, 20]) cube([40, 30, 2]);\n")

    (mesh,) = read_3mf(render(model, tmp_path / "table.3mf").output)

    assert [round(o.span) for o in unsupported_overhangs(mesh, max_span=10)] == [30]
