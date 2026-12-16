# OpenRod

[中文说明](README.zh-CN.md) · [Numerical benchmarks](benchmarks/reference/convergence.csv) · [Model notes in Chinese](docs/model.zh-CN.md)

OpenRod simulates how a planar fishing rod bends and transfers force through a line to a payload. A tapered beam, frictionless guides, a tension-only elastic line and a point mass share one implicit solver. The lure example unlocks a rotating spool. The fixed-line example keeps the line length constant.

**Research prototype.** Motions and material constants in the built-in templates are illustrative, not measurements. Physical validation is pending. Do not use these runs as measured casting distances or structural limits.

## Start the workbench

On macOS, double-click **启动 OpenRod.command** in the unpacked project. Or, with Python 3.10+ and an active virtual environment, run these commands from the project folder:

```sh
python -m pip install -e .
python examples/design/workbench.py
```

Open the local address printed in the terminal. The four pages cover rod design, casting, design search, and file export. Start with the lure rod: change the mandrel butt diameter from 10 to 10.5 mm and recompute. The interface runs the included Python solver; opening the raw HTML file will not run the workbench. See the [workbench guide (中文)](docs/workbench.zh-CN.md).

## Run the checks

Use Python 3.10 or newer in a virtual environment. From the repository root run

```sh
python -m pip install -e .
python tests/verify.py
python -m unittest discover -s tests
```

## Try a cast

```python
from openrod import example, simulate

history, states = simulate(*example("lure", 32))
print("Peak payload speed (m/s)", history[:, 5].max())
print("Peak tension (N)", history[:, 6].max())
```

Use `"fixed"` for the fixed-line example. The mesh size must be a positive multiple of four. Each row of `states` contains x, y and rotation at each node followed by payload x, payload y and spool payout. The CSV header in [run.py](benchmarks/run.py) defines the columns of `history`. Units are SI.

## Reproduce the reference runs

```sh
mkdir -p results
cd results
python ../tests/verify.py > verification.txt
OPENBLAS_NUM_THREADS=1 python ../benchmarks/run.py
python ../benchmarks/report.py
python ../examples/fly_check.py > fly.txt
```

Open `results/validation.html` for rod profiles and tension traces. The sweep compares 16–128 beam elements and three time steps. The 29 checks include mass ordering, rigid motion, pure bending, stiffness derivatives, the first bending frequency, guide reactions, slack line and energy balance. [Reference data](benchmarks/reference) are numerical regression records. Expect small differences between math libraries.

## Scope and limitations

The HHT integrator uses numerical damping. The model omits material damping, line mass and drag, water contact, joint slip and multi-body terminal tackle. It assumes an upright, stationary initial grip and a constant spool radius. Release must fall on a time step.

The independent fly-casting example revisits [Wang and Wereley (2011)](https://doi.org/10.3233/SAV-2010-0605). Its rod mass matrix uses node-major ordering. Remaining differences in line velocity are unresolved. The paper is not bundled.

[Contributing](CONTRIBUTING.md) · [Apache License 2.0](LICENSE)

## Manufacturing drafts

Run `python -m openrod.manufacturing examples/manufacturing/spinning.json results/spinning` to generate ply outlines, a roll layout, a bill of materials, a section profile and hardware stations. See the [design inputs](examples/manufacturing) and [model assumptions](docs/manufacturing.md). The examples are unqualified drafts. Run `python -m unittest discover -s tests` for manufacturing checks.

## Design search

Run `python -m openrod.search examples/design/lure.json results/trial` to screen a discrete set of layups, mandrels and guide positions, then export manufacturing drafts and cast histories for the baseline and selected designs. The [design notes](docs/design.md) describe the laminate assumptions, restrictions and offline comparison tool. Material constants and installed hardware masses are illustrative.
