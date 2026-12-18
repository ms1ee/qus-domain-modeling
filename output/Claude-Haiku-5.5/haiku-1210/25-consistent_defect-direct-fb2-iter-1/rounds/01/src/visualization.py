"""Plotting helpers for all models. Figures are rendered with the Agg backend."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

DPI = 150
STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=DPI)
    plt.close(fig)
    return path


def _time(result: dict, length: int) -> np.ndarray:
    return np.asarray(result.get("time", np.arange(length)))


def plot_si(result: dict, path) -> Path:
    """Time series of S and I for the SI model."""
    t = _time(result, len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="Susceptible S")
    ax.plot(t, result["I"], label="Infectious I")
    ax.set_xlabel("Day")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir(result: dict, path) -> Path:
    """Phase diagram (S versus I) and S, I, R time series for the SIR model."""
    t = _time(result, len(result["S"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(result["S"], result["I"], color="tab:purple")
    ax1.set_xlabel("S (susceptible)")
    ax1.set_ylabel("I (infectious)")
    ax1.set_title("SIR phase diagram")
    ax1.grid(alpha=0.3)
    ax2.plot(t, result["S"], label="S")
    ax2.plot(t, result["I"], label="I")
    ax2.plot(t, result["R"], label="R")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Number of individuals")
    ax2.set_title("SIR time series")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_seir(result: dict, path) -> Path:
    """Multi-state time series for the SEIR model."""
    t = _time(result, len(result["S"]))
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key, label in (("S", "Susceptible"), ("E", "Exposed"), ("I", "Infectious"), ("R", "Recovered")):
        ax.plot(t, result[key], label=label, color=STATE_COLORS[key])
    ax.set_xlabel("Day")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(baseline: dict, isolated: dict, path) -> Path:
    """Compare infectious and hospitalised curves with and without isolation."""
    t = _time(baseline, len(baseline["I"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(t, baseline["I"], "--", label="No isolation: I")
    ax1.plot(t, isolated["I"], label="With isolation: I")
    ax1.set_xlabel("Day")
    ax1.set_ylabel("Infectious individuals")
    ax1.set_title("Infectious curve before/after isolation")
    ax1.grid(alpha=0.3)
    ax1.legend()
    ax2.plot(t, baseline["R"], "--", label="No isolation: R")
    ax2.plot(t, isolated["R"], label="With isolation: R")
    ax2.plot(t, isolated["Sq"] + isolated["Eq"], label="With isolation: Sq+Eq")
    ax2.plot(t, isolated["H"], label="With isolation: H")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Individuals")
    ax2.set_title("Removed, isolated and hospitalised")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_spatial_timeseries(result: dict, path) -> Path:
    """Time series of S, E, I, R and isolated individuals for the spatial model."""
    t = _time(result, len(result["S"]))
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key, color=STATE_COLORS[key])
    ax.plot(t, result["isolated"], "k--", label="Isolated")
    ax.set_xlabel("Day")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian-motion epidemic")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def save_spatial_frames(snapshots: dict, grid_size: float, out_dir) -> list:
    """Save one scatter plot per snapshot as frame_<day>.png; returns the paths."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for day in sorted(snapshots):
        snap = snapshots[day]
        states = np.asarray(snap["state"])
        isolated = np.asarray(snap["isolated"], dtype=bool)
        x = np.asarray(snap["x"])
        y = np.asarray(snap["y"])
        fig, ax = plt.subplots(figsize=(6, 6))
        for state in ("S", "E", "I", "R"):
            mask = (states == state) & (~isolated)
            ax.scatter(x[mask], y[mask], s=8, c=STATE_COLORS[state], label=state)
        if np.any(isolated):
            ax.scatter(x[isolated], y[isolated], s=14, c="black", marker="x", label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {day}")
        ax.legend(loc="upper right", fontsize=7)
        path = out_dir / f"frame_{day}.png"
        fig.savefig(path, dpi=100)
        plt.close(fig)
        paths.append(path)
    return paths
