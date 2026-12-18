"""Matplotlib figures for the classic, isolation and spatial models."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402  (backend must be set first)
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    """Save a figure to path (creating folders) and close it."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(out, dpi=120)
    plt.close(fig)
    return out


def plot_si(result, path):
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="S (susceptible)")
    ax.plot(t, result["I"], label="I (infectious)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir(result, path):
    """Time series and S-I phase diagram for the SIR model."""
    t = np.arange(len(result["S"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(t, result["S"], label="S")
    ax1.plot(t, result["I"], label="I")
    ax1.plot(t, result["R"], label="R")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Number of individuals")
    ax1.set_title("SIR time series")
    ax1.legend()
    ax1.grid(alpha=0.3)
    ax2.plot(result["S"], result["I"], color="tab:purple")
    ax2.set_xlabel("S (susceptible)")
    ax2.set_ylabel("I (infectious)")
    ax2.set_title("SIR phase diagram (S-I)")
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir(result, path):
    """Multi-state time series of the SEIR model."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title(f"SEIR model (basic R0 = {result['R0_basic']:.2f})")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare infectious and removed curves with and without isolation measures."""
    t = baseline["time"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(t, baseline["I"], "--", label="without isolation")
    ax1.plot(t, isolated["I"], label="with isolation")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Infectious individuals I")
    ax1.set_title("Effect of isolation on infectious cases")
    ax1.legend()
    ax1.grid(alpha=0.3)
    ax2.plot(t, baseline["R"], "--", label="without isolation")
    ax2.plot(t, isolated["R"], label="with isolation")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Removed individuals R")
    ax2.set_title("Cumulative removed individuals")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_timeseries(histories, path):
    """One panel per scenario showing S, E, I, R and isolated counts over time."""
    n_panels = len(histories)
    fig, axes = plt.subplots(1, n_panels, figsize=(6 * n_panels, 4.5), squeeze=False)
    for ax, (label, history) in zip(axes[0], histories.items()):
        t = history["time"]
        for key in ("S", "E", "I", "R"):
            ax.plot(t, history[key], label=key, color=STATE_COLORS[key])
        ax.plot(t, history["isolated"], "k--", label="isolated")
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Number of individuals")
        ax.set_title(f"Spatial Brownian model: {label}")
        ax.legend(fontsize=8)
        ax.grid(alpha=0.3)
    return _save(fig, path)


def save_spatial_frames(snapshots, grid_size, out_dir):
    """Save one PNG per snapshot showing positions and infection status on the grid."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    for index, snap in enumerate(snapshots):
        fig, ax = plt.subplots(figsize=(6, 6))
        for state, color in STATE_COLORS.items():
            mask = snap["state"] == state
            normal = mask & ~snap["isolated"]
            isolated = mask & snap["isolated"]
            ax.scatter(snap["x"][normal], snap["y"][normal], s=8, c=color, label=state)
            ax.scatter(snap["x"][isolated], snap["y"][isolated], s=10, c=color,
                       marker="s", edgecolors="k", linewidths=0.4)
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {snap['day']} (squares = isolated)")
        ax.legend(loc="upper right", fontsize=8)
        paths.append(_save(fig, out / f"frame_{index}.png"))
    return paths
