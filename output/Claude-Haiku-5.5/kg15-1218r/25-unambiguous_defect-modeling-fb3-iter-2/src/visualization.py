"""Matplotlib figures for models, real-data fitting and spatial simulations."""

from __future__ import annotations

from pathlib import Path
from typing import Dict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path) -> Path:
    """Save a figure (creating parent folders) and close it."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(out, dpi=120)
    plt.close(fig)
    return out


def plot_si_result(result: dict, path) -> Path:
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="Susceptible (S)")
    ax.plot(t, result["I"], label="Infectious (I)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_result(result: dict, path) -> Path:
    """Phase diagram (S vs I) and time series for the SIR model."""
    t = np.arange(len(result["S"]))
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    axes[0].plot(result["S"], result["I"], color="tab:red")
    axes[0].set_xlabel("Susceptible (S)")
    axes[0].set_ylabel("Infectious (I)")
    axes[0].set_title("SIR phase diagram")
    axes[0].grid(alpha=0.3)
    for key, label in (("S", "Susceptible"), ("I", "Infectious"), ("R", "Recovered")):
        axes[1].plot(t, result[key], label=label)
    axes[1].set_xlabel("Time (days)")
    axes[1].set_ylabel("Population")
    axes[1].set_title("SIR time series")
    axes[1].grid(alpha=0.3)
    axes[1].legend()
    return _save(fig, path)


def plot_seir_result(result: dict, path) -> Path:
    """Multi-state time series for the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key, label in (("S", "Susceptible"), ("E", "Exposed"),
                       ("I", "Infectious"), ("R", "Recovered")):
        ax.plot(result["time"], result[key], label=label)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(curves: Dict[str, dict], path) -> Path:
    """Compare infectious curves and isolated populations across isolation scenarios."""
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5))
    for label, curve in curves.items():
        axes[0].plot(curve["time"], curve["I"], label=label)
        axes[1].plot(curve["time"], curve["Sq"] + curve["Eq"] + curve["H"], label=label)
    axes[0].set_title("Infectious individuals (I)")
    axes[0].set_xlabel("Time (days)")
    axes[0].set_ylabel("Population")
    axes[1].set_title("Isolated or hospitalized (Sq + Eq + H)")
    axes[1].set_xlabel("Time (days)")
    axes[1].set_ylabel("Population")
    for ax in axes:
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8)
    return _save(fig, path)


def plot_real_data_fit(dates, observed_i, sir_i, seir_i, path) -> Path:
    """Observed active cases compared with fitted SIR and SEIR predictions."""
    fig, ax = plt.subplots(figsize=(10, 5.5))
    ax.plot(dates, observed_i, "k.", label="Observed active cases")
    ax.plot(dates, sir_i, label="SIR (fitted)")
    ax.plot(dates, seir_i, label="SEIR (fitted)")
    ax.set_xlabel("Date")
    ax.set_ylabel("Infectious individuals")
    ax.set_title("Hubei Province: observed vs. fitted infectious counts")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.autofmt_xdate()
    return _save(fig, path)


def plot_spatial_frame(positions: np.ndarray, states: np.ndarray, isolated: np.ndarray,
                       grid_size: float, day: float, path) -> Path:
    """Scatter plot of individual positions coloured by infection status."""
    fig, ax = plt.subplots(figsize=(6, 6))
    for state, color in STATE_COLORS.items():
        mask = states == state
        if mask.any():
            ax.scatter(positions[mask, 0], positions[mask, 1], s=8, c=color,
                       label=f"{state}", edgecolors="none")
        ringed = mask & isolated
        if ringed.any():
            ax.scatter(positions[ringed, 0], positions[ringed, 1], s=18,
                       facecolors="none", edgecolors="black", linewidths=0.6)
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_aspect("equal")
    ax.set_title(f"Spatial spread, day {day:g} (black rings = isolated)")
    ax.legend(loc="upper right", fontsize=8, markerscale=2)
    return _save(fig, path)


def plot_spatial_timeseries(result: dict, path) -> Path:
    """Time series of compartment counts and isolated individuals in the spatial model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key, label in (("S", "Susceptible"), ("E", "Exposed"),
                       ("I", "Infectious"), ("R", "Recovered")):
        ax.plot(result["time"], result[key], label=label)
    ax.plot(result["time"], result["isolated"], "--", color="black", label="Isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)
