"""Matplotlib figures for model results, isolation comparison and spatial animation frames."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # headless rendering for local batch runs
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    """Save a figure (creating its folder) and close it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return str(path)


def plot_si_result(result, path):
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    t = result["time"]
    ax.plot(t, result["S"], label="Susceptible (S)")
    ax.plot(t, result["I"], label="Infectious (I)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SI model simulation")
    ax.grid(True, alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_result(result, path):
    """Time series and phase diagram (S vs I) of the SIR model."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    t = result["time"]
    ax1.plot(t, result["S"], label="Susceptible (S)")
    ax1.plot(t, result["I"], label="Infectious (I)")
    ax1.plot(t, result["R"], label="Recovered (R)")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Population")
    ax1.set_title("SIR time series")
    ax1.grid(True, alpha=0.3)
    ax1.legend()

    ax2.plot(result["S"], result["I"], color="purple")
    ax2.scatter([result["S"][0]], [result["I"][0]], color="green", label="start")
    ax2.scatter([result["S"][-1]], [result["I"][-1]], color="black", label="end")
    ax2.set_xlabel("Susceptible (S)")
    ax2.set_ylabel("Infectious (I)")
    ax2.set_title("SIR phase diagram (S-I plane)")
    ax2.grid(True, alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_seir_result(result, path):
    """Multi-state time series of the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = result["time"]
    ax.plot(t, result["S"], label="Susceptible (S)")
    ax.plot(t, result["E"], label="Exposed (E)")
    ax.plot(t, result["I"], label="Infectious (I)")
    ax.plot(t, result["R"], label="Recovered (R)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title(f"SEIR model simulation (R0 = {result['R0_basic']:.2f})")
    ax.grid(True, alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(results, path):
    """Compare active infectious cases and cumulative infections with/without isolation."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    for label, style in (("without_isolation", "--"), ("with_isolation", "-")):
        res = results[label]
        name = "without isolation" if label == "without_isolation" else "with isolation"
        ax1.plot(res["time"], res["I"], style, label=f"I ({name})")
        ax2.plot(res["time"], res["cumulative_infected"], style, label=f"cumulative infected ({name})")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Infectious population")
    ax1.set_title("Infectious curve before/after isolation")
    ax1.grid(True, alpha=0.3)
    ax1.legend()
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Population")
    ax2.set_title("Cumulative infections before/after isolation")
    ax2.grid(True, alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_spatial_timeseries(history, path):
    """Daily counts of each state and isolated individuals in the spatial model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = history["time"]
    for state in ("S", "E", "I", "R"):
        ax.plot(t, history[state], color=STATE_COLORS[state], label=f"{state}")
    ax.plot(t, history["isolated"], "k--", label="isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian transmission model")
    ax.grid(True, alpha=0.3)
    ax.legend()
    return _save(fig, path)


def save_spatial_frames(frames, out_dir, grid_size):
    """Save one scatter plot per stored frame as ``frame_<day>.png``.

    Returns the list of written file paths.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for frame in frames:
        fig, ax = plt.subplots(figsize=(6, 6))
        for state, color in STATE_COLORS.items():
            mask = frame["states"] == state
            if np.any(mask):
                ax.scatter(frame["x"][mask], frame["y"][mask], s=12, c=color, label=state)
        iso = frame["isolated"]
        if np.any(iso):
            ax.scatter(frame["x"][iso], frame["y"][iso], s=40, facecolors="none",
                       edgecolors="black", label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {frame['day']}")
        ax.set_xlabel("x (grid units)")
        ax.set_ylabel("y (grid units)")
        ax.legend(loc="upper right", fontsize=7)
        paths.append(_save(fig, out_dir / f"frame_{frame['day']}.png"))
    return paths
