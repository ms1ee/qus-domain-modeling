"""Matplotlib figure generation for all model outputs."""

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si_result(result, path):
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="S (susceptible)", color="tab:blue")
    ax.plot(t, result["I"], label="I (infectious)", color="tab:red")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_result(result, path):
    """Time series and S-I phase diagram for the SIR model."""
    t = np.arange(len(result["S"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(t, result["S"], label="S", color="tab:blue")
    ax1.plot(t, result["I"], label="I", color="tab:red")
    ax1.plot(t, result["R"], label="R", color="tab:green")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Number of individuals")
    ax1.set_title("SIR time series")
    ax1.grid(alpha=0.3)
    ax1.legend()
    ax2.plot(result["S"], result["I"], color="tab:purple")
    ax2.scatter([result["S"][0]], [result["I"][0]], color="k", zorder=3, label="start")
    ax2.set_xlabel("S (susceptible)")
    ax2.set_ylabel("I (infectious)")
    ax2.set_title("SIR phase diagram (S vs I)")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_seir_result(result, path):
    """Multi-state time series for the SEIR model."""
    t = np.asarray(result["time"])
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key, color in (("S", "tab:blue"), ("E", "tab:orange"), ("I", "tab:red"), ("R", "tab:green")):
        ax.plot(t, result[key], label=key, color=color)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title(f"SEIR model (basic reproduction number R0 = {result['R0_basic']:.3f})")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(time, baseline, isolation, path):
    """Compare transmission curves without and with isolation measures.

    ``baseline`` and ``isolation`` are solved IsolationSEIRModel objects.
    """
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(time, baseline.I, "--", color="tab:red", label="infectious, no isolation")
    ax1.plot(time, isolation.I, "-", color="darkred", label="infectious, with isolation")
    ax1.plot(time, baseline.E, "--", color="tab:orange", label="exposed, no isolation")
    ax1.plot(time, isolation.E, "-", color="saddlebrown", label="exposed, with isolation")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Number of individuals")
    ax1.set_title("Transmission curves: I and E")
    ax1.grid(alpha=0.3)
    ax1.legend(fontsize=8)

    ax2.plot(time, baseline.R, "--", color="tab:green", label="removed, no isolation")
    ax2.plot(time, isolation.R, "-", color="darkgreen", label="removed, with isolation")
    ax2.plot(time, isolation.H, "-", color="tab:purple", label="hospitalised, with isolation")
    ax2.plot(time, isolation.Sq + isolation.Eq, "-", color="tab:gray",
             label="isolated (Sq+Eq), with isolation")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Number of individuals")
    ax2.set_title("Removed, hospitalised and isolated populations")
    ax2.grid(alpha=0.3)
    ax2.legend(fontsize=8)
    return _save(fig, path)


def plot_spatial_timeseries(history, path):
    """Compartment counts and isolated individuals over time for the spatial model."""
    t = history["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, history[key], label=key, color=STATE_COLORS[key])
    ax.plot(t, history["isolated"], "--", color="black", label="isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian transmission model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def save_spatial_frames(frames, directory, grid_size):
    """Save one PNG per snapshot as ``frame_<day>.png`` and return the file paths."""
    os.makedirs(directory, exist_ok=True)
    paths = []
    for frame in frames:
        day = int(round(frame["time"]))
        states = frame["states"]
        iso = frame["isolated"]
        fig, ax = plt.subplots(figsize=(6, 6))
        for state, color in STATE_COLORS.items():
            mask = (states == state) & ~iso
            ax.scatter(frame["x"][mask], frame["y"][mask], s=8, c=color, label=state)
        if iso.any():
            ax.scatter(frame["x"][iso], frame["y"][iso], s=14, marker="x",
                       c="black", label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_xlabel("x (grid units)")
        ax.set_ylabel("y (grid units)")
        ax.set_title(f"Day {day}")
        ax.legend(loc="upper right", fontsize=8)
        path = os.path.join(directory, f"frame_{day}.png")
        fig.savefig(path, dpi=100)
        plt.close(fig)
        paths.append(path)
    return paths


def plot_fit_comparison(time, I_obs, R_obs, I_fit, R_fit, path):
    """Observed versus fitted curves for the real-data SIR fit."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(time, I_obs, "o", ms=3, color="tab:red", label="observed I")
    ax1.plot(time, I_fit, "-", color="darkred", label="fitted SIR")
    ax1.set_xlabel("Day")
    ax1.set_ylabel("Active infections")
    ax1.set_title("Infectious compartment fit")
    ax1.grid(alpha=0.3)
    ax1.legend()
    ax2.plot(time, R_obs, "o", ms=3, color="tab:green", label="observed R")
    ax2.plot(time, R_fit, "-", color="darkgreen", label="fitted SIR")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Removed (cumulative)")
    ax2.set_title("Removed compartment fit")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)
