"""Matplotlib figures for all simulation modules (non-interactive Agg backend)."""

import logging
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402  (backend must be set first)
import numpy as np  # noqa: E402

logger = logging.getLogger(__name__)

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    """Save and close a figure, creating parent directories as needed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    logger.info("saved figure %s", path)
    return path


def plot_si_result(result, path):
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(result["time"], result["S"], label="Susceptible S")
    ax.plot(result["time"], result["I"], label="Infectious I")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_result(result, path):
    """Time series and S-I phase diagram for the SIR model."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(result["time"], result["S"], label="S")
    ax1.plot(result["time"], result["I"], label="I")
    ax1.plot(result["time"], result["R"], label="R")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Number of individuals")
    ax1.set_title("SIR time series")
    ax1.grid(alpha=0.3)
    ax1.legend()
    ax2.plot(result["S"], result["I"], color="tab:purple")
    ax2.set_xlabel("Susceptible S")
    ax2.set_ylabel("Infectious I")
    ax2.set_title("SIR phase diagram (S-I plane)")
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir_result(result, path):
    """Multi-state time series for the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(result["time"], result[key], label=key)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(with_isolation, without_isolation, path):
    """Compare infectious and hospitalised curves with and without isolation."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    t = with_isolation["time"]
    ax1.plot(t, without_isolation["I"], "--", label="I without isolation")
    ax1.plot(t, with_isolation["I"], label="I with isolation")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Number of individuals")
    ax1.set_title("Infectious individuals")
    ax1.grid(alpha=0.3)
    ax1.legend()
    ax2.plot(t, without_isolation["E"], "--", label="E without isolation")
    ax2.plot(t, with_isolation["E"] + with_isolation["Eq"], label="E + Eq with isolation")
    ax2.plot(t, without_isolation["H"], "--", label="H without isolation")
    ax2.plot(t, with_isolation["H"], label="H with isolation")
    ax2.set_xlabel("Time (days)")
    ax2.set_title("Exposed and hospitalised individuals")
    ax2.grid(alpha=0.3)
    ax2.legend(fontsize=8)
    return _save(fig, path)


def plot_spatial_timeseries(history, path, baseline=None):
    """Daily counts of the spatial model; optional dashed baseline for the infectious curve."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = history["time"]
    for key in ("S", "E", "I", "R"):
        ax.plot(t, history[key], color=STATE_COLORS[key], label=key)
    ax.plot(t, history["isolated"], color="k", linestyle=":", label="isolated")
    if baseline is not None:
        ax.plot(t, baseline["I"], color="tab:red", linestyle="--", alpha=0.6,
                label="I without isolation")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian SEIR model")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    return _save(fig, path)


def plot_spatial_frames(snapshots, grid_size, out_dir):
    """Save one frame per snapshot as frame_<day>.png; returns the list of paths."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for day in sorted(snapshots):
        snap = snapshots[day]
        fig, ax = plt.subplots(figsize=(6, 6))
        for state, color in STATE_COLORS.items():
            mask = snap["state"] == state
            if np.any(mask):
                ax.scatter(snap["x"][mask], snap["y"][mask], s=8, c=color, label=state)
        isolated = snap["isolated"]
        if np.any(isolated):
            ax.scatter(snap["x"][isolated], snap["y"][isolated], s=20, facecolors="none",
                       edgecolors="k", linewidths=0.6, label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Day {day}")
        ax.legend(loc="upper right", fontsize=7)
        paths.append(_save(fig, out_dir / f"frame_{day}.png"))
    return paths


def plot_real_data_fit(observed, predictions, path, title="Observed vs fitted infectious counts"):
    """Plot observed infectious counts against fitted model predictions.

    predictions: dict mapping model name -> array of predicted I values.
    """
    fig, ax = plt.subplots(figsize=(10, 6))
    t = np.arange(len(observed))
    ax.plot(t, observed, "k.", label="observed I")
    for name, values in predictions.items():
        ax.plot(t[: len(values)], values, label=f"{name} fit")
    ax.set_xlabel("Day index")
    ax.set_ylabel("Infectious individuals")
    ax.set_title(title)
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)
