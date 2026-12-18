"""Matplotlib figures for all models (saved as PNG files)."""

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402


def _save(fig, path):
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _time(result, length):
    t = result.get("time") if isinstance(result, dict) else None
    return np.arange(length) if t is None else np.asarray(t)


def plot_si_model(result, path):
    """Time series of S and I for the SI model."""
    t = _time(result, len(result["S"]))
    fig, ax = plt.subplots(figsize=(9, 5.5))
    ax.plot(t, result["S"], label="Susceptible (S)")
    ax.plot(t, result["I"], label="Infectious (I)")
    ax.set(title="SI model", xlabel="Time (days)", ylabel="Population")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir_model(result, path):
    """Time series and S-I phase diagram for the SIR model."""
    t = _time(result, len(result["S"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5.5))
    ax1.plot(t, result["S"], label="S")
    ax1.plot(t, result["I"], label="I")
    ax1.plot(t, result["R"], label="R")
    ax1.set(title="SIR time series", xlabel="Time (days)", ylabel="Population")
    ax1.legend()
    ax1.grid(alpha=0.3)
    ax2.plot(result["S"], result["I"], color="tab:purple")
    ax2.set(title="SIR phase diagram (S vs I)", xlabel="Susceptible (S)", ylabel="Infectious (I)")
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir_model(result, path):
    """Multi-state time series for the SEIR model."""
    t = _time(result, len(result["S"]))
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key)
    ax.set(title="SEIR model", xlabel="Time (days)", ylabel="Population")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(with_isolation, without_isolation, path):
    """Compare infectious and hospitalised curves with and without isolation."""
    t_with = _time(with_isolation, len(with_isolation["I"]))
    t_without = _time(without_isolation, len(without_isolation["I"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5.5))
    ax1.plot(t_with, with_isolation["I"], label="with isolation")
    ax1.plot(t_without, without_isolation["I"], "--", label="without isolation")
    ax1.set(title="Infectious individuals (I)", xlabel="Time (days)", ylabel="Population")
    ax1.legend()
    ax1.grid(alpha=0.3)
    ax2.plot(t_with, with_isolation["H"], label="with isolation")
    ax2.plot(t_without, without_isolation["H"], "--", label="without isolation")
    ax2.set(title="Hospitalised individuals (H)", xlabel="Time (days)", ylabel="Population")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_frame(snapshot, grid_size, path):
    """Scatter plot of individual positions coloured by infection state."""
    colors = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}
    states = np.asarray(snapshot["states"])
    x = np.asarray(snapshot["x"])
    y = np.asarray(snapshot["y"])
    isolated = np.asarray(snapshot["isolated"], dtype=bool)
    fig, ax = plt.subplots(figsize=(6.5, 6.5))
    for state, color in colors.items():
        mask = states == state
        ax.scatter(x[mask & ~isolated], y[mask & ~isolated], s=8, c=color, label=state)
        ax.scatter(x[mask & isolated], y[mask & isolated], s=14, c=color, marker="x")
    ax.set(
        title=f"Spatial spread, day {int(snapshot['day'])} (x = isolated)",
        xlim=(0, grid_size),
        ylim=(0, grid_size),
        xlabel="x (grid units)",
        ylabel="y (grid units)",
    )
    ax.legend(loc="upper right", markerscale=2)
    return _save(fig, path)


def plot_spatial_timeseries(with_isolation, without_isolation, path):
    """Time series of infectious counts and cumulative infections with/without isolation."""
    t = np.asarray(with_isolation["time"])
    ever_with = with_isolation["_population"] - with_isolation["S"]
    ever_without = without_isolation["_population"] - without_isolation["S"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5.5))
    ax1.plot(t, with_isolation["I"], label="with isolation")
    ax1.plot(t, without_isolation["I"], "--", label="without isolation")
    ax1.set(title="Infectious individuals (spatial model)", xlabel="Time (days)", ylabel="Count")
    ax1.legend()
    ax1.grid(alpha=0.3)
    ax2.plot(t, ever_with, label="with isolation")
    ax2.plot(t, ever_without, "--", label="without isolation")
    ax2.set(title="Cumulative infections (spatial model)", xlabel="Time (days)", ylabel="Count")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save(fig, path)
