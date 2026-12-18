"""Matplotlib figures for classic, isolation and spatial models (non-interactive backend)."""

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _finish(fig, path):
    """Save and close a figure, creating the output folder if necessary."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si(result, path):
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    t = result["time"]
    ax.plot(t, result["S"], label="S (susceptible)")
    ax.plot(t, result["I"], label="I (infectious)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SI model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _finish(fig, path)


def plot_sir(result, path, basic_reproduction):
    """Phase diagram (S vs I) and time series for the SIR model."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(result["S"], result["I"], color="tab:red")
    ax1.set_xlabel("Susceptible S")
    ax1.set_ylabel("Infectious I")
    ax1.set_title(f"SIR phase diagram (R0 = {basic_reproduction:.3f})")
    ax1.grid(alpha=0.3)
    t = result["time"]
    ax2.plot(t, result["S"], label="S")
    ax2.plot(t, result["I"], label="I")
    ax2.plot(t, result["R"], label="R")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Population")
    ax2.set_title("SIR time series")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _finish(fig, path)


def plot_seir(result, path):
    """Multi-state time series for the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = result["time"]
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key, color=STATE_COLORS[key])
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _finish(fig, path)


def plot_isolation_comparison(with_model, without_model, path):
    """Compare infectious counts and cumulative infections with and without isolation."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    t = with_model.time
    ax1.plot(t, with_model.I, label="with isolation", color="tab:red")
    ax1.plot(t, without_model.I, label="without isolation", color="tab:gray", linestyle="--")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Infectious I")
    ax1.set_title("Infectious population")
    ax1.legend()
    ax1.grid(alpha=0.3)
    cum_with = with_model.N - with_model.S - with_model.Sq
    cum_without = without_model.N - without_model.S - without_model.Sq
    ax2.plot(t, cum_with, label="with isolation", color="tab:purple")
    ax2.plot(t, cum_without, label="without isolation", color="tab:gray", linestyle="--")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Cumulative infections")
    ax2.set_title("Cumulative infections")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _finish(fig, path)


def plot_spatial_timeseries(history, path):
    """Counts of each state and isolated individuals over time."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = history["time"]
    for key in ("S", "E", "I", "R"):
        ax.plot(t, history[key], label=key, color=STATE_COLORS[key])
    ax.plot(t, history["isolated"], label="isolated", color="black", linestyle=":")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian transmission model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _finish(fig, path)


def save_spatial_frame(individuals, day, grid_size, path):
    """Scatter plot of individual positions coloured by state; isolated people are circled."""
    fig, ax = plt.subplots(figsize=(6, 6))
    for state, color in STATE_COLORS.items():
        people = [p for p in individuals if p.state == state]
        if people:
            ax.scatter([p.x for p in people], [p.y for p in people],
                       s=8, c=color, label=state)
    isolated = [p for p in individuals if p.is_isolated]
    if isolated:
        ax.scatter([p.x for p in isolated], [p.y for p in isolated], s=22,
                   facecolors="none", edgecolors="black", linewidths=0.6,
                   label="isolated")
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_title(f"Spatial spread, day {day}")
    ax.legend(loc="upper right", fontsize=7)
    return _finish(fig, path)
