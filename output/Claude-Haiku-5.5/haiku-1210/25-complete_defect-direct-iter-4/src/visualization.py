"""Matplotlib figures for all models and analyses (non-interactive backend)."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402  pylint: disable=wrong-import-position
import numpy as np  # noqa: E402  pylint: disable=wrong-import-position

STATE_COLORS = {0: "tab:blue", 1: "tab:orange", 2: "tab:red", 3: "tab:green"}
STATE_LABELS = {0: "Susceptible", 1: "Exposed", 2: "Infectious",
                3: "Recovered"}


def _save(fig, path) -> Path:
    """Save a figure, creating its directory, and close it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si(result: dict, path) -> Path:
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="Susceptible (S)")
    ax.plot(t, result["I"], label="Infectious (I)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir(result: dict, path) -> Path:
    """Phase diagram (S versus I) and time series for the SIR model."""
    t = np.arange(len(result["S"]))
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    axes[0].plot(result["S"], result["I"], color="tab:purple")
    axes[0].set_xlabel("Susceptible (S)")
    axes[0].set_ylabel("Infectious (I)")
    axes[0].set_title("SIR phase diagram")
    axes[0].grid(alpha=0.3)
    axes[1].plot(t, result["S"], label="S")
    axes[1].plot(t, result["I"], label="I")
    axes[1].plot(t, result["R"], label="R")
    axes[1].set_xlabel("Time (days)")
    axes[1].set_ylabel("Individuals")
    axes[1].set_title("SIR time series")
    axes[1].grid(alpha=0.3)
    axes[1].legend()
    return _save(fig, path)


def plot_seir(result: dict, path) -> Path:
    """Multi-state time series for the SEIR model."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(baseline: dict, isolated: dict,
                              population: float, path) -> Path:
    """Compare transmission before and after isolation measures.

    Left: infectious counts. Right: cumulative infections (N - S - Sq).
    """
    t = np.asarray(isolated["time"], dtype=float)
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    axes[0].plot(t, baseline["I"], "--", label="Without isolation")
    axes[0].plot(t, isolated["I"], label="With isolation")
    axes[0].set_xlabel("Time (days)")
    axes[0].set_ylabel("Infectious individuals (I)")
    axes[0].set_title("Infectious curve")
    axes[0].grid(alpha=0.3)
    axes[0].legend()

    base_cum = population - baseline["S"] - baseline["Sq"]
    iso_cum = population - isolated["S"] - isolated["Sq"]
    axes[1].plot(t, base_cum, "--", label="Without isolation")
    axes[1].plot(t, iso_cum, label="With isolation")
    axes[1].set_xlabel("Time (days)")
    axes[1].set_ylabel("Cumulative infections")
    axes[1].set_title("Cumulative infections")
    axes[1].grid(alpha=0.3)
    axes[1].legend()
    return _save(fig, path)


def plot_spatial_timeseries(result: dict, path, baseline: dict | None = None
                            ) -> Path:
    """Counts of S, E, I, R for the spatial model (optional dashed baseline)."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=STATE_LABELS[
            {"S": 0, "E": 1, "I": 2, "R": 3}[key]])
    if baseline is not None:
        ax.plot(baseline["time"], baseline["I"], "k--",
                label="Infectious, no isolation")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def save_spatial_frames(snapshots, grid_size: float, out_dir,
                        interval: int = 5) -> list:
    """Save spatial snapshots as frame_<day>.png images.

    Args:
        snapshots: List of snapshot dicts produced by the spatial model.
        grid_size: Side length of the square domain.
        out_dir: Output directory.
        interval: Save one frame every ``interval`` days.

    Returns:
        List of written file paths.
    """
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    step = max(1, int(interval))
    for snap in snapshots:
        day = int(snap["day"])
        if day % step != 0:
            continue
        fig, ax = plt.subplots(figsize=(6, 6))
        for code in (0, 1, 2, 3):
            mask = snap["state"] == code
            if not mask.any():
                continue
            ax.scatter(snap["x"][mask], snap["y"][mask], s=8,
                       color=STATE_COLORS[code], label=STATE_LABELS[code])
        iso = snap["isolated"]
        if iso.any():
            ax.scatter(snap["x"][iso], snap["y"][iso], s=40,
                       facecolors="none", edgecolors="black",
                       label="Isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {day}")
        ax.set_aspect("equal")
        ax.legend(loc="upper right", fontsize=7)
        paths.append(_save(fig, out / f"frame_{day}.png"))
    return paths


def plot_observed_vs_fitted(dates, observed, predictions: dict, path,
                            title: str = "Observed vs fitted infectious cases"
                            ) -> Path:
    """Plot observed active cases against model predictions."""
    x = np.asarray(dates) if dates is not None else np.arange(len(observed))
    fig, ax = plt.subplots(figsize=(10, 5.5))
    ax.plot(x, observed, "ko", markersize=3, label="Observed I")
    for name, pred in predictions.items():
        if pred is None:
            continue
        ax.plot(x, pred[:len(x)], label=f"{name} fit")
    ax.set_xlabel("Date" if dates is not None else "Day")
    ax.set_ylabel("Active cases")
    ax.set_title(title)
    ax.grid(alpha=0.3)
    ax.legend()
    fig.autofmt_xdate()
    return _save(fig, path)
