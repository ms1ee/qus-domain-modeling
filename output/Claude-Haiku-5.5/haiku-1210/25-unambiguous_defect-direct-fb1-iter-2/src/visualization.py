"""Matplotlib figures for all models. All figures are written as PNG files."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, Mapping, Union

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

logger = logging.getLogger(__name__)

PathLike = Union[str, Path]
STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig: plt.Figure, path: PathLike) -> Path:
    """Save and close a figure, creating the parent directory if needed."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(target, dpi=150)
    plt.close(fig)
    logger.info("Figure saved: %s", target)
    return target


def plot_si(result: Mapping[str, Any], path: PathLike) -> Path:
    """Time series of S and I for the SI model."""
    days = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(days, result["S"], label="Susceptible (S)")
    ax.plot(days, result["I"], label="Infectious (I)")
    ax.set_xlabel("Day")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SI model time series")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir(result: Mapping[str, Any], path: PathLike) -> Path:
    """Time series plus S-I and I-R phase diagrams for the SIR model."""
    days = np.arange(len(result["S"]))
    fig, axes = plt.subplots(1, 3, figsize=(16, 5))
    ax = axes[0]
    ax.plot(days, result["S"], label="S")
    ax.plot(days, result["I"], label="I")
    ax.plot(days, result["R"], label="R")
    ax.set_xlabel("Day")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SIR time series")
    ax.legend()
    ax.grid(alpha=0.3)

    ax = axes[1]
    ax.plot(result["S"], result["I"], color="tab:red")
    ax.scatter([result["S"][0]], [result["I"][0]], color="black", zorder=3, label="start")
    ax.set_xlabel("S")
    ax.set_ylabel("I")
    ax.set_title("Phase diagram (S-I)")
    ax.legend()
    ax.grid(alpha=0.3)

    ax = axes[2]
    ax.plot(result["I"], result["R"], color="tab:green")
    ax.scatter([result["I"][0]], [result["R"][0]], color="black", zorder=3, label="start")
    ax.set_xlabel("I")
    ax.set_ylabel("R")
    ax.set_title("Phase diagram (I-R)")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir(result: Mapping[str, Any], path: PathLike) -> Path:
    """Multi-state time series for the SEIR model (full range and E/I zoom)."""
    time = np.asarray(result["time"])
    fig, axes = plt.subplots(1, 2, figsize=(14, 5))
    ax = axes[0]
    for state in ("S", "E", "I", "R"):
        ax.plot(time, result[state], label=state, color=STATE_COLORS[state])
    ax.set_xlabel("Day")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SEIR model: all compartments")
    ax.legend()
    ax.grid(alpha=0.3)

    ax = axes[1]
    for state in ("E", "I"):
        ax.plot(time, result[state], label=state, color=STATE_COLORS[state])
    ax.set_xlabel("Day")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SEIR model: exposed and infectious")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(curves: Mapping[str, Mapping[str, Any]], path: PathLike) -> Path:
    """Compare infectious curves and cumulative infections across isolation scenarios.

    Each entry of ``curves`` must provide keys time, I, S, Sq, H, N.
    """
    fig, axes = plt.subplots(1, 2, figsize=(14, 5))
    ax = axes[0]
    for label, curve in curves.items():
        ax.plot(curve["time"], curve["I"], label=label)
    ax.set_xlabel("Day")
    ax.set_ylabel("Infectious (I)")
    ax.set_title("Infectious curves before and after isolation")
    ax.legend()
    ax.grid(alpha=0.3)

    ax = axes[1]
    for label, curve in curves.items():
        cumulative = curve["N"] - curve["S"] - curve["Sq"]
        ax.plot(curve["time"], cumulative, label=label)
    ax.set_xlabel("Day")
    ax.set_ylabel("Cumulative infections (N - S - Sq)")
    ax.set_title("Cumulative infections")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_timeseries(curves: Mapping[str, Mapping[str, Any]], path: PathLike) -> Path:
    """Infectious counts for each scenario, and compartments of the first scenario."""
    fig, axes = plt.subplots(1, 2, figsize=(14, 5))
    ax = axes[0]
    for label, res in curves.items():
        ax.plot(res["time"], res["I"], label=f"I ({label})")
    ax.set_xlabel("Day")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian model: infectious individuals")
    ax.legend()
    ax.grid(alpha=0.3)

    ax = axes[1]
    first = next(iter(curves.values()))
    for state in ("S", "E", "I", "R"):
        ax.plot(first["time"], first[state], label=state, color=STATE_COLORS[state])
    ax.set_xlabel("Day")
    ax.set_ylabel("Number of individuals")
    ax.set_title(f"Compartments ({next(iter(curves.keys()))})")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def save_spatial_frames(snapshots: list, out_dir: PathLike, grid_size: float) -> int:
    """Save one scatter-plot frame per snapshot as frame_<day>.png.

    Returns:
        number of frames written.
    """
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    count = 0
    for snap in snapshots:
        day = int(round(snap["time"]))
        fig, ax = plt.subplots(figsize=(6, 6))
        for state, color in STATE_COLORS.items():
            mask = snap["state"] == state
            ax.scatter(snap["x"][mask], snap["y"][mask], s=8, c=color, label=state)
        iso = snap["isolated"]
        if np.any(iso):
            ax.scatter(snap["x"][iso], snap["y"][iso], s=18, facecolors="none",
                       edgecolors="black", linewidths=0.5, label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Spatial spread, day {day}")
        ax.legend(loc="upper right", fontsize=8)
        fig.savefig(directory / f"frame_{day}.png", dpi=80)
        plt.close(fig)
        count += 1
    logger.info("Saved %d spatial frames to %s", count, directory)
    return count
