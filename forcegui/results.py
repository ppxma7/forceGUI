"""
Turning metrics into result rows, and writing the CSV file.

MATLAB files: buildResultsStruct.m, buildRampResultsStruct.m,
              buildTRAPResultsStruct.m, and the export part of the app
              (ExportResultsButtonPushed)

A "result row" is a dict {column name: value}. Python dicts keep the order in
which keys were added, so the columns come out in the same order as MATLAB's
struct fields.
"""

import csv
import math

# Column order for the exported CSV ("custom ordering as per Nikki").
# Columns not listed here are added afterwards, in their original order.
EXPORT_COLUMN_ORDER = [
    "Code", "SteadyMean", "SteadySTD", "SteadyCoV", "CoV2s", "CoV5s",
    "CoVminus1", "MeanYank", "RMSYank", "ApEn", "SampEn", "DFA57", "MinForce", "MaxForce",
    "Mean2s", "Mean5s", "STD2s", "STD5s",
    "Up_SD", "Up_RMSE", "Up_RMSE_Norm", "Down_SD", "Down_RMSE", "Down_RMSE_Norm",
]


# ---------------------------------------------------------------------------
# MCON   (MATLAB: buildResultsStruct.m)
# ---------------------------------------------------------------------------
def build_results_struct(code, metrics):
    results = {}
    results["Code"] = code
    results["Lag"] = metrics["lag"]
    results["Corr"] = metrics["corr"]
    results["AUC"] = metrics["AUC"]
    results["NormAUC"] = metrics["normAUC"]

    if "LRlag" in metrics:
        results["LRlag"] = metrics["LRlag"]
        results["LRcorr"] = metrics["LRcorr"]

    return results


# ---------------------------------------------------------------------------
# Ramps   (MATLAB: buildRampResultsStruct.m)
# ---------------------------------------------------------------------------
def build_ramp_results_struct(code, M):
    """code = app.Code,  M = metrics from compute_ramp_stuff"""
    S = {}

    # Identifier
    S["Code"] = code

    # --- Up ramp metrics ---
    S["Up_SD"] = M["up"]["sd"]
    S["Up_RMSE"] = M["up"]["rmse"]
    S["Up_RMSE_Norm"] = M["up"]["rmse_norm"]

    # --- Down ramp metrics ---
    S["Down_SD"] = M["down"]["sd"]
    S["Down_RMSE"] = M["down"]["rmse"]
    S["Down_RMSE_Norm"] = M["down"]["rmse_norm"]

    # Printout (mirrors TRAP style)
    print("\nRamp Metrics:")
    print(f"  Up Ramp SD:        {S['Up_SD']:.4f}")
    print(f"  Up Ramp RMSE:      {S['Up_RMSE']:.4f}")
    print(f"  Up Ramp RMSE normalized:      {S['Up_RMSE_Norm']:.4f}")
    print(f"  Down Ramp SD:        {S['Down_SD']:.4f}")
    print(f"  Down Ramp RMSE:      {S['Down_RMSE']:.4f}")
    print(f"  Down Ramp RMSE normalized:        {S['Down_RMSE_Norm']:.4f}")

    return S


# ---------------------------------------------------------------------------
# TRAP   (MATLAB: buildTRAPResultsStruct.m)
# ---------------------------------------------------------------------------
def build_trap_results_struct(code, M):
    """code = app.Code,  M = metrics from compute_trap"""
    S = {}

    # Identifier
    S["Code"] = code

    # Steady-state metrics
    S["SteadyMean"] = M["steady_mean"]
    S["SteadySTD"] = M["steady_std"]
    S["SteadyCoV"] = M["steady_CoV"]

    print("\nTRAP Metrics:")

    # Lowest CoV windows: one set of columns per window length (CoV_5s, CoV_2s, ...)
    cov_tags = []
    for field_name in M.keys():
        if field_name.startswith("CoV_") and field_name != "CoV_minus1":
            tag = field_name[len("CoV_"):]   # e.g. '2s', '5s'
            cov_tags.append(tag)

    for tag in cov_tags:
        S[f"CoV{tag}"] = M[f"CoV_{tag}"]
        S[f"Mean{tag}"] = M[f"mean_{tag}"]
        S[f"STD{tag}"] = M[f"std_{tag}"]

        print(f"  CoV{tag}:      {M[f'CoV_{tag}']:.3f} %")
        print(f"  WorstCoV{tag}: {M[f'worstCoV_{tag}']:.3f} %")
        print(f"  CoVratio{tag}: {M[f'ratioCoV_{tag}']:.3f}")

    # Min-max scaled CoV
    S["ScaledCoV"] = M["ScaledCoV"]

    # CoV minus first 1 second
    S["CoVminus1"] = M["CoV_minus1"]

    # Yank metrics
    S["MeanYank"] = M["mean_yank"]
    S["RMSYank"] = M["RMS_yank"]

    # Complexity metrics
    S["ApEn"] = M["ApEn"]
    S["SampEn"] = M["SampEn"]
    S["DFA57"] = M["DFA57_alpha"]

    # Force range
    S["MinForce"] = M["minForce"]
    S["MaxForce"] = M["maxForce"]

    if "LRlag" in M:
        S["LRlag"] = M["LRlag"]
        S["LRcorr"] = M["LRcorr"]

    # New window metrics (added last so they appear at the end of the table)
    for tag in cov_tags:
        S[f"WorstCoV{tag}"] = M[f"worstCoV_{tag}"]
        S[f"CoVratio{tag}"] = M[f"ratioCoV_{tag}"]

    print(f"  SteadyMean: {M['steady_mean']:.3f}")
    print(f"  SteadySTD:  {M['steady_std']:.3f}")
    print(f"  SteadyCoV:  {M['steady_CoV']:.3f} %")
    print(f"  ScaledCoV:  {M['ScaledCoV']:.3f} %")
    print(f"  CoVminus1:  {M['CoV_minus1']:.3f} %")
    print(f"  MeanYank:   {M['mean_yank']:.3f}")
    print(f"  RMSYank:    {M['RMS_yank']:.3f}")
    print(f"  ApEn:       {M['ApEn']:.3f}")
    print(f"  SampEn:     {M['SampEn']:.3f}")
    print(f"  DFA57:      {M['DFA57_alpha']:.3f}")
    print(f"  MinForce:   {M['minForce']:.3f} N")
    print(f"  MaxForce:   {M['maxForce']:.3f} N")

    return S


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------
def order_columns_for_export(row):
    """Reorder a result row: first the columns in EXPORT_COLUMN_ORDER (if
    present), then every other column in its original order."""
    ordered = {}
    for column in EXPORT_COLUMN_ORDER:
        if column in row:
            ordered[column] = row[column]
    for column, value in row.items():
        if column not in ordered:
            ordered[column] = value
    return ordered


def format_csv_value(value):
    """Write numbers the way MATLAB's writetable does (15 significant digits)."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, (int, float)):
        if math.isnan(value):
            return "NaN"
        if math.isinf(value):
            if value > 0:
                return "Inf"
            return "-Inf"
        return f"{value:.15g}"
    if hasattr(value, "size") and value.size == 0:   # an empty numpy array ([] in MATLAB)
        return ""
    if hasattr(value, "item") and getattr(value, "size", 0) == 1:   # numpy number
        return format_csv_value(value.item())
    return str(value)


def write_results_csv(filepath, row):
    """Write one result row (a dict) as a CSV with a header line."""
    with open(filepath, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(list(row.keys()))
        writer.writerow([format_csv_value(value) for value in row.values()])
