"""Matplotlib figures for every simulation and analysis result."""

import os
from typing import Dict, List, Mapping, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from report import ensure_parent_dir  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _time_axis(result: Mapping, length: int) -> np.ndarray:
    if "time" in result:
        return np.asarray(result["time"], dtype=float)
    return np.arange(length, dtype=float)


def _save(fig, path: str) -> str:
    ensure_parent_dir(path)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si(result: Mapping, path: str) -> str:
    """Time series of the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    time = _time_axis(result, len(result["S"]))
    ax.plot(time, result["S"], label="Susceptible S", color=STATE_COLORS["S"])
    ax.plot(time, result["I"], label="Infectious I", color=STATE_COLORS["I"])
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SI model")
    ax.legend()
    ax.grid(True, alpha=0.3)
    return _save(fig, path)


def plot_sir(result: Mapping, path: str) -> str:
    """Phase diagram (S versus I) and time series of the SIR model."""
    fig, (ax_phase, ax_time) = plt.subplots(1, 2, figsize=(12, 5))
    time = _time_axis(result, len(result["S"]))
    ax_phase.plot(result["S"], result["I"], color="tab:purple")
    ax_phase.set_xlabel("Susceptible S")
    ax_phase.set_ylabel("Infectious I")
    ax_phase.set_title("SIR phase diagram")
    ax_phase.grid(True, alpha=0.3)
    ax_time.plot(time, result["S"], label="S", color=STATE_COLORS["S"])
    ax_time.plot(time, result["I"], label="I", color=STATE_COLORS["I"])
    ax_time.plot(time, result["R"], label="R", color=STATE_COLORS["R"])
    ax_time.set_xlabel("Time (days)")
    ax_time.set_ylabel("Population")
    ax_time.set_title("SIR time series")
    ax_time.legend()
    ax_time.grid(True, alpha=0.3)
    return _save(fig, path)


def plot_seir(result: Mapping, path: str) -> str:
    """Multi-state time series of the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5))
    time = _time_axis(result, len(result["S"]))
    for key in ("S", "E", "I", "R"):
        ax.plot(time, result[key], label=key, color=STATE_COLORS[key])
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SEIR model")
    ax.legend()
    ax.grid(True, alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(scenarios: Mapping[str, Mapping], population: float,
                              path: str) -> str:
    """Compare infectious and cumulative-infection curves across isolation scenarios."""
    fig, (ax_i, ax_cum) = plt.subplots(1, 2, figsize=(13, 5))
    for label, arrays in scenarios.items():
        time = _time_axis(arrays, len(arrays["I"]))
        ax_i.plot(time, arrays["I"], label=label)
        cumulative = population - arrays["S"] - arrays["Sq"]
        ax_cum.plot(time, cumulative, label=label)
    ax_i.set_xlabel("Time (days)")
    ax_i.set_ylabel("Infectious I")
    ax_i.set_title("Infectious population")
    ax_i.legend()
    ax_i.grid(True, alpha=0.3)
    ax_cum.set_xlabel("Time (days)")
    ax_cum.set_ylabel("Cumulative infected")
    ax_cum.set_title("Cumulative infections")
    ax_cum.legend()
    ax_cum.grid(True, alpha=0.3)
    return _save(fig, path)


def plot_spatial_frames(snapshots: Sequence[Mapping], grid_size: float,
                        output_dir: str, step: int = 5) -> List[str]:
    """Save one PNG frame every `step` days as frame_%d.png (index from 0)."""
    os.makedirs(output_dir, exist_ok=True)
    paths = []
    frame_index = 0
    for day in range(0, len(snapshots), max(1, int(step))):
        snapshot = snapshots[day]
        fig, ax = plt.subplots(figsize=(6, 6))
        for state, color in STATE_COLORS.items():
            mask = snapshot["state"] == state
            free = mask & ~snapshot["isolated"]
            isolated = mask & snapshot["isolated"]
            ax.scatter(snapshot["x"][free], snapshot["y"][free], s=8, c=color,
                       label=state)
            ax.scatter(snapshot["x"][isolated], snapshot["y"][isolated], s=14,
                       c=color, marker="x")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {day} (x = isolated)")
        ax.legend(loc="upper right", fontsize=8)
        path = os.path.join(output_dir, "frame_%d.png" % frame_index)
        paths.append(_save(fig, path))
        frame_index += 1
    return paths


def plot_spatial_timeseries(curves: Mapping[str, Mapping], path: str) -> str:
    """Infectious and recovered curves of each spatial isolation strategy."""
    fig, (ax_i, ax_r) = plt.subplots(1, 2, figsize=(13, 5))
    for label, result in curves.items():
        time = _time_axis(result, len(result["I"]))
        ax_i.plot(time, result["I"], label=label)
        ax_r.plot(time, result["R"], label=label)
    ax_i.set_xlabel("Time (days)")
    ax_i.set_ylabel("Infectious individuals")
    ax_i.set_title("Spatial model: infectious")
    ax_i.legend(fontsize=8)
    ax_i.grid(True, alpha=0.3)
    ax_r.set_xlabel("Time (days)")
    ax_r.set_ylabel("Recovered individuals")
    ax_r.set_title("Spatial model: recovered")
    ax_r.legend(fontsize=8)
    ax_r.grid(True, alpha=0.3)
    return _save(fig, path)


def plot_data_fit(time: Sequence[float], observed: Mapping[str, Sequence[float]],
                  predicted: Mapping[str, Sequence[float]], path: str) -> str:
    """Observed compartments (markers) against fitted model curves (lines)."""
    fig, ax = plt.subplots(figsize=(10, 6))
    t = np.asarray(time, dtype=float)
    for key, values in observed.items():
        ax.plot(t, values, "o", markersize=3, label=f"observed {key}")
        if key in predicted:
            ax.plot(t, predicted[key], "-", label=f"fitted {key}")
    ax.set_xlabel("Day index")
    ax.set_ylabel("Population")
    ax.set_title("Hubei data: observed versus fitted models")
    ax.legend(fontsize=8)
    ax.grid(True, alpha=0.3)
    return _save(fig, path)
