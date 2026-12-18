"""Matplotlib figures for all models. All figures are written as PNG files."""

from __future__ import annotations

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from common_utils import ensure_dir, get_logger  # noqa: E402

logger = get_logger()

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path: str) -> str:
    ensure_dir(os.path.dirname(os.path.abspath(path)))
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    logger.info("figure saved: %s", path)
    return path


def plot_si(result: dict, path: str) -> str:
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(result["time"], result["S"], label="S (susceptible)")
    ax.plot(result["time"], result["I"], label="I (infectious)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SI model time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir(result: dict, path: str) -> str:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(result["S"], result["I"], color="tab:purple")
    ax1.set_xlabel("S (susceptible)")
    ax1.set_ylabel("I (infectious)")
    ax1.set_title("SIR phase diagram (S-I)")
    ax1.grid(alpha=0.3)
    ax2.plot(result["time"], result["S"], label="S")
    ax2.plot(result["time"], result["I"], label="I")
    ax2.plot(result["time"], result["R"], label="R")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Population")
    ax2.set_title("SIR time series")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir(result: dict, path: str) -> str:
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key, label in (("S", "S"), ("E", "E (exposed)"), ("I", "I (infectious)"), ("R", "R")):
        ax.plot(result["time"], result[key], label=label)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SEIR model time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(baseline: dict, isolation: dict, path: str) -> str:
    """Compare transmission curves before (baseline) and after (isolation) isolation."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(baseline["time"], baseline["I"], "--", label="I without isolation")
    ax1.plot(isolation["time"], isolation["I"], label="I with isolation")
    ax1.plot(baseline["time"], baseline["E"], "--", label="E without isolation")
    ax1.plot(isolation["time"], isolation["E"], label="E with isolation")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Population")
    ax1.set_title("Exposed and infectious: before vs after isolation")
    ax1.legend()
    ax1.grid(alpha=0.3)

    ax2.plot(isolation["time"], isolation["Sq"], label="Sq (isolated susceptible)")
    ax2.plot(isolation["time"], isolation["Eq"], label="Eq (isolated exposed)")
    ax2.plot(isolation["time"], isolation["H"], label="H (hospitalised)")
    ax2.plot(baseline["time"], baseline["H"], "--", label="H without isolation")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Population")
    ax2.set_title("Isolation and hospital compartments")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_timeseries(result: dict, path: str) -> str:
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(result["time"], result[key], label=key, color=STATE_COLORS[key])
    ax.plot(result["time"], result["isolated"], "k--", label="isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian SEIR time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_frames(snapshots: list, out_dir: str, grid_size: float) -> list:
    """Save one PNG per snapshot as frame_<index>.png."""
    ensure_dir(out_dir)
    paths = []
    for index, snap in enumerate(snapshots):
        fig, ax = plt.subplots(figsize=(6, 6))
        for state, color in STATE_COLORS.items():
            mask = (snap["state"] == state) & (~snap["isolated"])
            ax.scatter(snap["x"][mask], snap["y"][mask], s=8, c=color, label=state)
        iso = snap["isolated"]
        if np.any(iso):
            ax.scatter(snap["x"][iso], snap["y"][iso], s=18, c="black", marker="x", label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Spatial spread, step {index}")
        ax.legend(loc="upper right", fontsize=7)
        path = os.path.join(out_dir, f"frame_{index}.png")
        fig.tight_layout()
        fig.savefig(path, dpi=80)
        plt.close(fig)
        paths.append(path)
    logger.info("saved %d spatial frames to %s", len(paths), out_dir)
    return paths


import numpy as np  # noqa: E402  (placed after plotting helpers for clarity)
