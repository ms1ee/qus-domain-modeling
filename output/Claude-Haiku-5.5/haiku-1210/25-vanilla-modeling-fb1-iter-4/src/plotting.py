"""Matplotlib figures: classic models, isolation comparison, spatial time series and animation frames."""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Mapping

import matplotlib

matplotlib.use("Agg")  # headless rendering, no display required
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}
STATE_LABELS = {"S": "Susceptible", "E": "Exposed", "I": "Infectious", "R": "Recovered"}


def _save(fig, path) -> str:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(target, dpi=150)
    plt.close(fig)
    return str(target)


def plot_si_result(result: Mapping[str, np.ndarray], path) -> str:
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(result["time"], result["S"], color=STATE_COLORS["S"], label="S (susceptible)")
    ax.plot(result["time"], result["I"], color=STATE_COLORS["I"], label="I (infectious)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_result(result: Mapping[str, np.ndarray], path, basic_reproduction_number: float) -> str:
    """Phase diagram (S vs I) and time series of S, I, R for the SIR model."""
    fig, (ax_phase, ax_time) = plt.subplots(1, 2, figsize=(12, 5))
    ax_phase.plot(result["S"], result["I"], color="tab:purple")
    ax_phase.set_xlabel("S (susceptible)")
    ax_phase.set_ylabel("I (infectious)")
    ax_phase.set_title(f"SIR phase diagram (R0 = {basic_reproduction_number:.2f})")
    ax_phase.grid(alpha=0.3)
    ax_time.plot(result["time"], result["S"], color=STATE_COLORS["S"], label="S")
    ax_time.plot(result["time"], result["I"], color=STATE_COLORS["I"], label="I")
    ax_time.plot(result["time"], result["R"], color=STATE_COLORS["R"], label="R")
    ax_time.set_xlabel("Time (days)")
    ax_time.set_ylabel("Number of individuals")
    ax_time.set_title("SIR time series")
    ax_time.grid(alpha=0.3)
    ax_time.legend()
    return _save(fig, path)


def plot_seir_result(result: Mapping[str, np.ndarray], path) -> str:
    """Multi-state time series for the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for state in ("S", "E", "I", "R"):
        ax.plot(result["time"], result[state], color=STATE_COLORS[state], label=STATE_LABELS[state])
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(curves: Mapping[str, Mapping[str, np.ndarray]], path) -> str:
    """Compare infectious and hospitalised curves across isolation scenarios."""
    fig, (ax_i, ax_h) = plt.subplots(1, 2, figsize=(13, 5))
    for label, data in curves.items():
        ax_i.plot(data["time"], data["I"], label=label)
        ax_h.plot(data["time"], data["H"], label=label)
    ax_i.set_xlabel("Time (days)")
    ax_i.set_ylabel("Infectious individuals")
    ax_i.set_title("Infectious curve before/after isolation")
    ax_i.grid(alpha=0.3)
    ax_i.legend()
    ax_h.set_xlabel("Time (days)")
    ax_h.set_ylabel("Hospitalised individuals")
    ax_h.set_title("Hospitalised curve before/after isolation")
    ax_h.grid(alpha=0.3)
    ax_h.legend()
    return _save(fig, path)


def plot_spatial_timeseries(result: Mapping[str, np.ndarray], path) -> str:
    """S, E, I, R and isolated counts over time for the spatial model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for state in ("S", "E", "I", "R"):
        ax.plot(result["time"], result[state], color=STATE_COLORS[state], label=STATE_LABELS[state])
    ax.plot(result["time"], result["isolated"], color="black", linestyle="--", label="Isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian-motion SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def save_spatial_frames(snapshots: List[dict], out_dir, grid_size: float) -> List[str]:
    """Save one scatter plot per snapshot as frame_<index>.png in ``out_dir``."""
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    paths: List[str] = []
    for index, snap in enumerate(snapshots):
        fig, ax = plt.subplots(figsize=(6, 6))
        x, y, states, isolated = snap["x"], snap["y"], snap["state"], snap["isolated"]
        for state in ("S", "E", "I", "R"):
            mask = states == state
            ax.scatter(x[mask], y[mask], s=10, color=STATE_COLORS[state], label=STATE_LABELS[state], alpha=0.8)
        if np.any(isolated):
            ax.scatter(x[isolated], y[isolated], s=45, facecolors="none", edgecolors="black",
                       label="Isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Day {snap['day']}")
        ax.legend(loc="upper right", fontsize=7)
        path = directory / f"frame_{index}.png"
        fig.savefig(path, dpi=110)
        plt.close(fig)
        paths.append(str(path))
    return paths
