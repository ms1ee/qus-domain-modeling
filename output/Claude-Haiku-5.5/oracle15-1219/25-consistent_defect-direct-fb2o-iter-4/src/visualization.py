"""Matplotlib figures for all models.  Figures are rendered with the Agg backend."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from settings import IMAGES_DIR, SPATIAL_FRAMES_DIR, get_logger  # noqa: E402

logger = get_logger("visualization")

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path: Path) -> Path:
    """Save and close a figure."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    logger.info("figure saved: %s", path)
    return path


def plot_si_result(result: dict, path: Path = IMAGES_DIR / "SI_model_result.png") -> Path:
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="Susceptible S")
    ax.plot(t, result["I"], label="Infectious I")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_result(result: dict, path: Path = IMAGES_DIR / "SIR_model_result.png") -> Path:
    """Phase diagrams (S-I, I-R) and time series for the SIR model."""
    t = np.arange(len(result["S"]))
    fig, axes = plt.subplots(1, 3, figsize=(16, 5))
    axes[0].plot(result["S"], result["I"], color="tab:purple")
    axes[0].set_xlabel("S")
    axes[0].set_ylabel("I")
    axes[0].set_title("Phase diagram S-I")
    axes[1].plot(result["I"], result["R"], color="tab:brown")
    axes[1].set_xlabel("I")
    axes[1].set_ylabel("R")
    axes[1].set_title("Phase diagram I-R")
    axes[2].plot(t, result["S"], label="S")
    axes[2].plot(t, result["I"], label="I")
    axes[2].plot(t, result["R"], label="R")
    axes[2].set_xlabel("Day")
    axes[2].set_ylabel("Individuals")
    axes[2].set_title("SIR time series")
    axes[2].legend()
    for ax in axes:
        ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir_result(result: dict, path: Path = IMAGES_DIR / "SEIR_model_result.png") -> Path:
    """Multi-state time series of the SEIR model."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key)
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title(f"SEIR model (basic R0 = {result['R0_basic']:.2f})")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(baseline: dict, isolated: dict,
                              path: Path = IMAGES_DIR / "isolation_comparison.png") -> Path:
    """Compare infectious, exposed and cumulative-infected curves with and without isolation.

    Each dict must contain arrays ``time``, ``S``, ``E``, ``I`` and optionally ``Sq``.
    Cumulative infections are approximated as N - S - Sq.
    """
    fig, axes = plt.subplots(1, 3, figsize=(16, 5))
    t = baseline["time"]
    for label, data, style in (("without isolation", baseline, "--"),
                               ("with isolation", isolated, "-")):
        axes[0].plot(t, data["I"], style, label=label)
        axes[1].plot(t, data["E"], style, label=label)
        n_total = data["S"][0] + data["E"][0] + data["I"][0]
        cum = n_total - data["S"] - data.get("Sq", np.zeros_like(data["S"]))
        axes[2].plot(t, cum, style, label=label)
    axes[0].set_title("Infectious individuals I")
    axes[1].set_title("Exposed individuals E")
    axes[2].set_title("Cumulative infections")
    for ax in axes:
        ax.set_xlabel("Day")
        ax.set_ylabel("Individuals")
        ax.grid(alpha=0.3)
        ax.legend()
    return _save(fig, path)


def plot_spatial_timeseries(history: dict,
                            path: Path = IMAGES_DIR / "spatial_brownian_timeseries.png") -> Path:
    """Compartment counts over time for the spatial Brownian model."""
    t = history["time"]
    fig, ax = plt.subplots(figsize=(9, 5))
    for state in ("S", "E", "I", "R"):
        ax.plot(t, history[state], color=STATE_COLORS[state], label=state)
    ax.plot(t, history["isolated"], "k--", label="isolated")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_spatial_frames(snapshots: list, out_dir: Path = SPATIAL_FRAMES_DIR,
                        interval: int = 10, grid_size: float = 50.0) -> list:
    """Save scatter plots of individual positions every ``interval`` days.

    Files are named ``frame_<k>.png`` with k = 0, 1, 2, ... in time order.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    selected = [snap for snap in snapshots if snap["day"] % interval == 0]
    paths = []
    for k, snap in enumerate(selected):
        fig, ax = plt.subplots(figsize=(6, 6))
        for state, color in STATE_COLORS.items():
            mask = (snap["state"] == state) & (~snap["isolated"])
            ax.scatter(snap["x"][mask], snap["y"][mask], s=8, c=color, label=state)
        iso = snap["isolated"]
        if np.any(iso):
            ax.scatter(snap["x"][iso], snap["y"][iso], s=14, c="black", marker="x",
                       label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {snap['day']}")
        ax.set_aspect("equal")
        ax.legend(loc="upper right", fontsize=7)
        path = out_dir / f"frame_{k}.png"
        fig.savefig(path, dpi=100)
        plt.close(fig)
        paths.append(path)
    logger.info("saved %d spatial frames to %s", len(paths), out_dir)
    return paths
