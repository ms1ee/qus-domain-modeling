"""Matplotlib figures for every model and analysis."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red",
                "R": "tab:green"}


def _save(fig, path):
    """Save and close a figure, creating the parent directory."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=120, bbox_inches="tight")
    plt.close(fig)
    return path


def plot_si_model(result, path, title="SI model"):
    """Time series of S and I."""
    fig, ax = plt.subplots(figsize=(8, 5))
    t = np.arange(len(result["S"]))
    ax.plot(t, result["S"], label="S (susceptible)")
    ax.plot(t, result["I"], label="I (infectious)")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title(title)
    ax.legend()
    ax.grid(True, alpha=0.3)
    return _save(fig, path)


def plot_sir_model(result, path, r0=None):
    """Time series and S-I phase diagram for the SIR model."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    t = np.arange(len(result["S"]))
    ax = axes[0]
    ax.plot(t, result["S"], label="S")
    ax.plot(t, result["I"], label="I")
    ax.plot(t, result["R"], label="R")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SIR time series")
    ax.legend()
    ax.grid(True, alpha=0.3)
    ax = axes[1]
    ax.plot(result["S"], result["I"], color="purple")
    ax.set_xlabel("S (susceptible)")
    ax.set_ylabel("I (infectious)")
    title = "SIR phase diagram (S-I)"
    if r0 is not None:
        title += f", R0 = {r0:.2f}"
    ax.set_title(title)
    ax.grid(True, alpha=0.3)
    return _save(fig, path)


def plot_seir_model(result, path):
    """Multi-state time series for S, E, I and R."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = result["time"]
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key, color=STATE_COLORS[key])
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SEIR model")
    ax.legend()
    ax.grid(True, alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare infectious curves with and without isolation measures."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    t = baseline["time"]
    ax = axes[0]
    ax.plot(t, baseline["I"], "--", label="I without isolation")
    ax.plot(t, isolated["I"], label="I with isolation")
    ax.plot(t, baseline["E"], "--", color="tab:orange",
            label="E without isolation")
    ax.plot(t, isolated["E"], color="tab:olive", label="E with isolation")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("Transmission curves before and after isolation")
    ax.legend(fontsize=8)
    ax.grid(True, alpha=0.3)
    ax = axes[1]
    ax.plot(t, isolated["Sq"], label="Sq (isolated susceptible)")
    ax.plot(t, isolated["Eq"], label="Eq (isolated exposed)")
    ax.plot(t, isolated["H"], label="H (hospitalised)")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("Isolation and hospital compartments")
    ax.legend(fontsize=8)
    ax.grid(True, alpha=0.3)
    return _save(fig, path)


def plot_spatial_frame(snapshot, grid_size, path):
    """Scatter plot of individual positions coloured by infection state."""
    fig, ax = plt.subplots(figsize=(6.5, 6.5))
    states = np.asarray(snapshot["state"])
    xs = np.asarray(snapshot["x"])
    ys = np.asarray(snapshot["y"])
    isolated = np.asarray(snapshot["isolated"], dtype=bool)
    for state, color in STATE_COLORS.items():
        mask = states == state
        ax.scatter(xs[mask], ys[mask], s=8, color=color, label=state)
    if isolated.any():
        ax.scatter(xs[isolated], ys[isolated], s=22, facecolors="none",
                   edgecolors="black", linewidths=0.6, label="isolated")
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_title(f"Spatial spread, day {snapshot['day']}")
    ax.legend(loc="upper right", fontsize=8)
    return _save(fig, path)


def plot_spatial_timeseries(result, path):
    """Time series of the spatial model's compartments and isolated count."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = result["time"]
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key, color=STATE_COLORS[key])
    ax.plot(t, result["isolated"], "k--", label="isolated")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("Brownian motion spatial transmission")
    ax.legend()
    ax.grid(True, alpha=0.3)
    return _save(fig, path)
