"""Matplotlib figures for all models and analyses."""

import logging
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

logger = logging.getLogger(__name__)

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _finish(fig, path):
    """Save and close a figure, creating the parent directory if needed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    logger.info("figure saved: %s", path)
    return path


def plot_si(result, path):
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(result["time"], result["S"], label="S (susceptible)")
    ax.plot(result["time"], result["I"], label="I (infectious)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SI model: time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _finish(fig, path)


def plot_sir(result, path):
    """Time series and S-I phase diagram for the SIR model."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(result["time"], result["S"], label="S")
    ax1.plot(result["time"], result["I"], label="I")
    ax1.plot(result["time"], result["R"], label="R")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Population")
    ax1.set_title("SIR model: time series")
    ax1.legend()
    ax1.grid(alpha=0.3)

    ax2.plot(result["S"], result["I"], color="purple")
    ax2.set_xlabel("S (susceptible)")
    ax2.set_ylabel("I (infectious)")
    ax2.set_title("SIR phase diagram (S-I)")
    ax2.grid(alpha=0.3)
    return _finish(fig, path)


def plot_seir(result, path):
    """Multi-state time series for the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(result["time"], result[key], label=key, color=STATE_COLORS[key])
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SEIR model: multi-state time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _finish(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare trajectories with and without isolation measures."""
    fig, axes = plt.subplots(2, 2, figsize=(12, 9))
    t = baseline["time"]

    ax = axes[0, 0]
    ax.plot(t, baseline["I"], label="without isolation", color="tab:red")
    ax.plot(t, isolated["I"], label="with isolation", color="tab:red", linestyle="--")
    ax.set_title("Infectious individuals I")

    ax = axes[0, 1]
    ax.plot(t, isolated["Sq"], label="Sq (susceptible isolated)")
    ax.plot(t, isolated["Eq"], label="Eq (exposed isolated)")
    ax.plot(t, isolated["H"], label="H (hospitalised)")
    ax.set_title("Isolated and hospitalised states (with isolation)")

    ax = axes[1, 0]
    ax.plot(t, baseline["R"], label="without isolation", color="tab:green")
    ax.plot(t, isolated["R"], label="with isolation", color="tab:green", linestyle="--")
    ax.set_title("Recovered R")

    ax = axes[1, 1]
    ax.plot(t, baseline["S"], label="without isolation", color="tab:blue")
    ax.plot(t, isolated["S"], label="with isolation", color="tab:blue", linestyle="--")
    ax.set_title("Susceptible S")

    for ax in axes.flat:
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Population")
        ax.legend()
        ax.grid(alpha=0.3)
    fig.suptitle("Isolation measures: comparison of transmission curves")
    return _finish(fig, path)


def plot_spatial_timeseries(result, path):
    """Time series of state counts for the spatial Brownian model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(result["time"], result[key], label=key, color=STATE_COLORS[key])
    ax.plot(result["time"], result["isolated"], label="isolated",
            color="black", linestyle=":")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian transmission: time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _finish(fig, path)


def save_spatial_frame(model, day, path):
    """Render the positions and infection status of all individuals."""
    fig, ax = plt.subplots(figsize=(6.5, 6.5))
    for state, color in STATE_COLORS.items():
        members = [ind for ind in model.individuals
                   if ind.state == state and not ind.is_isolated]
        if members:
            ax.scatter([m.x for m in members], [m.y for m in members],
                       s=10, c=color, label=f"{state} (free)")
    isolated = [ind for ind in model.individuals if ind.is_isolated]
    if isolated:
        ax.scatter([m.x for m in isolated], [m.y for m in isolated],
                   s=30, facecolors="none", edgecolors="black",
                   marker="s", label="isolated")
    ax.set_xlim(0, model.grid_size)
    ax.set_ylim(0, model.grid_size)
    ax.set_title(f"Day {day}")
    ax.set_xlabel("x (grid units)")
    ax.set_ylabel("y (grid units)")
    ax.legend(loc="upper right", fontsize=7)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=100)
    plt.close(fig)
    return path


def make_frame_callback(frame_dir, interval):
    """Return a callback(day, model) that saves frame_<day>.png every ``interval`` days."""
    frame_dir = Path(frame_dir)
    frame_dir.mkdir(parents=True, exist_ok=True)
    interval = max(1, int(interval))

    def callback(day, model):
        if day % interval == 0:
            save_spatial_frame(model, day, frame_dir / f"frame_{day}.png")

    return callback
