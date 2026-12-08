"""
Small tests that need no data files (so they can run anywhere, e.g. on GitHub).
They check the MATLAB-compatibility helpers and a full TRAP calculation on a
synthetic (made-up) trapezoid.

Run with:   uv run pytest
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import matplotlib
matplotlib.use("Agg")

import numpy as np

from forcegui.calibration import calibrate_trap, get_default_calibration
from forcegui.matfile import load_mat, save_mat
from forcegui.matlab_compat import hanning, matlab_round, std, str2num, take, xcorr
from forcegui.metrics import compute_trap
from forcegui.templates import find_true_runs


def test_matlab_round_rounds_halves_away_from_zero():
    assert list(matlab_round(np.array([0.5, 1.5, 2.5, -2.5]))) == [1, 2, 3, -3]


def test_hanning_matches_matlab():
    # MATLAB: hanning(4) = [0.3455 0.9045 0.9045 0.3455]
    assert np.allclose(hanning(4), [0.3454915, 0.9045085, 0.9045085, 0.3454915])


def test_std_uses_n_minus_1():
    assert np.isclose(std([1, 2, 3, 4]), 1.2909944487358056)


def test_take_is_one_based_and_inclusive():
    x = np.array([10, 20, 30, 40])
    assert list(take(x, 2, 3)) == [20, 30]


def test_xcorr_matches_definition():
    rng = np.random.default_rng(0)
    x = rng.standard_normal(30)
    y = rng.standard_normal(30)
    c, lags = xcorr(x, y)
    for k, m in enumerate(lags):
        expected = 0.0
        for n in range(30):
            if 0 <= n + m < 30:
                expected = expected + x[n + m] * y[n]
        assert np.isclose(c[k], expected)


def test_str2num():
    assert str2num("5 2") == [5.0, 2.0]
    assert str2num("[10, 3]") == [10.0, 3.0]
    assert str2num("abc") == []


def test_find_true_runs():
    mask = np.array([False, True, True, False, True])
    assert find_true_runs(mask) == [(1, 2), (4, 4)]


def test_calibration_ankle_left():
    calib = get_default_calibration()
    force, _ = calibrate_trap(np.array([0.0206 + 0.0938]), "Ankle", "Left", [], calib)
    assert np.isclose(force[0], 9.81)   # exactly 1 kg on the ankle rig


def test_trap_metrics_on_synthetic_plateau():
    fs = 2000.0
    rng = np.random.default_rng(1)
    plateau = 100 + rng.standard_normal(int(8 * fs))   # 8 s at ~100 N
    metrics = compute_trap(plateau, fs)
    assert abs(metrics["steady_mean"] - 100) < 0.1
    assert metrics["CoV_5s"] <= metrics["worstCoV_5s"]
    assert 0 < metrics["ratioCoV_2s"] <= 1


def test_mat_file_round_trip(tmp_path):
    path = str(tmp_path / "test.mat")
    original = {
        "Code": "abc",
        "Signal": np.arange(5.0),
        "Segments": {"Ramp1": np.array([1.0, 3.0])},
        "Contractions": [{"fs": 2000.0}, {"fs": 1000.0}],
    }
    save_mat(path, original)
    loaded = load_mat(path)
    assert loaded["Code"] == "abc"
    assert np.array_equal(loaded["Signal"], np.arange(5.0))
    assert np.array_equal(loaded["Segments"]["Ramp1"], [1.0, 3.0])
    assert loaded["Contractions"][1]["fs"] == 1000.0


def test_unfiltered_plateau_cuts_the_same_samples():
    from forcegui.spectral import unfiltered_plateau
    raw = np.arange(1.0, 11.0)
    filtered = raw * 2
    fallback = np.array([-1.0])
    wave, found = unfiltered_plateau(raw, filtered, np.array([3.0, 6.0]), fallback)
    assert found
    assert list(wave) == [3, 4, 5, 6]   # MATLAB raw(3:6)


def test_unfiltered_plateau_falls_back_when_unusable():
    from forcegui.spectral import unfiltered_plateau
    raw = np.arange(1.0, 11.0)
    fallback = np.array([-1.0])
    cases = [
        (None, raw, [3, 6]),                         # no Perf (old fullstate file)
        (raw[:5], raw, [3, 6]),                      # does not line up with the filtered trace
        (np.column_stack([raw, raw]), raw, [3, 6]),  # not one signal
        (raw, raw, [8, 12]),                         # plateau past the end
        (raw, raw, None),                            # no plateau
    ]
    for unfiltered, filtered, plateau in cases:
        wave, found = unfiltered_plateau(unfiltered, filtered, plateau, fallback)
        assert not found
        assert wave is fallback


def test_psd_bands_use_unfiltered_plateau():
    """The 15-30 Hz band must survive: a 20 Hz low-pass would remove a 25 Hz wobble."""
    from forcegui.filtering import lpbutter
    from forcegui.spectral import compute_spectral_bands, unfiltered_plateau
    fs = 2000
    t = np.arange(0, 10, 1 / fs)
    raw = 100 + np.sin(2 * np.pi * 25 * t)
    filtered = lpbutter(raw, 20, fs)
    plateau = np.array([2001.0, 18000.0])
    forcewave = take(filtered, 2001, 18000)

    wave, found = unfiltered_plateau(raw, filtered, plateau, forcewave)
    assert found
    high_unfiltered = compute_spectral_bands(wave, fs)["High"]
    high_filtered = compute_spectral_bands(forcewave, fs)["High"]
    assert high_unfiltered > 10 * high_filtered


def _fluctuations(fs, seconds=20, seed=0):
    t = np.arange(seconds * fs) / fs
    rng = np.random.default_rng(seed)
    return t, (0.5 * np.sin(2 * np.pi * 3 * t) + 0.3 * np.sin(2 * np.pi * 10 * t)
               + 0.1 * np.sin(2 * np.pi * 20 * t) + 0.05 * rng.standard_normal(len(t)))


def test_spectral_bands_do_not_depend_on_mean_force():
    # The same fluctuations at different mean forces must give the same bands.
    from forcegui.spectral import compute_spectral_bands
    fs = 1000
    _, fluct = _fluctuations(fs)
    ref = compute_spectral_bands(fluct, fs)
    assert ref["Low_Rel"] > ref["Mid_Rel"] > ref["High_Rel"] > 0
    for mean_force in (50, 200):
        b = compute_spectral_bands(fluct + mean_force, fs)
        for key in ("Low", "Mid", "High", "Total", "Low_Rel", "Mid_Rel", "High_Rel"):
            assert np.isclose(b[key], ref[key], rtol=1e-6, atol=1e-9), key


def test_tracking_lag_not_biased_by_mean_force():
    # A delayed copy of the target should give the true lag, whatever the offset.
    from forcegui.metrics import compute_metrics
    fs = 1000
    t = np.arange(20 * fs) / fs
    rng = np.random.default_rng(1)
    for mean_force in (0, 10, 50):
        target = mean_force + 5 * np.sin(2 * np.pi * 0.2 * t)
        for true_lag in (100, 300):
            force = np.roll(target, true_lag) + 0.2 * rng.standard_normal(len(t))
            lag = compute_metrics(force, target)["lag"]
            # xcorr(target, force): force lagging behind target gives a negative lag
            assert abs(lag + true_lag) <= 5, (mean_force, true_lag, lag)


def test_mvc_sampling_frequency_names(tmp_path):
    # MVC used to read only fsamp, and silently assumed 2000 Hz otherwise
    from forcegui.loading import load_data_generic
    from forcegui.templates import template_mvc
    path = str(tmp_path / "mvc.mat")
    force = {"ForceL": np.arange(5.0), "ForceR": np.arange(5.0)}
    cases = [
        ({"fsamp": 2048.0}, 2048),
        ({"SamplingFrequency": 2048.0}, 2048),
        ({"fs": 1000.0}, 1000),
        ({"fsamp": 2048.0, "SamplingFrequency": 1000.0}, 2048),   # fsamp comes first
        ({"signal_mvc": {"fsamp": 2048.0}, "fs": 1000.0}, 2048),
        ({}, 2000),
    ]
    for rate_variables, expected in cases:
        save_mat(path, {**force, **rate_variables})
        data = load_data_generic(path, template_mvc())
        assert data["fs"] == expected, rate_variables
