"""Matplotlib figures for every model and the spatial animation frames."""

import os

import matplotlib

matplotlib.use("Agg")  # headless rendering
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si(result, path):
    """Time series of the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    t = result["time"]
    ax.plot(t, result["S"], color=STATE_COLORS["S"], label="S (susceptible)")
    ax.plot(t, result["I"], color=STATE_COLORS["I"], label="I (infectious)")
    ax.set(xlabel="Time (days)", ylabel="Individuals", title="SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir(result, path):
    """Time series and S-I phase diagram of the SIR model."""
    fig, (ax_ts, ax_ph) = plt.subplots(1, 2, figsize=(13, 5))
    t = result["time"]
    for key, label in (("S", "S (susceptible)"), ("I", "I (infectious)"), ("R", "R (recovered)")):
        ax_ts.plot(t, result[key], color=STATE_COLORS[key], label=label)
    ax_ts.set(xlabel="Time (days)", ylabel="Individuals",
              title=f"SIR time series (R0 = {result['R0_basic']:.2f})")
    ax_ts.grid(alpha=0.3)
    ax_ts.legend()
    ax_ph.plot(result["S"], result["I"], color="tab:purple")
    ax_ph.scatter([result["S"][0]], [result["I"][0]], color="k", zorder=3, label="start")
    ax_ph.set(xlabel="S (susceptible)", ylabel="I (infectious)", title="SIR phase diagram")
    ax_ph.grid(alpha=0.3)
    ax_ph.legend()
    return _save(fig, path)


def plot_seir(result, path):
    """Multi-state time series of the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = result["time"]
    for key, label in (("S", "S"), ("E", "E (exposed)"), ("I", "I (infectious)"), ("R", "R (recovered)")):
        ax.plot(t, result[key], color=STATE_COLORS[key], label=label)
    ax.set(xlabel="Time (days)", ylabel="Individuals", title="SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare E and I with and without isolation, and show isolated and hospitalised groups."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    t = baseline["time"]
    ax1.plot(t, baseline["I"], "--", color="tab:red", label="I without isolation")
    ax1.plot(t, isolated["I"], color="tab:red", label="I with isolation")
    ax1.plot(t, baseline["E"], "--", color="tab:orange", label="E without isolation")
    ax1.plot(t, isolated["E"], color="tab:orange", label="E with isolation")
    ax1.set(xlabel="Time (days)", ylabel="Individuals", title="Effect of isolation on transmission")
    ax1.grid(alpha=0.3)
    ax1.legend()
    ax2.plot(t, isolated["Sq"], label="Sq (isolated susceptible)")
    ax2.plot(t, isolated["Eq"], label="Eq (isolated exposed)")
    ax2.plot(t, isolated["H"], label="H (hospitalised)")
    ax2.set(xlabel="Time (days)", ylabel="Individuals", title="Isolated and hospitalised groups")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_spatial_timeseries(full, baseline, path):
    """Spatial model time series with isolation and the no-isolation infectious curve."""
    fig, ax = plt.subplots(figsize=(10, 5.5))
    t = full["time"]
    for key in ("S", "E", "I", "R"):
        ax.plot(t, full[key], color=STATE_COLORS[key], label=f"{key} (with isolation)")
    ax.plot(t, baseline["I"], "k--", label="I (no isolation)")
    ax.plot(t, full["isolated"], ":", color="tab:purple", label="isolated individuals")
    ax.set(xlabel="Time (days)", ylabel="Individuals",
           title="Brownian-motion spatial SEIR model")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    return _save(fig, path)


def save_spatial_frames(snapshots, grid_size, out_dir):
    """Save one scatter plot per day as frame_<day>.png; returns the number of frames."""
    os.makedirs(out_dir, exist_ok=True)
    for day, snap in enumerate(snapshots):
        fig, ax = plt.subplots(figsize=(5.5, 5.5))
        states = np.asarray(snap["state"])
        isolated = snap["isolated"]
        for state, color in STATE_COLORS.items():
            mask = states == state
            free = mask & ~isolated
            held = mask & isolated
            if np.any(free):
                ax.scatter(snap["x"][free], snap["y"][free], s=8, color=color, label=state)
            if np.any(held):
                ax.scatter(snap["x"][held], snap["y"][held], s=14, marker="x", color=color)
        ax.set(xlim=(0, grid_size), ylim=(0, grid_size), xlabel="x", ylabel="y",
               title=f"Day {day} (x = isolated)")
        ax.legend(loc="upper right", fontsize=7, markerscale=1.5)
        fig.savefig(os.path.join(out_dir, f"frame_{day}.png"), dpi=80)
        plt.close(fig)
    return len(snapshots)
