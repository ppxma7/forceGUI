# forceGUI: User Walkthrough

forceGUI is an app for analysing force traces recorded alongside EMG experiments (isometric contractions on ankle, hand, knee, arm and Derby Chair rigs). It takes you from a raw `.mat` recording to a table of tidy metrics in a few clicks: load, calibrate and filter, mark the segments of interest, compute metrics, export.

It comes in two versions, **Python** and **MATLAB**, in the same repository. They have the same window, buttons, workflow, file formats and metrics, so this guide covers both. Where they differ, it says so (and §14 lists the differences in one place). File names in this guide are given as MATLAB / Python where both exist; §18 has the full map.

This document is a practical guide for someone who has just cloned the repo. It is written from the source code, so where behaviour is surprising it says so.

Repository: https://github.com/ppxma7/forceGUI  (current build: `v0.1.5-alpha`, a dev build and prone to bugs)

---

## 1. Installation

Pick one version. The Python version needs no licence or toolboxes.

First get the code (both versions): `git clone https://github.com/ppxma7/forceGUI.git`, or download the zip from GitHub and unzip it.

### 1A. Python version (Windows, macOS, Linux)

You only need **uv**, a small tool that installs the right Python and all packages for you. You don't need Python installed beforehand.

**1. Install uv** (once per computer; see the [uv install page](https://docs.astral.sh/uv/getting-started/installation/) for other options).

Windows (PowerShell):

```
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

macOS / Linux (Terminal):

```
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Then close the terminal and open a new one, so that it can find `uv`.

**2. Run the app** from inside the forceGUI folder:

```
cd path/to/forceGUI
uv run forcegui
```

The first run takes a minute and needs an internet connection: uv downloads Python (3.12) and the packages into a `.venv` folder inside forceGUI. Nothing else on your computer is changed. Later runs start straight away.

Keep the terminal visible: the startup banner, warnings and diagnostic output go there (it plays the role of MATLAB's Command Window).

To update later: `git pull`, then `uv run forcegui` as before.

The packages used are NumPy, SciPy, Matplotlib, PySide6 (the window) and h5py (v7.3 `.mat` files). They are listed in `pyproject.toml`, and exact versions are fixed in `uv.lock`.

### 1B. MATLAB version

**Tested on:** MATLAB R2025b (Update 4), Windows 11.

**Required toolboxes** (Home → Add-Ons):

| Toolbox                                 | Used for                                                                                     |
| --------------------------------------- | -------------------------------------------------------------------------------------------- |
| Signal Processing Toolbox               | `butter`, `filtfilt`, `xcorr`, `pwelch`, `spectrogram`                                       |
| Image Processing Toolbox                | `drawrectangle` (segment selection), `bwareaopen`/`bwconncomp` (multi-contraction detection) |
| Statistics and Machine Learning Toolbox | `pdist2` (entropy), `corr`                                                                   |

**Steps**

1. In MATLAB, `cd` into the `matlab` folder inside forceGUI, or add it to the path: `addpath('path/to/forceGUI/matlab')`.
2. Type `forceGUI` in the Command Window.

All helper functions must be on the path, because the app calls them by name. The GUI prints a banner with its version to the Command Window on startup. Keep the Command Window visible: much of the diagnostic output goes there.

---

## 2. The big picture

Every analysis follows the same five-step pipeline, mapped to the buttons on the left of the app:

```
Load File  →  Filter  →  Select Segment  →  Compute Metrics  →  Export Results
```

Buttons are enabled progressively, so you can't skip ahead. Two exceptions: **MVC** analysis skips Select Segment, and **Redo** skips both Filter and Select Segment (see below). In **TRAP_multi**, Filter only applies the calibration (see §6).

**What each step does under the hood**

1. **Load File**: reads a `.mat` file using a *template* chosen from your Analysis / Mode / Rig dropdown settings, and plots the raw trace.
2. **Filter**: (a) calibrates to Newtons, (b) subtracts a baseline, (c) low-pass filters. The filtered trace is plotted.
3. **Select Segment**: you draw two rectangles, one around the up-ramp and one around the down-ramp. The plateau is whatever lies between them.
4. **Compute Metrics**: calculates the metrics for your analysis type and shows them in the table.
5. **Export Results**: writes a CSV and a "full state" MAT file next to your original data.

---

## 3. The interface

**Top row of dropdowns, set these BEFORE loading a file:**

| Control      | Options                                                         | Meaning                                            |
| ------------ | --------------------------------------------------------------- | -------------------------------------------------- |
| **Analysis** | `MCON`, `TRAP`, `TRAP_multi`, `RAMP`, `MVC`                     | What kind of contraction/analysis (see §5)         |
| **Rig**      | `None`, `Ankle`, `Hand`, `Knee`, `Arm`, `Derby Chair`, `Custom` | Which load cell / calibration to use (see §6)      |
| **Mode**     | `Single Channel`, `Multi Channel`, `Dual Channel`               | How many force channels the file contains (see §4) |
| **Channel**  | `Left`, `Right`, `Bilateral`                                    | Which channel to analyse (multi/dual files)        |

**Left-hand buttons:** Load File, Filter, Select Segment, Compute Metrics, Export Results, Reset, Hard Reset.

**Left-hand options:** Multi (contraction picker), Show Target, Redo?, mV to V?

**Bottom-left fields:** Cut off (Hz), Samp Freq (Hz), CoV win

**Bottom-centre:** Left / Right calibration fields, Edit Calib, Flip

**Other:** Colour (change the window background), a GitHub link, the results table at the bottom, and the plot axes at the top.

Hovering over most controls shows a tooltip.

**Python version only:** a small toolbar sits above the plot for zooming and panning (the house icon restores the full view). The window can be resized and everything scales with it.

**Dropdown side effects**

- Choosing **MVC** forces Mode to *Multi Channel* and locks the Mode dropdown.
- Choosing the **Derby Chair** rig forces Mode to *Single Channel* and locks both the Mode and Channel dropdowns.
- Choosing **TRAP_multi** enables the **Multi** dropdown.

---

## 4. Loading data: Modes and file formats

forceGUI doesn't assume one file layout. A template is picked based on your dropdowns (`selectTemplate.m` / `forcegui/templates.py`) and a generic loader uses it to unpack the file (`loadData_generic.m` / `forcegui/loading.py`). If a file doesn't match what the template expects, you get an **"Invalid File"** alert listing your Mode / Rig / Analysis settings and the underlying error. The usual fix is to check those dropdowns.

Time is plotted in seconds. If the file has a `Time` variable it is zeroed to start at 0; otherwise the time axis is built from the sampling frequency.

### 4.0 Recommended file formats (start here)

The loaders accept many legacy layouts (described in 4.1 onwards). Both versions read the same files, so you don't need to convert anything to use the Python version. (The examples below are MATLAB code for saving a file. If your recording is a CSV or text file, see §4.6.) For **new recordings, save your `.mat` in one of the formats below**. There is no single layout that works for every Mode, because the Mode dropdown decides which variables are read, but every format follows the same rules:

**Rules for all files**

- Variables sit at the top level of the `.mat` (v7 or v7.3 both work). Anything extra is ignored.
- **Variable names:** every loader looks for the same common names, defined in one place, `forceAliases.m` / `forcegui/force_aliases.py`. Force = `Force`, `FORCE`, `force`, `Torque`, `torque`, `F`, `ref_signal`. Target = `Target`, `target`, `TARGET`, `requested`, `Desired`. Sampling rate = `SamplingFrequency`, `fs`, `Fs`, `fsamp`, `SampleRate`. If your variable has a different name (e.g. `myforce`), rename it or add the name to that file (edit the one for the version you run). The force names apply to Single Channel and Multi Channel files; MVC, Dual Channel and TRAP_multi expect the specific layouts described below.
- **Sampling rate:** if no rate variable is found, the app assumes 2000 Hz (2048 Hz for the Derby Chair). Dual Channel files must use `SamplingFrequency`.
- `Time` is optional. If absent, the time axis is built from the sampling frequency.
- Force should be the **raw** signal in the units your Rig calibration expects (see §6). Use Rig = `None` if it's already in Newtons.
- `Target` is optional. It is min–max rescaled to the force range (single channel), or multiplied by `mvc_value` (multi channel).
- Check your file with `whos -file myfile.mat` before loading.

**A. Single Channel** (Mode = Single Channel; Analysis = TRAP, MCON or RAMP)

```matlab
Force             = force;      % 1×N or N×1, raw
Target            = target;     % optional, N samples (resampled if the length differs)
SamplingFrequency = 2000;
save('P01_TRAP.mat', 'Force', 'Target', 'SamplingFrequency')
```

The same format is used for **RAMP** and for the **Derby Chair** (whose default rate is 2048 Hz if none is given).

**B. Multi Channel** (Mode = Multi Channel; Analysis = TRAP, MCON or RAMP). This is the format in the example below.

```matlab
Force             = [forceL; forceR; forceBi];   % channels × samples: row 1 = Left, 2 = Right, 3 = Bilateral
Target            = target;                      % 1×N, normalised target (fraction of MVC)
mvc_value         = mvc;                         % scalar MVC, same units as Force
SamplingFrequency = 2000;
save('P01_TRAP.mat', 'Force', 'Target', 'mvc_value', 'SamplingFrequency')
```

- Channels must be in **rows** (the loader transposes). Only rows 1–3 are used as force. In the lab's 7-row layout, rows 4–6 are the MVC-normalised versions of rows 1–3 (ignored) and row 7 is the target (used if there is no separate `Target` variable).
- If you only have Left and Right, make row 3 the sum (`forceL + forceR`).

**C. MVC** (Analysis = MVC)

```matlab
ForceBi = forceBi(:);   % Bilateral force
ForceL  = forceL(:);    % Left force
ForceR  = forceR(:);    % Right force
fsamp   = 2000;         % Sampling frequency (Hz)
```

`ForceBi`, `ForceL` and `ForceR` are saved as separate force vectors. If only one force channel is available, save it as `Force` instead.

**D. TRAP_multi** (several contractions in one trace; no target)

```matlab
Ch1.values   = force;       % N×1 or 1×N
Ch1.interval = 1/2000;      % seconds per sample
```

Any variable named `Ch<number>` with these two fields works (the first match is used).

### 4.1 Single Channel

Handled by `template_single.m` / `template_single()`. Accepted layouts:

- Named variables: any of the accepted names in the aliases file (`Force`, `FORCE`, `force`, `Torque`, `F`, `ref_signal`, ...), optionally with a target (`Target`, `target`, `requested`, `Desired`), `Acq` and `Perf`.
- A `Data` cell whose first element is a matrix with columns: **1 = Force, 2 = Acq, 3 = Perf, 4 = Target**. A 2-column matrix is read as Force + Target, and 1 column as Force only.
- Sampling frequency comes from any of the names in the aliases file (`SamplingFrequency`, `fs`, `fsamp`, ...), otherwise **defaults to 2000 Hz**.
- **Target scaling:** if a target exists it is automatically min–max rescaled to the range of the raw force trace (`scaleTarget.m` / `scale_target()`). So the target is a shape-matched reference, not an independently calibrated one.

Special cases: **RAMP** files (`template_ramp.m` / `template_ramp()`) and **Derby Chair + TRAP** files (`template_derby.m` / `template_derby()`) use the same accepted names. The Derby Chair also falls back to column 66 of a legacy `Data` block, and defaults to **2048 Hz** if no rate is given. If no force variable is found, the loader reports which names it looked for.

### 4.2 Multi Channel

Handled by `template_multi.m` / `template_multi()`. Left, Right and Bilateral force channels in one file.

- **New format:** a `Force` matrix (channels × samples); channels 1–3 are L, R, Bilateral. The target is taken from `Target` or channel 7, and multiplied by `mvc_value`. If there is no `mvc_value`, the target is min–max rescaled to each force channel instead.
- **Legacy format:** a `Data` block with a `Description` list; columns 1–3 are force L/R/Bi, and the target is detected from channels whose description contains "requested" and that actually vary.
- When loading, a figure pops up plotting every channel, for sanity-checking.

### 4.3 Dual Channel

Handled by `template_dual.m` / `template_dual()`, for files with only two channels (L and R; built for the canapi data). Detects the channel count from the number of `AUX` entries in `Description`. There's no target. Choosing *Bilateral* will tell you to select Left or Right instead, unless the file has three AUX channels.

### 4.4 TRAP_multi (several contractions in one long recording)

Handled by `template_multiContract.m` / `template_multi_contract()`. Needs either a `Data` cell (col 1 = force, col 4 = target) or channel structs named `Ch<number>` with `.values` and `.interval`. The loader **finds contractions automatically**:

1. Low-pass at 20 Hz.
2. Anything above 20% of max force, sustained for ≥5 s, counts as a plateau.
3. Each contraction is extended outward until force drops below 10% of max, plus 1.5 s padding either side (so you can draw the ramps).

Two diagnostic figures open (all contractions overlaid, and the whole filtered trace).

**Optional labels:** put a `contractionLabels.txt` in the same folder as the `.mat` (one label per line, same count as detected contractions). Otherwise they're numbered. The **Multi** dropdown then lists `Con 1  <label>`, etc.

### 4.5 MVC (maximum voluntary contraction)

Handled by `template_mvc.m` / `template_mvc()`. Reads `ForceL` and `ForceR` (plus `ForceBi`, or L + R if absent). Legacy files may instead have `signal_mvc.auxiliary` (row 1 = bilateral, 2 = left, 3 = right; a single-row file is used for all three) or a single `Force` channel, used for all three. The sampling rate comes from `fsamp`, then `signal_mvc.fsamp`, then any of the other names in the aliases file (§4.0), otherwise 2000 Hz.

### 4.6 Converting CSV or text files to `.mat`

forceGUI loads `.mat` files only. For a recording saved as text (comma, tab, semicolon or space separated), a standalone Python tool (not part of the GUI) makes a `.mat` for Single Channel or Multi Channel analysis, including MVC. It needs uv (§1A) but no MATLAB, and the file it writes opens in either version.

```
# single channel
uv run forcegui-convert recording.csv --force Force --target Target --fs 2000

# multi channel (Left and Right)
uv run forcegui-convert recording.csv --left L --right R --target Target --fs 2000
```

| Option | Meaning |
| --- | --- |
| `--force` | Single channel: force column, as its name in the header line or its number counting from 1 |
| `--left`, `--right` | Multi channel: the two force columns (use instead of `--force`) |
| `--bilateral` | Multi channel: bilateral column (default: Left + Right) |
| `--fs` | Sampling frequency in Hz (required; it is not guessed from a time column) |
| `--target` | Target column (needed for MCON and for Multi Channel mode) |
| `--mvc` | Multi channel: MVC value, in the same units as force. Use it only if the target is a fraction of MVC |
| `--skip-rows N` | Ignore N lines of notes at the top of the file |
| `--output` | Output file (default: the input name with `.mat`, in the same folder) |
| `--overwrite` | Replace an existing output file (otherwise the tool stops) |

A single-channel file holds `Force` and `Target` (if given), in format A (§4.0). A multi-channel file holds `ForceL`, `ForceR` and `ForceBi` (format C, for MVC) and, if there is a target, `Force` (3 × samples) and `Target` (format B), so one file works for both. Without `--mvc`, Multi Channel mode min–max rescales the target to each channel. Both kinds hold the sampling rate as `SamplingFrequency` and `fsamp`.

Values are copied as they are, so choose the Rig to match their units (§6). Any other columns, including time, are left out.

Limits: the Dual Channel and TRAP_multi layouts are not supported, decimals must use a point (`1.5`, not `1,5`), and Excel `.xlsx` files must be saved as CSV first.

**From your own Python script**, `scipy.io.savemat` does the same job:

```python
from scipy.io import savemat

savemat("P01_TRAP.mat", {"Force": force, "SamplingFrequency": 2000.0})
```

---

## 5. Analysis types

| Analysis       | Use it for                                                               | Needs segmenting?    | Output                                                 |
| -------------- | ------------------------------------------------------------------------ | -------------------- | ------------------------------------------------------ |
| **TRAP**       | Trapezoid contraction (ramp up, hold, ramp down): steadiness of the hold | Yes                  | Steadiness/complexity/spectral metrics + ramp metrics  |
| **TRAP_multi** | Several trapezoids in one recording                                      | Yes, per contraction | Same as TRAP, one contraction at a time                |
| **MCON**       | Matched-contraction / tracking a target                                  | Yes                  | Tracking-error metrics (lag, corr, AUC) + ramp metrics |
| **RAMP**       | Ramp-only analyses                                                       | Yes                  | Ramp metrics only                                      |
| **MVC**        | Maximal effort                                                           | No                   | Peak force                                             |

---

## 6. Calibration / Filter

The **Filter** button first converts raw voltages into Newtons using the Rig setting. Values live in `defaultCalibration.m` (MATLAB) or `forcegui/default_calibration.py` (Python). The two files are **independent**: if you change calibration values in one, make the same change in the other if you use both.

**Edit Calib** opens the file. In MATLAB this uses `winopen`, so it is Windows only (on other systems open the file manually). In Python it works on Windows, macOS and Linux, and the file is re-read every time you press Filter: change a value, save, press Filter again, no restart needed.

| Rig                   | Conversion                                                           |
| --------------------- | -------------------------------------------------------------------- |
| **None**              | No conversion (bilateral = L + R summed)                             |
| **Ankle**             | `((raw − b) / M) × 9.81` (linear regression, M and b per side)       |
| **Hand / Knee / Arm** | `raw × scale × 9.81` (scale per side)                                |
| **Derby Chair**       | `raw × scale` (one scale, no 9.81)                                   |
| **Custom**            | `raw × scale × 9.81`, scale must be typed into the Left/Right fields |

**Overriding the scale from the GUI:** for Hand/Knee/Arm, type a number into **Left** and/or **Right**; leave **0** to keep the default from the calibration file. Ankle and Derby Chair always use the file values and ignore the fields. For *Custom*, the field(s) needed for your selected channel must be non-zero or you'll get a "Missing Calibration" alert.

**Important:** in MCON analysis on the normal rigs, the signal is **not** calibrated (it's passed through as-is). Calibration is applied for TRAP, RAMP, MVC, and for the Derby Chair.

**TRAP_multi:** Filter also applies the calibration here. Set Rig, Channel (**Left or Right only**; Bilateral is not supported) and any Left/Right value, then press **Filter**. You can change the value and press Filter again at any time: it always recalibrates from a saved raw copy of each contraction, so calibrations never compound. If you have already drawn segments or computed metrics, press Reset and recompute afterwards. Segment detection at load time runs on the uncalibrated trace. Rig `None` leaves the data as it is.

---

## 7. Filtering and baseline

After calibration, **Filter** applies:

1. **Baseline subtraction** (TRAP/RAMP): subtract the mean of the first 0.5 s from the force (and target). *Not* applied for MCON (it would alter the tracking error) or MVC (people sometimes start pushing before the recording begins, so only the peak matters).
2. **Low-pass filter**: 5th-order Butterworth, zero-phase (`filtfilt`), via `lpbutter.m` / `forcegui/filtering.py`. The cutoff is the **Cut off (Hz)** field (default **20 Hz**). A cutoff ≥ Nyquist disables filtering; a cutoff ≤ 0 zeros the signal.

**Sampling frequency:** the file's own value is used unless you type something non-zero into **Samp Freq (Hz)**.

Note: TRAP_multi uses a fixed 20 Hz filter applied at load time, so the Cut off field is ignored. Its Filter button only applies the calibration (§6).

Tick/untick **Show Target** to toggle the target line (only works if a target exists).

---

## 8. Selecting segments

Click **Select Segment** and follow the prompts. In the Python version, press **OK** on each prompt, then drag the rectangle with the left mouse button (it is accepted when you release the button; zoom/pan mode is switched off for you).

1. **"Draw rectangle for UP RAMP"**: drag a rectangle over the up-ramp, from its bottom to where it reaches the plateau. Only the horizontal extent matters. The segment turns green.
2. **"Draw rectangle for DOWN RAMP"**: same for the down-ramp, from where it leaves the plateau to the bottom. It turns blue.
3. The **plateau** (magenta) is automatically everything between the two rectangles (from the end of the up-ramp to the start of the down-ramp).

If the ramps overlap (no plateau), you'll get a "Segment Error" and need to redo it. Rectangles are clamped to the trace edges. In Multi Channel mode, switching the Channel dropdown re-filters and **reuses your existing segments**, so you can compare L/R/Bilateral without redrawing.

---

## 9. Metrics

Press **Compute Metrics**. If results are already in the table you must press **Reset** first.

### 9.1 TRAP metrics (computed on the plateau)

| Column                                                | Meaning                                                                                                                                                                                    |
| ----------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `SteadyMean`, `SteadySTD`, `SteadyCoV`                | Mean, SD and coefficient of variation (SD/mean × 100) over the whole plateau                                                                                                               |
| `CoV2s`, `CoV5s` (+ `Mean…`, `STD…`)                  | Statistics for the **steadiest window**: the window of that length with the lowest CoV (a sliding search over the plateau)                                                                 |
| `WorstCoV2s`, `WorstCoV5s`,`CoVratio2s`, `CoVratio5s` | Highest CoV of any sliding window of that length on the plateau (the least steady window). Best CoV / worst CoV for that window length (0–1; closer to 1 means more consistent steadiness) |
| `ScaledCoV`                                           | CoV after min–max scaling the plateau to 0–1                                                                                                                                               |
| `CoVminus1`                                           | CoV excluding the first second of the plateau                                                                                                                                              |
| `MeanYank`, `RMSYank`                                 | Mean absolute and RMS of the derivative of force (N/s), i.e. how jerky the force is                                                                                                        |
| `ApEn`, `SampEn`                                      | Approximate / sample entropy (m = 2, r = 0.1 × SD) on the plateau **downsampled by 20**                                                                                                    |
| `DFA57`                                               | Detrended fluctuation analysis scaling exponent using 57 log-spaced box sizes (4 samples up to N/4), on the downsampled signal                                                             |
| `MinForce`, `MaxForce`                                | Range of the plateau                                                                                                                                                                       |

**Custom CoV windows:** the **CoV win** field takes a list of window lengths in seconds, e.g. `5 2` (the default if blank) or `10 3`. Column names follow the length (`CoV10s`, `Mean10s`, `STD10s`). `WorstCoV…` and `CoVratio…` columns follow the same naming (e.g. `WorstCoV10s`, `CoVratio10s`). A window longer than the plateau gives NaN. In MATLAB use whole numbers: a fractional window such as `2.5` produces an invalid field name and an error. The Python version accepts fractions.

**Spectral bands** (also computed for TRAP): the plateau is taken from the unfiltered force (before the Cut off filter, which would remove most of the 15–30 Hz band), low-passed at 35 Hz, mean-removed, then Welch's method (1 s Hann window, 50% overlap) gives:

| Band   | Range    |
| ------ | -------- |
| Low    | 1-5 Hz   |
| Medium | 5-15 Hz  |
| High   | 15-30 Hz |

You get absolute band power (`PSD_Low`, `PSD_Mid`, `PSD_High`, in N²), `PSD_Total`, and relative power in % (`PSD_Low_Rel`, `PSD_Mid_Rel`, `PSD_High_Rel`). A figure shows the filtered force on top and a high-resolution time–frequency spectrogram below with band boundaries marked.

### 9.2 Ramp metrics (computed for TRAP, MCON and RAMP)

For each ramp, a straight line is fitted and the residuals measured: how wobbly is the force around a perfectly linear ramp?

| Column                           | Meaning                                                           |
| -------------------------------- | ----------------------------------------------------------------- |
| `Up_SD`, `Down_SD`               | SD of residuals from the linear fit                               |
| `Up_RMSE`, `Down_RMSE`           | RMSE of those residuals                                           |
| `Up_RMSE_Norm`, `Down_RMSE_Norm` | RMSE divided by the ramp's range (fraction of the ramp amplitude) |

A figure shows each ramp, its fit, and the residuals (titled with the normalised RMSE as a percentage).

### 9.3 MCON metrics (tracking a target; plateau)

| Column    | Meaning                                                                                                                                       |
| --------- | --------------------------------------------------------------------------------------------------------------------------------------------- |
| `Lag`     | Lag of peak cross-correlation between the mean-removed target and force, **in samples** (divide by fs for seconds). Check the sign convention on your own data |
| `Corr`    | Pearson correlation between force and target                                                                                                  |
| `AUC`     | Area under the absolute error curve (trapezoidal integral of \|force − target\|)                                                              |
| `NormAUC` | `AUC` divided by the number of samples                                                                                                        |

### 9.4 Left/Right coupling (Multi Channel mode, TRAP and MCON)

When Mode is *Multi Channel*, the raw left and right traces over the plateau are filtered (same cutoff) and compared:

- `LRcorr`: correlation between left and right

### 9.5 MVC

No segments needed. Press Filter, then Compute Metrics.

- **Single/other channel:** `MVC` = peak of the filtered trace.
- **Multi Channel + Bilateral:** `MVC_Bilat` = peak of the calibrated, filtered bilateral force (L + R); `MVC_L` and `MVC_R` are the left and right values **at the same instant** as the bilateral peak (not their own separate peaks). The Command Window (MATLAB) or terminal (Python) prints each channel's own peaks alongside, for debugging.

Run **Filter** first for the bilateral case, because it sets the calibration used here.

### 9.6 TRAP_multi workflow

1. Load the file and pick a contraction in **Multi**. Its trace is plotted.
2. If your data needs calibrating, set Rig, Channel (Left or Right) and any Left/Right value, then press **Filter** (§6).
3. Select Segment (up-ramp, down-ramp), then Compute Metrics.
4. Export, then move to the next contraction.

Results are stored per contraction, and **Reset** clears only the current contraction's segments and results.

---

## 10. Exporting

**Export Results** saves two files in the *same folder as the loaded file*, without overwriting anything (a timestamp is added):

- `<name>_<yyyyMMdd_HHmmss>_forceresults.csv`: the metrics table. Columns are ordered `Code, SteadyMean, SteadySTD, SteadyCoV, CoV2s, CoV5s, CoVminus1, MeanYank, RMSYank, ApEn, SampEn, DFA57, MinForce, MaxForce, Mean/STD windows, Up/Down ramp metrics`, followed by any remaining columns (worst-window CoV and CoV ratios, spectral bands, LR coupling, etc.).
- `<name>_<timestamp>_fullstate.mat`: everything needed to reproduce the analysis (data, filtered traces, segments, metrics, results).

TRAP_multi adds `_con<N>_<label>` to the name, one file per contraction. Redo exports add `_redo`.

File names and CSV columns are the same in both versions. The Python version writes numbers to 15 significant digits, so the last digits of a CSV may look different from MATLAB's.

---

## 11. Redo: reprocessing a saved analysis

Tick **Redo?** *before* loading, then load a `*_fullstate.mat` from a previous export. The app restores the data, filtered signal and segments, skips Filter and Select Segment, and enables **Compute Metrics** directly. Useful for recomputing metrics after a code update, or changing the **CoV win**, without re-drawing segments. Keep the Mode / Channel / Analysis dropdowns the same as the original run. Exports carry a `_redo` suffix.

**TRAP_multi:** a fullstate file records which contraction it was exported from (`CurrentContraction`), and Redo reopens that one. Files exported before this was added open at contraction 1, so a Redo of any other contraction from such a file mixes up its segments: load the raw file again and re-export instead.

**Between versions:** the Python version can Redo a fullstate file saved by MATLAB. Python writes the same variable names so that MATLAB can read its files back.

---

## 12. Utility controls

| Control            | What it does                                                                                                                                                                                                                                                                               |
| ------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **Reset**          | Soft reset: clears segments, results and the table so you can re-draw. Keeps the file loaded.                                                                                                                                                                                              |
| **Hard Reset**     | Clears everything. You must load a file again. (Load File does this automatically.)                                                                                                                                                                                                        |
| **Flip**           | Inverts the trace (`−force`, then shifts the minimum to 0) for signals recorded upside-down. The target is shifted too. Press **Filter** again afterwards. Pressing Flip twice undoes it.                                                                                                  |
| **mV to V?**       | Divides all loaded numeric traces by 1000 (unticking multiplies back). It acts on the data loaded *at the moment you toggle it*, so tick it after loading each file, and untick/re-tick if you load a new file while it's still ticked. In TRAP_multi it works in the Python version only. |
| **Samp Freq (Hz)** | Override sampling frequency (0 = use the file's).                                                                                                                                                                                                                                          |
| **Colour**         | Pick the window background colour.                                                                                                                                                                                                                                                         |

---

## 13. Combining results across participants

A standalone tool (not part of the GUI) that stitches the exported CSVs together.

**Python:**

```
uv run forcegui-combine --mode TRAP path/to/results_folder
```

`--mode` is `TRAP`, `MCON` or `RAMP` (default `TRAP`). Leave out the folder to get a folder picker.

**MATLAB:** open `combineMatFileResults.m`, set `thisMode = 'TRAP';` (or `'MCON'`, `'RAMP'`), run it and choose the folder of exported results.

Both read every `*_forceresults*.csv`, keep only the columns expected for that mode (`modeCols` in MATLAB, `MODE_COLUMNS` in `forcegui/combine_results.py`), and write `combined_<mode>_<timestamp>.csv` to the same folder.

Files missing any expected column are **skipped and listed** at the end. Extra columns (for example the PSD band columns) are dropped, so edit the column list if you want them. The `MCON` list includes the left/right coupling columns, so single-channel MCON exports will be skipped. The `TRAP` list includes `WorstCoV5s`, `WorstCoV2s`, `CoVratio5s` and `CoVratio2s`, so exports made before these metrics were added, or with other CoV windows, will be skipped.

---

## 14. Python vs MATLAB: differences and validation

**Behaviour that differs in the Python version**

- Pop-up messages wait for you to press **OK** before anything else happens.
- The plot has a zoom/pan toolbar.
- **Edit Calib** works on all operating systems, and opens `default_calibration.py`.
- The combine tool is a command rather than a script you edit.
- These cases fail or misbehave in MATLAB and are fixed in Python: fractional **CoV win** values; **mV to V?** in TRAP_multi; Reset followed by recompute in TRAP_multi; Dual Channel with Channel = Bilateral; changing the Channel dropdown on a single-channel file.

**Which results have been compared with MATLAB**

The test suite runs example recordings through the Python app, using the segments saved by MATLAB, and compares the exported numbers. Single-channel TRAP and RAMP, multi-channel TRAP and MCON (including a legacy-format file) and TRAP_multi agree. ApEn and SampEn agree slightly less tightly than the other metrics (differences of about 1 in 100,000), because they are sensitive to tiny rounding differences in the filtered signal.

---

## 15. Quick-start recipes

The steps are the same in both versions; start the app with `uv run forcegui` (Python) or `forceGUI` (MATLAB).

**A. Single-channel ankle TRAP**

1. Analysis = `TRAP`, Rig = `Ankle`, Mode = `Single Channel`.
2. Load File → Filter (cutoff 20 Hz) → Select Segment (up, then down ramp) → Compute Metrics → Export Results.

**B. Bilateral TRAP with left/right coupling**

1. Analysis = `TRAP`, Rig = `Knee` (type L/R scales if needed), Mode = `Multi Channel`, Channel = `Bilateral`.
2. Load → Filter → Select Segment → Compute. The table includes `LRcorr`. Switch Channel to Left or Right to get per-limb metrics from the same segments.

**C. Bilateral MVC**

1. Analysis = `MVC` (Mode locks to Multi Channel), Channel = `Bilateral`, pick your Rig.
2. Load → Filter → Compute Metrics → Export.

**D. Many contractions in one recording**

1. Analysis = `TRAP_multi`. Optionally add `contractionLabels.txt` to the data folder.
2. Load, then for each contraction in **Multi**: Select Segment → Compute → Export.

---

## 16. Troubleshooting

| Symptom                                                                    | Likely cause / fix                                                                                 |
| -------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------- |
| "Invalid File" alert                                                       | Dropdowns don't match the file. Check Analysis, Mode, Rig.                                         |
| "You must filter the signals before selecting a segment"                   | Press Filter first.                                                                                |
| "Results already exist. Press Reset…"                                      | Press Reset, then recompute.                                                                       |
| "Ramp segments overlap"                                                    | Redraw with the down-ramp rectangle starting after the up-ramp ends.                               |
| "Custom rig requires a Left/Right value"                                   | Enter the scale in the Left/Right fields.                                                          |
| Wrong units or huge values                                                 | Check the Rig and the Left/Right overrides; for mV data try *mV to V?*.                            |
| Error with a custom CoV window                                             | Use whole-number seconds, e.g. `10 3`.                                                             |
| "No force variable found. Looked for: …"                                   | Your force variable has a different name. Rename it, or add the name to the aliases file (§4.0).   |
| "Force is a NxM matrix. For multi-channel files set Mode = Multi Channel." | A multi-channel file was loaded in Single Channel mode. Change Mode and reload.                    |
| Edit Calib does nothing (MATLAB)                                           | `winopen` is Windows only; open `defaultCalibration.m` manually.                                   |
| Entropy/CoV step is slow                                                   | Long plateaus make the sliding CoV window search and pairwise-distance entropy calculations heavy. |

**Python version**

| Symptom                                                         | Likely cause / fix                                                                                             |
| --------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------- |
| `uv` is not recognised / command not found                      | Open a new terminal after installing uv. If it still fails, follow the uv install page (§1A).                  |
| "No `pyproject.toml` found" or `forcegui` not found             | You are in the wrong folder. `cd` into the forceGUI folder first.                                              |
| Python is blocked on Windows ("Application Control policy")     | Windows Smart App Control is blocking it. Check Windows Security → App & browser control, or ask your IT team. |
| `DLL load failed` when importing PySide6                        | The Qt install is broken. Run `uv sync --reinstall-package pyside6-essentials --reinstall-package shiboken6`.  |
| Window does not open on Linux (`xcb` plugin error)              | Install the missing system library, usually `libxcb-cursor0`.                                                  |
| An error appears in the terminal and nothing happens in the app | Copy the whole error message from the terminal into a GitHub issue, with the dropdown settings you used.       |
| Something is badly broken after an update                       | Delete the `.venv` folder and run `uv run forcegui` again.                                                     |

---

## 17. Editing the Python code

The Python code is deliberately plain, and follows the MATLAB structure: each button has a function in `forcegui/app.py` named after the MATLAB callback (`LoadFileButtonPushed` is `load_file_button_pushed`), and the app's stored variables have the same names (`app.PerfFilt` is `self.PerfFilt`).

| To change...                          | Edit                                                    |
| ------------------------------------- | ------------------------------------------------------- |
| Calibration values                    | `forcegui/default_calibration.py`                       |
| Accepted variable names               | `forcegui/force_aliases.py`                             |
| Position or text of a button or field | `forcegui/gui_layout.py`                                |
| What a button does                    | `forcegui/app.py`                                       |
| How a type of file is read            | `forcegui/templates.py`                                 |
| A metric                              | `forcegui/metrics.py` (and `results.py` for the column) |

Save, close the app and run `uv run forcegui` again (calibration values are the one thing re-read without a restart).

Two things to watch if you are used to MATLAB:

- Python counts from 0 and MATLAB from 1. Segment boundaries are still stored as MATLAB-style sample numbers (starting at 1, both ends included) so that fullstate files match; use `take(signal, first, last)` to cut them out.
- Some Python functions behave differently from the MATLAB function of the same name (`std`, `round`, `filtfilt`, `hanning`). Use the versions in `forcegui/matlab_compat.py`.

---

## 18. Repository map

| Purpose                       | MATLAB (`matlab/`)                                                                                                                        | Python (`forcegui/`)          |
| ----------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------- |
| App and callbacks             | `forceGUI.mlapp`                                                                                                                          | `app.py`                      |
| Window layout                 | `forceGUI.mlapp`                                                                                                                          | `gui_layout.py`, `widgets.py` |
| Template choice and templates | `selectTemplate.m`, `template_single/ramp/derby/multi/dual/multiContract/mvc.m`                                                           | `templates.py`                |
| Loading and Redo              | `loadData_generic.m`, `loadData_redo.m`, `loadContractionLabels.m`, `getTimeAxis.m`, `getTargetOrEmpty.m`, `scaleTarget.m`, `pickField.m` | `loading.py`, `matfile.py`    |
| Accepted variable names       | `forceAliases.m`                                                                                                                          | `force_aliases.py`            |
| Calibration values            | `defaultCalibration.m`                                                                                                                    | `default_calibration.py`      |
| Calibration                   | `calibrateTRAP.m` (also RAMP/MVC), `calibrateDerby.m`                                                                                     | `calibration.py`              |
| Filter                        | `lpbutter.m`                                                                                                                              | `filtering.py`                |
| Metrics                       | `computeTRAP.m`, `computeMetrics.m` (MCON), `computeRampStuff.m`, `computeBilateralMVC.m`                                                 | `metrics.py`                  |
| Entropy and DFA               | `FastApEn.m`, `FastSampEn.m`, `calc_entropy.m`, `DFA.m`                                                                                   | `complexity.py`               |
| Spectral bands                | `computeSpectralBands.m`, `extractUnfilteredPlateau.m`                                                                                    | `spectral.py`                 |
| Pop-up figures                | `plotBandsTFS.m` and inside the functions above                                                                                           | `figures.py`                  |
| Results and CSV               | `buildTRAPResultsStruct.m`, `buildResultsStruct.m`, `buildRampResultsStruct.m`                                                            | `results.py`                  |
| Combine CSVs                  | `combineMatFileResults.m`                                                                                                                 | `combine_results.py`          |
| Convert text files to `.mat`  | (none)                                                                                                                                    | `convert_to_mat.py`           |
| MATLAB-matching helpers       | (built into MATLAB)                                                                                                                       | `matlab_compat.py`            |

Older MATLAB functions that the app no longer uses are kept in `matlab/legacy/`. The example data are in `data/`, the tests in `tests/` and the documentation website in `docs/`.

**Licence:** GNU GPL v3 (see `LICENSE`).
