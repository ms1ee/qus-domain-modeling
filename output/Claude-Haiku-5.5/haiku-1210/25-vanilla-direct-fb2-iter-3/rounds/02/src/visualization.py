"""Matplotlib figures for all models."""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402  (backend must be set first)
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "#1f77b4", "E": "#ff7f0e", "I": "#d62728", "R": "#2ca02c"}


def _save(fig, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si(result, path):
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    t = result["time"]
    ax.plot(t, result["S"], label="Susceptible S")
    ax.plot(t, result["I"], label="Infectious I")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model (N=10000, beta=0.01, r=10)")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir(result, path):
    """Time series and S-I phase diagram for the SIR model."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    t = result["time"]
    ax1.plot(t, result["S"], label="S")
    ax1.plot(t, result["I"], label="I")
    ax1.plot(t, result["R"], label="R")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Individuals")
    ax1.set_title("SIR time series")
    ax1.legend()
    ax1.grid(alpha=0.3)
    ax2.plot(result["S"], result["I"], color="purple")
    ax2.set_xlabel("Susceptible S")
    ax2.set_ylabel("Infectious I")
    ax2.set_title("SIR phase diagram (S vs I)")
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir(result, path):
    """Multi-state time series for the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5))
    t = result["time"]
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key, color=STATE_COLORS[key])
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SEIR model (beta=0.03, sigma=0.1, gamma=0.1, r=20)")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(without, with_iso, path):
    """Compare transmission curves before and after isolation measures."""
    fig, axes = plt.subplots(2, 2, figsize=(12, 9))
    panels = [
        ("Infectious I", lambda d: d["I"]),
        ("Exposed E", lambda d: d["E"]),
        ("Hospitalised H", lambda d: d["H"]),
        ("Isolated (Sq + Eq)", lambda d: d["Sq"] + d["Eq"]),
    ]
    for ax, (title, getter) in zip(axes.ravel(), panels):
        ax.plot(without["time"], getter(without), label="without isolation", linestyle="--")
        ax.plot(with_iso["time"], getter(with_iso), label="with isolation")
        ax.set_title(title)
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Individuals")
        ax.legend()
        ax.grid(alpha=0.3)
    fig.suptitle("Effect of isolation measures on transmission (improved SEIR)")
    return _save(fig, path)


def plot_spatial_timeseries(scenarios, path):
    """Infectious counts and isolated counts for each spatial scenario."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    for name, res in scenarios.items():
        ax1.plot(res["time"], res["I"], label=name)
        ax2.plot(res["time"], res["isolated"], label=name)
    ax1.set_title("Infectious individuals (spatial model)")
    ax2.set_title("Isolated individuals (spatial model)")
    for ax in (ax1, ax2):
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Individuals")
        ax.legend()
        ax.grid(alpha=0.3)
    return _save(fig, path)


def save_spatial_frames(snapshots, directory, grid_size, interval=1):
    """Save one PNG per recorded day as frame_<day>.png showing positions and states."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    paths = []
    fig, ax = plt.subplots(figsize=(6, 6))
    for day, snap in enumerate(snapshots):
        if day % max(1, int(interval)) != 0:
            continue
        ax.clear()
        for state, color in STATE_COLORS.items():
            mask = snap["state"] == state
            ax.scatter(snap["x"][mask], snap["y"][mask], s=8, c=color, label=state)
        iso = snap["isolated"]
        if np.any(iso):
            ax.scatter(snap["x"][iso], snap["y"][iso], s=22, facecolors="none",
                       edgecolors="black", linewidths=0.6, label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {day}")
        ax.legend(loc="upper right", fontsize=7)
        path = directory / f"frame_{day}.png"
        fig.savefig(path, dpi=80)
        paths.append(path)
    plt.close(fig)
    return paths
