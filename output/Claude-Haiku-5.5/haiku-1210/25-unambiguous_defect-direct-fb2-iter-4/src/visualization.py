"""Plotting utilities (matplotlib, non-interactive backend)."""

import logging
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from config import ensure_parent_dir  # noqa: E402

logger = logging.getLogger(__name__)

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    ensure_parent_dir(path)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    logger.info("Saved figure %s", path)
    return path


def plot_si_result(result, path):
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.plot(t, result["S"], label="Susceptible (S)")
    ax.plot(t, result["I"], label="Infectious (I)")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir_result(result, path):
    """Phase diagram (S vs I) and time series of the SIR model."""
    t = np.arange(len(result["S"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(result["S"], result["I"], color="tab:purple")
    ax1.set_xlabel("S")
    ax1.set_ylabel("I")
    ax1.set_title("SIR phase diagram (S-I)")
    ax1.grid(alpha=0.3)
    ax2.plot(t, result["S"], label="S")
    ax2.plot(t, result["I"], label="I")
    ax2.plot(t, result["R"], label="R")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Individuals")
    ax2.set_title("SIR time series")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir_result(result, path):
    """Multi-state time series of the SEIR model."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key, color=STATE_COLORS[key])
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title(f"SEIR model (basic R0 = {result['R0_basic']:.2f})")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(without, with_iso, path,
                              labels=("Without isolation", "With isolation")):
    """Compare transmission curves with and without isolation.

    ``without`` and ``with_iso`` are dicts with keys 'time', 'I', 'H', 'Eq', 'Sq'.
    """
    panels = [
        ("I", "Infectious (I)"),
        ("H", "Hospitalized (H)"),
        ("Eq", "Isolated exposed (Eq)"),
        ("Sq", "Isolated susceptible (Sq)"),
    ]
    fig, axes = plt.subplots(2, 2, figsize=(12, 9))
    for ax, (key, title) in zip(axes.ravel(), panels):
        ax.plot(without["time"], without[key], label=labels[0])
        ax.plot(with_iso["time"], with_iso[key], label=labels[1])
        ax.set_title(title)
        ax.set_xlabel("Day")
        ax.set_ylabel("Individuals")
        ax.legend()
        ax.grid(alpha=0.3)
    fig.suptitle("Effect of isolation measures")
    return _save(fig, path)


def plot_spatial_timeseries(result, path):
    """Time series of S, E, I, R and isolated individuals in the spatial model."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5))
    for key, color in STATE_COLORS.items():
        ax.plot(t, result[key], label=key, color=color)
    ax.plot(t, result["isolated"], "k--", label="Isolated")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian transmission model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def save_spatial_frames(snapshots, grid_size, out_dir):
    """Save one scatter plot per snapshot as ``frame_<day>.png``.

    Returns
    -------
    list[str]
        Paths of the written frames.
    """
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for snap in snapshots:
        fig, ax = plt.subplots(figsize=(6, 6))
        states = np.asarray(snap["state"])
        isolated = np.asarray(snap["isolated"], dtype=bool)
        for key, color in STATE_COLORS.items():
            mask = states == key
            ax.scatter(snap["x"][mask], snap["y"][mask], s=8, c=color, label=key)
        if isolated.any():
            ax.scatter(
                snap["x"][isolated], snap["y"][isolated], s=30,
                facecolors="none", edgecolors="k", label="Isolated",
            )
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {snap['day']}")
        ax.legend(loc="upper right", fontsize=7)
        path = os.path.join(out_dir, f"frame_{snap['day']}.png")
        fig.savefig(path, dpi=80)
        plt.close(fig)
        paths.append(path)
    return paths
