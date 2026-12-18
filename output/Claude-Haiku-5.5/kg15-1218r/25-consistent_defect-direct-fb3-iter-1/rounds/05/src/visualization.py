"""Matplotlib figures for every model and output of the project."""

from __future__ import annotations

from pathlib import Path
from typing import Dict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

SPATIAL_COLORS = {0: "tab:blue", 1: "tab:orange", 2: "tab:red", 3: "tab:green"}
SPATIAL_LABELS = {0: "S", 1: "E", 2: "I", 3: "R"}


def _save(fig, path) -> None:
    """Save and close a figure, creating parent folders."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(target, dpi=120)
    plt.close(fig)


def plot_si(result: dict, path, title: str = "SI model") -> None:
    """Time series of S and I."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="Susceptible S")
    ax.plot(t, result["I"], label="Infectious I")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title(title)
    ax.legend()
    ax.grid(alpha=0.3)
    _save(fig, path)


def plot_sir(result: dict, path) -> None:
    """Time series of S, I, R plus the S-I phase diagram."""
    t = np.arange(len(result["S"]))
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    ax = axes[0]
    ax.plot(t, result["S"], label="S")
    ax.plot(t, result["I"], label="I")
    ax.plot(t, result["R"], label="R")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SIR time series")
    ax.legend()
    ax.grid(alpha=0.3)
    ax = axes[1]
    ax.plot(result["S"], result["I"], color="purple")
    ax.scatter([result["S"][0]], [result["I"][0]], color="green", label="start")
    ax.scatter([result["S"][-1]], [result["I"][-1]], color="red", label="end")
    ax.set_xlabel("S")
    ax.set_ylabel("I")
    ax.set_title("SIR phase diagram (S vs I)")
    ax.legend()
    ax.grid(alpha=0.3)
    _save(fig, path)


def plot_seir(result: dict, path) -> None:
    """Multi-state time series of S, E, I, R."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key)
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    _save(fig, path)


def plot_isolation_comparison(with_iso: Dict[str, np.ndarray],
                              without_iso: Dict[str, np.ndarray], path) -> None:
    """Compare transmission curves with and without isolation."""
    t = with_iso["time"]
    fig, axes = plt.subplots(2, 2, figsize=(12, 9))
    ax = axes[0, 0]
    ax.plot(t, without_iso["I"], "r--", label="No isolation (q=0)")
    ax.plot(t, with_iso["I"], "r-", label="With isolation")
    ax.set_title("Infectious cases I(t)")
    ax = axes[0, 1]
    ax.plot(t, without_iso["H"], "b--", label="No isolation (q=0)")
    ax.plot(t, with_iso["H"], "b-", label="With isolation")
    ax.set_title("Hospitalised H(t)")
    ax = axes[1, 0]
    ax.plot(t, without_iso["R"], "g--", label="No isolation (q=0)")
    ax.plot(t, with_iso["R"], "g-", label="With isolation")
    ax.set_title("Removed R(t)")
    ax = axes[1, 1]
    ax.plot(t, without_iso["Sq"] + without_iso["Eq"], "k--", label="No isolation (q=0)")
    ax.plot(t, with_iso["Sq"] + with_iso["Eq"], "k-", label="With isolation")
    ax.set_title("Isolated population Sq+Eq")
    for a in axes.ravel():
        a.set_xlabel("Day")
        a.set_ylabel("Individuals")
        a.grid(alpha=0.3)
        a.legend(fontsize=8)
    fig.suptitle("Effect of isolation measures")
    _save(fig, path)


def plot_spatial_timeseries(result: dict, path) -> None:
    """Time series of compartment counts for the spatial Brownian model."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key)
    ax.plot(t, result["isolated"], "k--", label="isolated I")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian SEIR time series")
    ax.legend()
    ax.grid(alpha=0.3)
    _save(fig, path)


def save_spatial_frame(positions: np.ndarray, states: np.ndarray, isolated: np.ndarray,
                       day: int, grid_size: int, path) -> None:
    """Scatter plot of individual positions coloured by infection status."""
    fig, ax = plt.subplots(figsize=(6, 6))
    for code, color in SPATIAL_COLORS.items():
        mask = states == code
        if np.any(mask):
            ax.scatter(positions[mask, 0], positions[mask, 1], s=12, c=color,
                       label=SPATIAL_LABELS[code], alpha=0.8)
    iso_mask = np.asarray(isolated, dtype=bool)
    if np.any(iso_mask):
        ax.scatter(positions[iso_mask, 0], positions[iso_mask, 1], s=40,
                   facecolors="none", edgecolors="k", label="isolated")
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_title(f"Day {day}")
    ax.set_xlabel("x (grid units)")
    ax.set_ylabel("y (grid units)")
    ax.legend(loc="upper right", fontsize=8)
    _save(fig, path)
