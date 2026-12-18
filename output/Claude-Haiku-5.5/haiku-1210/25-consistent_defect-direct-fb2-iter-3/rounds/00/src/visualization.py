"""Matplotlib figure generation for all model outputs (headless, Agg backend)."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _finish(fig, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return str(path)


def plot_si(result, path):
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    t = result["time"]
    ax.plot(t, result["S"], color=STATE_COLORS["S"], label="Susceptible (S)")
    ax.plot(t, result["I"], color=STATE_COLORS["I"], label="Infectious (I)")
    ax.set(xlabel="Time (days)", ylabel="Individuals", title="SI model")
    ax.grid(True, alpha=0.3)
    ax.legend()
    return _finish(fig, path)


def plot_sir(result, path):
    """Phase diagram (S vs I) and time series of S, I, R for the SIR model."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    axes[0].plot(result["S"], result["I"], color="tab:purple")
    axes[0].set(xlabel="Susceptible S", ylabel="Infectious I",
                title="SIR phase diagram (S vs I)")
    axes[0].grid(True, alpha=0.3)
    t = result["time"]
    axes[1].plot(t, result["S"], color=STATE_COLORS["S"], label="S")
    axes[1].plot(t, result["I"], color=STATE_COLORS["I"], label="I")
    axes[1].plot(t, result["R"], color=STATE_COLORS["R"], label="R")
    axes[1].set(xlabel="Time (days)", ylabel="Individuals", title="SIR time series")
    axes[1].grid(True, alpha=0.3)
    axes[1].legend()
    return _finish(fig, path)


def plot_seir(result, path):
    """Multi-state time series of S, E, I, R for the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = result["time"]
    for state in ("S", "E", "I", "R"):
        ax.plot(t, result[state], color=STATE_COLORS[state], label=state)
    ax.set(xlabel="Time (days)", ylabel="Individuals", title="SEIR model")
    ax.grid(True, alpha=0.3)
    ax.legend()
    return _finish(fig, path)


def plot_data_fit(dates, observed, fitted, path):
    """Observed data (markers) against fitted model curves."""
    fig, ax = plt.subplots(figsize=(10, 5.5))
    for name, values in observed.items():
        ax.plot(dates, values, "o", ms=3, label=f"{name} observed")
    for name, values in fitted.items():
        ax.plot(dates, values, "-", label=f"{name} fitted")
    ax.set(xlabel="Date", ylabel="Individuals", title="Model fit to Hubei COVID-19 data")
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=8)
    fig.autofmt_xdate()
    return _finish(fig, path)


def plot_isolation_comparison(scenarios, path):
    """Infectious curves and isolated populations before and after isolation."""
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5))
    for label, res in scenarios.items():
        axes[0].plot(res["time"], res["I"], label=label)
        axes[1].plot(res["time"], res["Sq"] + res["Eq"], label=label)
    axes[0].set(xlabel="Time (days)", ylabel="Infectious individuals I",
                title="Transmission curves with and without isolation")
    axes[1].set(xlabel="Time (days)", ylabel="Isolated individuals (Sq + Eq)",
                title="Isolated population")
    for ax in axes:
        ax.grid(True, alpha=0.3)
        ax.legend()
    return _finish(fig, path)


def plot_spatial_timeseries(result, path):
    """Time series of compartment counts in the spatial simulation."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = result["time"]
    for state in ("S", "E", "I", "R"):
        ax.plot(t, result[state], color=STATE_COLORS[state], label=state)
    ax.plot(t, result["isolated"], "k--", label="isolated")
    ax.set(xlabel="Time (days)", ylabel="Individuals",
           title="Spatial Brownian model: population time series")
    ax.grid(True, alpha=0.3)
    ax.legend()
    return _finish(fig, path)


def save_spatial_frames(snapshots, grid_size, out_dir):
    """Save one scatter-plot frame per snapshot as frame_<day>.png."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for snap in snapshots:
        fig, ax = plt.subplots(figsize=(6.5, 6.5))
        states, x, y, iso = snap["states"], snap["x"], snap["y"], snap["isolated"]
        for state, color in STATE_COLORS.items():
            free = (states == state) & (~iso)
            ax.scatter(x[free], y[free], s=8, color=color, label=state)
            held = (states == state) & iso
            if held.any():
                ax.scatter(x[held], y[held], s=16, color=color, marker="x",
                           label=f"{state} (isolated)")
        ax.set(xlim=(0, grid_size), ylim=(0, grid_size), xlabel="x (grid units)",
               ylabel="y (grid units)", title=f"Day {snap['day']}")
        ax.legend(loc="upper right", fontsize=7)
        path = out_dir / f"frame_{snap['day']}.png"
        fig.savefig(path, dpi=100)
        plt.close(fig)
        paths.append(str(path))
    return paths
