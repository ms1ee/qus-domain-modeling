"""Matplotlib figures for every model in the project (non-interactive Agg backend)."""

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402  (backend must be set first)
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _finish(fig, path):
    """Save the figure, close it and return the path."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si(result, path, title="SI model: susceptible and infectious over time"):
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="S (susceptible)")
    ax.plot(t, result["I"], label="I (infectious)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title(title)
    ax.legend()
    ax.grid(alpha=0.3)
    return _finish(fig, path)


def plot_sir(result, path):
    """Phase diagram (S versus I) and time series of S, I and R for the SIR model."""
    t = np.arange(len(result["S"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(result["S"], result["I"], color="tab:red")
    ax1.set_xlabel("S (susceptible)")
    ax1.set_ylabel("I (infectious)")
    ax1.set_title("SIR phase diagram (S vs I)")
    ax1.grid(alpha=0.3)
    ax2.plot(t, result["S"], label="S")
    ax2.plot(t, result["I"], label="I")
    ax2.plot(t, result["R"], label="R")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Population")
    ax2.set_title("SIR time series")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _finish(fig, path)


def plot_seir(result, path):
    """Multi-state time series of S, E, I and R for the SEIR model."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], color=STATE_COLORS[key], label=key)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SEIR model compartments")
    ax.legend()
    ax.grid(alpha=0.3)
    return _finish(fig, path)


def plot_isolation_comparison(before, after, path):
    """Compare I, H and R with (solid) and without (dashed) isolation measures."""
    fig, axes = plt.subplots(1, 3, figsize=(16, 5))
    panels = (("I", "Infectious I"), ("H", "Hospitalised H"), ("R", "Recovered R"))
    for ax, (key, title) in zip(axes, panels):
        ax.plot(before["time"], before[key], "--", label="without isolation")
        ax.plot(after["time"], after[key], "-", label="with isolation")
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Population")
        ax.set_title(title)
        ax.legend()
        ax.grid(alpha=0.3)
    fig.suptitle("Effect of isolation measures on transmission")
    return _finish(fig, path)


def plot_spatial_timeseries(results, path):
    """Left: S, E, I, R of the first scenario. Right: I for every isolation scenario."""
    names = list(results.keys())
    first = results[names[0]]
    t = first["time"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))
    for key in ("S", "E", "I", "R"):
        ax1.plot(t, first[key], color=STATE_COLORS[key], label=key)
    ax1.set_title(f"Spatial SEIR with Brownian motion ({names[0]})")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Individuals")
    ax1.legend()
    ax1.grid(alpha=0.3)
    for name in names:
        ax2.plot(results[name]["time"], results[name]["I"], label=name)
    ax2.set_title("Infectious individuals by isolation strategy")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Infectious individuals")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _finish(fig, path)


def save_spatial_frame(individuals, day, grid_size, path):
    """Scatter plot of individual positions coloured by infection state."""
    fig, ax = plt.subplots(figsize=(6, 6))
    for state, color in STATE_COLORS.items():
        pts = np.array([(ind.x, ind.y) for ind in individuals if ind.state == state])
        if pts.size:
            ax.scatter(pts[:, 0], pts[:, 1], s=10, c=color, label=state)
    isolated = np.array([(ind.x, ind.y) for ind in individuals if ind.is_isolated])
    if isolated.size:
        ax.scatter(isolated[:, 0], isolated[:, 1], s=16, marker="x", c="black",
                   label="isolated")
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_title(f"Spatial spread, day {day}")
    ax.set_xlabel("x (grid units)")
    ax.set_ylabel("y (grid units)")
    ax.legend(loc="upper right", fontsize=7)
    return _finish(fig, path)
