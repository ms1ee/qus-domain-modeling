"""Matplotlib figure generation for all model outputs."""

from __future__ import annotations

from pathlib import Path
from collections.abc import Mapping, Sequence

import matplotlib

matplotlib.use("Agg")  # non-interactive backend: figures are only written to disk
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save_figure(fig, path: Path | str) -> Path:
    """Save a figure as PNG and close it."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(target, dpi=150)
    plt.close(fig)
    return target


def plot_si_result(result: Mapping[str, np.ndarray], path: Path | str) -> Path:
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="Susceptible S")
    ax.plot(t, result["I"], label="Infectious I")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save_figure(fig, path)


def plot_sir_result(result: Mapping[str, np.ndarray], path: Path | str) -> Path:
    """Phase diagram (S versus I) and time series of S, I, R for the SIR model."""
    t = np.arange(len(result["S"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(result["S"], result["I"], color="tab:purple")
    ax1.set_xlabel("Susceptible S")
    ax1.set_ylabel("Infectious I")
    ax1.set_title("SIR phase diagram")
    ax1.grid(alpha=0.3)
    ax2.plot(t, result["S"], label="S")
    ax2.plot(t, result["I"], label="I")
    ax2.plot(t, result["R"], label="R")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Individuals")
    ax2.set_title("SIR time series")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save_figure(fig, path)


def plot_seir_result(result: Mapping[str, np.ndarray], path: Path | str) -> Path:
    """Multi-state time series for the SEIR model."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key, label in (("S", "Susceptible S"), ("E", "Exposed E"),
                       ("I", "Infectious I"), ("R", "Recovered R")):
        ax.plot(t, result[key], label=label)
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save_figure(fig, path)


def plot_isolation_comparison(baseline: Mapping[str, np.ndarray],
                              isolated: Mapping[str, np.ndarray],
                              path: Path | str) -> Path:
    """Compare infectious counts and cumulative infections with and without isolation."""
    t = baseline["time"]
    total_base = sum(baseline[k] for k in ("S", "E", "I", "Sq", "Eq", "H", "R"))
    total_iso = sum(isolated[k] for k in ("S", "E", "I", "Sq", "Eq", "H", "R"))
    cum_base = total_base - baseline["S"] - baseline["Sq"]
    cum_iso = total_iso - isolated["S"] - isolated["Sq"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(t, baseline["I"], "--", label="Without isolation")
    ax1.plot(t, isolated["I"], label="With isolation")
    ax1.set_xlabel("Day")
    ax1.set_ylabel("Infectious I")
    ax1.set_title("Infectious curve before and after isolation")
    ax1.grid(alpha=0.3)
    ax1.legend()
    ax2.plot(t, cum_base, "--", label="Without isolation")
    ax2.plot(t, cum_iso, label="With isolation")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Cumulative infected")
    ax2.set_title("Cumulative infections")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save_figure(fig, path)


def plot_spatial_timeseries(result: Mapping[str, np.ndarray], path: Path | str) -> Path:
    """Time series of the spatial model compartments and isolated individuals."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], color=STATE_COLORS[key], label=key)
    ax.plot(t, result["isolated"], "k--", label="Isolated")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian transmission model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save_figure(fig, path)


def save_spatial_frames(snapshots: Sequence[Mapping[str, np.ndarray]],
                        grid_size: float, directory: Path | str) -> int:
    """Write one PNG per day showing positions and health states: frame_<day>.png."""
    target = Path(directory)
    target.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(6, 6))
    for day, snap in enumerate(snapshots):
        ax.clear()
        states = snap["state"]
        isolated = snap["isolated"]
        for state in ("S", "E", "I", "R"):
            mask = states == state
            ax.scatter(snap["x"][mask], snap["y"][mask], s=8, c=STATE_COLORS[state],
                       label=state, edgecolors=np.where(isolated[mask], "black", "none"),
                       linewidths=0.5)
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Day {day}")
        ax.legend(loc="upper right", fontsize=7, markerscale=1.5)
        fig.savefig(target / f"frame_{day}.png", dpi=80)
    plt.close(fig)
    return len(snapshots)
