"""Matplotlib figure generation for all models and analyses."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # headless rendering; safe on Windows, macOS and Linux

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        fig.savefig(path, dpi=120, bbox_inches="tight")
    except OSError as exc:
        raise OSError(f"cannot save figure {path}: {exc}") from exc
    finally:
        plt.close(fig)
    return path


def plot_si_model(result: dict, path) -> Path:
    """Time series of S and I for the SI model."""
    t = result.get("time", np.arange(len(result["S"])))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="S (susceptible)")
    ax.plot(t, result["I"], label="I (infectious)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_model(result: dict, r0: float, path) -> Path:
    """Phase diagram (S vs I) and time series for the SIR model."""
    t = result["time"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(result["S"], result["I"], color="tab:purple")
    ax1.set_xlabel("S (susceptible)")
    ax1.set_ylabel("I (infectious)")
    ax1.set_title(f"SIR phase diagram (R0 = {r0:.2f})")
    ax1.grid(alpha=0.3)
    ax2.plot(t, result["S"], label="S")
    ax2.plot(t, result["I"], label="I")
    ax2.plot(t, result["R"], label="R")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Population")
    ax2.set_title("SIR time series")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_seir_model(result: dict, path) -> Path:
    """Multi-state time series for the SEIR model."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(with_model, without_model, path) -> Path:
    """Compare exposed and infectious curves with and without isolation."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(with_model.time, without_model.E, "--", label="E without isolation")
    ax1.plot(with_model.time, with_model.E, label="E with isolation")
    ax1.set_title("Exposed population")
    ax2.plot(with_model.time, without_model.I, "--", label="I without isolation")
    ax2.plot(with_model.time, with_model.I, label="I with isolation")
    ax2.set_title("Infectious population")
    for ax in (ax1, ax2):
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Population")
        ax.grid(alpha=0.3)
        ax.legend()
    fig.suptitle("Effect of isolation measures on transmission")
    return _save(fig, path)


def plot_spatial_frames(snapshots: list[dict], grid_size: float, out_dir, stride: int = 1) -> list[Path]:
    """Save one scatter-plot frame per ``stride`` days as frame_<k>.png."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    for snap in snapshots:
        day = int(snap["time"])
        if day % stride != 0:
            continue
        fig, ax = plt.subplots(figsize=(6, 6))
        for state, color in STATE_COLORS.items():
            mask = snap["state"] == state
            ax.scatter(snap["x"][mask], snap["y"][mask], s=12, c=color, label=state)
        iso = snap["isolated"]
        if np.any(iso):
            ax.scatter(
                snap["x"][iso],
                snap["y"][iso],
                s=40,
                facecolors="none",
                edgecolors="black",
                linewidths=0.8,
                label="isolated",
            )
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Day {day}")
        ax.legend(loc="upper right", fontsize=8)
        paths.append(_save(fig, out / f"frame_{day // stride}.png"))
    return paths


def plot_spatial_timeseries(result: dict, path) -> Path:
    """Time series of compartment counts for the spatial model."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key, color=STATE_COLORS[key])
    ax.plot(t, result["isolated"], "--", color="black", label="isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)
