"""
Combine the exported *_forceresults*.csv files from many participants into
one CSV.   (MATLAB: combineMatFileResults.m)

This is a standalone tool, not part of the GUI.

Usage (from the forceGUI folder):
    uv run forcegui-combine --mode TRAP
    uv run forcegui-combine --mode MCON  path/to/folder

If no folder is given, a folder picker opens.

Only the columns listed for the chosen mode in MODE_COLUMNS are kept (in
that order). Files missing any of those columns are skipped and listed at the
end. Edit MODE_COLUMNS if you want extra columns (e.g. the PSD bands).
"""

import argparse
import csv
import glob
import os
import sys
from datetime import datetime

MODE_COLUMNS = {
    "MCON": ["Code", "Lag", "Corr", "AUC", "NormAUC", "LRlag", "LRcorr",
             "Up_SD", "Up_RMSE", "Up_RMSE_Norm", "Down_SD", "Down_RMSE", "Down_RMSE_Norm"],
    "TRAP": ["Code", "SteadyMean", "SteadySTD", "SteadyCoV", "CoV5s", "CoV2s",
             "ScaledCoV", "CoVminus1", "MeanYank", "RMSYank", "ApEn", "SampEn", "DFA57",
             "MinForce", "MaxForce", "Up_SD", "Up_RMSE", "Up_RMSE_Norm", "Down_SD",
             "Down_RMSE", "Down_RMSE_Norm",
             "WorstCoV5s", "WorstCoV2s", "CoVratio5s", "CoVratio2s"],
    "RAMP": ["Code", "Up_SD", "Up_RMSE", "Up_RMSE_Norm", "Down_SD", "Down_RMSE", "Down_RMSE_Norm"],
}


def choose_folder():
    """Open a folder picker (MATLAB: uigetdir)."""
    from PySide6.QtWidgets import QApplication, QFileDialog
    qt_app = QApplication.instance()
    if qt_app is None:
        qt_app = QApplication(sys.argv)
    return QFileDialog.getExistingDirectory(None, "Select folder containing CSV files", os.getcwd())


def combine_results(mode, data_folder):
    """Combine all *_forceresults*.csv files in data_folder. Returns the output path."""
    expected_columns = MODE_COLUMNS[mode]

    csv_files = sorted(glob.glob(os.path.join(data_folder, "*_forceresults*.csv")))
    if len(csv_files) == 0:
        raise FileNotFoundError(f"No *_forceresults.csv files found in {data_folder}")
    print(f"Found {len(csv_files)} CSV files.")

    # ---------------- now combine ----------------
    combined_rows = []
    n_files_used = 0
    skipped = []

    for path in csv_files:
        file_name = os.path.basename(path)
        try:
            with open(path, "r", newline="", encoding="utf-8") as f:
                rows = list(csv.DictReader(f))
                file_columns = []
                if len(rows) > 0:
                    file_columns = list(rows[0].keys())

            # Check that the file has every column we expect
            missing = []
            for column in expected_columns:
                if column not in file_columns:
                    missing.append(column)
            if len(missing) > 0:
                print(f"Warning: Skipping {file_name} - missing columns: {', '.join(missing)}")
                skipped.append(file_name)
                continue

            # Keep only expected columns, in the correct order
            for row in rows:
                kept = []
                for column in expected_columns:
                    kept.append(row[column])
                combined_rows.append(kept)
            n_files_used = n_files_used + 1

        except Exception as error:
            print(f"Warning: Could not read {file_name}: {error}")
            skipped.append(file_name)

    if len(combined_rows) == 0:
        raise ValueError(f"No valid files could be combined for mode: {mode}")

    print(f"Combined {n_files_used} files, {len(combined_rows)} rows total.")

    # ---------------- now save ----------------
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_name = f"combined_{mode}_{timestamp}.csv"
    out_path = os.path.join(data_folder, out_name)

    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(expected_columns)
        writer.writerows(combined_rows)
    print(f"Saved: {out_path}")

    if len(skipped) > 0:
        print(f"\nSkipped {len(skipped)} file(s):")
        for file_name in skipped:
            print(file_name)

    return out_path


def main():
    parser = argparse.ArgumentParser(description="Combine forceGUI result CSV files.")
    parser.add_argument("--mode", default="TRAP", choices=list(MODE_COLUMNS.keys()),
                        help="Which analysis the results came from (default TRAP)")
    parser.add_argument("folder", nargs="?", default=None,
                        help="Folder with the *_forceresults*.csv files (default: ask)")
    args = parser.parse_args()

    folder = args.folder
    if folder is None:
        folder = choose_folder()
        if folder == "":
            sys.exit("No folder selected. Exiting.")

    combine_results(args.mode, folder)


if __name__ == "__main__":
    main()
