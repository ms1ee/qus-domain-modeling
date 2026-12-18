"""Matplotlib figures for all models, the isolation comparison, spatial
time series and spatial animation frames."""

from __future__ import annotations

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

DPI = 150
STATE_STYLE = {
    0: ("Susceptible", "tab:blue"),
    1: ("Exposed", "tab:orange"),
    2: ("Infectious", "tab:red"),
    3: ("Recovered", "tab:gray"),
}


def _save(fig, path: str) -> str:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=DPI)
    plt.close(fig)
    return path


def plot_si(result: dict, path: str) -> str:
    """Time series of S and I for the SI model."""
    days = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(days, result["S"], label="S (susceptible)")
    ax.plot(days, result["I"], label="I (infectious)")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir(result: dict, path: str) -> str:
    """Phase diagram (S vs I) and time series of S, I, R for the SIR model."""
    days = np.arange(len(result["S"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(result["S"], result["I"], color="tab:red")
    ax1.set_xlabel("S (susceptible)")
    ax1.set_ylabel("I (infectious)")
    ax1.set_title("SIR phase diagram")
    ax1.grid(alpha=0.3)
    ax2.plot(days, result["S"], label="S")
    ax2.plot(days, result["I"], label="I")
    ax2.plot(days, result["R"], label="R")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Individuals")
    ax2.set_title("SIR time series")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir(result: dict, path: str) -> str:
    """Multi-state time series of S, E, I, R for the SEIR model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    for key, label in (("S", "S"), ("E", "E (exposed)"), ("I", "I (infectious)"), ("R", "R")):
        ax.plot(result["time"], result[key], label=label)
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(baseline: dict, isolated: dict, path: str) -> str:
    """Compare infectious and exposed curves before and after isolation measures."""
    fig, axes = plt.subplots(1, 3, figsize=(16, 5))
    panels = (("I", "Infectious I"), ("E", "Exposed E"), ("H", "Hospitalised H"))
    for ax, (key, title) in zip(axes, panels):
        ax.plot(baseline["time"], baseline[key], "--", label="without isolation (q=0)")
        ax.plot(isolated["time"], isolated[key], label="with isolation")
        ax.set_xlabel("Day")
        ax.set_ylabel("Individuals")
        ax.set_title(title)
        ax.legend()
        ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_timeseries(result: dict, path: str, baseline: dict | None = None) -> str:
    """Daily S, E, I, R counts of the spatial model (optionally vs a baseline run)."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))
    for key, label in (("S", "S"), ("E", "E"), ("I", "I"), ("R", "R")):
        ax1.plot(result["time"], result[key], label=label)
    ax1.plot(result["time"], result["isolated"], ":", color="black", label="isolated")
    ax1.set_xlabel("Day")
    ax1.set_ylabel("Individuals")
    ax1.set_title("Spatial Brownian SEIR (with isolation)")
    ax1.legend()
    ax1.grid(alpha=0.3)
    if baseline is not None:
        ax2.plot(baseline["time"], baseline["I"], "--", label="I without isolation")
    ax2.plot(result["time"], result["I"], label="I with isolation")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Infectious individuals")
    ax2.set_title("Isolation effect on infectious count")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def save_spatial_frames(snapshots: dict, grid_size: int, out_dir: str) -> list:
    """Render one frame per stored snapshot as frame_<day>.png."""
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for day in sorted(snapshots):
        arr = snapshots[day]
        fig, ax = plt.subplots(figsize=(6, 6))
        for code, (label, color) in STATE_STYLE.items():
            mask = (arr[:, 2] == code) & (arr[:, 3] == 0)
            ax.scatter(arr[mask, 0], arr[mask, 1], s=8, c=color, label=label)
        isolated = arr[:, 3] == 1
        if np.any(isolated):
            ax.scatter(arr[isolated, 0], arr[isolated, 1], s=22, c="black",
                       marker="x", label="Isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {day}")
        ax.legend(loc="upper right", fontsize=7)
        path = os.path.join(out_dir, f"frame_{day}.png")
        fig.savefig(path, dpi=100)
        plt.close(fig)
        paths.append(path)
    return paths


def plot_real_data_fit(dates, observed, predictions: dict, path: str) -> str:
    """Observed cumulative confirmed cases against each model's prediction."""
    fig, ax = plt.subplots(figsize=(10, 6))
    ax.plot(dates, observed, "k.", label="observed cumulative confirmed")
    for name, values in predictions.items():
        ax.plot(dates[:len(values)], values, label=f"{name} prediction")
    ax.set_xlabel("Date index")
    ax.set_ylabel("Cumulative infections")
    ax.set_title("Model fit to Hubei COVID-19 data")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)
