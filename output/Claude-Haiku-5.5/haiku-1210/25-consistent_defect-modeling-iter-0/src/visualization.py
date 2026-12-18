"""Matplotlib figure generation for every model output."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _finish(fig, path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si_result(result: dict, path) -> Path:
    """Time series of the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    t = result["time"]
    ax.plot(t, result["S"], label="Susceptible (S)", color=STATE_COLORS["S"])
    ax.plot(t, result["I"], label="Infectious (I)", color=STATE_COLORS["I"])
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SI model: time series")
    ax.grid(alpha=0.3)
    ax.legend()
    return _finish(fig, path)


def plot_sir_result(result: dict, path) -> Path:
    """Phase diagram (S-I plane) and time series of the SIR model."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    s, i, r, t = result["S"], result["I"], result["R"], result["time"]
    ax1.plot(s, i, color="tab:purple", label="trajectory")
    ax1.scatter([s[0]], [i[0]], color="green", zorder=3, label="start")
    ax1.scatter([s[-1]], [i[-1]], color="red", zorder=3, label="end")
    ax1.set_xlabel("Susceptible S")
    ax1.set_ylabel("Infectious I")
    ax1.set_title("SIR phase diagram (S-I plane)")
    ax1.grid(alpha=0.3)
    ax1.legend()
    ax2.plot(t, s, label="S", color=STATE_COLORS["S"])
    ax2.plot(t, i, label="I", color=STATE_COLORS["I"])
    ax2.plot(t, r, label="R", color=STATE_COLORS["R"])
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Population")
    ax2.set_title("SIR time series")
    ax2.grid(alpha=0.3)
    ax2.legend()
    fig.suptitle(f"SIR model (R0 = {result.get('basic_reproduction_number', float('nan')):.3g})")
    return _finish(fig, path)


def plot_seir_result(result: dict, path) -> Path:
    """Multi-state time series of the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = result["time"]
    for key, label in (("S", "Susceptible"), ("E", "Exposed"), ("I", "Infectious"), ("R", "Recovered")):
        ax.plot(t, result[key], label=label, color=STATE_COLORS[key])
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SEIR model: multi-state time series")
    ax.grid(alpha=0.3)
    ax.legend()
    return _finish(fig, path)


def plot_isolation_comparison(before: dict, after: dict, path) -> Path:
    """Infection curves before and after isolation, plus isolation compartments."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    t = after["time"]
    ax1.plot(t, before["I"], "--", color="tab:gray", label="before isolation (q=0, lambda=0)")
    ax1.plot(t, after["I"], color="tab:red", label="with isolation")
    ax1.plot(t, before["E"], "--", color="tab:orange", alpha=0.6, label="E before")
    ax1.plot(t, after["E"], color="tab:orange", alpha=0.9, label="E with isolation")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Population")
    ax1.set_title("Transmission curves before vs after isolation")
    ax1.grid(alpha=0.3)
    ax1.legend(fontsize=8)
    ax2.plot(t, after["Sq"], label="Sq (susceptible isolated)")
    ax2.plot(t, after["Eq"], label="Eq (exposed isolated)")
    ax2.plot(t, after["H"], label="H (hospitalised)")
    ax2.plot(t, after["I"], label="I (infectious)")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Population")
    ax2.set_title("Isolation and treatment compartments")
    ax2.grid(alpha=0.3)
    ax2.legend(fontsize=8)
    return _finish(fig, path)


def plot_spatial_timeseries(result: dict, path) -> Path:
    """Compartment counts over time for the spatial Brownian model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = result["time"]
    for key, label in (("S", "Susceptible"), ("E", "Exposed"), ("I", "Infectious"), ("R", "Recovered")):
        ax.plot(t, result[key], label=label, color=STATE_COLORS[key])
    ax.plot(t, result["isolated"], "--", color="tab:purple", label="Isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _finish(fig, path)


def save_spatial_frames(snapshots: list, out_dir, grid_size: float) -> list[Path]:
    """Save one PNG per snapshot showing positions and infection status."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for snap in snapshots:
        fig, ax = plt.subplots(figsize=(6, 6), dpi=90)
        x, y, states, isolated = snap["x"], snap["y"], snap["state"], snap["isolated"]
        for state, color in STATE_COLORS.items():
            free = (states == state) & (~isolated)
            iso = (states == state) & isolated
            if np.any(free):
                ax.scatter(x[free], y[free], s=10, color=color, label=state)
            if np.any(iso):
                ax.scatter(x[iso], y[iso], s=18, marker="x", color=color)
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Day {int(snap['day'])} (x = isolated)")
        ax.legend(loc="upper right", fontsize=7)
        path = out_dir / f"frame_{int(snap['day'])}.png"
        fig.savefig(path)
        plt.close(fig)
        paths.append(path)
    return paths


def plot_data_fit(states, predictions: dict, path) -> Path:
    """Observed versus fitted infectious and recovered series."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    t = np.arange(len(states))
    ax1.plot(t, states["I"].to_numpy(dtype=float), "k.", label="observed I")
    ax2.plot(t, states["R"].to_numpy(dtype=float), "k.", label="observed R")
    for model, series in predictions.items():
        if "I" in series:
            ax1.plot(t, series["I"], label=f"{model} fit")
        if "R" in series:
            ax2.plot(t, series["R"], label=f"{model} fit")
    ax1.set_title("Infectious cases: observed vs fitted")
    ax2.set_title("Recovered (deaths + discharges): observed vs fitted")
    for ax in (ax1, ax2):
        ax.set_xlabel("Day index")
        ax.set_ylabel("Population")
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8)
    return _finish(fig, path)
