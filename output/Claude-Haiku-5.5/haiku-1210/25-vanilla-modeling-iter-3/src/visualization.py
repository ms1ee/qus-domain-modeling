"""Matplotlib figures for all simulation modules (saved as PNG files)."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Iterable, Mapping, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402  (backend must be set first)
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}
STATE_LABELS = {"S": "Susceptible", "E": "Exposed", "I": "Infectious", "R": "Recovered"}


def _save(fig, path) -> Path:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(out, dpi=120)
    plt.close(fig)
    return out


def plot_si_result(result: Mapping, path) -> Path:
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(result["time"], result["S"], label="S (susceptible)")
    ax.plot(result["time"], result["I"], label="I (infectious)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SI model: time series")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_result(result: Mapping, r0: float, path) -> Path:
    """Phase diagram (S versus I) and time series of S, I and R for the SIR model."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(result["S"], result["I"], color="tab:red")
    ax1.set_xlabel("S (susceptible)")
    ax1.set_ylabel("I (infectious)")
    ax1.set_title(f"SIR phase diagram (R0 = {r0:.2f})")
    ax1.grid(alpha=0.3)
    ax2.plot(result["time"], result["S"], label="S")
    ax2.plot(result["time"], result["I"], label="I")
    ax2.plot(result["time"], result["R"], label="R")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Number of individuals")
    ax2.set_title("SIR time series")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_seir_result(result: Mapping, path) -> Path:
    """Multi-state time series of S, E, I and R for the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(result["time"], result[key], label=STATE_LABELS[key], color=STATE_COLORS[key])
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title(f"SEIR model (R0 = {result['R0_basic']:.2f})")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(
    time: np.ndarray, with_isolation: Mapping, without_isolation: Mapping, population: float, path
) -> Path:
    """Compare infectious and cumulative-infection curves with and without isolation."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(time, without_isolation["I"], "--", label="Without isolation")
    ax1.plot(time, with_isolation["I"], label="With isolation")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Infectious individuals I")
    ax1.set_title("Infectious curve")
    ax1.grid(alpha=0.3)
    ax1.legend()
    cum_without = population - np.asarray(without_isolation["S"])
    cum_with = population - np.asarray(with_isolation["S"])
    ax2.plot(time, cum_without, "--", label="Without isolation")
    ax2.plot(time, cum_with, label="With isolation")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Cumulative infections (N - S)")
    ax2.set_title("Cumulative infections")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_spatial_timeseries(with_isolation: Mapping, without_isolation: Mapping, path) -> Path:
    """Time series of the spatial model with and without isolation strategies."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    time = with_isolation["time"]
    for key in ("S", "E", "I", "R"):
        ax1.plot(time, with_isolation[key], label=STATE_LABELS[key], color=STATE_COLORS[key])
        ax1.plot(time, without_isolation[key], "--", color=STATE_COLORS[key], alpha=0.5)
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Number of individuals")
    ax1.set_title("Spatial SEIR (solid: isolation, dashed: none)")
    ax1.grid(alpha=0.3)
    ax1.legend()
    ax2.plot(time, with_isolation["isolated"], label="Isolated (with strategy)")
    ax2.plot(time, without_isolation["I"], "--", label="Infectious (no isolation)", color="tab:red")
    ax2.plot(time, with_isolation["I"], label="Infectious (with isolation)", color="tab:purple")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Number of individuals")
    ax2.set_title("Isolation effect on infectious individuals")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def save_spatial_frame(individuals: Iterable, grid_size: float, day: float, path) -> Path:
    """Scatter plot of individual positions coloured by health state."""
    individuals = list(individuals)
    fig, ax = plt.subplots(figsize=(6.5, 6.5))
    for state in ("S", "E", "I", "R"):
        group = [ind for ind in individuals if ind.state == state]
        if not group:
            continue
        xs = [ind.x for ind in group]
        ys = [ind.y for ind in group]
        ax.scatter(xs, ys, s=10, color=STATE_COLORS[state], label=STATE_LABELS[state], edgecolors="none")
        isolated = [ind for ind in group if ind.is_isolated]
        if isolated:
            ax.scatter(
                [ind.x for ind in isolated], [ind.y for ind in isolated],
                s=40, facecolors="none", edgecolors="black", linewidths=0.8,
            )
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_aspect("equal")
    ax.set_title(f"Spatial spread, day {int(round(day))} (black rings: isolated)")
    ax.legend(loc="upper right", fontsize=8)
    return _save(fig, path)
