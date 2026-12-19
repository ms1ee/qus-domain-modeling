"""Matplotlib figures for all models, the isolation comparison and spatial frames."""

import logging
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402  (backend must be set first)

logger = logging.getLogger(__name__)

STATE_ORDER = ("S", "E", "I", "R")
STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    """Save a figure (creating its directory) and close it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    logger.info("Saved figure %s", path)
    return path


def plot_si(result, path):
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(result["time"], result["S"], label="S (susceptible)")
    ax.plot(result["time"], result["I"], label="I (infectious)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir(result, path):
    """Phase diagrams (S-I and I-R) and the time series for the SIR model."""
    fig, axes = plt.subplots(1, 3, figsize=(16, 5))
    axes[0].plot(result["S"], result["I"], "b-")
    axes[0].set_xlabel("S")
    axes[0].set_ylabel("I")
    axes[0].set_title("Phase diagram S-I")
    axes[1].plot(result["I"], result["R"], "m-")
    axes[1].set_xlabel("I")
    axes[1].set_ylabel("R")
    axes[1].set_title("Phase diagram I-R")
    for key in ("S", "I", "R"):
        axes[2].plot(result["time"], result[key], label=key)
    axes[2].set_xlabel("Time (days)")
    axes[2].set_ylabel("Individuals")
    axes[2].set_title("SIR time series")
    axes[2].legend()
    for ax in axes:
        ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir(result, path):
    """Multi-state time series for the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(result["time"], result[key], label=key)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title(f"SEIR model (R0 = {result.get('R0_basic', float('nan')):.2f})")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(time, baseline, isolated, path):
    """Compare infectious curves and cumulative infections with and without isolation.

    Args:
        time: day indices.
        baseline: dict with keys I and S (no isolation).
        isolated: dict with keys I and S (with isolation).
        path: output file.
    """
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    axes[0].plot(time, baseline["I"], "r--", label="Before isolation")
    axes[0].plot(time, isolated["I"], "r-", label="After isolation")
    axes[0].set_xlabel("Time (days)")
    axes[0].set_ylabel("Infectious individuals")
    axes[0].set_title("Infectious curve")
    axes[0].legend()

    base_total = baseline["N"] - baseline["S"]
    iso_total = isolated["N"] - isolated["S"]
    axes[1].plot(time, base_total, "b--", label="Before isolation")
    axes[1].plot(time, iso_total, "b-", label="After isolation")
    axes[1].set_xlabel("Time (days)")
    axes[1].set_ylabel("Cumulative infections (N - S)")
    axes[1].set_title("Cumulative infections")
    axes[1].legend()
    for ax in axes:
        ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_real_data_fit(time, observed, predictions, path):
    """Observed versus predicted infectious and removed counts."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    axes[0].plot(time, observed["I"], "k.", label="Observed I")
    for name, series in predictions.items():
        axes[0].plot(time, series["I"], label=f"{name} prediction")
    axes[0].set_title("Infectious individuals (Hubei)")
    axes[1].plot(time, observed["R"], "k.", label="Observed R")
    for name, series in predictions.items():
        axes[1].plot(time, series["R"], label=f"{name} prediction")
    axes[1].set_title("Removed individuals (Hubei)")
    for ax in axes:
        ax.set_xlabel("Day")
        ax.set_ylabel("Individuals")
        ax.legend()
        ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_timeseries(results, path):
    """Time series of infections for each isolation strategy.

    Args:
        results: dict strategy name -> spatial simulation result.
        path: output file.
    """
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    for name, result in results.items():
        axes[0].plot(result["time"], result["I"], label=name)
        total = result["S"][0] - result["S"] + result["I"][0] * 0
        axes[1].plot(result["time"], result["S"][0] + result["E"][0] * 0 + 0 * total
                     + (result["time"] * 0) + (result["E"] + result["I"] + result["R"]) * 0
                     + (result["S"][0] - result["S"]), label=name)
    axes[0].set_xlabel("Time (days)")
    axes[0].set_ylabel("Infectious individuals")
    axes[0].set_title("Infectious individuals by isolation strategy")
    axes[0].legend()
    axes[1].set_xlabel("Time (days)")
    axes[1].set_ylabel("Cumulative infections")
    axes[1].set_title("Cumulative infections by isolation strategy")
    axes[1].legend()
    for ax in axes:
        ax.grid(alpha=0.3)
    return _save(fig, path)


def save_spatial_frames(snapshots, grid_size, out_dir, step=1):
    """Render one PNG per day showing individual positions and infection status.

    Frames are named ``frame_%d.png`` with the day index.

    Args:
        snapshots: list of dicts with keys x, y, codes, isolated.
        grid_size: side length of the square grid.
        out_dir: output directory.
        step: save every ``step``-th day.

    Returns:
        list[Path]: paths of the written frames.
    """
    if step < 1:
        raise ValueError("step must be at least 1")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(6, 6), dpi=100)
    paths = []
    try:
        for day, snap in enumerate(snapshots):
            if day % step:
                continue
            ax.clear()
            for code, state in enumerate(STATE_ORDER):
                mask = snap["codes"] == code
                ax.scatter(snap["x"][mask], snap["y"][mask], s=8,
                           c=STATE_COLORS[state], label=state)
            iso = snap["isolated"]
            if np.any(iso):
                ax.scatter(snap["x"][iso], snap["y"][iso], s=22, facecolors="none",
                           edgecolors="k", linewidths=0.6, label="isolated")
            ax.set_xlim(0, grid_size)
            ax.set_ylim(0, grid_size)
            ax.set_title(f"Day {day}")
            ax.legend(loc="upper right", fontsize=7)
            path = out_dir / f"frame_{day}.png"
            fig.savefig(path, dpi=100)
            paths.append(path)
    finally:
        plt.close(fig)
    logger.info("Saved %d spatial frames to %s", len(paths), out_dir)
    return paths


import numpy as np  # noqa: E402  (used by save_spatial_frames)
