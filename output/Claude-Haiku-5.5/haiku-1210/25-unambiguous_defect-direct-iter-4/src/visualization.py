"""Matplotlib figures for every model and analysis in the project."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # headless rendering; no display required
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from config import FRAMES_DIR, IMAGES_DIR  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    """Save a figure to ``path``, creating the directory if needed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si_model(result, path=IMAGES_DIR / "SI_model_result.png"):
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(result["time"], result["S"], label="Susceptible S")
    ax.plot(result["time"], result["I"], label="Infectious I")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SI model simulation")
    ax.grid(True, alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_model(result, path=IMAGES_DIR / "SIR_model_result.png"):
    """Phase diagrams (S-I, I-R) and time series for the SIR model."""
    fig, axes = plt.subplots(1, 3, figsize=(16, 4.8))
    axes[0].plot(result["S"], result["I"], color="tab:purple")
    axes[0].set_xlabel("S")
    axes[0].set_ylabel("I")
    axes[0].set_title("Phase diagram S-I")
    axes[1].plot(result["I"], result["R"], color="tab:brown")
    axes[1].set_xlabel("I")
    axes[1].set_ylabel("R")
    axes[1].set_title("Phase diagram I-R")
    axes[2].plot(result["time"], result["S"], label="S")
    axes[2].plot(result["time"], result["I"], label="I")
    axes[2].plot(result["time"], result["R"], label="R")
    axes[2].set_xlabel("Time (days)")
    axes[2].set_ylabel("Number of individuals")
    axes[2].set_title("SIR time series")
    axes[2].legend()
    for ax in axes:
        ax.grid(True, alpha=0.3)
    return _save(fig, path)


def plot_seir_model(result, path=IMAGES_DIR / "SEIR_model_result.png"):
    """Multi-state time series for the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key, label in (("S", "Susceptible S"), ("E", "Exposed E"),
                       ("I", "Infectious I"), ("R", "Recovered R")):
        ax.plot(result["time"], result[key], label=label)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SEIR model simulation")
    ax.grid(True, alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(before, after, path=IMAGES_DIR / "isolation_comparison.png"):
    """Compare infection curves before and after isolation measures."""
    fig, axes = plt.subplots(1, 2, figsize=(14, 5))
    axes[0].plot(before["time"], before["I"], "--", label="I without isolation")
    axes[0].plot(after["time"], after["I"], label="I with isolation")
    axes[0].plot(before["time"], before["H"], ":", label="H without isolation")
    axes[0].plot(after["time"], after["H"], "-.", label="H with isolation")
    axes[0].set_xlabel("Time (days)")
    axes[0].set_ylabel("Number of individuals")
    axes[0].set_title("Infectious and hospitalised populations")
    axes[0].legend()
    axes[1].plot(after["time"], after["Sq"] + after["Eq"], label="Isolated (Sq + Eq)")
    axes[1].plot(after["time"], after["Sq"], ":", label="Sq")
    axes[1].plot(after["time"], after["Eq"], ":", label="Eq")
    axes[1].set_xlabel("Time (days)")
    axes[1].set_ylabel("Number of individuals")
    axes[1].set_title("Isolated population with isolation measures")
    axes[1].legend()
    for ax in axes:
        ax.grid(True, alpha=0.3)
    return _save(fig, path)


def plot_spatial_frames(frames, out_dir=FRAMES_DIR, grid_size=50):
    """Write one PNG per snapshot showing positions and infection states."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for index, frame in enumerate(frames):
        fig, ax = plt.subplots(figsize=(6, 6))
        states = np.asarray(frame["state"])
        xs = np.asarray(frame["x"])
        ys = np.asarray(frame["y"])
        isolated = np.asarray(frame["isolated"], dtype=bool)
        for state, color in STATE_COLORS.items():
            mask = states == state
            ax.scatter(xs[mask], ys[mask], s=8, c=color, label=state)
        if isolated.any():
            ax.scatter(xs[isolated], ys[isolated], s=22, facecolors="none",
                       edgecolors="black", linewidths=0.6, label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Day {frame['day']:.0f}")
        ax.legend(loc="upper right", fontsize=8)
        path = out_dir / f"frame_{index}.png"
        fig.savefig(path, dpi=100)
        plt.close(fig)
        paths.append(path)
    return paths


def plot_spatial_timeseries(with_isolation, without_isolation,
                            path=IMAGES_DIR / "spatial_brownian_timeseries.png"):
    """Infectious and exposed counts over time with and without isolation."""
    fig, axes = plt.subplots(1, 2, figsize=(14, 5))
    t_with = with_isolation["time"]
    t_without = without_isolation["time"]
    axes[0].plot(t_with, with_isolation["I"], label="with isolation")
    axes[0].plot(t_without, without_isolation["I"], "--", label="without isolation")
    axes[0].set_title("Infectious individuals I")
    axes[1].plot(t_with, with_isolation["E"], label="with isolation")
    axes[1].plot(t_without, without_isolation["E"], "--", label="without isolation")
    axes[1].set_title("Exposed individuals E")
    for ax in axes:
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Number of individuals")
        ax.grid(True, alpha=0.3)
        ax.legend()
    return _save(fig, path)
