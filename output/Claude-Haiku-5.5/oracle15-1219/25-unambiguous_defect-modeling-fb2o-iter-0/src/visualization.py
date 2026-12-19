"""Matplotlib figures for all models and analyses."""

from __future__ import annotations

import os
from typing import Dict, Optional

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLOURS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red",
                 "R": "tab:gray"}


def _save(fig, path: str) -> str:
    """Save a figure (creating the folder) and close it."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si_model(result: dict, path: str) -> str:
    """Time series of S and I for the SI model."""
    days = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(days, result["S"], label="S (susceptible)")
    ax.plot(days, result["I"], label="I (infectious)")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir_model(result: dict, path: str,
                   basic_reproduction: Optional[float] = None) -> str:
    """Phase diagram (S vs I) and time series of the SIR model."""
    days = np.arange(len(result["S"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(result["S"], result["I"], color="tab:purple")
    ax1.set_xlabel("S (susceptible)")
    ax1.set_ylabel("I (infectious)")
    title = "SIR phase diagram"
    if basic_reproduction is not None:
        title += f" (R0 = {basic_reproduction:.3f})"
    ax1.set_title(title)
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


def plot_seir_model(result: dict, path: str) -> str:
    """Multi-state time series of the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    time = result["time"]
    for key in ("S", "E", "I", "R"):
        ax.plot(time, result[key], label=key)
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title(f"SEIR model (R0 = {result['R0_basic']:.3f})")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(before: dict, after: dict, path: str) -> str:
    """Compare transmission with and without isolation measures."""
    days = np.asarray(after["time"], dtype=float)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(days, before["I"], label="before isolation")
    ax1.plot(days, after["I"], label="after isolation")
    ax1.set_xlabel("Day")
    ax1.set_ylabel("Infectious I(t)")
    ax1.set_title("Infectious population")
    ax1.legend()
    ax1.grid(alpha=0.3)

    ax2.plot(days, before["E"], "--", label="E before")
    ax2.plot(days, after["E"], "--", label="E after")
    ax2.plot(days, after["Sq"] + after["Eq"], label="isolated (Sq+Eq) after")
    ax2.plot(days, before["H"], label="H before")
    ax2.plot(days, after["H"], label="H after")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Individuals")
    ax2.set_title("Exposed, isolated and hospitalised")
    ax2.legend(fontsize=8)
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_timeseries(history: dict, path: str) -> str:
    """Time series of the spatial model state counts."""
    time = history["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(time, history[key], label=key, color=STATE_COLOURS[key])
    ax.plot(time, history["Q"], "--", color="black", label="isolated (Q)")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_frame(model, step: int, path: str) -> str:
    """Scatter plot of individual positions coloured by infection state."""
    fig, ax = plt.subplots(figsize=(6.5, 6.5))
    for state, colour in STATE_COLOURS.items():
        members = [ind for ind in model.individuals if ind.state == state]
        if not members:
            continue
        xs = np.array([ind.x for ind in members])
        ys = np.array([ind.y for ind in members])
        ax.scatter(xs, ys, s=8, c=colour, label=f"{state} ({len(members)})")
    isolated = [ind for ind in model.individuals if ind.is_isolated]
    if isolated:
        xs = np.array([ind.x for ind in isolated])
        ys = np.array([ind.y for ind in isolated])
        ax.scatter(xs, ys, s=22, facecolors="none", edgecolors="black",
                   linewidths=0.7, label=f"isolated ({len(isolated)})")
    ax.set_xlim(0, model.grid_size)
    ax.set_ylim(0, model.grid_size)
    ax.set_aspect("equal")
    ax.set_title(f"Spatial spread, day {step}")
    ax.legend(loc="upper right", fontsize=7)
    return _save(fig, path)


def plot_real_data_fit(observed: Dict[str, np.ndarray],
                       predictions: Dict[str, Dict[str, np.ndarray]],
                       path: str) -> str:
    """Observed active cases versus fitted SIR and SEIR predictions."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    days = np.arange(len(observed["I"]))
    ax1.plot(days, observed["I"], "k.", label="observed I")
    ax2.plot(days, observed["R"], "k.", label="observed R")
    for name, pred in predictions.items():
        ax1.plot(days, pred["I"], label=f"{name} fit")
        ax2.plot(days, pred["R"], label=f"{name} fit")
    ax1.set_title("Active infected: data vs. model")
    ax2.set_title("Removed: data vs. model")
    for ax in (ax1, ax2):
        ax.set_xlabel("Day")
        ax.legend()
        ax.grid(alpha=0.3)
    return _save(fig, path)
