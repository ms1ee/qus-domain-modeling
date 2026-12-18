"""Matplotlib figures for all models and analyses (non-interactive backend)."""

import logging
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

logger = logging.getLogger(__name__)

STATE_COLORS = {
    "S": "tab:blue",
    "E": "tab:orange",
    "I": "tab:red",
    "R": "tab:green",
    "Sq": "tab:purple",
    "Eq": "tab:brown",
    "H": "tab:pink",
}


def _finish(fig, path):
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(target, dpi=120)
    plt.close(fig)
    logger.info("Figure saved: %s", target)
    return str(target)


def plot_si_result(result, path):
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    t = result["time"]
    ax.plot(t, result["S"], label="S (susceptible)")
    ax.plot(t, result["I"], label="I (infectious)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SI model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _finish(fig, path)


def plot_sir_result(result, path):
    """Phase diagram (S versus I) and time series of the SIR model."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(result["S"], result["I"], color="tab:purple")
    ax1.set_xlabel("S (susceptible)")
    ax1.set_ylabel("I (infectious)")
    ax1.set_title("SIR phase diagram")
    ax1.grid(alpha=0.3)

    t = result["time"]
    ax2.plot(t, result["S"], label="S")
    ax2.plot(t, result["I"], label="I")
    ax2.plot(t, result["R"], label="R")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Number of individuals")
    ax2.set_title("SIR time series")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _finish(fig, path)


def plot_seir_result(result, path):
    """Four panels, one per compartment, plus the combined view."""
    fig, axes = plt.subplots(2, 2, figsize=(12, 9))
    t = result["time"]
    for ax, key in zip(axes.ravel()[:4], ("S", "E", "I", "R")):
        ax.plot(t, result[key], color=STATE_COLORS[key])
        ax.set_title(f"{key} compartment")
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Number of individuals")
        ax.grid(alpha=0.3)
    fig.suptitle("SEIR model: multi-state time series")
    return _finish(fig, path)


def plot_isolation_comparison(before, after, path, N):
    """Compare transmission curves without (before) and with (after) isolation."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    t = after["time"]
    ax1.plot(t, before["I"], "--", label="I without isolation")
    ax1.plot(t, after["I"], label="I with isolation")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Infectious individuals")
    ax1.set_title("Infectious curve before/after isolation")
    ax1.legend()
    ax1.grid(alpha=0.3)

    cum_before = N - np.asarray(before["S"])
    cum_after = N - np.asarray(after["S"])
    ax2.plot(t, cum_before, "--", label="Ever infected without isolation")
    ax2.plot(t, cum_after, label="Ever infected with isolation")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Cumulative infections (N - S)")
    ax2.set_title("Cumulative infections before/after isolation")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _finish(fig, path)


def plot_spatial_timeseries(result, path, baseline=None):
    """Spatial model time series; optional dashed baseline (e.g. no isolation)."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = result["time"]
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], color=STATE_COLORS[key], label=f"{key} (isolation strategy)")
    if baseline is not None:
        for key in ("I", "R"):
            ax.plot(baseline["time"], baseline[key], "--", color=STATE_COLORS[key],
                    label=f"{key} (no isolation)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian-motion SEIR model")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    return _finish(fig, path)


def save_spatial_frames(snapshots, grid_size, out_dir):
    """Save one PNG per snapshot as frame_<day>.png.

    Each frame shows individual positions coloured by infection status;
    isolated individuals are drawn with black crosses.

    Returns:
        list of written file paths.
    """
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    for snap in snapshots:
        fig, ax = plt.subplots(figsize=(6, 6))
        states = snap["state"]
        isolated = snap["is_isolated"]
        for key in ("S", "E", "I", "R"):
            mask = (states == key) & (~isolated)
            ax.scatter(snap["x"][mask], snap["y"][mask], s=10, color=STATE_COLORS[key],
                       label=key)
        mask_iso = isolated
        if np.any(mask_iso):
            ax.scatter(snap["x"][mask_iso], snap["y"][mask_iso], s=18, marker="x",
                       color="black", label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Day {snap['day']}")
        ax.legend(loc="upper right", fontsize=7, markerscale=1.5)
        paths.append(_finish(fig, out / f"frame_{snap['day']}.png"))
    return paths


def plot_fit_to_data(observed, predictions, path, title="Model fit to observed data"):
    """Plot observed active infections against model predictions."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    obs = np.asarray(observed, dtype=float)
    ax.plot(np.arange(obs.size), obs, "k.", label="observed I")
    for name, pred in predictions.items():
        if pred is not None:
            ax.plot(np.arange(len(pred)), pred, label=f"{name} prediction")
    ax.set_xlabel("Day index")
    ax.set_ylabel("Active infected cases")
    ax.set_title(title)
    ax.legend()
    ax.grid(alpha=0.3)
    return _finish(fig, path)
