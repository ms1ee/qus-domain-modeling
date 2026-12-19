"""Matplotlib figures for every model and analysis stage (headless, Agg backend)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional, Union

import matplotlib

matplotlib.use("Agg")  # headless rendering; no display required

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange",
                "I": "tab:red", "R": "tab:green"}


def _finish(fig, path: Union[str, Path]) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def plot_si_result(result: Dict[str, np.ndarray], days: int,
                   path: Union[str, Path]) -> Path:
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="Susceptible S")
    ax.plot(t, result["I"], label="Infectious I")
    ax.set_title(f"SI model ({days} days)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.legend()
    ax.grid(alpha=0.3)
    return _finish(fig, path)


def plot_sir_result(result: Dict[str, np.ndarray], N: float,
                    path: Union[str, Path]) -> Path:
    """Phase diagram (S versus I) and time series of S, I, R."""
    t = np.arange(len(result["S"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(result["S"], result["I"], color="tab:purple")
    ax1.scatter([result["S"][0]], [result["I"][0]], color="k", zorder=3,
                label="start")
    ax1.set_title("SIR phase diagram (S vs I)")
    ax1.set_xlabel("Susceptible S")
    ax1.set_ylabel("Infectious I")
    ax1.legend()
    ax1.grid(alpha=0.3)
    ax2.plot(t, result["S"], label="S")
    ax2.plot(t, result["I"], label="I")
    ax2.plot(t, result["R"], label="R")
    ax2.set_title(f"SIR time series (N={N:g})")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Number of individuals")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _finish(fig, path)


def plot_seir_result(result: Dict[str, Any], path: Union[str, Path]) -> Path:
    """Multi-state time series of the SEIR model."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key, label in (("S", "Susceptible S"), ("E", "Exposed E"),
                       ("I", "Infectious I"), ("R", "Recovered R")):
        ax.plot(t, result[key], label=label)
    ax.set_title("SEIR model time series")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.legend()
    ax.grid(alpha=0.3)
    return _finish(fig, path)


def plot_isolation_comparison(results: Dict[str, Dict[str, np.ndarray]],
                              path: Union[str, Path]) -> Path:
    """Compare transmission curves with and without isolation measures."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    styles = {"no_isolation": "--", "isolation": "-"}
    labels = {"no_isolation": "without isolation", "isolation": "with isolation"}
    for key, style in styles.items():
        r = results[key]
        ax1.plot(r["time"], r["I"] + r["H"], style, label=labels[key])
        ax2.plot(r["time"], r["N_total"] - r["S"] - r["Sq"], style,
                 label=labels[key])
    ax1.set_title("Infectious load (I + H)")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Number of individuals")
    ax1.legend()
    ax1.grid(alpha=0.3)
    ax2.set_title("Cumulative infected (N - S - Sq)")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Number of individuals")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _finish(fig, path)


def plot_spatial_timeseries(history: Dict[str, np.ndarray],
                            path: Union[str, Path],
                            baseline: Optional[Dict[str, np.ndarray]] = None
                            ) -> Path:
    """Time series of the spatial model (optionally with a no-isolation baseline)."""
    t = history["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for state in ("S", "E", "I", "R"):
        ax.plot(t, history[state], color=STATE_COLORS[state],
                label=f"{state} (with isolation)")
    if baseline is not None:
        for state in ("I", "R"):
            ax.plot(t, baseline[state], ":", color=STATE_COLORS[state],
                    label=f"{state} (no isolation)")
    ax.set_title("Spatial Brownian-motion SEIR: population counts")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    return _finish(fig, path)


def save_spatial_frames(snapshots, grid_size: float, out_dir: Union[str, Path],
                        interval: int = 1) -> int:
    """Save one frame_<day>.png per ``interval`` days; returns the frame count."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    count = 0
    for snap in snapshots:
        day = snap["day"]
        if interval > 1 and day % interval:
            continue
        fig, ax = plt.subplots(figsize=(5.5, 5.5), dpi=100)
        iso = snap["isolated"]
        for state, color in STATE_COLORS.items():
            mask = snap["state"] == state
            ax.scatter(snap["x"][mask & ~iso], snap["y"][mask & ~iso], s=8,
                       c=color, marker="o", label=state)
            ax.scatter(snap["x"][mask & iso], snap["y"][mask & iso], s=12,
                       c=color, marker="x")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Day {day} (x = isolated)")
        ax.legend(loc="upper right", fontsize=7)
        fig.tight_layout()
        fig.savefig(out_dir / f"frame_{day}.png")
        plt.close(fig)
        count += 1
    return count


def plot_real_data_fit(time: np.ndarray, observed: Dict[str, np.ndarray],
                       sir_curve: Dict[str, np.ndarray],
                       seir_curve: Dict[str, np.ndarray],
                       path: Union[str, Path]) -> Path:
    """Observed I and R against fitted SIR and SEIR curves."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(time, observed["I"], "k.", label="observed I")
    ax1.plot(time, sir_curve["I"], label="SIR fit")
    ax1.plot(time, seir_curve["I"], label="SEIR fit")
    ax1.set_title("Active cases I (Hubei)")
    ax1.set_xlabel("Day index")
    ax1.legend()
    ax1.grid(alpha=0.3)
    ax2.plot(time, observed["R"], "k.", label="observed R")
    ax2.plot(time, sir_curve["R"], label="SIR fit")
    ax2.plot(time, seir_curve["R"], label="SEIR fit")
    ax2.set_title("Removed R = deaths + recovered (Hubei)")
    ax2.set_xlabel("Day index")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _finish(fig, path)
