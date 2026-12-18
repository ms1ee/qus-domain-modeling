"""Matplotlib figures for every model result."""

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path, dpi=120):
    """Save a figure (creating its directory) and close it."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=dpi)
    plt.close(fig)
    return path


def plot_si_result(result, path):
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    t = result["time"]
    ax.plot(t, result["S"], label="S (susceptible)")
    ax.plot(t, result["I"], label="I (infectious)")
    ax.set(xlabel="Time (days)", ylabel="Individuals", title="SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_result(result, path):
    """Time series and phase diagram (S versus I) for the SIR model."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    t = result["time"]
    axes[0].plot(t, result["S"], label="S")
    axes[0].plot(t, result["I"], label="I")
    axes[0].plot(t, result["R"], label="R")
    axes[0].set(xlabel="Time (days)", ylabel="Individuals",
                title="SIR time series")
    axes[0].grid(alpha=0.3)
    axes[0].legend()
    axes[1].plot(result["S"], result["I"], color="tab:purple")
    axes[1].set(xlabel="S (susceptible)", ylabel="I (infectious)",
                title="SIR phase diagram")
    axes[1].grid(alpha=0.3)
    return _save(fig, path)


def plot_seir_result(result, path):
    """Multi-state time series (all compartments and a zoom on E and I)."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    t = result["time"]
    for key in ("S", "E", "I", "R"):
        axes[0].plot(t, result[key], label=key, color=STATE_COLORS[key])
    axes[0].set(xlabel="Time (days)", ylabel="Individuals", title="SEIR model")
    axes[0].grid(alpha=0.3)
    axes[0].legend()
    for key in ("E", "I"):
        axes[1].plot(t, result[key], label=key, color=STATE_COLORS[key])
    axes[1].set(xlabel="Time (days)", ylabel="Individuals",
                title="Exposed and infectious (zoom)")
    axes[1].grid(alpha=0.3)
    axes[1].legend()
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare transmission curves before (baseline) and after isolation.

    ``baseline`` and ``isolated`` are solved IsolationSEIRModel objects.
    """
    fig, axes = plt.subplots(1, 3, figsize=(17, 5))
    t_base = np.asarray(baseline.time)
    t_iso = np.asarray(isolated.time)
    axes[0].plot(t_base, baseline.I, "--", label="without isolation")
    axes[0].plot(t_iso, isolated.I, label="with isolation")
    axes[0].set(xlabel="Time (days)", ylabel="Individuals", title="Infectious I")
    axes[1].plot(t_base, baseline.E, "--", label="without isolation")
    axes[1].plot(t_iso, isolated.E, label="with isolation")
    axes[1].set(xlabel="Time (days)", ylabel="Individuals", title="Exposed E")
    axes[2].plot(t_iso, isolated.Sq, label="Sq")
    axes[2].plot(t_iso, isolated.Eq, label="Eq")
    axes[2].plot(t_iso, isolated.H, label="H (hospital)")
    axes[2].set(xlabel="Time (days)", ylabel="Individuals",
                title="Isolated and hospitalised compartments")
    for ax in axes:
        ax.grid(alpha=0.3)
        ax.legend()
    return _save(fig, path)


def plot_spatial_timeseries(history, path):
    """Time series of S, E, I, R and isolated individuals for the spatial model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = history["time"]
    for key in ("S", "E", "I", "R"):
        ax.plot(t, history[key], label=key, color=STATE_COLORS[key])
    ax.plot(t, history["isolated"], "k--", label="isolated")
    ax.set(xlabel="Time (days)", ylabel="Individuals",
           title="Spatial Brownian SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def save_spatial_frame(individuals, day, grid_size, path):
    """Render one animation frame: positions coloured by state, isolated as crosses."""
    xs = np.array([ind.x for ind in individuals])
    ys = np.array([ind.y for ind in individuals])
    states = np.array([ind.state for ind in individuals])
    isolated = np.array([ind.is_isolated for ind in individuals], dtype=bool)

    fig, ax = plt.subplots(figsize=(6, 6))
    for state in ("S", "E", "I", "R"):
        mask = states == state
        free = mask & ~isolated
        iso = mask & isolated
        ax.scatter(xs[free], ys[free], s=8, color=STATE_COLORS[state], label=state)
        if np.any(iso):
            ax.scatter(xs[iso], ys[iso], s=18, marker="x",
                       color=STATE_COLORS[state])
    ax.set(xlim=(0, grid_size), ylim=(0, grid_size), title=f"Day {day}",
           xlabel="x", ylabel="y")
    ax.set_aspect("equal")
    ax.legend(loc="upper right", fontsize=8, markerscale=2,
              title="state (x = isolated)")
    return _save(fig, path, dpi=80)
