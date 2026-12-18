"""Matplotlib figures for every model and analysis (PRD 2.1, 2.3, 2.4)."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # headless rendering; no display required

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

_STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path) -> str:
    """Save a figure, creating its folder, and close it."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(target, dpi=120, bbox_inches="tight")
    plt.close(fig)
    return str(target)


def plot_si_model(result: dict, path) -> str:
    """Time series of S and I for the SI model."""
    days = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(days, result["S"], label="Susceptible S")
    ax.plot(days, result["I"], label="Infectious I")
    ax.set(xlabel="Day", ylabel="Population", title="SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_model(result: dict, path, r0=None) -> str:
    """Phase diagram (S vs I) and time series of S, I, R for the SIR model."""
    days = np.arange(len(result["S"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(result["S"], result["I"], color="tab:purple")
    ax1.set(xlabel="Susceptible S", ylabel="Infectious I", title="SIR phase diagram")
    ax1.grid(alpha=0.3)
    ax2.plot(days, result["S"], label="S")
    ax2.plot(days, result["I"], label="I")
    ax2.plot(days, result["R"], label="R")
    title = "SIR time series" if r0 is None else f"SIR time series (R0 = {r0:.2f})"
    ax2.set(xlabel="Day", ylabel="Population", title=title)
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_seir_model(result: dict, path) -> str:
    """Multi-state time series (S, E, I, R) for the SEIR model."""
    time = np.asarray(result["time"])
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(time, result[key], label=key)
    ax.set(xlabel="Day", ylabel="Population", title="SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(baseline: dict, isolated: dict, path) -> str:
    """Compare infectious, exposed and hospitalised curves with and without isolation."""
    fig, axes = plt.subplots(1, 3, figsize=(16, 5))
    for ax, key, title in zip(
        axes, ("I", "E", "H"), ("Infectious I", "Exposed E", "Hospitalised H")
    ):
        ax.plot(baseline["time"], baseline[key], label="without isolation", linestyle="--")
        ax.plot(isolated["time"], isolated[key], label="with isolation")
        ax.set(xlabel="Day", ylabel="Population", title=title)
        ax.grid(alpha=0.3)
        ax.legend()
    fig.suptitle("Effect of isolation measures on transmission")
    return _save(fig, path)


def plot_spatial_timeseries(records_by_strategy: dict, path) -> str:
    """Infectious and recovered counts over time for each isolation strategy."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    for name, records in records_by_strategy.items():
        ax1.plot(records["day"], records["I"], label=name)
        ax2.plot(records["day"], records["R"], label=name)
    ax1.set(xlabel="Day", ylabel="Individuals", title="Infectious individuals")
    ax2.set(xlabel="Day", ylabel="Individuals", title="Recovered individuals")
    for ax in (ax1, ax2):
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8)
    return _save(fig, path)


def save_spatial_frames(snapshots, output_dir, grid_size, dpi: int = 80) -> list:
    """Render one PNG per snapshot: positions coloured by state, isolated shown as 'x'.

    Files are named frame_<day>.png inside ``output_dir``.
    """
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    for snapshot in snapshots:
        states = np.asarray(snapshot["state"])
        xs = np.asarray(snapshot["x"])
        ys = np.asarray(snapshot["y"])
        isolated = np.asarray(snapshot["isolated"], dtype=bool)
        fig, ax = plt.subplots(figsize=(6, 6))
        for code, color in _STATE_COLORS.items():
            mask = states == code
            free = mask & ~isolated
            held = mask & isolated
            if np.any(free):
                ax.scatter(xs[free], ys[free], s=8, c=color, label=code)
            if np.any(held):
                ax.scatter(xs[held], ys[held], s=20, c=color, marker="x")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {snapshot['day']} (x = isolated)")
        ax.set_aspect("equal")
        ax.legend(loc="upper right", fontsize=7)
        target = out / f"frame_{int(snapshot['day'])}.png"
        fig.savefig(target, dpi=dpi)
        plt.close(fig)
        paths.append(str(target))
    return paths
