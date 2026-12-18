"""Matplotlib figures for model outputs (saved as PNG files)."""

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path: str) -> None:
    """Save a figure, creating the directory if necessary, and close it."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def plot_si_result(result: dict, path: str) -> None:
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="S (susceptible)")
    ax.plot(t, result["I"], label="I (infectious)")
    ax.set_title("SI model")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.grid(alpha=0.3)
    ax.legend()
    _save(fig, path)


def plot_sir_result(result: dict, path: str) -> None:
    """Phase diagram (S vs I) and time series of S, I, R for the SIR model."""
    t = np.arange(len(result["S"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(result["S"], result["I"], color="tab:purple")
    ax1.set_title("Phase diagram (S vs I)")
    ax1.set_xlabel("Susceptible S")
    ax1.set_ylabel("Infectious I")
    ax1.grid(alpha=0.3)
    ax2.plot(t, result["S"], label="S")
    ax2.plot(t, result["I"], label="I")
    ax2.plot(t, result["R"], label="R")
    ax2.set_title("SIR time series")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Population")
    ax2.grid(alpha=0.3)
    ax2.legend()
    _save(fig, path)


def plot_seir_result(result: dict, path: str) -> None:
    """Multi-state time series of S, E, I, R for the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(result["time"], result[key], label=key)
    ax.set_title("SEIR model")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.grid(alpha=0.3)
    ax.legend()
    _save(fig, path)


def plot_isolation_comparison(baseline: dict, isolated: dict, path: str) -> None:
    """Compare infectious and isolated populations without and with isolation.

    Each dict has keys "time", "I" and "isolated" (Sq + Eq + H).
    """
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(baseline["time"], baseline["I"], "--", label="no isolation (q=0)")
    ax1.plot(isolated["time"], isolated["I"], label="with isolation")
    ax1.set_title("Infectious population")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("I")
    ax1.grid(alpha=0.3)
    ax1.legend()
    ax2.plot(baseline["time"], baseline["isolated"], "--", label="no isolation (q=0)")
    ax2.plot(isolated["time"], isolated["isolated"], label="with isolation")
    ax2.set_title("Isolated and hospitalized population (Sq+Eq+H)")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Population")
    ax2.grid(alpha=0.3)
    ax2.legend()
    _save(fig, path)


def plot_spatial_timeseries(history: dict, path: str) -> None:
    """Time series of state counts for the spatial Brownian model."""
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R", "isolated"):
        ax.plot(history["time"], history[key], label=key)
    ax.set_title("Spatial Brownian SEIR model")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.grid(alpha=0.3)
    ax.legend()
    _save(fig, path)


def save_spatial_frame(model, day: int, path: str) -> None:
    """Render individual positions and infection status for one day."""
    fig, ax = plt.subplots(figsize=(6, 6))
    for state, color in STATE_COLORS.items():
        free = [ind for ind in model.individuals if ind.state == state and not ind.is_isolated]
        iso = [ind for ind in model.individuals if ind.state == state and ind.is_isolated]
        ax.scatter([i.x for i in free], [i.y for i in free], s=8, c=color, label=state)
        if iso:
            ax.scatter([i.x for i in iso], [i.y for i in iso], s=14, c=color,
                       marker="x")
    ax.set_xlim(0, model.grid_size)
    ax.set_ylim(0, model.grid_size)
    ax.set_title(f"Day {day} (x = isolated)")
    ax.set_xlabel("x")
    ax.set_ylabel("y")
    ax.legend(loc="upper right", fontsize=8)
    _save(fig, path)
