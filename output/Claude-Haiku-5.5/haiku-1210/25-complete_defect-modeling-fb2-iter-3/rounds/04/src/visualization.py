"""Matplotlib figures for the epidemic models, isolation comparison and spatial spread."""

from __future__ import annotations

from pathlib import Path
from typing import List, Mapping, Sequence, Union

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path: Union[str, Path]) -> Path:
    """Save a figure to disk and close it."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(target, dpi=120)
    plt.close(fig)
    return target


def plot_si_result(result: Mapping[str, np.ndarray], path: Union[str, Path]) -> Path:
    """Time series of the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="S (susceptible)")
    ax.plot(t, result["I"], label="I (infectious)")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_result(result: Mapping[str, np.ndarray], path: Union[str, Path]) -> Path:
    """Time series and S-I phase diagram of the SIR model."""
    t = np.arange(len(result["S"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    for key in ("S", "I", "R"):
        ax1.plot(t, result[key], label=key)
    ax1.set_xlabel("Day")
    ax1.set_ylabel("Individuals")
    ax1.set_title("SIR time series")
    ax1.grid(alpha=0.3)
    ax1.legend()
    ax2.plot(result["S"], result["I"], color="tab:red")
    ax2.scatter([result["S"][0]], [result["I"][0]], color="k", zorder=3, label="start")
    ax2.set_xlabel("S (susceptible)")
    ax2.set_ylabel("I (infectious)")
    ax2.set_title("SIR phase diagram (S-I)")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_seir_result(result: Mapping[str, np.ndarray], path: Union[str, Path]) -> Path:
    """Multi-state time series of the SEIR model."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key)
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(without: Mapping[str, np.ndarray],
                              with_isolation: Mapping[str, np.ndarray],
                              path: Union[str, Path]) -> Path:
    """Infectious curves before and after isolation, and the isolated population."""
    t = with_isolation["time"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(t, without["I"], "--", label="infectious, no isolation")
    ax1.plot(t, with_isolation["I"], label="infectious, with isolation")
    ax1.plot(t, without["H"], "--", alpha=0.6, label="hospitalised, no isolation")
    ax1.plot(t, with_isolation["H"], alpha=0.6, label="hospitalised, with isolation")
    ax1.set_xlabel("Day")
    ax1.set_ylabel("Individuals")
    ax1.set_title("Effect of isolation on transmission")
    ax1.grid(alpha=0.3)
    ax1.legend(fontsize=8)
    ax2.plot(t, with_isolation["Sq"], label="Sq (isolated susceptible)")
    ax2.plot(t, with_isolation["Eq"], label="Eq (isolated exposed)")
    ax2.plot(t, with_isolation["E"], "--", label="E (exposed, not isolated)")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Individuals")
    ax2.set_title("Isolated compartments")
    ax2.grid(alpha=0.3)
    ax2.legend(fontsize=8)
    return _save(fig, path)


def plot_spatial_timeseries(result: Mapping[str, np.ndarray], path: Union[str, Path]) -> Path:
    """Compartment counts and the number of isolated individuals over time."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], color=STATE_COLORS[key], label=key)
    ax.plot(t, result["isolated"], "k--", label="isolated")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian SEIR simulation")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_spatial_frames(snapshots: Sequence[Mapping], grid_size: float,
                        directory: Union[str, Path]) -> List[Path]:
    """Save one PNG per snapshot as frame_<index>.png showing positions and statuses."""
    target_dir = Path(directory)
    target_dir.mkdir(parents=True, exist_ok=True)
    paths: List[Path] = []
    for index, snapshot in enumerate(snapshots):
        fig, ax = plt.subplots(figsize=(6, 6))
        x = np.asarray(snapshot["x"])
        y = np.asarray(snapshot["y"])
        states = np.asarray(snapshot["states"])
        isolated = np.asarray(snapshot["isolated"], dtype=bool)
        for state, color in STATE_COLORS.items():
            mask = states == state
            if mask.any():
                ax.scatter(x[mask], y[mask], s=10, color=color, label=state)
        if isolated.any():
            ax.scatter(x[isolated], y[isolated], s=40, facecolors="none",
                       edgecolors="k", label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Day {snapshot['day']}")
        ax.legend(loc="upper right", fontsize=8)
        path = target_dir / f"frame_{index}.png"
        fig.savefig(path, dpi=100)
        plt.close(fig)
        paths.append(path)
    return paths


def plot_fit_comparison(observed: Mapping[str, np.ndarray],
                        predictions: Mapping[str, Mapping[str, np.ndarray]],
                        path: Union[str, Path]) -> Path:
    """Observed I and R data against the model predictions."""
    t = np.arange(len(observed["I"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    for ax, target in ((ax1, "I"), (ax2, "R")):
        ax.scatter(t, observed[target], s=12, color="k", label="observed")
        for name, series in predictions.items():
            ax.plot(t, series[target], label=name)
        ax.set_xlabel("Day")
        ax.set_ylabel("Individuals")
        ax.set_title(f"Observed vs predicted {target}")
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8)
    return _save(fig, path)
