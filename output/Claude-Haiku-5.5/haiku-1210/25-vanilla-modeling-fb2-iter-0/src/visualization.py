"""Matplotlib figures for every model and analysis of the project."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

DPI = 150
STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _finish(fig, path):
    """Save the figure to path, close it and return the path as a string."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(target, dpi=DPI)
    plt.close(fig)
    return str(target)


def plot_si(result, path):
    """Time series of S and I for the SI model."""
    days = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(days, result["S"], label="Susceptible (S)")
    ax.plot(days, result["I"], label="Infectious (I)")
    ax.set(xlabel="Day", ylabel="Number of individuals", title="SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _finish(fig, path)


def plot_sir(result, path):
    """Phase diagram (S vs I) and S, I, R time series for the SIR model."""
    days = np.arange(len(result["S"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(result["S"], result["I"], color="purple")
    ax1.scatter([result["S"][0]], [result["I"][0]], color="black", zorder=3, label="start")
    ax1.set(xlabel="Susceptible S", ylabel="Infectious I", title="SIR phase diagram (S vs I)")
    ax1.grid(alpha=0.3)
    ax1.legend()
    ax2.plot(days, result["S"], label="S")
    ax2.plot(days, result["I"], label="I")
    ax2.plot(days, result["R"], label="R")
    ax2.set(xlabel="Day", ylabel="Number of individuals", title="SIR time series")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _finish(fig, path)


def plot_seir(result, path):
    """Multi-state time series for the SEIR model."""
    time = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key, label in (("S", "Susceptible"), ("E", "Exposed"),
                       ("I", "Infectious"), ("R", "Recovered")):
        ax.plot(time, result[key], label=label)
    ax.set(xlabel="Day", ylabel="Number of individuals", title="SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _finish(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare transmission curves without and with isolation.

    Each dict has keys "time", "I", "H", "isolated" and "cumulative".
    """
    panels = [("I", "Infectious I"), ("H", "Hospital treatment H"),
              ("isolated", "Isolated (Sq + Eq)"), ("cumulative", "Cumulative infections")]
    fig, axes = plt.subplots(2, 2, figsize=(12, 9))
    for ax, (key, title) in zip(axes.ravel(), panels):
        ax.plot(baseline["time"], baseline[key], "--", label="No isolation (q = 0)")
        ax.plot(isolated["time"], isolated[key], "-", label="With isolation")
        ax.set(xlabel="Day", ylabel="Number of individuals", title=title)
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8)
    fig.suptitle("Effect of isolation measures on transmission")
    return _finish(fig, path)


def plot_spatial_timeseries(result, path):
    """Time series of state counts and isolated individuals for the spatial model."""
    time = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(time, result[key], color=STATE_COLORS[key], label=key)
    ax.plot(time, result["isolated"], "k--", label="Isolated")
    ax.set(xlabel="Day", ylabel="Number of individuals",
           title="Spatial Brownian SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _finish(fig, path)


def save_spatial_frame(model, day, path):
    """Scatter plot of individual positions coloured by health state."""
    fig, ax = plt.subplots(figsize=(6, 6))
    for state, color in STATE_COLORS.items():
        members = [ind for ind in model.individuals
                   if ind.state == state and not ind.is_isolated]
        if members:
            ax.scatter([m.x for m in members], [m.y for m in members],
                       s=10, color=color, label=state)
    isolated = [ind for ind in model.individuals if ind.is_isolated]
    if isolated:
        ax.scatter([m.x for m in isolated], [m.y for m in isolated], s=28,
                   facecolors="none", edgecolors="black", marker="s", label="isolated")
    ax.set_xlim(0, model.grid_size)
    ax.set_ylim(0, model.grid_size)
    ax.set_aspect("equal")
    ax.set(xlabel="x (grid units)", ylabel="y (grid units)", title=f"Day {day}")
    ax.legend(loc="upper right", fontsize=7)
    return _finish(fig, path)
