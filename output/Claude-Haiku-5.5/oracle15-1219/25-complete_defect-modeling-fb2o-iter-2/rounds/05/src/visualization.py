"""Matplotlib figures for the models, isolation study, and spatial simulation."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402  (backend must be set first)
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _finish(fig, path) -> Path:
    """Save, close, and return the path of a figure."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(target, dpi=120)
    plt.close(fig)
    return target


def plot_si_model(result: dict, path) -> Path:
    """Time series of susceptible and infectious individuals."""
    s = np.asarray(result["S"], dtype=float)
    i = np.asarray(result["I"], dtype=float)
    t = np.arange(s.size)
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, s, label="Susceptible S")
    ax.plot(t, i, label="Infectious I")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _finish(fig, path)


def plot_sir_model(result: dict, path) -> Path:
    """Phase diagram (S versus I) and time series for the SIR model."""
    s = np.asarray(result["S"], dtype=float)
    i = np.asarray(result["I"], dtype=float)
    r = np.asarray(result["R"], dtype=float)
    t = np.arange(s.size)
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    axes[0].plot(s, i, color="tab:purple")
    axes[0].set_xlabel("Susceptible S")
    axes[0].set_ylabel("Infectious I")
    axes[0].set_title("SIR phase diagram (S-I)")
    axes[0].grid(alpha=0.3)
    axes[1].plot(t, s, label="Susceptible S")
    axes[1].plot(t, i, label="Infectious I")
    axes[1].plot(t, r, label="Recovered R")
    axes[1].set_xlabel("Time (days)")
    axes[1].set_ylabel("Population")
    axes[1].set_title("SIR time series")
    axes[1].grid(alpha=0.3)
    axes[1].legend()
    return _finish(fig, path)


def plot_seir_model(result: dict, path) -> Path:
    """Multi-state time series for the SEIR model."""
    t = np.asarray(result["time"])
    fig, ax = plt.subplots(figsize=(9, 5))
    for key, label in (("S", "Susceptible S"), ("E", "Exposed E"),
                       ("I", "Infectious I"), ("R", "Recovered R")):
        ax.plot(t, np.asarray(result[key], dtype=float), label=label)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _finish(fig, path)


def plot_isolation_comparison(time, baseline: dict, isolation: dict, path) -> Path:
    """Compare infectious and recovered curves with and without isolation."""
    t = np.asarray(time)
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    axes[0].plot(t, baseline["I"], "--", label="Without isolation")
    axes[0].plot(t, isolation["I"], label="With isolation")
    axes[0].set_title("Infectious individuals I(t)")
    axes[1].plot(t, baseline["R"], "--", label="Without isolation")
    axes[1].plot(t, isolation["R"], label="With isolation")
    axes[1].set_title("Recovered R(t)")
    for ax in axes:
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Population")
        ax.grid(alpha=0.3)
        ax.legend()
    fig.suptitle("Effect of isolation measures")
    return _finish(fig, path)


def plot_spatial_timeseries(histories: dict, path) -> Path:
    """Plot infectious/exposed counts and isolation counts for each scenario."""
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    for label, hist in histories.items():
        t = np.asarray(hist["time"])
        axes[0].plot(t, hist["I"], label=f"I ({label})")
        axes[0].plot(t, hist["E"], "--", label=f"E ({label})")
        axes[1].plot(t, hist["isolated"], label=label)
    axes[0].set_title("Exposed and infectious counts")
    axes[1].set_title("Individuals in isolation")
    for ax in axes:
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Individuals")
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8)
    return _finish(fig, path)


def save_spatial_frame(snapshot: dict, grid_size, path) -> Path:
    """Scatter plot of individual positions coloured by health state."""
    fig, ax = plt.subplots(figsize=(5, 5))
    states = np.asarray(snapshot["state"])
    xs = np.asarray(snapshot["x"], dtype=float)
    ys = np.asarray(snapshot["y"], dtype=float)
    isolated = np.asarray(snapshot["is_isolated"], dtype=bool)
    for state, color in STATE_COLORS.items():
        mask = states == state
        if np.any(mask & ~isolated):
            ax.scatter(xs[mask & ~isolated], ys[mask & ~isolated], s=10,
                       c=color, label=state)
        if np.any(mask & isolated):
            ax.scatter(xs[mask & isolated], ys[mask & isolated], s=22,
                       c=color, marker="s", edgecolors="black", linewidths=0.5,
                       label=f"{state} (isolated)")
    ax.set_xlim(0, float(grid_size))
    ax.set_ylim(0, float(grid_size))
    ax.set_title(f"Day {snapshot['day']}")
    ax.set_xlabel("x")
    ax.set_ylabel("y")
    ax.legend(fontsize=7, loc="upper right")
    return _finish(fig, path)
