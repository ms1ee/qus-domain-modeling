"""Matplotlib figures for the models and the analysis outputs."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path, dpi=150):
    """Save a figure (creating its folder) and close it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        fig.savefig(path, dpi=dpi, bbox_inches="tight")
    finally:
        plt.close(fig)
    return path


def _time_axis(result, length_key="S"):
    """Return the time axis of a result dict (days)."""
    if "time" in result:
        return np.asarray(result["time"], dtype=float)
    return np.arange(len(result[length_key]), dtype=float)


def plot_si(result, path):
    """Time series of S and I for the SI model."""
    time = _time_axis(result)
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(time, result["S"], label="Susceptible S")
    ax.plot(time, result["I"], label="Infected I")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir(result, path):
    """Phase diagram (S versus I) and time series of S, I and R for the SIR model."""
    time = _time_axis(result)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(result["S"], result["I"], color="tab:purple")
    ax1.set_xlabel("Susceptible S")
    ax1.set_ylabel("Infected I")
    ax1.set_title("SIR phase diagram (S-I)")
    ax1.grid(alpha=0.3)
    ax2.plot(time, result["S"], label="S")
    ax2.plot(time, result["I"], label="I")
    ax2.plot(time, result["R"], label="R")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Population")
    ax2.set_title("SIR time series")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_seir(result, path):
    """Multi-state time series of S, E, I and R for the SEIR model."""
    time = _time_axis(result)
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key, label in (("S", "Susceptible S"), ("E", "Exposed E"),
                       ("I", "Infected I"), ("R", "Recovered R")):
        ax.plot(time, result[key], label=label, color=STATE_COLORS[key])
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(before, after, path):
    """Compare transmission curves before (no isolation) and after isolation.

    ``before`` and ``after`` are solved IsolationSEIRModel objects.
    """
    time = np.asarray(before.time, dtype=float)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(time, before.I, "--", color="tab:red", label="Infected, no isolation")
    ax1.plot(time, after.I, color="tab:red", label="Infected, with isolation")
    ax1.plot(time, after.Sq + after.Eq, color="tab:gray", label="Isolated (Sq+Eq), with isolation")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Population")
    ax1.set_title("Infectious curve before and after isolation")
    ax1.grid(alpha=0.3)
    ax1.legend(fontsize=8)
    ax2.plot(time, before.R, "--", color="tab:green", label="Recovered, no isolation")
    ax2.plot(time, after.R, color="tab:green", label="Recovered, with isolation")
    ax2.plot(time, before.H, "--", color="tab:purple", label="Hospitalised, no isolation")
    ax2.plot(time, after.H, color="tab:purple", label="Hospitalised, with isolation")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Population")
    ax2.set_title("Recovered and hospitalised curves")
    ax2.grid(alpha=0.3)
    ax2.legend(fontsize=8)
    return _save(fig, path)


def plot_spatial_timeseries(result, path, baseline=None):
    """Time series of the spatial model; optional baseline (no isolation) infected curve."""
    time = _time_axis(result)
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key, label in (("S", "Susceptible"), ("E", "Exposed"),
                       ("I", "Infected"), ("R", "Recovered")):
        ax.plot(time, result[key], label=label, color=STATE_COLORS[key])
    if baseline is not None:
        ax.plot(time, baseline["I"], "--", color="black", label="Infected, no isolation")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def save_spatial_frame(snapshot, grid_size, path, title=None):
    """Draw individual positions coloured by health state (squares = isolated)."""
    x = np.asarray(snapshot["x"], dtype=float)
    y = np.asarray(snapshot["y"], dtype=float)
    states = np.asarray(snapshot["states"])
    isolated = np.asarray(snapshot["isolated"], dtype=bool)
    fig, ax = plt.subplots(figsize=(6, 6))
    for state, color in STATE_COLORS.items():
        mask = states == state
        free = mask & ~isolated
        iso = mask & isolated
        if free.any():
            ax.scatter(x[free], y[free], s=8, color=color, label=state)
        if iso.any():
            ax.scatter(x[iso], y[iso], s=16, color=color, marker="s",
                       edgecolors="black", linewidths=0.4)
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_aspect("equal")
    ax.set_title(title or f"Day {snapshot['day']}")
    ax.legend(loc="upper right", fontsize=7, markerscale=1.5)
    return _save(fig, path, dpi=100)
