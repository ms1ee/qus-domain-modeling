"""Matplotlib figures for all models, data fits, isolation and spatial frames."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # headless rendering
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402


@dataclass
class AnimationFrame:
    """One saved spatial frame."""

    frame_index: int
    file_name: str


def _save(fig, path) -> Path:
    """Save a figure to disk, close it and return the path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si(result: dict, path) -> Path:
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    t = result["time"]
    ax.plot(t, result["S"], label="Susceptible S")
    ax.plot(t, result["I"], label="Infectious I")
    ax.set(xlabel="Time (days)", ylabel="Number of individuals",
           title="SI model simulation")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir(result: dict, path) -> Path:
    """Phase diagram (S vs I) and time series of the SIR model."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(result["S"], result["I"], color="tab:purple")
    ax1.set(xlabel="Susceptible S", ylabel="Infectious I",
            title="SIR phase diagram (S vs I)")
    ax1.grid(alpha=0.3)
    t = result["time"]
    ax2.plot(t, result["S"], label="S")
    ax2.plot(t, result["I"], label="I")
    ax2.plot(t, result["R"], label="R")
    ax2.set(xlabel="Time (days)", ylabel="Number of individuals",
            title="SIR time series")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_seir(result: dict, path) -> Path:
    """Multi-state time series of the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5))
    t = result["time"]
    for key, label in (("S", "Susceptible S"), ("E", "Exposed E"),
                       ("I", "Infectious I"), ("R", "Recovered R")):
        ax.plot(t, result[key], label=label)
    ax.set(xlabel="Time (days)", ylabel="Number of individuals",
           title="SEIR model simulation")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(baseline: dict, isolated: dict, population: float,
                              path) -> Path:
    """Compare infectious counts and cumulative infections with and without isolation."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    for data, label, style in ((baseline, "No isolation", "--"),
                               (isolated, "With isolation", "-")):
        t = data["time"]
        ax1.plot(t, data["I"], style, label=label)
        cumulative = population - data["S"] - data["Sq"]
        ax2.plot(t, cumulative, style, label=label)
    ax1.set(xlabel="Time (days)", ylabel="Infectious I", title="Infectious population")
    ax2.set(xlabel="Time (days)", ylabel="Cumulative infected",
            title="Cumulative infections")
    for ax in (ax1, ax2):
        ax.grid(alpha=0.3)
        ax.legend()
    return _save(fig, path)


def plot_spatial_timeseries(result: dict, path) -> Path:
    """Daily state counts of the spatial Brownian simulation."""
    fig, ax = plt.subplots(figsize=(9, 5))
    t = result["time"]
    for key, label in (("S", "Susceptible"), ("E", "Exposed"),
                       ("I", "Infectious"), ("R", "Recovered")):
        ax.plot(t, result[key], label=label)
    if "isolated" in result:
        ax.plot(t, result["isolated"], "k--", label="Isolated")
    ax.set(xlabel="Time (days)", ylabel="Number of individuals",
           title="Spatial Brownian transmission")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def save_spatial_frames(snapshots, grid_size: float, directory,
                        interval: int = 5) -> list[AnimationFrame]:
    """Save one scatter-plot frame every ``interval`` days as frame_<day>.png."""
    if interval < 1:
        raise ValueError("interval must be at least 1")
    colours = {"S": "tab:blue", "E": "gold", "I": "tab:red", "R": "tab:green"}
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    frames: list[AnimationFrame] = []
    for snap in snapshots:
        day = int(snap["day"])
        if day % interval != 0:
            continue
        fig, ax = plt.subplots(figsize=(6, 6))
        x, y = snap["x"], snap["y"]
        state, iso = snap["state"], snap["isolated"]
        for code, colour in colours.items():
            mask = state == code
            ax.scatter(x[mask & ~iso], y[mask & ~iso], s=8, c=colour, label=code)
            ax.scatter(x[mask & iso], y[mask & iso], s=16, c=colour, marker="x")
        ax.scatter([], [], marker="x", c="black", label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {day}")
        ax.legend(loc="upper right", fontsize=8)
        file_path = _save(fig, directory / f"frame_{day}.png")
        frames.append(AnimationFrame(frame_index=day, file_name=file_path.name))
    return frames


def plot_model_vs_data(observed, predictions: dict, path) -> Path:
    """Overlay model predictions of cumulative infections on the observed series."""
    obs = np.asarray(observed, dtype=float)
    t = np.arange(obs.size)
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.plot(t, obs, "k.", label="Observed cumulative confirmed")
    for name, pred in predictions.items():
        if pred is not None:
            ax.plot(t[:len(pred)], pred, label=f"{name} fit")
    ax.set(xlabel="Days since first record", ylabel="Cumulative infected",
           title="Model fit to Hubei COVID-19 data")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)
