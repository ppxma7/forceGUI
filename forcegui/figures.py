"""
The extra pop-up figure windows that forceGUI opens.

In MATLAB these plots were written inside the calculation functions
(e.g. DFA.m opens a figure). Here they are collected in one file so the
calculation code stays easy to read; the calculation functions simply call
these at the same moment MATLAB would have opened the figure.

Matplotlib's "pyplot" is used for these windows (like MATLAB's figure()).
"""

import math

import matplotlib.pyplot as plt
import numpy as np


def show_figure(fig):
    """Show a pop-up figure without pausing the app (like MATLAB's figure).

    When there is no screen (for example when running the automated tests,
    which use matplotlib's "Agg" backend) the figure is just closed instead.
    """
    if plt.get_backend().lower() == "agg":
        plt.close(fig)
        return
    fig.show()


# ---------------------------------------------------------------------------
# Loading: Multi Channel sanity check   (MATLAB: template_multi.m)
# ---------------------------------------------------------------------------
def plot_all_channels(force_data):
    """One small plot per channel (column) of force_data, for sanity-checking."""
    n_channels = force_data.shape[1]

    # MATLAB used tiledlayout('flow'); a near-square grid does the same job
    n_cols = math.ceil(math.sqrt(n_channels))
    n_rows = math.ceil(n_channels / n_cols)

    fig = plt.figure(figsize=(12, 6))
    for i in range(n_channels):
        ax = fig.add_subplot(n_rows, n_cols, i + 1)
        ax.plot(force_data[:, i])
        ax.set_title(f"Ch {i + 1}")
    fig.tight_layout()
    show_figure(fig)


# ---------------------------------------------------------------------------
# Loading: TRAP_multi contraction detection   (MATLAB: template_multiContract.m)
# ---------------------------------------------------------------------------
def plot_detected_contractions(contractions, force_filt):
    """Two figures: every detected contraction overlaid, and the whole filtered trace."""
    fig1 = plt.figure()
    ax1 = fig1.add_subplot(1, 1, 1)
    for i, contraction in enumerate(contractions):
        ax1.plot(contraction["Force"], label=f"data{i + 1}")
    if len(contractions) > 0:
        ax1.legend()
    show_figure(fig1)

    fig2 = plt.figure()
    ax2 = fig2.add_subplot(1, 1, 1)
    ax2.plot(force_filt)
    show_figure(fig2)


# ---------------------------------------------------------------------------
# Ramp metrics   (MATLAB: computeRampStuff.m)
# ---------------------------------------------------------------------------
def _plot_one_ramp(ax, ramp, fit, title):
    t = np.arange(1, len(ramp) + 1)
    ax.plot(t, ramp, color=(0.6, 0.6, 0.6), linewidth=1.0, label="Signal")
    ax.plot(t, fit, color=(0.2, 0.5, 0.9), linewidth=1.8, label="Linear fit")

    # thin vertical lines between the signal and the fit (the residuals)
    ax.vlines(t, fit, ramp, colors=[(0.9, 0.4, 0.2, 0.3)], linewidth=0.8)

    ax.legend(loc="best", fontsize=9)
    ax.set_xlabel("Sample")
    ax.set_ylabel("Amplitude")
    ax.set_title(title)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def plot_ramp_fits(upramp, fit_up, up_rmse_norm, downramp, fit_dn, down_rmse_norm):
    fig = plt.figure(figsize=(9, 4.2), facecolor="w")

    ax1 = fig.add_subplot(1, 2, 1)
    _plot_one_ramp(ax1, upramp, fit_up, f"Up ramp  |  RMSE = {up_rmse_norm * 100:.1f}%")

    ax2 = fig.add_subplot(1, 2, 2)
    _plot_one_ramp(ax2, downramp, fit_dn, f"Down ramp  |  RMSE = {down_rmse_norm * 100:.1f}%")

    fig.tight_layout()
    show_figure(fig)


# ---------------------------------------------------------------------------
# DFA   (MATLAB: DFA.m)
# ---------------------------------------------------------------------------
def plot_dfa(n_vals, F, alpha, n_vals57, F57, alpha57):
    fig = plt.figure()

    ax1 = fig.add_subplot(2, 1, 1)
    ax1.loglog(n_vals, F, "o-", linewidth=2)
    ax1.set_xlabel("Window Size (n)")
    ax1.set_ylabel("Fluctuation Function F(n)")
    ax1.set_title(f"DFA (User-defined scales): $\\alpha$ = {alpha:.5g}")
    ax1.grid(True, which="both")

    ax2 = fig.add_subplot(2, 1, 2)
    ax2.loglog(n_vals57, F57, "o-", linewidth=2)
    ax2.set_xlabel("Window Size (n)")
    ax2.set_ylabel("Fluctuation Function F(n)")
    ax2.set_title(f"DFA57 (57 box sizes): $\\alpha$ = {alpha57:.5g}")
    ax2.grid(True, which="both")

    fig.tight_layout()
    show_figure(fig)


# ---------------------------------------------------------------------------
# Spectral bands   (MATLAB: plotBandsTFS.m)
# ---------------------------------------------------------------------------
def plot_bands_tfs(bands):
    """Filtered force on top, high-resolution time-frequency spectrum below,
    with the Low / Mid / High band boundaries marked."""
    if bands["S_PdB"] is None or np.size(bands["S_PdB"]) == 0:
        print("Warning: No TFS data found in bands structure.")
        return

    fig = plt.figure(figsize=(8, 6), facecolor="w")
    if fig.canvas.manager is not None:
        fig.canvas.manager.set_window_title("High-Resolution TFS Analysis")

    ax1 = fig.add_subplot(2, 1, 1)
    ax2 = fig.add_subplot(2, 1, 2, sharex=ax1)   # sharex = MATLAB linkaxes(..., 'x')

    t_end = bands["t"][-1]

    # --- Top Panel: Filtered Force Signal ---
    ax1.plot(bands["t"], bands["filtF"], "k-", linewidth=1.2)
    ax1.set_ylabel("Force")
    ax1.set_title("Time-Domain Force Signal")
    ax1.grid(True)
    ax1.set_xlim(0, t_end)

    # --- Bottom Panel: High-Res Smooth Spectrogram ---
    # shading="gouraud" = MATLAB's shading interp (smooth colour gradient)
    mesh = ax2.pcolormesh(bands["S_t"], bands["S_f"], bands["S_PdB"],
                          shading="gouraud", cmap="turbo")
    ax2.set_ylabel("Frequency (Hz)")
    ax2.set_xlabel("Time (s)")
    ax2.set_title("Time-Frequency Spectrum (0-35 Hz)")
    ax2.set_xlim(0, t_end)
    ax2.set_ylim(0, np.max(bands["S_f"]))

    colorbar = fig.colorbar(mesh, ax=ax2)
    colorbar.set_label("Power Density (dB/Hz)")

    # --- Overlay Frequency Band Boundaries ---
    boundaries = [1, 5, 15, 30]
    labels = ["Low (1-5 Hz)", "Mid (5-15 Hz)", "High (15-30 Hz)"]
    label_y_positions = [3, 10, 22]

    for y in boundaries:
        ax2.plot([0, t_end], [y, y], color=(1, 1, 1, 0.6), linestyle="--", linewidth=1.0)

    # Add text labels inside each band region
    for label, y in zip(labels, label_y_positions):
        ax2.text(t_end * 0.01, y, label, color="w", fontsize=8, fontweight="bold",
                 bbox=dict(facecolor=(0, 0, 0, 0.4), edgecolor="none", pad=2))

    fig.tight_layout()
    show_figure(fig)
