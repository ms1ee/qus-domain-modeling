"""Matplotlib figures for all models and spatial animation frames."""

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402


def _save(fig, path):
    """Save and close a figure, creating the directory if needed."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si(result, path):
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(7, 4.5))
    ax.plot(result["time"], result["S"], label="Susceptible (S)")
    ax.plot(result["time"], result["I"], label="Infectious (I)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir(result, path):
    """Phase diagram (S vs I) and time series of the SIR model."""
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))
    axes[0].plot(result["S"], result["I"], color="tab:purple")
    axes[0].set_xlabel("Susceptible (S)")
    axes[0].set_ylabel("Infectious (I)")
    axes[0].set_title("SIR phase diagram")
    axes[0].grid(alpha=0.3)
    axes[1].plot(result["time"], result["S"], label="S")
    axes[1].plot(result["time"], result["I"], label="I")
    axes[1].plot(result["time"], result["R"], label="R")
    axes[1].set_xlabel("Time (days)")
    axes[1].set_ylabel("Individuals")
    axes[1].set_title("SIR time series")
    axes[1].legend()
    axes[1].grid(alpha=0.3)
    return _save(fig, path)


def plot_seir(result, path):
    """Multi-state time series of the SEIR model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(result["time"], result[key], label=key)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare transmission curves before (baseline) and after isolation measures."""
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))
    t = baseline["time"]
    axes[0].plot(t, baseline["I"], label="I without isolation")
    axes[0].plot(t, isolated["I"], "--", label="I with isolation")
    axes[0].set_xlabel("Time (days)")
    axes[0].set_ylabel("Infectious individuals")
    axes[0].set_title("Infectious curve")
    axes[0].legend()
    axes[0].grid(alpha=0.3)

    def ever_infected(d):
        zeros = np.zeros_like(d["I"])
        return d["R"] + d["H"] + d["I"] + d["E"] + d.get("Eq", zeros)

    axes[1].plot(t, ever_infected(baseline), label="cumulative infected, no isolation")
    axes[1].plot(t, ever_infected(isolated), "--", label="cumulative infected, isolation")
    axes[1].set_xlabel("Time (days)")
    axes[1].set_ylabel("Individuals")
    axes[1].set_title("Cumulative infections")
    axes[1].legend()
    axes[1].grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_timeseries(result, path):
    """Time series of S, E, I, R and isolated individuals in the spatial model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(result["time"], result[key], label=key)
    ax.plot(result["time"], result["isolated"], "--", label="isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def save_spatial_frames(snapshots, grid_size, out_dir, dpi=80):
    """Save one PNG per snapshot as frame_<day>.png; returns the list of paths."""
    os.makedirs(out_dir, exist_ok=True)
    colors = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:gray"}
    paths = []
    for snap in snapshots:
        fig, ax = plt.subplots(figsize=(5, 5))
        states = snap["state"]
        for state, color in colors.items():
            mask = states == state
            ax.scatter(snap["x"][mask], snap["y"][mask], s=6, c=color, label=state)
        iso = snap["isolated"]
        if np.any(iso):
            ax.scatter(snap["x"][iso], snap["y"][iso], s=16, facecolors="none",
                       edgecolors="k", linewidths=0.5, label="isolated")
        day = int(round(snap["time"]))
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {day}")
        ax.legend(loc="upper right", fontsize=7, markerscale=1.5)
        path = os.path.join(out_dir, f"frame_{day}.png")
        fig.savefig(path, dpi=dpi)
        plt.close(fig)
        paths.append(path)
    return paths
