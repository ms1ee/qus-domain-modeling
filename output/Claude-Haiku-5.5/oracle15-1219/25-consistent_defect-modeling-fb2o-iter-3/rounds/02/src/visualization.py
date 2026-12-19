"""Matplotlib figure generation for all model outputs."""

from __future__ import annotations

import os
from typing import Dict, Iterable, List, Sequence, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from utils import ensure_dir, get_logger  # noqa: E402

logger = get_logger()

STATE_COLORS = {
    "S": "tab:blue",
    "E": "tab:orange",
    "I": "tab:red",
    "R": "tab:green",
}
STATE_LABELS = {
    "S": "Susceptible",
    "E": "Exposed",
    "I": "Infectious",
    "R": "Recovered",
}


def _save(fig, path: str) -> str:
    parent = os.path.dirname(path)
    if parent:
        ensure_dir(parent)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    logger.info("figure saved: %s", path)
    return path


def _plot_compartments(result: Dict, keys: Sequence[str], title: str, path: str) -> str:
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = np.asarray(result["time"])
    for key in keys:
        ax.plot(t, result[key], color=STATE_COLORS.get(key), lw=2, label=STATE_LABELS.get(key, key))
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title(title)
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_si_model(result: Dict, path: str) -> str:
    """Time series of the SI model."""
    return _plot_compartments(result, ("S", "I"), "SI model time series", path)


def plot_sir_model(result: Dict, path: str) -> str:
    """Phase diagram (S-I plane) and time series of the SIR model."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5.5))
    s_vals = np.asarray(result["S"])
    i_vals = np.asarray(result["I"])
    ax1.plot(s_vals, i_vals, color="tab:red", lw=2, label="trajectory")
    ax1.scatter([s_vals[0]], [i_vals[0]], color="k", zorder=3, label="initial state")
    ax1.set_xlabel("Susceptible S")
    ax1.set_ylabel("Infectious I")
    ax1.set_title("SIR phase diagram (S-I plane)")
    ax1.grid(alpha=0.3)
    ax1.legend()

    t = np.asarray(result["time"])
    for key in ("S", "I", "R"):
        ax2.plot(t, result[key], color=STATE_COLORS[key], lw=2, label=STATE_LABELS[key])
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Number of individuals")
    ax2.set_title("SIR time series")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_seir_model(result: Dict, path: str) -> str:
    """Multi-state time series of the SEIR model."""
    return _plot_compartments(
        result, ("S", "E", "I", "R"), "SEIR model time series", path
    )


def plot_isolation_comparison(baseline: Dict, isolation: Dict, path: str) -> str:
    """Compare infection curves with and without isolation.

    Args:
        baseline: arrays for the run without isolation (keys time, S, E, I, Eq, H, R, Sq).
        isolation: arrays for the run with isolation.
    """
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5.5))
    t = np.asarray(baseline["time"])
    base_inf = np.asarray(baseline["I"]) + np.asarray(baseline["H"])
    iso_inf = np.asarray(isolation["I"]) + np.asarray(isolation["H"])
    ax1.plot(t, base_inf, lw=2, label="without isolation (q = 0)")
    ax1.plot(t, iso_inf, lw=2, linestyle="--", label="with isolation")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Individuals")
    ax1.set_title("Infectious individuals (I + H)")
    ax1.grid(alpha=0.3)
    ax1.legend()

    def cumulative(d):
        return (
            np.asarray(d["E"]) + np.asarray(d["Eq"]) + np.asarray(d["I"])
            + np.asarray(d["H"]) + np.asarray(d["R"])
        )

    ax2.plot(t, cumulative(baseline), lw=2, label="without isolation (q = 0)")
    ax2.plot(t, cumulative(isolation), lw=2, linestyle="--", label="with isolation")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Individuals")
    ax2.set_title("Cumulative infections (E + Eq + I + H + R)")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_spatial_timeseries(result: Dict, path: str) -> str:
    """Time series of the spatial model compartments and isolated individuals."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = np.asarray(result["time"])
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], color=STATE_COLORS[key], lw=2, label=STATE_LABELS[key])
    ax.plot(t, result["isolated"], color="k", lw=2, linestyle=":", label="Isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian SEIR model time series")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def save_spatial_frames(
    snapshots: Iterable[Dict], grid_size: float, out_dir: str, every: int = 5
) -> List[str]:
    """Save spatial snapshots as frame_<day>.png images every ``every`` days."""
    ensure_dir(out_dir)
    paths: List[str] = []
    for snap in snapshots:
        day = int(round(snap["time"]))
        if day % every != 0:
            continue
        positions = snap["positions"]
        states = snap["states"]
        isolated = snap["isolated"]
        fig, ax = plt.subplots(figsize=(6.5, 6.5))
        for state in ("S", "E", "I", "R"):
            mask = (states == state) & (~isolated)
            if mask.any():
                ax.scatter(
                    positions[mask, 0],
                    positions[mask, 1],
                    s=8,
                    color=STATE_COLORS[state],
                    label=STATE_LABELS[state],
                )
        if isolated.any():
            ax.scatter(
                positions[isolated, 0],
                positions[isolated, 1],
                s=30,
                facecolors="none",
                edgecolors="k",
                label="Isolated",
            )
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Spatial spread, day {day}")
        ax.legend(loc="upper right", fontsize=7)
        path = os.path.join(out_dir, f"frame_{day}.png")
        fig.savefig(path, dpi=100)
        plt.close(fig)
        paths.append(path)
    logger.info("saved %d spatial frames to %s", len(paths), out_dir)
    return paths


def plot_parameter_fit(
    observed: Dict[str, np.ndarray],
    fits: Sequence[Tuple[str, Dict[str, np.ndarray]]],
    path: str,
) -> str:
    """Plot observed I and R series against each fitted model's predictions."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5.5))
    t = np.arange(len(observed["I"]))
    ax1.plot(t, observed["I"], "k.", label="observed")
    ax2.plot(t, observed["R"], "k.", label="observed")
    for name, pred in fits:
        if "I" in pred:
            ax1.plot(t, pred["I"][: len(t)], lw=2, label=name)
        if "R" in pred:
            ax2.plot(t, pred["R"][: len(t)], lw=2, label=name)
    ax1.set_title("Infectious series: observed vs fitted")
    ax2.set_title("Recovered series: observed vs fitted")
    for ax in (ax1, ax2):
        ax.set_xlabel("Day index")
        ax.set_ylabel("Individuals")
        ax.grid(alpha=0.3)
        ax.legend()
    return _save(fig, path)
