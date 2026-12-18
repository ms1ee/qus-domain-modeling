"""Matplotlib figures for all models (saved to PNG files)."""

from __future__ import annotations

from pathlib import Path
from typing import List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si_result(result: dict, path) -> Path:
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    t = result["time"]
    ax.plot(t, result["S"], label="S (susceptible)")
    ax.plot(t, result["I"], label="I (infectious)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SI model time series")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_result(result: dict, path) -> Path:
    """Phase diagram (S versus I) and time series of S, I, R for the SIR model."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(result["S"], result["I"], color="tab:red")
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
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_seir_result(result: dict, path) -> Path:
    """Multi-state time series of S, E, I, R for the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5))
    t = result["time"]
    for state in ("S", "E", "I", "R"):
        ax.plot(t, result[state], label=state, color=STATE_COLORS[state])
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SEIR model time series")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(before, after, path) -> Path:
    """Compare infectious and hospitalized curves before and after isolation measures."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(before.time, before.I, "--", label="I without isolation")
    ax1.plot(after.time, after.I, label="I with isolation")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Infectious individuals")
    ax1.set_title("Infectious curve: before vs. after isolation")
    ax1.grid(alpha=0.3)
    ax1.legend()
    ax2.plot(before.time, before.H, "--", label="H without isolation")
    ax2.plot(after.time, after.H, label="H with isolation")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Hospitalized individuals")
    ax2.set_title("Hospitalization: before vs. after isolation")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_spatial_timeseries(result: dict, path) -> Path:
    """Time series of state counts and isolated individuals in the spatial model."""
    fig, ax = plt.subplots(figsize=(9, 5))
    t = result["time"]
    for state in ("S", "E", "I", "R"):
        ax.plot(t, result[state], label=state, color=STATE_COLORS[state])
    ax.plot(t, result["isolated"], "k--", label="isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian SEIR model time series")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def save_spatial_frames(snapshots: List[dict], grid_size: float, out_dir) -> List[Path]:
    """Save one PNG per snapshot showing positions and states; named frame_<day>.png."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    for snap in snapshots:
        fig, ax = plt.subplots(figsize=(6, 6))
        isolated = snap["isolated"]
        for state in ("S", "E", "I", "R"):
            mask = (snap["states"] == state) & (~isolated)
            ax.scatter(snap["x"][mask], snap["y"][mask], s=8, color=STATE_COLORS[state],
                       label=f"{state}")
        if isolated.any():
            ax.scatter(snap["x"][isolated], snap["y"][isolated], s=14, marker="x",
                       color="black", label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {snap['day']}")
        ax.legend(loc="upper right", fontsize=8)
        paths.append(_save(fig, out / f"frame_{snap['day']}.png"))
    return paths
