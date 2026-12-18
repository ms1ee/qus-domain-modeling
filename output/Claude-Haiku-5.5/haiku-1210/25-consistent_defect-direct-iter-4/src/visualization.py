"""Matplotlib figures for all models. Figures are written to disk (no GUI)."""

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402  (backend must be set first)
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "#7f7f7f", "E": "#ff9900", "I": "#d62728", "R": "#2ca02c"}


def _save(fig, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si(result, path):
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    t = result["time"]
    ax.plot(t, result["S"], label="Susceptible S")
    ax.plot(t, result["I"], label="Infectious I")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir(result, path):
    """Phase diagram (S versus I) and time series for the SIR model."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    axes[0].plot(result["S"], result["I"], color="tab:purple")
    axes[0].set_xlabel("S (susceptible)")
    axes[0].set_ylabel("I (infectious)")
    axes[0].set_title("SIR phase diagram")
    axes[0].grid(alpha=0.3)

    t = result["time"]
    axes[1].plot(t, result["S"], label="S")
    axes[1].plot(t, result["I"], label="I")
    axes[1].plot(t, result["R"], label="R")
    axes[1].set_xlabel("Time (days)")
    axes[1].set_ylabel("Number of individuals")
    axes[1].set_title("SIR time series")
    axes[1].grid(alpha=0.3)
    axes[1].legend()
    return _save(fig, path)


def plot_seir(result, path):
    """Multi-state time series for the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = result["time"]
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(before, after, path):
    """Transmission curves before and after isolation measures."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    t = after["time"]
    axes[0].plot(t, before["I"], "--", label="I without isolation")
    axes[0].plot(t, after["I"], label="I with isolation")
    axes[0].plot(t, before["E"], "--", label="E without isolation")
    axes[0].plot(t, after["E"], label="E with isolation")
    axes[0].set_xlabel("Time (days)")
    axes[0].set_ylabel("Number of individuals")
    axes[0].set_title("Effect of isolation on transmission")
    axes[0].grid(alpha=0.3)
    axes[0].legend()

    axes[1].plot(t, after["Sq"], label="Sq (isolated susceptible)")
    axes[1].plot(t, after["Eq"], label="Eq (isolated exposed)")
    axes[1].plot(t, after["H"], label="H (hospitalised)")
    axes[1].set_xlabel("Time (days)")
    axes[1].set_ylabel("Number of individuals")
    axes[1].set_title("Isolated and hospitalised compartments")
    axes[1].grid(alpha=0.3)
    axes[1].legend()
    return _save(fig, path)


def plot_spatial_timeseries(result, path):
    """Counts of each state and of isolated individuals over time."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = result["time"]
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], color=STATE_COLORS[key], label=key)
    ax.plot(t, result["isolated"], "k--", label="isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian-motion SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def save_spatial_frames(snapshots, out_dir, grid_size, cell_size):
    """Save one PNG per snapshot as frame_<day>.png. Returns the file paths."""
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for snap in snapshots:
        day = int(round(snap["day"]))
        fig, ax = plt.subplots(figsize=(6, 6))
        for state, color in STATE_COLORS.items():
            mask = snap["state"] == state
            if not np.any(mask):
                continue
            iso = mask & snap["isolated"]
            free = mask & ~snap["isolated"]
            ax.scatter(snap["x"][free], snap["y"][free], s=8, c=color, label=state)
            if np.any(iso):
                ax.scatter(snap["x"][iso], snap["y"][iso], s=18, facecolors="none",
                           edgecolors="black", linewidths=0.6)
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ticks = np.arange(0, grid_size + 1, cell_size)
        ax.set_xticks(ticks)
        ax.set_yticks(ticks)
        ax.grid(alpha=0.3)
        ax.set_title(f"Day {day} (black rings = isolated)")
        ax.legend(loc="upper right", fontsize=8, markerscale=1.5)
        path = os.path.join(out_dir, "frame_%d.png" % day)
        fig.savefig(path, dpi=90)
        plt.close(fig)
        paths.append(path)
    return paths


def plot_fit(t, observed, predictions, path, title="Model fit to observed infected cases"):
    """Observed infected series against model predictions."""
    fig, ax = plt.subplots(figsize=(10, 5.5))
    ax.plot(t, observed, "k.", label="observed I")
    for name, pred in predictions.items():
        ax.plot(t, pred, label=name)
    ax.set_xlabel("Day index")
    ax.set_ylabel("Active confirmed cases")
    ax.set_title(title)
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)
