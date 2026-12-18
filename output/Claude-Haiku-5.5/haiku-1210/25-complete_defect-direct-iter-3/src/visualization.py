"""Matplotlib figures for every model and analysis stage."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS: dict[str, str] = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig: Any, path: Path | str) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        fig.tight_layout()
        fig.savefig(target, dpi=120)
    except OSError as exc:
        raise ValueError(f"cannot save figure {target}: {exc}") from exc
    finally:
        plt.close(fig)
    return target


def plot_si_result(result: Mapping[str, np.ndarray], path: Path | str) -> Path:
    """Time series of the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    t = result["time"]
    ax.plot(t, result["S"], label="S (susceptible)")
    ax.plot(t, result["I"], label="I (infected)")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir_result(result: Mapping[str, Any], path: Path | str) -> Path:
    """Time series and S-I phase diagram of the SIR model."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    t = result["time"]
    axes[0].plot(t, result["S"], label="S")
    axes[0].plot(t, result["I"], label="I")
    axes[0].plot(t, result["R"], label="R")
    axes[0].set_xlabel("Day")
    axes[0].set_ylabel("Individuals")
    axes[0].set_title(f"SIR time series (R0 = {result.get('R0_basic', float('nan')):.3f})")
    axes[0].legend()
    axes[0].grid(alpha=0.3)
    axes[1].plot(result["S"], result["I"], color="tab:purple")
    axes[1].scatter([result["S"][0]], [result["I"][0]], color="green", label="start")
    axes[1].scatter([result["S"][-1]], [result["I"][-1]], color="red", label="end")
    axes[1].set_xlabel("S (susceptible)")
    axes[1].set_ylabel("I (infected)")
    axes[1].set_title("SIR phase diagram")
    axes[1].legend()
    axes[1].grid(alpha=0.3)
    return _save(fig, path)


def plot_seir_result(result: Mapping[str, np.ndarray], path: Path | str) -> Path:
    """Multi-state time series of the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = result["time"]
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key)
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(
    scenarios: Mapping[str, Mapping[str, np.ndarray]],
    population: float,
    path: Path | str,
) -> Path:
    """Compare infectious counts and cumulative infections across isolation scenarios."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    for name, res in scenarios.items():
        t = res["time"]
        axes[0].plot(t, res["I"], label=name)
        axes[1].plot(t, population - res["S"], label=name)
    axes[0].set_title("Infectious individuals I(t)")
    axes[0].set_xlabel("Day")
    axes[0].set_ylabel("Individuals")
    axes[1].set_title("Cumulative infections (N - S)")
    axes[1].set_xlabel("Day")
    axes[1].set_ylabel("Individuals")
    for ax in axes:
        ax.legend()
        ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_timeseries(
    scenarios: Mapping[str, Mapping[str, np.ndarray]],
    path: Path | str,
) -> Path:
    """Infection curves of the spatial Brownian model for each isolation strategy."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    for name, res in scenarios.items():
        t = res["time"]
        axes[0].plot(t, res["I"], label=f"{name}")
        total = res["S"][0] + res["E"][0] + res["I"][0] + res["R"][0]
        axes[1].plot(t, total - res["S"], label=f"{name}")
    axes[0].set_title("Infectious individuals (spatial model)")
    axes[0].set_xlabel("Day")
    axes[0].set_ylabel("Individuals")
    axes[1].set_title("Cumulative infections (spatial model)")
    axes[1].set_xlabel("Day")
    axes[1].set_ylabel("Individuals")
    for ax in axes:
        ax.legend()
        ax.grid(alpha=0.3)
    return _save(fig, path)


def save_spatial_frame(
    individuals: Sequence[Any],
    day: int,
    grid_size: float,
    path: Path | str,
) -> Path:
    """Draw individuals on the grid colored by state; isolated ones are marked with crosses."""
    fig, ax = plt.subplots(figsize=(6, 6))
    for state, color in STATE_COLORS.items():
        free = [ind for ind in individuals if ind.state == state and not ind.is_isolated]
        isolated = [ind for ind in individuals if ind.state == state and ind.is_isolated]
        if free:
            ax.scatter([i.x for i in free], [i.y for i in free], s=10, c=color, label=state)
        if isolated:
            ax.scatter(
                [i.x for i in isolated],
                [i.y for i in isolated],
                s=22,
                c=color,
                marker="x",
                label=f"{state} (isolated)",
            )
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_title(f"Spatial spread, day {day}")
    ax.set_xlabel("x")
    ax.set_ylabel("y")
    ax.legend(loc="upper right", fontsize=7)
    return _save(fig, path)


def plot_real_data_fit(
    observed_i: np.ndarray,
    predictions: Mapping[str, np.ndarray],
    path: Path | str,
) -> Path:
    """Observed active cases versus fitted model predictions."""
    fig, ax = plt.subplots(figsize=(9, 5))
    days = np.arange(len(observed_i))
    ax.scatter(days, observed_i, s=14, color="black", label="observed I")
    for name, pred in predictions.items():
        ax.plot(days, pred, label=f"{name} fit")
    ax.set_xlabel("Day index")
    ax.set_ylabel("Active infected cases")
    ax.set_title("Real data fit (Hubei)")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)
