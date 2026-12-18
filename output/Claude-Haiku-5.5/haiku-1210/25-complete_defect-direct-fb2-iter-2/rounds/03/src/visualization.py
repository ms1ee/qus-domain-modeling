"""Matplotlib figures for model results, isolation comparison and spatial spread."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402


def _save_figure(fig, path) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(target, dpi=150)
    plt.close(fig)
    return target


def plot_si_result(result: dict, path) -> Path:
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="S (susceptible)")
    ax.plot(t, result["I"], label="I (infectious)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save_figure(fig, path)


def plot_sir_result(result: dict, path) -> Path:
    """Phase diagram (S versus I) and time series of S, I and R for the SIR model."""
    t = np.arange(len(result["S"]))
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    axes[0].plot(result["S"], result["I"], color="tab:purple")
    axes[0].scatter([result["S"][0]], [result["I"][0]], color="k", zorder=3, label="start")
    axes[0].set_xlabel("S (susceptible)")
    axes[0].set_ylabel("I (infectious)")
    axes[0].set_title("SIR phase diagram")
    axes[0].grid(alpha=0.3)
    axes[0].legend()
    axes[1].plot(t, result["S"], label="S")
    axes[1].plot(t, result["I"], label="I")
    axes[1].plot(t, result["R"], label="R")
    axes[1].set_xlabel("Time (days)")
    axes[1].set_ylabel("Individuals")
    axes[1].set_title("SIR time series")
    axes[1].grid(alpha=0.3)
    axes[1].legend()
    return _save_figure(fig, path)


def plot_seir_result(result: dict, path) -> Path:
    """Multi-state time series for the SEIR model."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key, label in (("S", "S (susceptible)"), ("E", "E (exposed)"),
                       ("I", "I (infectious)"), ("R", "R (recovered)")):
        ax.plot(t, result[key], label=label)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title(f"SEIR model (R0 = beta/gamma = {result['R0_basic']:.2f})")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save_figure(fig, path)


def plot_isolation_comparison(baseline: dict, isolated: dict, path) -> Path:
    """Compare transmission with and without isolation measures.

    Left: infectious individuals. Centre: isolation and hospital compartments under
    isolation. Right: cumulative removed individuals.
    """
    t = np.arange(len(baseline["I"]))
    fig, axes = plt.subplots(1, 3, figsize=(17, 5))
    axes[0].plot(t, baseline["I"], label="without isolation")
    axes[0].plot(t, isolated["I"], label="with isolation")
    axes[0].set_title("Infectious individuals I")
    axes[1].plot(t, isolated["H"], label="H (hospitalised)")
    axes[1].plot(t, isolated["Sq"], label="Sq (isolated susceptible)")
    axes[1].plot(t, isolated["Eq"], label="Eq (isolated exposed)")
    axes[1].set_title("Isolation compartments (with isolation)")
    axes[2].plot(t, baseline["R"], label="without isolation")
    axes[2].plot(t, isolated["R"], label="with isolation")
    axes[2].set_title("Removed individuals R")
    for ax in axes:
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Individuals")
        ax.grid(alpha=0.3)
        ax.legend()
    return _save_figure(fig, path)


def plot_spatial_timeseries(primary: dict, scenario_infectious: dict, path) -> Path:
    """Spatial model time series: compartments of the primary run and infectious counts per scenario."""
    t = primary["time"]
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5))
    for key, label in (("S", "Susceptible"), ("E", "Exposed"), ("I", "Infectious"),
                       ("R", "Recovered"), ("isolated", "Isolated")):
        axes[0].plot(t, primary[key], label=label)
    axes[0].set_title("Spatial Brownian model: primary run")
    axes[0].set_xlabel("Time (days)")
    axes[0].set_ylabel("Individuals")
    axes[0].grid(alpha=0.3)
    axes[0].legend()
    for label, series in scenario_infectious.items():
        axes[1].plot(t, series, label=label)
    axes[1].set_title("Infectious individuals under isolation strategies")
    axes[1].set_xlabel("Time (days)")
    axes[1].set_ylabel("Infectious individuals")
    axes[1].grid(alpha=0.3)
    axes[1].legend(fontsize=8)
    return _save_figure(fig, path)


def save_spatial_frames(history: list, grid_size: float, output_dir, interval: int = 1) -> list:
    """Save one PNG per recorded snapshot as frame_<k>.png showing positions and states.

    Returns
    -------
    list of Path
        Paths of the frames written, in order.
    """
    if not history:
        return []
    interval = max(1, int(interval))
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    colours = {"S": "tab:blue", "E": "gold", "I": "tab:red", "R": "tab:green"}
    paths = []
    frame_number = 0
    for index, snapshot in enumerate(history):
        if index % interval != 0:
            continue
        x = snapshot["x"]
        y = snapshot["y"]
        states = snapshot["state"]
        isolated = snapshot["isolated"]
        fig, ax = plt.subplots(figsize=(5, 5), dpi=100)
        for state, colour in colours.items():
            mask = states == state
            if np.any(mask):
                ax.scatter(x[mask], y[mask], s=8, color=colour, label=state)
        if np.any(isolated):
            ax.scatter(x[isolated], y[isolated], s=22, facecolors="none",
                       edgecolors="black", linewidths=0.6, label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Day {snapshot['time']:g}")
        ax.legend(loc="upper right", fontsize=7, markerscale=1.5)
        path = out_dir / f"frame_{frame_number}.png"
        fig.tight_layout()
        fig.savefig(path, dpi=100)
        plt.close(fig)
        paths.append(path)
        frame_number += 1
    return paths
