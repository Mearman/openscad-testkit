# openscad-testkit

Test helpers for OpenSCAD projects: render a model with a pinned engine in Docker, read the exported 3MF, and check the mesh.

## What it can do

- `render(scad, output, defines)` runs the pinned OpenSCAD image with the Manifold backend and no network.
- `read_3mf(path)` returns each mesh object with its per-triangle colours.
- `Mesh` reports `volume()`, `bounds()`, `shells()` and `is_watertight()`.
- `unsupported_overhangs(mesh, max_span)` lists the downward faces a printer would need support for.
- `section(mesh, z)` cuts a mesh at a height, `loops` groups the cut into closed outlines, and `narrowest_distance` measures the space between two of them, for checking walls and gaps.

## Use it

Prerequisites: Python 3.12 or newer, [uv](https://docs.astral.sh/uv/) and Docker.

```sh
uv add --dev git+https://github.com/Mearman/openscad-testkit
```

```python
from openscad_testkit import read_3mf, render, unsupported_overhangs

(mesh,) = read_3mf(render(model, model.with_suffix(".3mf")).output)
assert mesh.is_watertight()
assert unsupported_overhangs(mesh, max_span=10) == []
```

## Limits

- The output file must sit beside the model, the only directory the engine sees.
- The overhang check cannot tell a bridge from a cantilever of the same width.

## Development

```sh
uv sync --locked
uv run ruff check && uv run ruff format --check && uv run mypy && uv run pytest
```

## Help

Open an issue on the repository.

## Licence

[CC BY-NC-SA 4.0](LICENSE).
