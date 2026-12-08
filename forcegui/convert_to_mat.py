"""
Convert a text recording (CSV, tab, semicolon or space separated) into a
.mat file that forceGUI and MATLAB can open.

This is a standalone tool, not part of the GUI.

Usage (from the forceGUI folder):
    Single channel:
    uv run forcegui-convert recording.csv --force Force --fs 2000
    uv run forcegui-convert recording.txt --force 2 --target 3 --fs 2048

    Multi channel (Left and Right):
    uv run forcegui-convert recording.csv --left L --right R --target Target --fs 2000

--force, --left, --right, --bilateral and --target take a column name (from the
header line) or a column number, counting from 1 as in MATLAB. Use --skip-rows N
if the file has N lines of notes above the header or data.

The .mat file is written next to the input, with the same name. Force values are
raw (no calibration or filtering). A single-channel file holds:
    Force              the force column
    Target             the target column (only if --target is given)
    SamplingFrequency  the value of --fs
    fsamp              the same value (older versions of MVC analysis read only this)

A multi-channel file holds:
    ForceL, ForceR, ForceBi   read by MVC analysis (ForceBi = Left + Right
                              unless --bilateral is given)
    Force, Target             3 x samples (Left, Right, Bilateral) and the
                              target, read by Multi Channel mode. Both are
                              left out if there is no --target
    mvc_value                 the value of --mvc, if given
    SamplingFrequency, fsamp  as above
"""

import argparse
import csv
import os
import sys

import numpy as np

from forcegui.matfile import save_mat


def is_number(text):
    try:
        float(text)
    except ValueError:
        return False
    return True


def read_table(path, skip_rows=0):
    """Read a text table. Returns (header, rows):
    header is a list of column names, or None if the file has no header line;
    rows is a list of (line number, list of cells)."""
    # utf-8-sig drops the invisible mark Excel puts at the start of CSV files
    with open(path, "r", newline="", encoding="utf-8-sig") as f:
        lines = f.read().splitlines()

    numbered = []
    for number, line in enumerate(lines, start=1):
        if number > skip_rows and line.strip() != "":
            numbered.append((number, line))
    if len(numbered) == 0:
        raise ValueError("The file has no data")

    # Work out the separator from the first line
    first_line = numbered[0][1]
    separator = None   # None = any run of spaces
    for candidate in ["\t", ";", ","]:
        if candidate in first_line:
            separator = candidate
            break

    rows = []
    for number, line in numbered:
        if separator is None:
            cells = line.split()
        else:
            cells = next(csv.reader([line], delimiter=separator))
        rows.append((number, [cell.strip() for cell in cells]))

    # A first line containing any text (not just numbers) is a header
    first_cells = rows[0][1]
    header = None
    if any(cell != "" and not is_number(cell) for cell in first_cells):
        header = first_cells
        rows = rows[1:]
    if len(rows) == 0:
        raise ValueError("The file has a header line but no data")

    return header, rows


def find_column(header, wanted, n_columns):
    """Turn a column name or a 1-based column number into a Python index."""
    if header is not None and wanted in header:
        return header.index(wanted)
    if wanted.isdigit() and 1 <= int(wanted) <= n_columns:
        return int(wanted) - 1

    if header is None:
        available = f"the file has no header, so use a number from 1 to {n_columns}"
    else:
        available = "columns are: " + ", ".join(header)
    raise ValueError(f"No column '{wanted}' ({available})")


def read_column(rows, index, n_columns):
    """One column as an array of numbers."""
    values = []
    for number, cells in rows:
        if len(cells) != n_columns:
            raise ValueError(f"Line {number} has {len(cells)} columns, expected {n_columns}")
        if not is_number(cells[index]):
            raise ValueError(f"Line {number}: '{cells[index]}' is not a number "
                             f"(decimals must use a point, e.g. 1.5)")
        values.append(float(cells[index]))
    return np.array(values)


