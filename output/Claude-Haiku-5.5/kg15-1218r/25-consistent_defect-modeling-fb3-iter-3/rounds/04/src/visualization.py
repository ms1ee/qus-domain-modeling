"""Matplotlib figures for model results, isolation comparison, spatial frames and data fits."""

from __future__ import annotations

import os
from typing import Dict, Mapping, Optional, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path) -> str:
    """Save a figure, creating the directory if needed, and close it."""
    directory = os.path.dirname(os.path.abspath(str(path)))
    os.makedirs(directory, exist_ok=True)
    fig.tight_layout()
    fig.savefig(str(path), dpi=120)
    plt.close(fig)
    return str(path)


def plot_si_result(result: Mapping[str, np.ndarray], path) -> str:
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    t = result["time"]
    ax.plot(t, result["S"], label="Susceptible S")
    ax.plot(t, result["I"], label="Infectious I")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model (N=10000, beta=0.01, r=10)")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_result(result: Mapping[str, np.ndarray], path, basic_reproduction_number: float) -> str:
    """Phase diagram (S vs I) and time series of S, I, R for the SIR model."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(result["S"], result["I"], color="tab:purple")
    ax1.set_xlabel("Susceptible S")
    ax1.set_ylabel("Infectious I")
    ax1.set_title(f"Phase diagram (R0 = {basic_reproduction_number:.2f})")
    ax1.grid(alpha=0.3)
    t = result["time"]
    ax2.plot(t, result["S"], label="S")
    ax2.plot(t, result["I"], label="I")
    ax2.plot(t, result["R"], label="R")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Individuals")
    ax2.set_title("SIR time series")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_seir_result(result: Mapping[str, np.ndarray], path) -> str:
    """Multi-state time series for S, E, I, R."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = result["time"]
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key)
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title(f"SEIR model (R0 = {result['R0_basic']:.2f})")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(
    time: np.ndarray,
    baseline: Mapping[str, np.ndarray],
    isolated: Mapping[str, np.ndarray],
    path,
) -> str:
    """Infectious and hospitalised curves with and without isolation measures."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(time, baseline["I"], "--", label="I without isolation")
    ax1.plot(time, isolated["I"], label="I with isolation")
    ax1.set_xlabel("Day")
    ax1.set_ylabel("Infectious individuals")
    ax1.set_title("Effect of isolation on infectious curve")
    ax1.grid(alpha=0.3)
    ax1.legend()
    ax2.plot(time, baseline["H"], "--", label="H without isolation")
    ax2.plot(time, isolated["H"], label="H with isolation")
    ax2.plot(time, isolated["Eq"], label="Eq with isolation")
    ax2.plot(time, isolated["Sq"], label="Sq with isolation")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Individuals")
    ax2.set_title("Hospitalised and isolated compartments")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_spatial_timeseries(history: Mapping[str, np.ndarray], path) -> str:
    """Time series of spatial model compartment counts."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = history["time"]
    for state in ("S", "E", "I", "R"):
        ax.plot(t, history[state], color=STATE_COLORS[state], label=state)
    ax.plot(t, history["isolated"], "k--", label="isolated")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_spatial_frame(individuals: Sequence, day: int, grid_size: float, path) -> str:
    """Scatter plot of individual positions coloured by health state; isolated shown with 'x'."""
    fig, ax = plt.subplots(figsize=(6.5, 6.5))
    for state, color in STATE_COLORS.items():
        pts = [(ind.x, ind.y) for ind in individuals if ind.state == state and not ind.is_isolated]
        if pts:
            arr = np.array(pts)
            ax.scatter(arr[:, 0], arr[:, 1], s=8, c=color, label=state)
        iso = [(ind.x, ind.y) for ind in individuals if ind.state == state and ind.is_isolated]
        if iso:
            arr = np.array(iso)
            ax.scatter(arr[:, 0], arr[:, 1], s=14, c=color, marker="x")
    counts = {s: sum(1 for ind in individuals if ind.state == s) for s in STATE_COLORS}
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_aspect("equal")
    ax.set_title(f"Day {day}: S={counts['S']} E={counts['E']} I={counts['I']} R={counts['R']}")
    ax.legend(loc="upper right", fontsize=8)
    return _save(fig, path)


def plot_fit_comparison(
    time: np.ndarray,
    observed: Mapping[str, np.ndarray],
    fits: Mapping[str, dict],
    path,
    title: Optional[str] = "Model fits to real data",
) -> str:
    """Observed I and R against each successful model fit."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.scatter(time, observed["I"], s=10, c="black", label="observed I")
    ax2.scatter(time, observed["R"], s=10, c="black", label="observed R")
    for name, fit in fits.items():
        if not fit.get("success"):
            continue
        ax1.plot(time, fit["predictions"]["I"], label=f"{name} fit")
        if fit["predictions"].get("R") is not None:
            ax2.plot(time, fit["predictions"]["R"], label=f"{name} fit")
    for ax, label in ((ax1, "Infectious I"), (ax2, "Removed R")):
        ax.set_xlabel("Day index")
        ax.set_ylabel(label)
        ax.grid(alpha=0.3)
        ax.legend()
    fig.suptitle(title)
    return _save(fig, path)
