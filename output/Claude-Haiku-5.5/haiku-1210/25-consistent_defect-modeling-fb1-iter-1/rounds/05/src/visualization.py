"""Matplotlib figures for all models and analyses (non-interactive Agg backend)."""

from __future__ import annotations

import math
import os
from typing import Any, Dict, List, Optional

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from io_utils import ensure_dir  # noqa: E402


def _finish(fig, path: str) -> str:
    """Save and close a figure, creating the output directory if needed."""
    directory = os.path.dirname(path)
    if directory:
        ensure_dir(directory)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si(result: Dict[str, np.ndarray], path: str) -> str:
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="Susceptible (S)")
    ax.plot(t, result["I"], label="Infectious (I)")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _finish(fig, path)


def plot_sir(result: Dict[str, np.ndarray], path: str,
             r0: Optional[float] = None) -> str:
    """Phase diagram (S versus I) and time series of S, I and R for the SIR model."""
    t = np.arange(len(result["S"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(result["S"], result["I"], color="tab:purple")
    ax1.set_xlabel("Susceptible (S)")
    ax1.set_ylabel("Infectious (I)")
    ax1.set_title("Phase diagram (S-I)")
    ax1.grid(alpha=0.3)
    ax2.plot(t, result["S"], label="S")
    ax2.plot(t, result["I"], label="I")
    ax2.plot(t, result["R"], label="R")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Individuals")
    title = "SIR time series"
    if r0 is not None:
        title += f" (R0 = {r0:.3g})"
    ax2.set_title(title)
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _finish(fig, path)


def plot_seir(result: Dict[str, Any], path: str) -> str:
    """Multi-state time series of S, E, I and R for the SEIR model."""
    t = result.get("time", np.arange(len(result["S"])))
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key, label in (("S", "Susceptible"), ("E", "Exposed"),
                       ("I", "Infectious"), ("R", "Recovered")):
        ax.plot(t, result[key], label=label)
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title(f"SEIR model (R0 = {result.get('R0_basic', float('nan')):.3g})")
    ax.grid(alpha=0.3)
    ax.legend()
    return _finish(fig, path)


def plot_isolation_comparison(with_iso: Dict[str, np.ndarray],
                              without_iso: Dict[str, np.ndarray], path: str) -> str:
    """Compare infectious and isolated curves with and without isolation measures."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    t = with_iso["time"]
    ax1.plot(t, without_iso["I"], "--", color="tab:red", label="Infectious, no isolation")
    ax1.plot(t, with_iso["I"], color="tab:red", label="Infectious, with isolation")
    ax1.set_xlabel("Day")
    ax1.set_ylabel("Individuals")
    ax1.set_title("Infectious curve before and after isolation")
    ax1.grid(alpha=0.3)
    ax1.legend()

    iso_with = with_iso["Sq"] + with_iso["Eq"]
    iso_without = without_iso["Sq"] + without_iso["Eq"]
    ax2.plot(t, without_iso["H"], "--", color="tab:gray", label="Hospitalized, no isolation")
    ax2.plot(t, with_iso["H"], color="tab:gray", label="Hospitalized, with isolation")
    ax2.plot(t, iso_without, "--", color="tab:blue", label="Isolated (Sq+Eq), no isolation")
    ax2.plot(t, iso_with, color="tab:blue", label="Isolated (Sq+Eq), with isolation")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Individuals")
    ax2.set_title("Hospitalized and isolated individuals")
    ax2.grid(alpha=0.3)
    ax2.legend(fontsize=8)
    return _finish(fig, path)


def plot_spatial_timeseries(result: Dict[str, np.ndarray], path: str,
                            comparison: Optional[Dict[str, np.ndarray]] = None) -> str:
    """Time series of S, E, I, R of the spatial model, optionally with a no-isolation run."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    colors = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}
    for key, color in colors.items():
        ax.plot(t, result[key], color=color, label=f"{key} (isolation)")
        if comparison is not None:
            ax.plot(t, comparison[key], "--", color=color, label=f"{key} (no isolation)")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian transmission")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=7, ncol=2)
    return _finish(fig, path)


def save_spatial_frames(snapshots: List[Dict[str, Any]], directory: str,
                        grid_size: float) -> List[Dict[str, Any]]:
    """Render population snapshots as frame_%d.png images.

    Returns:
        List of dicts with keys frameIndex, filePath, timeStep (AnimationFrame).
    """
    ensure_dir(directory)
    colors = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}
    frames: List[Dict[str, Any]] = []
    fig, ax = plt.subplots(figsize=(6, 6))
    for index, snap in enumerate(snapshots):
        ax.clear()
        for state, color in colors.items():
            mask = snap["state"] == state
            ax.scatter(snap["x"][mask], snap["y"][mask], s=8, c=color, label=state)
        isolated = snap["isolated"]
        if np.any(isolated):
            ax.scatter(snap["x"][isolated], snap["y"][isolated], s=20,
                       facecolors="none", edgecolors="black", linewidths=0.5,
                       label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {snap['day']}")
        ax.legend(loc="upper right", fontsize=7)
        path = os.path.join(directory, f"frame_{index}.png")
        fig.savefig(path, dpi=80)
        frames.append({"frameIndex": index, "filePath": path,
                       "timeStep": int(snap["day"])})
    plt.close(fig)
    return frames


def plot_fit(observed: np.ndarray, predictions: Dict[str, np.ndarray],
             path: str, title: str) -> str:
    """Observed daily infectious counts against model predictions."""
    observed = np.asarray(observed, dtype=float)
    t = np.arange(observed.size)
    fig, ax = plt.subplots(figsize=(9, 5.5))
    ax.plot(t, observed, "o", markersize=3, label="Observed")
    for name, pred in predictions.items():
        ax.plot(np.arange(len(pred)), pred, label=name)
    ax.set_xlabel("Day")
    ax.set_ylabel("Active infections")
    ax.set_title(title)
    ax.grid(alpha=0.3)
    ax.legend()
    return _finish(fig, path)
