"""Matplotlib figures for the classic, isolation and spatial models."""

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from utils import get_logger  # noqa: E402

logger = get_logger(__name__)

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _finish(fig, path):
    """Save and close a figure."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    logger.info("saved figure %s", path)
    return path


def plot_si_result(result, days, path):
    """Time series of S and I for the SI model."""
    t = np.arange(days + 1)
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="Susceptible S")
    ax.plot(t, result["I"], label="Infectious I")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _finish(fig, path)


def plot_sir_result(result, r0, path):
    """Phase diagram (S versus I) and time series of the SIR model."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(result["S"], result["I"], color="tab:purple")
    ax1.plot(result["S"][0], result["I"][0], "go", label="start")
    ax1.plot(result["S"][-1], result["I"][-1], "rs", label="end")
    ax1.set_xlabel("Susceptible S")
    ax1.set_ylabel("Infectious I")
    ax1.set_title(f"SIR phase diagram (R0 = {r0:.2f})")
    ax1.legend()
    ax1.grid(alpha=0.3)
    t = np.arange(result["S"].size)
    ax2.plot(t, result["S"], label="S")
    ax2.plot(t, result["I"], label="I")
    ax2.plot(t, result["R"], label="R")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Individuals")
    ax2.set_title("SIR time series")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _finish(fig, path)


def plot_seir_result(result, path):
    """Multi-state time series of the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(result["time"], result[key], label=key)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title(f"SEIR model (R0 = {result['R0_basic']:.2f})")
    ax.grid(alpha=0.3)
    ax.legend()
    return _finish(fig, path)


def plot_isolation_comparison(before, after, path):
    """Infectious, exposed and hospitalised curves with and without isolation."""
    fig, axes = plt.subplots(1, 3, figsize=(16, 5))
    panels = (("I", "Infectious I"), ("E", "Exposed E"), ("H", "Hospitalised H"))
    t = before["time"]
    for ax, (key, title) in zip(axes, panels):
        ax.plot(t, before[key], "--", label="without isolation")
        ax.plot(t, after[key], label="with isolation")
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Individuals")
        ax.set_title(title)
        ax.grid(alpha=0.3)
        ax.legend()
    return _finish(fig, path)


def plot_spatial_timeseries(scenarios, path):
    """Infectious and removed counts of the spatial model for each scenario."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    for name, res in scenarios.items():
        ax1.plot(res["time"], res["I"], label=name)
        ax2.plot(res["time"], res["R"], label=name)
    ax1.set_title("Spatial model: infectious individuals")
    ax2.set_title("Spatial model: recovered individuals")
    for ax in (ax1, ax2):
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Individuals")
        ax.grid(alpha=0.3)
        ax.legend()
    return _finish(fig, path)


def save_spatial_frames(snapshots, grid_size, frame_dir):
    """Save one scatter plot per snapshot as frame_<day>.png."""
    os.makedirs(frame_dir, exist_ok=True)
    paths = []
    for snap in snapshots:
        fig, ax = plt.subplots(figsize=(6, 6))
        states = np.asarray(snap["state"])
        for state, color in STATE_COLORS.items():
            mask = states == state
            if np.any(mask):
                ax.scatter(snap["x"][mask], snap["y"][mask], s=8, c=color, label=state)
        iso = snap["isolated"]
        if np.any(iso):
            ax.scatter(snap["x"][iso], snap["y"][iso], s=22, facecolors="none",
                       edgecolors="k", linewidths=0.6, label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {snap['day']}")
        ax.legend(loc="upper right", fontsize=8)
        paths.append(_finish(fig, os.path.join(frame_dir, f"frame_{snap['day']}.png")))
    return paths
