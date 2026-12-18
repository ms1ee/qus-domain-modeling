"""Matplotlib figures for all model outputs (non-interactive Agg backend)."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:gray"}


def _save(fig, path):
    """Save a figure to path (creating parent folders) and close it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=120, bbox_inches="tight")
    plt.close(fig)


def plot_si_model(result, path):
    """Time series of S and I for the SI model."""
    days = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(days, result["S"], label="Susceptible (S)")
    ax.plot(days, result["I"], label="Infectious (I)")
    ax.set_xlabel("Day")
    ax.set_ylabel("Population")
    ax.set_title("SI model")
    ax.legend()
    ax.grid(alpha=0.3)
    _save(fig, path)


def plot_sir_model(result, path):
    """Time series and phase diagram (S versus I) for the SIR model."""
    days = np.arange(len(result["S"]))
    fig, (ax_ts, ax_phase) = plt.subplots(1, 2, figsize=(12, 5))
    ax_ts.plot(days, result["S"], label="S")
    ax_ts.plot(days, result["I"], label="I")
    ax_ts.plot(days, result["R"], label="R")
    ax_ts.set_xlabel("Day")
    ax_ts.set_ylabel("Population")
    ax_ts.set_title("SIR time series")
    ax_ts.legend()
    ax_ts.grid(alpha=0.3)
    ax_phase.plot(result["S"], result["I"], color="tab:purple")
    ax_phase.set_xlabel("S")
    ax_phase.set_ylabel("I")
    ax_phase.set_title("SIR phase diagram (S-I plane)")
    ax_phase.grid(alpha=0.3)
    _save(fig, path)


def plot_seir_model(result, path):
    """Multi-state time series for the SEIR model."""
    days = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(days, result[key], label=key)
    ax.set_xlabel("Day")
    ax.set_ylabel("Population")
    ax.set_title("SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    _save(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare infectious and exposed curves with and without isolation."""
    fig, (ax_i, ax_e) = plt.subplots(1, 2, figsize=(12, 5))
    ax_i.plot(baseline["time"], baseline["I"], "--", label="without isolation")
    ax_i.plot(isolated["time"], isolated["I"], label="with isolation")
    ax_i.set_title("Infectious (I)")
    ax_e.plot(baseline["time"], baseline["E"], "--", label="without isolation")
    ax_e.plot(isolated["time"], isolated["E"], label="with isolation")
    ax_e.set_title("Exposed (E)")
    for ax in (ax_i, ax_e):
        ax.set_xlabel("Day")
        ax.set_ylabel("Population")
        ax.legend()
        ax.grid(alpha=0.3)
    fig.suptitle("Effect of isolation measures")
    _save(fig, path)


def plot_spatial_timeseries(history, path):
    """Time series of compartment counts for the spatial Brownian model."""
    days = history["time"]
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R", "isolated"):
        ax.plot(days, history[key], label=key)
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian transmission")
    ax.legend()
    ax.grid(alpha=0.3)
    _save(fig, path)


def save_spatial_frame(individuals, day, grid_size, path):
    """Draw the positions and infection status of all individuals on one day."""
    fig, ax = plt.subplots(figsize=(6, 6))
    for state, color in STATE_COLORS.items():
        free = [ind for ind in individuals if ind.state == state and not ind.is_isolated]
        isolated = [ind for ind in individuals if ind.state == state and ind.is_isolated]
        if free:
            ax.scatter([ind.x for ind in free], [ind.y for ind in free],
                       s=8, c=color, label=state)
        if isolated:
            ax.scatter([ind.x for ind in isolated], [ind.y for ind in isolated],
                       s=18, c=color, marker="x")
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_title(f"Day {day} (x = isolated)")
    ax.legend(loc="upper right", fontsize=8)
    _save(fig, path)
