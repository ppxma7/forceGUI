# forceGUI

![forceGUI](images/forcegui-header.png)

forceGUI analyses force traces recorded alongside EMG experiments (isometric contractions on ankle, hand, knee, arm and Derby Chair rigs). It takes you from a raw `.mat` recording to a table of metrics:

**Load File → Filter → Select Segment → Compute Metrics → Export Results**

It comes in a **Python** version and a **MATLAB** version with the same window, workflow and file formats.

## Quick start (Python)

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then:

```
git clone https://github.com/ppxma7/forceGUI.git
cd forceGUI
uv run forcegui
```

For the MATLAB version and full instructions, see the [walkthrough](walkthrough.md).

## Documentation

- [Walkthrough](walkthrough.md): installation, file formats, every control, troubleshooting
- [Metrics explained](metrics.md): how each metric is calculated and why
- [Contributing](contributing.md): reporting problems and changing the code

## Demos

The demos show the MATLAB version.

**Trapezoid (TRAP)**

![Trapezoid analysis](https://raw.githubusercontent.com/ppxma7/forceGUI/HEAD/demos/trapdemo.gif)

**Matched contraction (MCON)**

![Matched contraction analysis](https://raw.githubusercontent.com/ppxma7/forceGUI/HEAD/demos/mcondemo.gif)

**Multiple contractions (TRAP_multi)**

![Multiple contraction analysis](https://raw.githubusercontent.com/ppxma7/forceGUI/HEAD/demos/multicontractrapdemo.gif)

## Citing and licence

See [CITATION.cff](https://github.com/ppxma7/forceGUI/blob/HEAD/CITATION.cff) for how to cite forceGUI. It is released under the [GNU GPL v3](https://github.com/ppxma7/forceGUI/blob/HEAD/LICENSE).

```{toctree}
:hidden:
:maxdepth: 2

walkthrough
metrics
contributing
```
