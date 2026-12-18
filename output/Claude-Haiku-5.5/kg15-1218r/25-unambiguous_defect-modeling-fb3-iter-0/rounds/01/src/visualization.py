"""Matplotlib figures for all model outputs (saved as PNG files)."""

import os

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402  (backend must be set first)
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    """Save and close a figure, creating the directory if needed."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si(result, path, title="SI model"):
    """Time series of S and I."""
    fig, ax = plt.subplots(figsize=(8, 5))
    t = np.arange(len(result["S"]))
    ax.plot(t, result["S"], label="S (susceptible)")
    ax.plot(t, result["I"], label="I (infectious)")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title(title)
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir(result, path, r0=None):
    """Phase diagram (S versus I) and time series of S, I, R."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    axes[0].plot(result["S"], result["I"], color="tab:purple")
    axes[0].set_xlabel("S")
    axes[0].set_ylabel("I")
    axes[0].set_title("SIR phase diagram (S-I)")
    axes[0].grid(alpha=0.3)
    t = np.arange(len(result["S"]))
    axes[1].plot(t, result["S"], label="S")
    axes[1].plot(t, result["I"], label="I")
    axes[1].plot(t, result["R"], label="R")
    axes[1].set_xlabel("Day")
    axes[1].set_ylabel("Individuals")
    title = "SIR time series"
    if r0 is not None:
        title += f" (R0 = {r0:.2f})"
    axes[1].set_title(title)
    axes[1].grid(alpha=0.3)
    axes[1].legend()
    return _save(fig, path)


def plot_seir(result, path):
    """Multi-state time series of S, E, I, R."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = result.get("time", np.arange(len(result["S"])))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key, color=STATE_COLORS[key])
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(curves, path):
    """Compare infectious (I) and hospitalised (H) curves across isolation scenarios."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    for name, curve in curves.items():
        axes[0].plot(curve["time"], curve["I"], label=name)
        axes[1].plot(curve["time"], curve["H"], label=name)
    axes[0].set_title("Infectious individuals I(t) before and after isolation")
    axes[1].set_title("Hospitalised individuals H(t)")
    for ax in axes:
        ax.set_xlabel("Day")
        ax.set_ylabel("Individuals")
        ax.grid(alpha=0.3)
        ax.legend()
    return _save(fig, path)


def plot_spatial_timeseries(ts_by_strategy, path, focus="full_isolation"):
    """Infected curves for every strategy (left) and S/E/I/R for the focus strategy (right)."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    for name, ts in ts_by_strategy.items():
        axes[0].plot(ts["time"], ts["I"], label=name)
    axes[0].set_title("Infectious count under isolation strategies")
    axes[0].set_xlabel("Day")
    axes[0].set_ylabel("Individuals")
    axes[0].grid(alpha=0.3)
    axes[0].legend(fontsize=8)
    chosen = ts_by_strategy.get(focus) or next(iter(ts_by_strategy.values()))
    for key in ("S", "E", "I", "R"):
        axes[1].plot(chosen["time"], chosen[key], label=key, color=STATE_COLORS[key])
    axes[1].set_title("Spatial SEIR states (focus strategy)")
    axes[1].set_xlabel("Day")
    axes[1].set_ylabel("Individuals")
    axes[1].grid(alpha=0.3)
    axes[1].legend()
    return _save(fig, path)


def save_spatial_frames(snapshots, grid_size, out_dir):
    """Save one PNG per snapshot as frame_<k>.png. Returns the list of paths."""
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for k, snap in enumerate(snapshots):
        fig, ax = plt.subplots(figsize=(6, 6))
        states = snap["state"]
        for state in ("S", "E", "I", "R"):
            mask = states == state
            ax.scatter(snap["x"][mask], snap["y"][mask], s=10,
                       c=STATE_COLORS[state], label=state)
        isolated = snap["isolated"]
        if isolated.any():
            ax.scatter(snap["x"][isolated], snap["y"][isolated], s=30,
                       facecolors="none", edgecolors="black", linewidths=0.6,
                       label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Day {snap['day']}")
        ax.legend(loc="upper right", fontsize=7)
        path = os.path.join(out_dir, f"frame_{k}.png")
        paths.append(_save(fig, path))
    return paths
