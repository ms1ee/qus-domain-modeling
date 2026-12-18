"""Matplotlib figures for every model and analysis result."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Mapping, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path) -> str:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(out, dpi=120)
    plt.close(fig)
    return str(out)


def plot_si_model(result: Mapping, path, title: str = "SI model") -> str:
    """Time series of S and I."""
    days = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(days, result["S"], color=STATE_COLORS["S"], label="Susceptible S")
    ax.plot(days, result["I"], color=STATE_COLORS["I"], label="Infectious I")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title(title)
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_model(result: Mapping, path) -> str:
    """Phase diagram (S versus I) and time series of S, I, R."""
    days = np.arange(len(result["S"]))
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    ax = axes[0]
    ax.plot(result["S"], result["I"], color="tab:purple")
    ax.scatter([result["S"][0]], [result["I"][0]], color="black", zorder=3, label="start")
    ax.scatter([result["S"][-1]], [result["I"][-1]], color="red", zorder=3, label="end")
    ax.set_xlabel("Susceptible S")
    ax.set_ylabel("Infectious I")
    ax.set_title("SIR phase diagram (S vs I)")
    ax.grid(alpha=0.3)
    ax.legend()
    ax = axes[1]
    ax.plot(days, result["S"], color=STATE_COLORS["S"], label="S")
    ax.plot(days, result["I"], color=STATE_COLORS["I"], label="I")
    ax.plot(days, result["R"], color=STATE_COLORS["R"], label="R")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SIR time series")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_seir_model(result: Mapping, path) -> str:
    """Multi-state time series of S, E, I, R."""
    days = np.asarray(result.get("time", np.arange(len(result["S"]))))
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(days, result[key], color=STATE_COLORS[key], label=key)
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SEIR model time series")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(baseline: Mapping, isolated: Mapping, path) -> str:
    """Infectious curves before/after isolation and the isolation compartments."""
    days = np.asarray(isolated["time"])
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    ax = axes[0]
    ax.plot(days, baseline["I"], "--", color="gray", label="without isolation")
    ax.plot(days, isolated["I"], color="tab:red", label="with isolation")
    ax.set_xlabel("Day")
    ax.set_ylabel("Infectious I")
    ax.set_title("Effect of isolation on infectious population")
    ax.grid(alpha=0.3)
    ax.legend()
    ax = axes[1]
    ax.plot(days, isolated["Sq"], label="Sq (isolated susceptible)")
    ax.plot(days, isolated["Eq"], label="Eq (isolated exposed)")
    ax.plot(days, isolated["H"], label="H (hospital)")
    ax.plot(days, isolated["E"], label="E (exposed)")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("Isolation and treatment states")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_spatial_timeseries(result: Mapping, path) -> str:
    """Time series of the spatial SEIR counts."""
    days = np.asarray(result["time"])
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(days, result[key], color=STATE_COLORS[key], label=key)
    ax.plot(days, result["isolated"], "k--", label="isolated")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian SEIR time series")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_spatial_frames(frames: Sequence[Mapping], out_dir, grid_size: float) -> List[str]:
    """Save one scatter plot per stored snapshot as frame_<index>.png."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    for index, frame in enumerate(frames):
        fig, ax = plt.subplots(figsize=(6, 6))
        for state, color in STATE_COLORS.items():
            mask = frame["state"] == state
            if mask.any():
                ax.scatter(frame["x"][mask], frame["y"][mask], s=8, color=color,
                           label=state, alpha=0.8)
        iso = frame["isolated"]
        if iso.any():
            ax.scatter(frame["x"][iso], frame["y"][iso], s=28, facecolors="none",
                       edgecolors="black", linewidths=0.6, label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Day {frame['day']}")
        ax.legend(loc="upper right", fontsize=7)
        path = out / f"frame_{index}.png"
        fig.savefig(path, dpi=90)
        plt.close(fig)
        paths.append(str(path))
    return paths


def plot_model_fit(days, observed, predictions: Mapping[str, np.ndarray], path) -> str:
    """Observed infectious series against model predictions."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    ax.plot(days, observed, "ko", markersize=3, label="observed I")
    for name, pred in predictions.items():
        ax.plot(days, pred, label=f"{name} prediction")
    ax.set_xlabel("Day index")
    ax.set_ylabel("Infectious cases")
    ax.set_title("Model fit to Hubei COVID-19 data")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)
