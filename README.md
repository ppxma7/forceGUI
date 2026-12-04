# forceGUI

<p align="center">
  <img src="docs/images/forcegui-header.png" alt="forceGUI" width="700">
</p>

[![Tests](https://github.com/ppxma7/forceGUI/actions/workflows/tests.yml/badge.svg)](https://github.com/ppxma7/forceGUI/actions/workflows/tests.yml)
[![Documentation](https://readthedocs.org/projects/forcegui/badge/?version=latest)](https://forcegui.readthedocs.io)
[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](LICENSE)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
[![Release](https://img.shields.io/github/v/release/ppxma7/forceGUI?include_prereleases)](https://github.com/ppxma7/forceGUI/releases)
[![Issues](https://img.shields.io/github/issues/ppxma7/forceGUI)](https://github.com/ppxma7/forceGUI/issues)

A MATLAB and Python App used for EMG force trace analysis. 

Please see [forceGUI_walkthrough.md](forceGUI_walkthrough.md) for a detailed guide. 

Also see [forceGUI_metrics_explained.md](forceGUI_metrics_explained.md) for an explanation of the metrics used. 

The documentation is also online at https://forcegui.readthedocs.io

# Python version

forceGUI is also available as a Python 3 app (the `forcegui/` folder). It has the same window, buttons, workflow and results as the MATLAB app, and reads and writes the same `.mat` files (a MATLAB `*_fullstate.mat` can be redone in Python and vice versa).

**Install and run** (Windows, macOS or Linux). You only need [uv](https://docs.astral.sh/uv/getting-started/installation/); it downloads the right Python and all packages by itself:

```
git clone https://github.com/ppxma7/forceGUI.git
cd forceGUI
uv run forcegui
```

The first run takes a minute while uv sets things up; after that it starts straight away.

Other commands:

| Command                               | What it does                                                        |
| ------------------------------------- | ------------------------------------------------------------------- |
| `uv run forcegui-combine --mode TRAP` | Combine exported result CSVs (the Python `combineMatFileResults.m`) |

Where things live in the Python version:

| MATLAB                                                                             | Python                            |
| ---------------------------------------------------------------------------------- | --------------------------------- |
| `forceGUI.mlapp` (callbacks)                                                       | `forcegui/app.py`                 |
| `forceGUI.mlapp` (layout)                                                          | `forcegui/gui_layout.py`          |
| `defaultCalibration.m` (edit for your rig)                                         | `forcegui/default_calibration.py` |
| `forceAliases.m` (accepted variable names)                                         | `forcegui/force_aliases.py`       |
| `calibrateTRAP.m`, `calibrateDerby.m`                                              | `forcegui/calibration.py`         |
| `selectTemplate.m`, `template_*.m`                                                 | `forcegui/templates.py`           |
| `loadData_generic.m`, `loadData_redo.m`, `getTimeAxis.m`, `scaleTarget.m`, ...     | `forcegui/loading.py`             |
| `lpbutter.m`                                                                       | `forcegui/filtering.py`           |
| `computeTRAP.m`, `computeMetrics.m`, `computeRampStuff.m`, `computeBilateralMVC.m` | `forcegui/metrics.py`             |
| `computeSpectralBands.m`, `extractUnfilteredPlateau.m`                             | `forcegui/spectral.py`            |
| `FastApEn.m`, `FastSampEn.m`, `DFA.m`                                              | `forcegui/complexity.py`          |
| `build*ResultsStruct.m`, CSV export                                                | `forcegui/results.py`             |
| figures opened by the functions above                                              | `forcegui/figures.py`             |
| `combineMatFileResults.m`                                                          | `forcegui/combine_results.py`     |
| (MATLAB behaviour, e.g. `round`, `std`, `filtfilt`)                                | `forcegui/matlab_compat.py`       |

# Prerequisites (MATLAB version):

Currently tested on:

MATLAB Version: 25.2.0.3150157 (R2025b) Update 4    
MATLAB License Number: 646274    
Operating System: Microsoft Windows 11 Home Version 10.0 (Build 26200)    

You will also need these MATLAB toolboxes. These can be downloaded by clicking on the 'Add-Ons' button on the top bar in MATLAB 2025.

- Signal Processing Toolbox
- Image Processing Toolbox
- Statistics and Machine Learning Toolbox

## Demos

<p align="center">
  <img src="demos/trapdemo.gif" width="600" />
  <img src="demos/mcondemo.gif" width="600" />
  <img src="demos/multicontractrapdemo.gif" width="600" />
  <img src="demos/colordemo.gif" width="300" />
</p>
