"""Matplotlib figures for every model and analysis output."""

from pathlib import Path
from typing import Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path) -> Path:
    """Save a figure to disk, creating parent directories, and close it."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(target, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return target


def plot_si(result: dict, path) -> Path:
    """Time series of S and I for the SI model."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="S (susceptible)", color=STATE_COLORS["S"])
    ax.plot(t, result["I"], label="I (infectious)", color=STATE_COLORS["I"])
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir(result: dict, path) -> Path:
    """Phase diagrams (S-I, I-R) and time series of the SIR model."""
    s, i, r = result["S"], result["I"], result["R"]
    t = np.arange(len(s))
    fig, axes = plt.subplots(1, 3, figsize=(16, 5))
    axes[0].plot(s, i, color="tab:red")
    axes[0].set_xlabel("S")
    axes[0].set_ylabel("I")
    axes[0].set_title("Phase diagram: S vs I")
    axes[1].plot(i, r, color="tab:green")
    axes[1].set_xlabel("I")
    axes[1].set_ylabel("R")
    axes[1].set_title("Phase diagram: I vs R")
    axes[2].plot(t, s, label="S", color=STATE_COLORS["S"])
    axes[2].plot(t, i, label="I", color=STATE_COLORS["I"])
    axes[2].plot(t, r, label="R", color=STATE_COLORS["R"])
    axes[2].set_xlabel("Time (days)")
    axes[2].set_ylabel("Population")
    axes[2].set_title("SIR time series")
    axes[2].legend()
    for ax in axes:
        ax.grid(alpha=0.3)
    fig.suptitle("SIR model")
    return _save(fig, path)


def plot_seir(result: dict, path) -> Path:
    """Multi-state time series of the SEIR model."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key, label in (("S", "S (susceptible)"), ("E", "E (exposed)"),
                       ("I", "I (infectious)"), ("R", "R (recovered)")):
        ax.plot(t, result[key], label=label, color=STATE_COLORS[key])
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(with_iso: dict, without_iso: dict, path) -> Path:
    """Compare transmission curves with and without isolation measures."""
    t = with_iso["time"]
    fig, axes = plt.subplots(2, 2, figsize=(13, 9))
    panels = [("I", "Infectious I"), ("E", "Exposed E"),
              ("H", "Hospitalised H"), ("R", "Removed R")]
    for ax, (key, title) in zip(axes.ravel(), panels):
        ax.plot(t, without_iso[key], "--", color="gray", label="without isolation")
        ax.plot(t, with_iso[key], color="tab:red", label="with isolation")
        ax.set_title(title)
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Population")
        ax.grid(alpha=0.3)
        ax.legend()
    fig.suptitle("Isolation mechanism comparison (seven-compartment SEIR)")
    return _save(fig, path)


def plot_spatial_timeseries(result: dict, path) -> Path:
    """Time series of S, E, I, R and isolated counts for the spatial model."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key, color=STATE_COLORS[key])
    ax.plot(t, result["isolated"], "--", color="black", label="isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def save_spatial_frames(snapshots: List[Dict], grid_size: float, out_dir) -> List[Path]:
    """Save one scatter-plot frame per snapshot as frame_<index>.png."""
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    paths = []
    for index, snap in enumerate(snapshots):
        fig, ax = plt.subplots(figsize=(6, 6), dpi=80)
        codes = snap["state"]
        isolated = snap["isolated"]
        colors = np.array(["tab:blue", "tab:orange", "tab:red", "tab:green"])[codes]
        free = ~isolated
        ax.scatter(snap["x"][free], snap["y"][free], c=list(colors[free]), s=8)
        if isolated.any():
            ax.scatter(snap["x"][isolated], snap["y"][isolated],
                       c=list(colors[isolated]), s=14, marker="s",
                       edgecolors="black", linewidths=0.5)
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Day {snap['time']:.0f}  (squares = isolated)")
        counts = np.bincount(codes, minlength=4)
        ax.set_xlabel(f"S={counts[0]}  E={counts[1]}  I={counts[2]}  R={counts[3]}")
        fig.tight_layout()
        target = directory / f"frame_{index}.png"
        fig.savefig(target)
        plt.close(fig)
        paths.append(target)
    return paths


def plot_fit_vs_data(daily: pd.DataFrame, predictions: Dict[str, dict], path) -> Path:
    """Observed Hubei I and R compared with the fitted model predictions."""
    dates = pd.to_datetime(daily["date"])
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5))
    axes[0].plot(dates, daily["I"], "k.", label="observed I")
    axes[1].plot(dates, daily["R"], "k.", label="observed R")
    for name, pred in predictions.items():
        if name == "Naive persistence":
            continue
        axes[0].plot(dates, pred["I"], label=name)
        if pred["R"] is not None:
            axes[1].plot(dates, pred["R"], label=name)
    axes[0].set_title("Active cases I")
    axes[1].set_title("Removed cases R (deaths + recovered)")
    for ax in axes:
        ax.set_xlabel("Date")
        ax.set_ylabel("People")
        ax.grid(alpha=0.3)
        ax.legend()
        ax.tick_params(axis="x", rotation=30)
    fig.suptitle("Model fit to Hubei COVID-19 data")
    return _save(fig, path)
