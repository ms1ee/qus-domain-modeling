"""Matplotlib figures for the models and simulations."""

import logging
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

logger = logging.getLogger(__name__)

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red",
                "R": "tab:green"}


def _save(fig, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    logger.info("saved figure %s", path)
    return path


def _time_axis(result, key):
    if "time" in result:
        return np.asarray(result["time"])
    return np.arange(len(result[key]))


def plot_si(result, path):
    """Time series of S and I for the SI model."""
    t = _time_axis(result, "S")
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="Susceptible S", color="tab:blue")
    ax.plot(t, result["I"], label="Infectious I", color="tab:red")
    ax.set_xlabel("Day")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SI model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir(result, path, title="SIR model"):
    """Phase diagram (S versus I) and time series of S, I, R."""
    t = _time_axis(result, "S")
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(result["S"], result["I"], color="tab:red")
    ax1.set_xlabel("Susceptible S")
    ax1.set_ylabel("Infectious I")
    ax1.set_title("Phase diagram (S-I)")
    ax1.grid(alpha=0.3)
    ax2.plot(t, result["S"], label="S", color="tab:blue")
    ax2.plot(t, result["I"], label="I", color="tab:red")
    ax2.plot(t, result["R"], label="R", color="tab:green")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Number of individuals")
    ax2.set_title("Time series")
    ax2.legend()
    ax2.grid(alpha=0.3)
    fig.suptitle(title)
    return _save(fig, path)


def plot_seir(result, path):
    """Multi-state time series of the SEIR model."""
    t = _time_axis(result, "S")
    fig, ax = plt.subplots(figsize=(9, 5))
    for key, color in (("S", "tab:blue"), ("E", "tab:orange"),
                       ("I", "tab:red"), ("R", "tab:green")):
        ax.plot(t, result[key], label=key, color=color)
    ax.set_xlabel("Day")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare epidemic curves before and after isolation measures.

    Args:
        baseline, isolated: dicts with keys "time", "I", "E", "H", "R".
    """
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    t = baseline["time"]
    ax1.plot(t, baseline["I"], "--", color="tab:red", label="I without isolation")
    ax1.plot(t, isolated["I"], color="tab:red", label="I with isolation")
    ax1.plot(t, baseline["E"], "--", color="tab:orange", label="E without isolation")
    ax1.plot(t, isolated["E"], color="tab:orange", label="E with isolation")
    ax1.set_xlabel("Day")
    ax1.set_ylabel("Number of individuals")
    ax1.set_title("Exposed and infectious")
    ax1.legend(fontsize=8)
    ax1.grid(alpha=0.3)

    ax2.plot(t, baseline["H"], "--", color="tab:purple", label="H without isolation")
    ax2.plot(t, isolated["H"], color="tab:purple", label="H with isolation")
    ax2.plot(t, baseline["R"], "--", color="tab:green", label="R without isolation")
    ax2.plot(t, isolated["R"], color="tab:green", label="R with isolation")
    ax2.set_xlabel("Day")
    ax2.set_title("Hospitalised and recovered")
    ax2.legend(fontsize=8)
    ax2.grid(alpha=0.3)
    fig.suptitle("Effect of isolation measures")
    return _save(fig, path)


def plot_spatial_timeseries(result, path):
    """Counts of each state over time for the spatial simulation."""
    t = np.asarray(result["time"])
    fig, ax = plt.subplots(figsize=(9, 5))
    for key, label, color in (
            ("S", "Susceptible", "tab:blue"),
            ("E", "Exposed", "tab:orange"),
            ("I", "Infectious", "tab:red"),
            ("R", "Recovered", "tab:green"),
            ("isolated", "Isolated", "tab:purple")):
        if key in result:
            ax.plot(t, result[key], label=label, color=color)
    ax.set_xlabel("Day")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian-motion SEIR simulation")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def save_spatial_frame(individuals, day, path, grid_size):
    """Scatter plot of individual positions coloured by infection status."""
    fig, ax = plt.subplots(figsize=(5, 5), dpi=80)
    for state, color in STATE_COLORS.items():
        members = [ind for ind in individuals if ind.state == state]
        free = [ind for ind in members if not ind.is_isolated]
        isolated = [ind for ind in members if ind.is_isolated]
        if free:
            ax.scatter([p.x for p in free], [p.y for p in free], s=8,
                       c=color, label=f"{state} ({len(members)})")
        if isolated:
            ax.scatter([p.x for p in isolated], [p.y for p in isolated],
                       s=14, c=color, marker="s", edgecolors="black",
                       linewidths=0.5)
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_title(f"Day {day} (squares = isolated)")
    ax.set_xlabel("x")
    ax.set_ylabel("y")
    ax.legend(fontsize=7, loc="upper right")
    return _save(fig, path)
