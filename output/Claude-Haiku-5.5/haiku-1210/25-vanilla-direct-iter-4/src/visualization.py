"""Matplotlib figures for all models. Uses the non-interactive Agg backend."""
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402


def _save(fig, path):
    """Save and close a figure, creating parent directories if needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si_result(result, path):
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(result["time"], result["S"], label="S (susceptible)")
    ax.plot(result["time"], result["I"], label="I (infectious)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir_result(result, path, r0_value):
    """Phase diagram (S versus I) and time series for the SIR model."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    axes[0].plot(result["S"], result["I"], color="tab:red")
    axes[0].set_xlabel("S (susceptible)")
    axes[0].set_ylabel("I (infectious)")
    axes[0].set_title(f"SIR phase diagram (R0 = {r0_value:.2f})")
    axes[0].grid(alpha=0.3)

    axes[1].plot(result["time"], result["S"], label="S")
    axes[1].plot(result["time"], result["I"], label="I")
    axes[1].plot(result["time"], result["R"], label="R")
    axes[1].set_xlabel("Time (days)")
    axes[1].set_ylabel("Individuals")
    axes[1].set_title("SIR time series")
    axes[1].legend()
    axes[1].grid(alpha=0.3)
    return _save(fig, path)


def plot_seir_result(result, path):
    """Multi-state time series for the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(result["time"], result[key], label=key)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title(f"SEIR model (R0 = {result['R0_basic']:.2f})")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare infection curves with and without isolation measures."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    axes[0].plot(baseline["time"], baseline["I"], "--", label="I without isolation")
    axes[0].plot(isolated["time"], isolated["I"], label="I with isolation")
    axes[0].plot(baseline["time"], baseline["E"], "--", label="E without isolation")
    axes[0].plot(isolated["time"], isolated["E"], label="E with isolation")
    axes[0].set_xlabel("Time (days)")
    axes[0].set_ylabel("Individuals")
    axes[0].set_title("Transmission curves before and after isolation")
    axes[0].legend(fontsize=8)
    axes[0].grid(alpha=0.3)

    axes[1].plot(baseline["time"], baseline["R"], "--", label="R without isolation")
    axes[1].plot(isolated["time"], isolated["R"], label="R with isolation")
    axes[1].plot(isolated["time"], isolated["H"], label="H (hospitalised, with isolation)")
    axes[1].plot(isolated["time"], isolated["Sq"] + isolated["Eq"], label="Sq+Eq (isolated)")
    axes[1].set_xlabel("Time (days)")
    axes[1].set_ylabel("Individuals")
    axes[1].set_title("Removed, hospitalised and isolated compartments")
    axes[1].legend(fontsize=8)
    axes[1].grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_frames(snapshots, frames_dir, grid_size):
    """Save one scatter frame per snapshot as ``frame_<day>.png``."""
    frames_dir.mkdir(parents=True, exist_ok=True)
    colors = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}
    paths = []
    for snap in snapshots:
        fig, ax = plt.subplots(figsize=(6, 6))
        states = np.asarray(snap["state"])
        isolated = np.asarray(snap["isolated"], dtype=bool)
        for state, color in colors.items():
            mask = (states == state) & ~isolated
            ax.scatter(snap["x"][mask], snap["y"][mask], s=6, c=color, label=state)
            iso_mask = (states == state) & isolated
            if iso_mask.any():
                ax.scatter(
                    snap["x"][iso_mask], snap["y"][iso_mask], s=14,
                    facecolors="none", edgecolors="black", linewidths=0.6,
                )
        ax.scatter([], [], s=14, facecolors="none", edgecolors="black", label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {snap['day']}")
        ax.legend(loc="upper right", fontsize=7, markerscale=1.5)
        path = frames_dir / f"frame_{snap['day']}.png"
        fig.savefig(path, dpi=80)
        plt.close(fig)
        paths.append(path)
    return paths


def plot_spatial_timeseries(history, path):
    """Time series of state counts and isolated individuals for the spatial model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R", "isolated"):
        ax.plot(history["time"], history[key], label=key)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)
