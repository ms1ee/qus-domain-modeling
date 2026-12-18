"""Matplotlib figures for all models (non-interactive backend)."""

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    """Save a figure to disk, creating the directory if needed."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si(result, path):
    """Time series of S and I for the SI model."""
    days = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(days, result["S"], label="Susceptible S")
    ax.plot(days, result["I"], label="Infectious I")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir(result, path):
    """Phase diagram (S versus I) and time series of S, I, R for the SIR model."""
    days = np.arange(len(result["S"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(result["S"], result["I"], color="tab:purple")
    ax1.set_xlabel("S")
    ax1.set_ylabel("I")
    ax1.set_title("SIR phase diagram (S vs I)")
    ax1.grid(alpha=0.3)
    ax2.plot(days, result["S"], label="S")
    ax2.plot(days, result["I"], label="I")
    ax2.plot(days, result["R"], label="R")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Individuals")
    ax2.set_title("SIR time series")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_seir(result, path):
    """Multi-state time series of S, E, I, R for the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5))
    for key, color in (("S", "tab:blue"), ("E", "tab:orange"), ("I", "tab:red"),
                       ("R", "tab:green")):
        ax.plot(result["time"], result[key], label=key, color=color)
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare transmission curves without and with isolation measures."""
    fig, axes = plt.subplots(2, 2, figsize=(12, 9))
    panels = [
        (axes[0, 0], "Infectious I", lambda d: d["I"]),
        (axes[0, 1], "Exposed (E + Eq)", lambda d: d["E"] + d["Eq"]),
        (axes[1, 0], "Hospitalised H", lambda d: d["H"]),
        (axes[1, 1], "Isolated susceptible Sq", lambda d: d["Sq"]),
    ]
    for ax, title, getter in panels:
        ax.plot(baseline["time"], getter(baseline), label="without isolation")
        ax.plot(isolated["time"], getter(isolated), label="with isolation")
        ax.set_title(title)
        ax.set_xlabel("Day")
        ax.set_ylabel("Individuals")
        ax.grid(alpha=0.3)
        ax.legend()
    fig.suptitle("Isolation measures: transmission curves before and after isolation")
    return _save(fig, path)


def plot_spatial_frame(snapshot, grid_size, path, title=""):
    """Scatter plot of individual positions coloured by health state.

    Isolated individuals are drawn with 'x' markers.
    """
    x = np.asarray(snapshot["x"])
    y = np.asarray(snapshot["y"])
    states = np.asarray(snapshot["states"])
    isolated = np.asarray(snapshot["isolated"], dtype=bool)
    fig, ax = plt.subplots(figsize=(6.5, 6.5))
    for state, color in STATE_COLORS.items():
        mask = states == state
        free = mask & ~isolated
        iso = mask & isolated
        if np.any(free):
            ax.scatter(x[free], y[free], s=8, c=color, label=state)
        if np.any(iso):
            ax.scatter(x[iso], y[iso], s=16, c=color, marker="x",
                       label=f"{state} (isolated)")
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_aspect("equal")
    ax.set_title(title)
    ax.legend(loc="upper right", fontsize=7, markerscale=1.5)
    return _save(fig, path)


def plot_spatial_timeseries(result, path, baseline=None):
    """Spatial model time series; compares infectious counts with and without isolation."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    t = result["time"]
    for key in ("S", "E", "I", "R"):
        ax1.plot(t, result[key], label=key, color=STATE_COLORS[key])
    ax1.plot(t, result["isolated"], label="isolated", color="gray", linestyle="--")
    ax1.set_xlabel("Day")
    ax1.set_ylabel("Individuals")
    ax1.set_title("Spatial Brownian model (with isolation strategy)")
    ax1.grid(alpha=0.3)
    ax1.legend()
    ax2.plot(t, result["I"], label="infectious, with isolation")
    if baseline is not None:
        ax2.plot(baseline["time"], baseline["I"], label="infectious, no isolation")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Infectious individuals")
    ax2.set_title("Inhibition of transmission by isolation")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)
