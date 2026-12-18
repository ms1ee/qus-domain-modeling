"""Matplotlib figures for every model and the spatial animation frames."""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si(result: dict, path) -> Path:
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="S (susceptible)")
    ax.plot(t, result["I"], label="I (infectious)")
    ax.set(xlabel="Day", ylabel="Population", title="SI model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir(result: dict, path) -> Path:
    """Phase diagram (S versus I) and S, I, R time series for the SIR model."""
    s, i, r = result["S"], result["I"], result["R"]
    t = np.arange(len(s))
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    axes[0].plot(s, i, color="purple")
    axes[0].set(xlabel="Susceptible S", ylabel="Infectious I", title="SIR phase diagram")
    axes[0].grid(alpha=0.3)
    axes[1].plot(t, s, label="S")
    axes[1].plot(t, i, label="I")
    axes[1].plot(t, r, label="R")
    axes[1].set(xlabel="Day", ylabel="Population", title="SIR time series")
    axes[1].legend()
    axes[1].grid(alpha=0.3)
    return _save(fig, path)


def plot_seir(result: dict, path) -> Path:
    """Multi-state time series for the SEIR model."""
    t = result.get("time", np.arange(len(result["S"])))
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key)
    ax.set(xlabel="Day", ylabel="Population", title="SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(baseline: dict, isolated: dict, path) -> Path:
    """Compare transmission curves before (no isolation) and after isolation."""
    t = baseline.get("time", np.arange(len(baseline["I"])))
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    axes[0].plot(t, baseline["I"], "--", label="I without isolation")
    axes[0].plot(t, isolated["I"], label="I with isolation")
    axes[0].plot(t, baseline["R"], "--", label="R without isolation")
    axes[0].plot(t, isolated["R"], label="R with isolation")
    axes[0].set(xlabel="Day", ylabel="Population", title="Effect of isolation on transmission")
    axes[0].legend(fontsize=8)
    axes[0].grid(alpha=0.3)
    for key in ("Sq", "Eq", "H"):
        axes[1].plot(t, isolated[key], label=key)
    axes[1].set(xlabel="Day", ylabel="Population", title="Isolated and hospitalised compartments")
    axes[1].legend()
    axes[1].grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_timeseries(result: dict, path) -> Path:
    """Compartment counts over time for the spatial model (with isolated count)."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key, color=STATE_COLORS[key])
    if "isolated" in result:
        ax.plot(t, result["isolated"], "k--", label="isolated")
    ax.set(xlabel="Day", ylabel="Individuals", title="Spatial Brownian SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def save_spatial_frame(model, day, path) -> Path:
    """Scatter plot of individual positions coloured by infection state."""
    fig, ax = plt.subplots(figsize=(6, 6))
    for state, color in STATE_COLORS.items():
        pts = [ind for ind in model.individuals if ind.state == state and not ind.is_isolated]
        if pts:
            ax.scatter([p.x for p in pts], [p.y for p in pts], s=12, c=color, label=state)
    isolated = [ind for ind in model.individuals if ind.is_isolated]
    if isolated:
        ax.scatter([p.x for p in isolated], [p.y for p in isolated], s=40,
                   facecolors="none", edgecolors="black", label="isolated")
    ax.set_xlim(0, model.grid_size)
    ax.set_ylim(0, model.grid_size)
    ax.set_title(f"Day {day}")
    ax.legend(loc="upper right", fontsize=8)
    return _save(fig, path)
