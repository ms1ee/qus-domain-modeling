"""Matplotlib figure generation for all models and analyses."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402  (backend must be set first)
import numpy as np  # noqa: E402


def _save(fig, path):
    """Save and close a figure, creating parent folders as needed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si_result(result, path):
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    t = result["time"]
    ax.plot(t, result["S"], label="S (susceptible)")
    ax.plot(t, result["I"], label="I (infectious)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_result(result, path, basic_r0=None):
    """Time series and S-I phase diagram for the SIR model."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    t = result["time"]
    ax1.plot(t, result["S"], label="S")
    ax1.plot(t, result["I"], label="I")
    ax1.plot(t, result["R"], label="R")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Individuals")
    title = "SIR time series"
    if basic_r0 is not None:
        title += f" (R0 = {basic_r0:.3g})"
    ax1.set_title(title)
    ax1.grid(alpha=0.3)
    ax1.legend()

    ax2.plot(result["S"], result["I"], color="tab:purple")
    ax2.scatter([result["S"][0]], [result["I"][0]], color="green", label="start")
    ax2.set_xlabel("S (susceptible)")
    ax2.set_ylabel("I (infectious)")
    ax2.set_title("SIR phase diagram (S vs I)")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_seir_result(result, path):
    """Multi-state time series for the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = result["time"]
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title(f"SEIR model (basic R0 = {result.get('R0_basic', float('nan')):.3g})")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare transmission with and without isolation measures."""
    fig, axes = plt.subplots(2, 2, figsize=(12, 9))
    t = isolated["time"]
    ax = axes[0, 0]
    ax.plot(t, baseline["I"], "--", label="No isolation")
    ax.plot(t, isolated["I"], label="With isolation")
    ax.set_title("Infectious individuals I(t)")
    ax.set_ylabel("Individuals")

    ax = axes[0, 1]
    baseline_ever = baseline["E"] + baseline["I"] + baseline["H"] + baseline["R"]
    isolated_ever = (isolated["E"] + isolated["Eq"] + isolated["I"]
                     + isolated["H"] + isolated["R"])
    ax.plot(t, baseline_ever, "--", label="No isolation")
    ax.plot(t, isolated_ever, label="With isolation")
    ax.set_title("Individuals ever infected (E+Eq+I+H+R)")

    ax = axes[1, 0]
    for key in ("Sq", "Eq", "H"):
        ax.plot(t, isolated[key], label=key)
    ax.set_title("Isolated and hospitalised compartments (with isolation)")
    ax.set_ylabel("Individuals")

    ax = axes[1, 1]
    ax.plot(t, baseline["S"], "--", label="S, no isolation")
    ax.plot(t, isolated["S"], label="S, with isolation")
    ax.set_title("Susceptible S(t)")

    for ax in axes.ravel():
        ax.set_xlabel("Time (days)")
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8)
    fig.suptitle("Effect of isolation measures on transmission")
    return _save(fig, path)


def plot_spatial_timeseries(primary, baseline, path):
    """Spatial model time series: state counts and infectious comparison."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    t = primary["time"]
    for key in ("S", "E", "I", "R"):
        ax1.plot(t, primary[key], label=key)
    ax1.plot(t, primary["isolated"], ":", label="isolated")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Individuals")
    ax1.set_title("Spatial Brownian model with isolation")
    ax1.grid(alpha=0.3)
    ax1.legend()

    ax2.plot(t, baseline["I"], "--", label="I, no isolation")
    ax2.plot(t, primary["I"], label="I, with isolation")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Infectious individuals")
    ax2.set_title("Inhibition of transmission by isolation")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def save_spatial_frames(snapshots, out_dir, grid_size, every=5):
    """Save animation frames named frame_<day>.png; returns the list of paths."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    colors = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}
    every = max(1, int(every))
    paths = []
    for snap in snapshots:
        day = int(round(snap["time"]))
        if day % every != 0:
            continue
        fig, ax = plt.subplots(figsize=(6, 6))
        states = snap["state"]
        isolated = snap["isolated"]
        for state, color in colors.items():
            mask = (states == state) & (~isolated)
            ax.scatter(snap["x"][mask], snap["y"][mask], s=8, c=color, label=state)
            mask_iso = (states == state) & isolated
            ax.scatter(snap["x"][mask_iso], snap["y"][mask_iso], s=16, c=color,
                       marker="x")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Day {day} (x = isolated)")
        ax.legend(loc="upper right", fontsize=7)
        paths.append(_save(fig, out_dir / f"frame_{day}.png"))
    return paths
