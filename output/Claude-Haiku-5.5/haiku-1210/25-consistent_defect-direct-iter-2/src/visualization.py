"""Plotting helpers for all models and analyses (saved as PNG files)."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # non-interactive backend so the program runs without a display
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si_result(result, time, path):
    """Time series of the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(time, result["S"], label="Susceptible S")
    ax.plot(time, result["I"], label="Infectious I")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SI model (N=10000, beta=0.01, r=10)")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir_result(result, time, path, basic_reproduction):
    """Time series and S-I phase diagram of the SIR model."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    ax = axes[0]
    ax.plot(time, result["S"], label="S")
    ax.plot(time, result["I"], label="I")
    ax.plot(time, result["R"], label="R")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title(f"SIR time series (R0 = {basic_reproduction:.2f})")
    ax.legend()
    ax.grid(alpha=0.3)

    ax = axes[1]
    ax.plot(result["S"], result["I"], color="purple")
    ax.scatter([result["S"][0]], [result["I"][0]], color="green", label="start")
    ax.scatter([result["S"][-1]], [result["I"][-1]], color="red", label="end")
    ax.set_xlabel("Susceptible S")
    ax.set_ylabel("Infectious I")
    ax.set_title("SIR phase diagram (S-I plane)")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir_result(result, path):
    """Multi-state time series of the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for state in ("S", "E", "I", "R"):
        ax.plot(result["time"], result[state], label=state, color=STATE_COLORS[state])
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SEIR model (N=10000, beta=0.03, sigma=0.1, gamma=0.1, r=20)")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolated, time, path):
    """Compare transmission curves before (baseline) and after isolation measures.

    Args:
        baseline: dict with arrays I, E, Sq, Eq, H for the no-isolation run.
        isolated: dict with arrays I, E, Sq, Eq, H for the isolation run.
    """
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    ax = axes[0]
    ax.plot(time, baseline["I"], label="Infectious I (no isolation)", color="tab:red", linestyle="--")
    ax.plot(time, isolated["I"], label="Infectious I (with isolation)", color="tab:red")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Effect of isolation on infectious individuals")
    ax.legend()
    ax.grid(alpha=0.3)

    ax = axes[1]
    ax.plot(time, isolated["Sq"], label="Sq (isolated susceptible)")
    ax.plot(time, isolated["Eq"], label="Eq (isolated exposed)")
    ax.plot(time, isolated["H"], label="H (hospitalised)")
    ax.plot(time, baseline["E"], label="E (no isolation)", linestyle="--", color="tab:orange")
    ax.plot(time, isolated["E"], label="E (with isolation)", color="tab:orange")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Isolated compartments and exposed individuals")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_frame(frame, grid_size, path):
    """Scatter plot of individual positions coloured by infection state."""
    fig, ax = plt.subplots(figsize=(7, 7))
    states = frame["state"]
    isolated = frame["isolated"]
    for state, color in STATE_COLORS.items():
        free = (states == state) & (~isolated)
        iso = (states == state) & isolated
        ax.scatter(frame["x"][free], frame["y"][free], s=8, color=color, label=state)
        if np.any(iso):
            ax.scatter(frame["x"][iso], frame["y"][iso], s=18, color=color, marker="x")
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_aspect("equal")
    ax.set_title(f"Spatial spread, day {frame['time']:.0f} (x = isolated)")
    ax.legend(loc="upper right", fontsize=8)
    return _save(fig, path)


def plot_spatial_timeseries(history, path):
    """Counts of S, E, I, R and isolated individuals over time."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for state in ("S", "E", "I", "R"):
        ax.plot(history["time"], history[state], label=state, color=STATE_COLORS[state])
    ax.plot(history["time"], history["isolated"], label="isolated", linestyle="--", color="black")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian SEIR simulation")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_model_fit(time, observed, predictions, path, title):
    """Compare observed daily infections with model predictions."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    ax.plot(time, observed, "ko", markersize=3, label="observed I")
    for name, values in predictions.items():
        if values is not None:
            ax.plot(time, values, label=f"{name} fit")
    ax.set_xlabel("Day index")
    ax.set_ylabel("Active infected cases")
    ax.set_title(title)
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)