def convert_to_mat(input_path, force_column, fs, target_column=None,
                   output_path=None, skip_rows=0, overwrite=False,
                   left_column=None, right_column=None, bilateral_column=None,
                   mvc=None):
    """Convert one text file to .mat. Returns the output path.

    Give either force_column (single channel) or left_column and right_column
    (multi channel), with force_column=None."""
    if not fs > 0:
        raise ValueError("The sampling frequency must be greater than 0")

    multi = (left_column is not None or right_column is not None
             or bilateral_column is not None)
    if multi and force_column is not None:
        raise ValueError("Use either --force, or --left and --right, not both")
    if multi and (left_column is None or right_column is None):
        raise ValueError("Multi channel needs both --left and --right")
    if not multi and force_column is None:
        raise ValueError("Give --force, or --left and --right")
    if mvc is not None:
        if not multi or target_column is None:
            raise ValueError("--mvc is only used with --left, --right and --target")
        if not mvc > 0:
            raise ValueError("--mvc must be greater than 0")

    if output_path is None:
        output_path = os.path.splitext(input_path)[0] + ".mat"
    elif not output_path.lower().endswith(".mat"):
        output_path = output_path + ".mat"
    if os.path.exists(output_path) and not overwrite:
        raise FileExistsError(f"{output_path} already exists (use --overwrite to replace it)")

    header, rows = read_table(input_path, skip_rows)
    if header is None:
        n_columns = len(rows[0][1])
    else:
        n_columns = len(header)

    def get_column(wanted):
        return read_column(rows, find_column(header, wanted, n_columns), n_columns)

    variables = {}
    target = None
    if target_column is not None:
        target = get_column(target_column)

    if multi:
        left = get_column(left_column)
        right = get_column(right_column)
        if bilateral_column is None:
            bilateral = left + right
        else:
            bilateral = get_column(bilateral_column)

        variables["ForceL"] = left
        variables["ForceR"] = right
        variables["ForceBi"] = bilateral
        channels = {"Left": left, "Right": right, "Bilateral": bilateral}
        # Multi Channel mode needs a target, so only write its variables with one
        if target is not None:
            variables["Force"] = np.vstack([left, right, bilateral])
            variables["Target"] = target
        if mvc is not None:
            variables["mvc_value"] = float(mvc)
    else:
        variables["Force"] = get_column(force_column)
        channels = {"Force": variables["Force"]}
        if target is not None:
            variables["Target"] = target

    variables["SamplingFrequency"] = float(fs)
    variables["fsamp"] = float(fs)

    save_mat(output_path, variables)

    n_samples = len(rows)
    print(f"Saved: {output_path}")
    print(f"  {n_samples} samples, {n_samples / fs:.2f} s at {fs:g} Hz")
    for name, values in channels.items():
        print(f"  {name} range: {np.nanmin(values):g} to {np.nanmax(values):g}")
        if np.any(~np.isfinite(values)):
            print(f"  Warning: {name} contains NaN or Inf values")
    if multi and target is None:
        print("  Note: no --target, so this file works for MVC analysis only")

    return output_path


def main():
    parser = argparse.ArgumentParser(
        description="Convert a CSV or text recording to a forceGUI .mat file.")
    parser.add_argument("input", help="The CSV or text file to convert")
    parser.add_argument("--force", default=None,
                        help="Single channel: force column, name or number (from 1)")
    parser.add_argument("--left", default=None, help="Multi channel: left force column")
    parser.add_argument("--right", default=None, help="Multi channel: right force column")
    parser.add_argument("--bilateral", default=None,
                        help="Multi channel: bilateral column (default: left + right)")
    parser.add_argument("--mvc", default=None, type=float,
                        help="Multi channel: MVC value, if the target is a fraction of MVC")
    parser.add_argument("--fs", required=True, type=float, help="Sampling frequency in Hz")
    parser.add_argument("--target", default=None, help="Target column: name or number (optional)")
    parser.add_argument("--output", default=None,
                        help="Output .mat file (default: input name with .mat)")
    parser.add_argument("--skip-rows", default=0, type=int,
                        help="Number of lines to ignore at the top of the file")
    parser.add_argument("--overwrite", action="store_true",
                        help="Replace the output file if it already exists")
    args = parser.parse_args()

    try:
        convert_to_mat(args.input, args.force, args.fs, target_column=args.target,
                       output_path=args.output, skip_rows=args.skip_rows,
                       overwrite=args.overwrite, left_column=args.left,
                       right_column=args.right, bilateral_column=args.bilateral,
                       mvc=args.mvc)
    except (OSError, ValueError) as error:
        sys.exit(f"Error: {error}")


if __name__ == "__main__":
    main()
