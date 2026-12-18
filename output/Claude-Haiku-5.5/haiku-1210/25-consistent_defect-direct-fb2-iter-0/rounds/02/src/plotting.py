"""Matplotlib figures for all models (saved to files, no display needed)."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from utils import ensure_dir  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    """Save a figure as PNG, creating the parent folder."""
    target = Path(path)
    ensure_dir(target.parent)
    fig.tight_layout()
    fig.savefig(target, dpi=120)
    plt.close(fig)
    return target


def plot_si(result, path):
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="Susceptible S")
    ax.plot(t, result["I"], label="Infectious I")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir(result, path):
    """Phase diagram (S vs I) and time series of S, I, R for the SIR model."""
    t = np.arange(len(result["S"]))
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    axes[0].plot(result["S"], result["I"], color="tab:purple")
    axes[0].set_xlabel("Susceptible S")
    axes[0].set_ylabel("Infectious I")
    axes[0].set_title("SIR phase diagram (S-I)")
    axes[0].grid(alpha=0.3)
    axes[1].plot(t, result["S"], label="S")
    axes[1].plot(t, result["I"], label="I")
    axes[1].plot(t, result["R"], label="R")
    axes[1].set_xlabel("Time (days)")
    axes[1].set_ylabel("Individuals")
    axes[1].set_title("SIR time series")
    axes[1].legend()
    axes[1].grid(alpha=0.3)
    return _save(fig, path)


def plot_seir(result, path):
    """Multi-state time series of the SEIR model."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key, color=STATE_COLORS[key])
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SEIR model time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(before, after, path):
    """Compare infection curves before and after isolation measures."""
    fig, axes = plt.subplots(2, 2, figsize=(12, 9))
    panels = [("I", "Infectious I"), ("E", "Exposed E"),
              ("H", "Hospitalised H"), ("R", "Recovered R")]
    for ax, (key, label) in zip(axes.ravel(), panels):
        ax.plot(before["time"], before[key], "--", label="without isolation")
        ax.plot(after["time"], after[key], "-", label="with isolation")
        ax.set_title(label)
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Individuals")
        ax.grid(alpha=0.3)
        ax.legend()
    fig.suptitle("Effect of isolation measures on transmission")
    return _save(fig, path)


def plot_spatial_frame(snapshot, grid_size, path, title=None):
    """Scatter plot of individuals coloured by state (isolated shown as triangles)."""
    fig, ax = plt.subplots(figsize=(6.5, 6))
    states = snapshot["state"]
    isolated = snapshot["isolated"]
    for state, color in STATE_COLORS.items():
        mask = (states == state) & (~isolated)
        ax.scatter(snapshot["x"][mask], snapshot["y"][mask], s=10, c=color,
                   label=state, marker="o")
        mask_iso = (states == state) & isolated
        if mask_iso.any():
            ax.scatter(snapshot["x"][mask_iso], snapshot["y"][mask_iso], s=14, c=color,
                       marker="^", edgecolors="black", linewidths=0.4)
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_aspect("equal")
    ax.set_title(title or f"Day {snapshot['day']}")
    ax.legend(loc="upper right", fontsize=8, markerscale=1.5)
    return _save(fig, path)


def plot_spatial_timeseries(history, path):
    """Time series of S, E, I, R and isolated count for the spatial model."""
    t = history["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, history[key], label=key, color=STATE_COLORS[key])
    ax.plot(t, history["isolated"], "k--", label="isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian SEIR time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_real_data_fit(time, observed_I, predictions, path, title="Fit to observed active cases"):
    """Observed active infections against fitted model predictions."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    ax.plot(time, observed_I, "ko", markersize=3, label="observed I")
    for name, pred in predictions.items():
        if pred is not None:
            ax.plot(time, pred, label=f"{name} fit")
    ax.set_xlabel("Days since start of data")
    ax.set_ylabel("Active infections")
    ax.set_title(title)
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)
