"""Matplotlib figures for all models (saved as PNG files)."""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402


def _save(fig, path) -> str:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return str(path)


def plot_si_model(result: dict, path) -> str:
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    t = result["time"]
    ax.plot(t, result["S"], label="S (susceptible)")
    ax.plot(t, result["I"], label="I (infectious)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir_model(result: dict, path) -> str:
    """Phase diagrams (S-I, I-R) and time series for the SIR model."""
    fig, axes = plt.subplots(1, 3, figsize=(16, 5))
    axes[0].plot(result["S"], result["I"], color="tab:red")
    axes[0].set_xlabel("S")
    axes[0].set_ylabel("I")
    axes[0].set_title("Phase diagram S-I")
    axes[1].plot(result["I"], result["R"], color="tab:green")
    axes[1].set_xlabel("I")
    axes[1].set_ylabel("R")
    axes[1].set_title("Phase diagram I-R")
    t = result["time"]
    axes[2].plot(t, result["S"], label="S")
    axes[2].plot(t, result["I"], label="I")
    axes[2].plot(t, result["R"], label="R")
    axes[2].set_xlabel("Time (days)")
    axes[2].set_ylabel("Individuals")
    axes[2].set_title("Time series")
    axes[2].legend()
    for ax in axes:
        ax.grid(alpha=0.3)
    fig.suptitle("SIR model")
    return _save(fig, path)


def plot_seir_model(result: dict, path) -> str:
    """Multi-state time series for the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = result["time"]
    for key, label in (("S", "S (susceptible)"), ("E", "E (exposed)"),
                       ("I", "I (infectious)"), ("R", "R (recovered)")):
        ax.plot(t, result[key], label=label)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title(f"SEIR model (R0 = {result.get('R0_basic', float('nan')):.2f})")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(before: dict, after: dict, path) -> str:
    """Transmission curves before and after isolation measures."""
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5))
    t = before["time"]
    axes[0].plot(t, before["I"], "--", label="I without isolation")
    axes[0].plot(after["time"], after["I"], label="I with isolation")
    axes[0].set_title("Infectious individuals I(t)")
    axes[1].plot(t, before["E"] + before["I"] + before["H"], "--",
                 label="E+I+H without isolation")
    axes[1].plot(after["time"], after["E"] + after["I"] + after["H"],
                 label="E+I+H with isolation")
    axes[1].set_title("Symptomatic and latent cases (E+I+H)")
    for ax in axes:
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Individuals")
        ax.legend()
        ax.grid(alpha=0.3)
    fig.suptitle("Effect of isolation measures")
    return _save(fig, path)


def plot_spatial_timeseries(result: dict, path) -> str:
    """Time series of compartment counts and isolated individuals in the spatial model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = result["time"]
    for key, label in (("S", "S"), ("E", "E"), ("I", "I"), ("R", "R")):
        ax.plot(t, result[key], label=label)
    ax.plot(t, result["isolated"], "k--", label="isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def save_spatial_frames(snapshots: list, out_dir, grid_size: float, max_frames: int = 20) -> list:
    """Save position/infection-status frames as frame_<index>.png."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if not snapshots:
        return []
    step = max(1, int(np.ceil(len(snapshots) / max_frames)))
    colors = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}
    paths = []
    for index, snap in enumerate(snapshots[::step]):
        fig, ax = plt.subplots(figsize=(6, 6))
        states = np.array(snap["state"])
        for state, color in colors.items():
            mask = states == state
            ax.scatter(snap["x"][mask], snap["y"][mask], s=6, c=color,
                       label=state, alpha=0.7)
        iso = snap["isolated"]
        ax.scatter(snap["x"][iso], snap["y"][iso], s=20, facecolors="none",
                   edgecolors="k", linewidths=0.6, label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {snap['day']}")
        ax.legend(loc="upper right", fontsize=7)
        paths.append(_save(fig, out_dir / f"frame_{index}.png"))
    return paths
