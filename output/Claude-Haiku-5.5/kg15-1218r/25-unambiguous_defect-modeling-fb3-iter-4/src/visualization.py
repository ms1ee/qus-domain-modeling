"""Matplotlib figure generation for all model outputs."""

from __future__ import annotations

from pathlib import Path
from typing import Mapping, Sequence, Union

import matplotlib

matplotlib.use("Agg")  # headless rendering; no display required

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

PathLike = Union[str, Path]

COLOURS = {
    "S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green",
    "Sq": "tab:purple", "Eq": "tab:brown", "H": "tab:gray",
}


def _finish(fig, path: PathLike) -> str:
    """Save and close a figure, creating parent folders when needed."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(target, dpi=120)
    plt.close(fig)
    return str(target)


def plot_si_result(result: Mapping, path: PathLike) -> str:
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    time = np.arange(len(result["S"]))
    ax.plot(time, result["S"], label="Susceptible (S)", color=COLOURS["S"])
    ax.plot(time, result["I"], label="Infectious (I)", color=COLOURS["I"])
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model: time series")
    ax.grid(alpha=0.3)
    ax.legend()
    return _finish(fig, path)


def plot_sir_result(result: Mapping, path: PathLike) -> str:
    """Phase diagram (S versus I) and time series of S, I and R for the SIR model."""
    fig, (phase, series) = plt.subplots(1, 2, figsize=(12, 5))
    phase.plot(result["S"], result["I"], color=COLOURS["I"])
    phase.set_xlabel("Susceptible (S)")
    phase.set_ylabel("Infectious (I)")
    phase.set_title("SIR phase diagram")
    phase.grid(alpha=0.3)
    time = np.arange(len(result["S"]))
    for key in ("S", "I", "R"):
        series.plot(time, result[key], label=key, color=COLOURS[key])
    series.set_xlabel("Day")
    series.set_ylabel("Individuals")
    series.set_title("SIR time series")
    series.grid(alpha=0.3)
    series.legend()
    return _finish(fig, path)


def plot_seir_result(result: Mapping, path: PathLike) -> str:
    """Multi-state time series of S, E, I and R for the SEIR model."""
    fig, (linear, log_scale) = plt.subplots(1, 2, figsize=(12, 5))
    time = result.get("time", np.arange(len(result["S"])))
    for ax in (linear, log_scale):
        for key in ("S", "E", "I", "R"):
            ax.plot(time, result[key], label=key, color=COLOURS[key])
        ax.set_xlabel("Day")
        ax.set_ylabel("Individuals")
        ax.grid(alpha=0.3)
        ax.legend()
    linear.set_title("SEIR model: time series")
    log_scale.set_yscale("symlog", linthresh=1.0)
    log_scale.set_title("SEIR model: time series (symlog scale)")
    return _finish(fig, path)


def plot_isolation_comparison(baseline: Mapping, isolation: Mapping, path: PathLike) -> str:
    """Infectious curves with and without isolation, plus isolation compartments."""
    fig, (infect_ax, iso_ax) = plt.subplots(1, 2, figsize=(13, 5))
    time = np.asarray(isolation["time"])
    infect_ax.plot(time, baseline["I"], label="I without isolation (q = 0)", color="tab:red")
    infect_ax.plot(time, isolation["I"], label="I with isolation", color="tab:green")
    infect_ax.plot(time, baseline["H"], "--", label="H without isolation", color="tab:gray")
    infect_ax.plot(time, isolation["H"], "--", label="H with isolation", color="tab:olive")
    infect_ax.set_xlabel("Day")
    infect_ax.set_ylabel("Individuals")
    infect_ax.set_title("Transmission before and after isolation")
    infect_ax.grid(alpha=0.3)
    infect_ax.legend(fontsize=8)
    iso_ax.plot(time, isolation["Sq"], label="Sq (susceptible isolated)", color=COLOURS["Sq"])
    iso_ax.plot(time, isolation["Eq"], label="Eq (exposed isolated)", color=COLOURS["Eq"])
    iso_ax.plot(time, isolation["R"], label="R (removed)", color=COLOURS["R"])
    iso_ax.set_xlabel("Day")
    iso_ax.set_ylabel("Individuals")
    iso_ax.set_title("Isolation compartments (with isolation)")
    iso_ax.grid(alpha=0.3)
    iso_ax.legend(fontsize=8)
    return _finish(fig, path)


def plot_spatial_frames(frames: Sequence[Mapping], grid_size: float, out_dir: PathLike) -> list:
    """Save one PNG per frame as ``frame_<day>.png`` in ``out_dir``."""
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    saved = []
    for frame in frames:
        fig, ax = plt.subplots(figsize=(6, 6))
        x = np.asarray(frame["x"])
        y = np.asarray(frame["y"])
        states = np.asarray(frame["state"])
        isolated = np.asarray(frame["isolated"], dtype=bool)
        for state in ("S", "E", "I", "R"):
            mask = states == state
            ax.scatter(x[mask], y[mask], s=10, c=COLOURS[state], label=state, alpha=0.8)
        if isolated.any():
            ax.scatter(x[isolated], y[isolated], s=34, facecolors="none",
                       edgecolors="black", linewidths=0.6, label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Spatial spread, day {int(frame['day'])}")
        ax.legend(loc="upper right", fontsize=7)
        saved.append(_finish(fig, directory / f"frame_{int(frame['day'])}.png"))
    return saved


def plot_spatial_timeseries(results_by_name: Mapping[str, Mapping], primary: str, path: PathLike) -> str:
    """Infectious curves for each isolation strategy and S/E/I/R for the primary one."""
    fig, (strategy_ax, state_ax) = plt.subplots(1, 2, figsize=(13, 5))
    for name, result in results_by_name.items():
        time = np.asarray(result["time"])
        strategy_ax.plot(time, result["I"], label=name)
    strategy_ax.set_xlabel("Day")
    strategy_ax.set_ylabel("Infectious individuals")
    strategy_ax.set_title("Isolation strategies: infectious counts")
    strategy_ax.grid(alpha=0.3)
    strategy_ax.legend(fontsize=8)

    primary_result = results_by_name[primary]
    time = np.asarray(primary_result["time"])
    for key in ("S", "E", "I", "R"):
        state_ax.plot(time, primary_result[key], label=key, color=COLOURS[key])
    state_ax.plot(time, primary_result["isolated"], "--", label="isolated", color="black")
    state_ax.set_xlabel("Day")
    state_ax.set_ylabel("Individuals")
    state_ax.set_title(f"Spatial Brownian model ({primary})")
    state_ax.grid(alpha=0.3)
    state_ax.legend(fontsize=8)
    return _finish(fig, path)
