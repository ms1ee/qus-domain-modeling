"""Matplotlib figures for all models and spatial simulations."""

import os

import matplotlib

matplotlib.use("Agg")  # headless rendering; no display required
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {
    "S": "tab:blue",
    "E": "tab:orange",
    "I": "tab:red",
    "R": "tab:green",
}
STATES = ("S", "E", "I", "R")


def _save_figure(fig, path):
    """Save and close a figure, creating the directory if needed."""
    try:
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        fig.tight_layout()
        fig.savefig(path, dpi=120)
    except OSError as exc:
        raise OSError(f"cannot save figure {path}: {exc}") from exc
    finally:
        plt.close(fig)
    return path


def plot_si_result(result, path):
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.plot(t, result["S"], color=STATE_COLORS["S"], label="Susceptible (S)")
    ax.plot(t, result["I"], color=STATE_COLORS["I"], label="Infectious (I)")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save_figure(fig, path)


def plot_sir_result(result, path):
    """Phase diagram (S versus I) and time series for the SIR model."""
    t = np.arange(len(result["S"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(result["S"], result["I"], color=STATE_COLORS["I"])
    ax1.set_xlabel("S")
    ax1.set_ylabel("I")
    ax1.set_title("SIR phase diagram (S-I)")
    ax1.grid(alpha=0.3)
    ax2.plot(t, result["S"], color=STATE_COLORS["S"], label="S")
    ax2.plot(t, result["I"], color=STATE_COLORS["I"], label="I")
    ax2.plot(t, result["R"], color=STATE_COLORS["R"], label="R")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Individuals")
    ax2.set_title("SIR time series")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save_figure(fig, path)


def plot_seir_result(result, path):
    """Multi-state time series for the SEIR model."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5))
    for state in ("S", "E", "I", "R"):
        ax.plot(t, result[state], color=STATE_COLORS[state], label=state)
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SEIR model time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save_figure(fig, path)


def plot_isolation_comparison(with_model, without_model, path):
    """Compare infectious and cumulative infection curves with and without isolation.

    Both arguments are solved IsolationSEIRModel instances.
    """
    t = with_model.time
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(t, without_model.I, "--", color=STATE_COLORS["I"], label="I without isolation")
    ax1.plot(t, with_model.I, color=STATE_COLORS["I"], label="I with isolation")
    ax1.plot(t, without_model.E, "--", color=STATE_COLORS["E"], label="E without isolation")
    ax1.plot(t, with_model.E, color=STATE_COLORS["E"], label="E with isolation")
    ax1.set_xlabel("Day")
    ax1.set_ylabel("Individuals")
    ax1.set_title("Infectious and exposed curves")
    ax1.legend(fontsize=8)
    ax1.grid(alpha=0.3)

    cumulative_with = with_model.N - with_model.S
    cumulative_without = without_model.N - without_model.S
    ax2.plot(t, cumulative_without, "--", color="black", label="cumulative, no isolation")
    ax2.plot(t, cumulative_with, color="black", label="cumulative, with isolation")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Individuals")
    ax2.set_title("Cumulative infections")
    ax2.legend(fontsize=8)
    ax2.grid(alpha=0.3)
    return _save_figure(fig, path)


def plot_spatial_frame(snapshot, grid_size, path):
    """Scatter plot of individual positions coloured by infection state."""
    x = snapshot["x"]
    y = snapshot["y"]
    states = snapshot["states"]
    isolated = snapshot["isolated"]
    fig, ax = plt.subplots(figsize=(6, 6))
    for state in STATES:
        mask = states == state
        if np.any(mask):
            ax.scatter(x[mask], y[mask], s=10, color=STATE_COLORS[state], label=state)
    if np.any(isolated):
        ax.scatter(x[isolated], y[isolated], s=40, facecolors="none",
                   edgecolors="black", label="isolated")
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_xlabel("x")
    ax.set_ylabel("y")
    ax.set_title(f"Spatial spread, day {snapshot['day']}")
    ax.legend(loc="upper right", fontsize=7)
    return _save_figure(fig, path)


def plot_spatial_timeseries(history, path, baseline=None):
    """Time series of the spatial SEIR counts; optional no-isolation baseline."""
    t = history["time"]
    fig, ax = plt.subplots(figsize=(9, 5))
    for state in STATES:
        ax.plot(t, history[state], color=STATE_COLORS[state],
                label=f"{state} (with isolation)")
    if baseline is not None:
        ax.plot(t, baseline["I"], "--", color="black", label="I (no isolation)")
    ax.plot(t, history["isolated"], ":", color="gray", label="isolated (with isolation)")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian motion SEIR model")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    return _save_figure(fig, path)
