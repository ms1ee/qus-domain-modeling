"""Matplotlib figures for all models. Figures are rendered with the Agg backend
so the program runs without a display."""

import logging
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

logger = logging.getLogger(__name__)

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    logger.info("figure saved: %s", path)
    return path


def _style(ax, xlabel, ylabel, title):
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.grid(alpha=0.3)
    ax.legend()


def plot_si(result, path):
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    t = result["time"]
    ax.plot(t, result["S"], label="Susceptible (S)")
    ax.plot(t, result["I"], label="Infectious (I)")
    _style(ax, "Time (days)", "Individuals", "SI model time series")
    return _save(fig, path)


def plot_sir(result, path):
    """Time series plus S-I and I-R phase diagrams for the SIR model."""
    fig, axes = plt.subplots(1, 3, figsize=(16, 5))
    t, S, I, R = result["time"], result["S"], result["I"], result["R"]
    ax = axes[0]
    ax.plot(t, S, label="S")
    ax.plot(t, I, label="I")
    ax.plot(t, R, label="R")
    _style(ax, "Time (days)", "Individuals", "SIR time series")
    axes[1].plot(S, I, color="tab:purple")
    axes[1].plot(S[0], I[0], "go", label="start")
    _style(axes[1], "S", "I", "Phase diagram S-I")
    axes[2].plot(I, R, color="tab:brown")
    axes[2].plot(I[0], R[0], "go", label="start")
    _style(axes[2], "I", "R", "Phase diagram I-R")
    return _save(fig, path)


def plot_seir(result, path):
    """Multi-state time series of S, E, I and R."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = result["time"]
    for state in ("S", "E", "I", "R"):
        ax.plot(t, result[state], label=state, color=STATE_COLORS[state])
    _style(ax, "Time (days)", "Individuals", f"SEIR model (R0 = {result.get('R0_basic', float('nan')):.2f})")
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare transmission curves before (baseline) and after isolation measures."""
    fig, axes = plt.subplots(1, 3, figsize=(17, 5))
    t = isolated["time"]
    axes[0].plot(t, baseline["I"], "--", label="without isolation")
    axes[0].plot(t, isolated["I"], label="with isolation")
    _style(axes[0], "Time (days)", "Infectious (I)", "Infectious cases")
    cum_base = baseline["S"][0] - baseline["S"]
    cum_iso = isolated["S"][0] - isolated["S"]
    axes[1].plot(t, cum_base, "--", label="without isolation")
    axes[1].plot(t, cum_iso, label="with isolation")
    _style(axes[1], "Time (days)", "Cumulative infections", "Cumulative infections")
    axes[2].plot(t, baseline["H"], "--", label="without isolation")
    axes[2].plot(t, isolated["H"], label="with isolation")
    _style(axes[2], "Time (days)", "Hospitalised (H)", "Hospital occupancy")
    return _save(fig, path)


def plot_spatial_timeseries(history, path):
    """Daily counts of S, E, I, R and isolated individuals."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = history["time"]
    for state in ("S", "E", "I", "R"):
        ax.plot(t, history[state], label=state, color=STATE_COLORS[state])
    ax.plot(t, history["isolated"], "k--", label="isolated")
    _style(ax, "Time (days)", "Individuals", "Spatial Brownian SEIR model")
    return _save(fig, path)


def plot_spatial_frame(snapshot, grid_size, path, title=None):
    """Scatter plot of individual positions coloured by infection status."""
    fig, ax = plt.subplots(figsize=(6.5, 6.5))
    states = np.asarray(snapshot["state"])
    xs = np.asarray(snapshot["x"])
    ys = np.asarray(snapshot["y"])
    isolated = np.asarray(snapshot["isolated"], dtype=bool)
    for state in ("S", "E", "I", "R"):
        mask = states == state
        free = mask & ~isolated
        iso = mask & isolated
        ax.scatter(xs[free], ys[free], s=10, c=STATE_COLORS[state], label=state)
        if np.any(iso):
            ax.scatter(xs[iso], ys[iso], s=18, c=STATE_COLORS[state], marker="x")
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_aspect("equal")
    ax.set_title(title or "Spatial spread")
    ax.legend(loc="upper right", fontsize=8)
    return _save(fig, path)
