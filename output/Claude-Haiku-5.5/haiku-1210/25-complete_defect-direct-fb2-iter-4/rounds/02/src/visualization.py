"""Plot generation for model results, isolation comparisons and spatial frames."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import List, Optional

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

logger = logging.getLogger(__name__)

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path) -> Path:
    """Save a figure to disk, creating parent folders, and close it."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(target, dpi=120)
    plt.close(fig)
    return target


def plot_si(result: dict, path, title: str = "SI model") -> Path:
    """Time series of S and I."""
    S = np.asarray(result["S"])
    I = np.asarray(result["I"])
    t = np.arange(S.size)
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, S, label="S(t)")
    ax.plot(t, I, label="I(t)")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title(title)
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir(result: dict, path, r0: Optional[float] = None) -> Path:
    """Phase diagram (S versus I) and time series of S, I and R."""
    S = np.asarray(result["S"])
    I = np.asarray(result["I"])
    R = np.asarray(result["R"])
    t = np.arange(S.size)
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    axes[0].plot(S, I, color="tab:purple")
    axes[0].scatter([S[0]], [I[0]], color="green", label="start")
    axes[0].scatter([S[-1]], [I[-1]], color="red", label="end")
    axes[0].set_xlabel("S")
    axes[0].set_ylabel("I")
    axes[0].set_title("Phase diagram (S vs I)")
    axes[0].legend()
    axes[0].grid(alpha=0.3)
    axes[1].plot(t, S, label="S(t)")
    axes[1].plot(t, I, label="I(t)")
    axes[1].plot(t, R, label="R(t)")
    axes[1].set_xlabel("Day")
    axes[1].set_ylabel("Individuals")
    title = "Time series"
    if r0 is not None:
        title += f" (R0 = {r0:.2f})"
    axes[1].set_title(title)
    axes[1].legend()
    axes[1].grid(alpha=0.3)
    return _save(fig, path)


def plot_seir(result: dict, path) -> Path:
    """Multi-state time series for S, E, I and R."""
    t = np.asarray(result["time"])
    fig, ax = plt.subplots(figsize=(8, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, np.asarray(result[key]), label=f"{key}(t)")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(no_iso: dict, with_iso: dict, path) -> Path:
    """Compare infectious and exposed (including isolated exposed) curves with and without isolation."""
    t = np.asarray(with_iso["time"])
    zeros = np.zeros_like(t)
    e_no = np.asarray(no_iso["E"]) + np.asarray(no_iso.get("Eq", zeros))
    e_with = np.asarray(with_iso["E"]) + np.asarray(with_iso.get("Eq", zeros))
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    axes[0].plot(t, np.asarray(no_iso["I"]), "--", label="Without isolation")
    axes[0].plot(t, np.asarray(with_iso["I"]), label="With isolation")
    axes[0].set_xlabel("Day")
    axes[0].set_ylabel("Infectious individuals")
    axes[0].set_title("Infectious curve before and after isolation")
    axes[0].legend()
    axes[0].grid(alpha=0.3)
    axes[1].plot(t, e_no, "--", label="Without isolation")
    axes[1].plot(t, e_with, label="With isolation")
    axes[1].set_xlabel("Day")
    axes[1].set_ylabel("Exposed individuals")
    axes[1].set_title("Exposed curve before and after isolation")
    axes[1].legend()
    axes[1].grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_frames(snapshots: List[dict], grid_size: float, out_dir) -> List[Path]:
    """Save one PNG per snapshot showing positions and infection states."""
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    paths: List[Path] = []
    for k, snap in enumerate(snapshots):
        fig, ax = plt.subplots(figsize=(6, 6))
        states = snap["state"]
        x = snap["x"]
        y = snap["y"]
        iso = snap["isolated"]
        for st in ("S", "E", "I", "R"):
            mask = states == st
            ax.scatter(x[mask], y[mask], s=10, c=STATE_COLORS[st], label=st, alpha=0.8)
        if np.any(iso):
            ax.scatter(x[iso], y[iso], s=30, facecolors="none", edgecolors="k",
                       linewidths=0.6, label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {snap['day']}")
        ax.legend(loc="upper right", fontsize=8)
        paths.append(_save(fig, directory / f"frame_{k}.png"))
    return paths


def plot_spatial_timeseries(result: dict, path) -> Path:
    """Time series of compartment counts and isolated individuals for the spatial model."""
    t = np.asarray(result["time"])
    fig, ax = plt.subplots(figsize=(8, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, np.asarray(result[key]), label=key)
    ax.plot(t, np.asarray(result["isolated"]), "--", color="gray", label="isolated")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian model time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)
