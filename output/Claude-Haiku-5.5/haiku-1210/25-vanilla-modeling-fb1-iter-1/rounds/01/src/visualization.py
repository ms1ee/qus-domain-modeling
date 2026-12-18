"""Matplotlib figures for simulations and analysis (rendered with the Agg backend)."""

from __future__ import annotations

import os
from typing import Dict, List, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path: str) -> str:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si(result: Dict, path: str) -> str:
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(result["time"], result["S"], label="Susceptible S")
    ax.plot(result["time"], result["I"], label="Infectious I")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SI model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir(result: Dict, path: str) -> str:
    """Time series (left) and S-I phase diagram (right) for the SIR model."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    t = result["time"]
    ax1.plot(t, result["S"], label="S")
    ax1.plot(t, result["I"], label="I")
    ax1.plot(t, result["R"], label="R")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Population")
    ax1.set_title("SIR time series")
    ax1.legend()
    ax1.grid(alpha=0.3)
    ax2.plot(result["S"], result["I"], color="tab:purple")
    ax2.set_xlabel("Susceptible S")
    ax2.set_ylabel("Infectious I")
    ax2.set_title("SIR phase diagram (S-I)")
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir(result: Dict, path: str) -> str:
    """Multi-state time series for the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key, label in (("S", "Susceptible S"), ("E", "Exposed E"),
                       ("I", "Infectious I"), ("R", "Recovered R")):
        ax.plot(result["time"], result[key], label=label)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(with_isolation: Dict, without_isolation: Dict, path: str) -> str:
    """Infectious curves before/after isolation (left) and isolation-state curves (right)."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    t = with_isolation["time"]
    ax1.plot(t, without_isolation["I"], "--", label="I without isolation")
    ax1.plot(t, with_isolation["I"], label="I with isolation")
    ax1.plot(t, without_isolation["R"], "--", label="R without isolation")
    ax1.plot(t, with_isolation["R"], label="R with isolation")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Population")
    ax1.set_title("Effect of isolation on transmission")
    ax1.legend(fontsize=8)
    ax1.grid(alpha=0.3)
    for key, label in (("Sq", "Sq (susceptible isolated)"), ("Eq", "Eq (exposed isolated)"),
                       ("H", "H (hospitalized)")):
        ax2.plot(t, with_isolation[key], label=label)
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Population")
    ax2.set_title("Isolation-related states (with isolation)")
    ax2.legend(fontsize=8)
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_timeseries(result: Dict, path: str) -> str:
    """Time series of S, E, I, R and the number of isolated individuals."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = result["time"]
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], color=STATE_COLORS[key], label=key)
    ax.plot(t, result["isolated"], "k--", label="isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def save_spatial_frames(snapshots: Sequence[Dict], grid_size: float, out_dir: str) -> List[str]:
    """Save one scatter plot per snapshot as ``frame_<index>.png`` in ``out_dir``."""
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for index, snap in enumerate(snapshots):
        fig, ax = plt.subplots(figsize=(6, 6))
        x = np.asarray(snap["x"])
        y = np.asarray(snap["y"])
        states = np.asarray(snap["states"])
        isolated = np.asarray(snap["isolated"], dtype=bool)
        for state, color in STATE_COLORS.items():
            mask = states == state
            if np.any(mask):
                ax.scatter(x[mask], y[mask], s=12, color=color, label=state)
        if np.any(isolated):
            ax.scatter(x[isolated], y[isolated], s=45, facecolors="none",
                       edgecolors="black", label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {snap['day']:g}")
        ax.legend(loc="upper right", fontsize=7)
        path = os.path.join(out_dir, f"frame_{index}.png")
        paths.append(_save(fig, path))
    return paths
